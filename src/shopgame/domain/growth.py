"""Business growth: conditions of the next stage, moving to it, and opening stores in a chain."""

from dataclasses import dataclass

from ..rules import (
    MAX_STORE_NAME_LENGTH,
    STAGE_TITLES,
    STORE_OPENING_COST,
    TRANSITIONS,
    Stage,
    get_stage_products,
)
from .errors import ActionRefusedError, InvalidInputError
from .ledger import Ledger
from .money import format_amount
from .state import Event, EventKind, GameState, Journal, Store, StoreItem

STAGE_UNLOCKS: dict[Stage, tuple[str, ...]] = {
    Stage.SHOP: (
        "ассортимент 12 товаров",
        "склад 100 шт. на товар",
        "вдвое больше покупателей",
        "правила автозаказа",
        "расходы: аренда и зарплата продавца",
    ),
    Stage.CHAIN: (
        "открытие новых точек (до 4)",
        "сравнение точек в отчётах",
        "у каждой точки свои цены, остатки и спрос",
    ),
}


@dataclass(frozen=True, slots=True)
class Condition:
    """One condition of moving to the next stage and the progress towards it."""

    title: str
    current: int
    required: int
    is_money: bool

    @property
    def is_met(self) -> bool:
        """Whether the condition is fulfilled."""
        return self.current >= self.required


@dataclass(frozen=True, slots=True)
class GrowthOutlook:
    """Where the business is and what the next stage needs and gives."""

    stage: Stage
    next_stage: Stage | None
    conditions: list[Condition]
    cost: int
    unlocks: tuple[str, ...]
    store_count: int
    max_stores: int
    store_opening_cost: int

    @property
    def can_advance(self) -> bool:
        """Whether all conditions of the next stage are met."""
        return self.next_stage is not None and all(condition.is_met for condition in self.conditions)


def describe_growth(state: GameState) -> GrowthOutlook:
    """Report the conditions, the price and the gains of the next stage."""
    transition = TRANSITIONS.get(state.stage)
    conditions: list[Condition] = []

    if transition is not None:
        conditions = [
            Condition("Деньги компании", max(state.cash, 0), transition.min_cash, is_money=True),
            Condition("Прибыльных дней подряд", state.profitable_streak, transition.min_profitable_streak, is_money=False),
        ]

    return GrowthOutlook(
        stage=state.stage,
        next_stage=transition.target if transition else None,
        conditions=conditions,
        cost=transition.cost if transition else 0,
        unlocks=STAGE_UNLOCKS.get(transition.target, ()) if transition else (),
        store_count=len(state.stores),
        max_stores=state.profile.max_stores,
        store_opening_cost=STORE_OPENING_COST,
    )


def advance_stage(state: GameState, journal: Journal) -> GrowthOutlook:
    """Move to the next stage when every condition is met, paying the investment."""
    outlook = describe_growth(state)

    if outlook.next_stage is None:
        raise ActionRefusedError("Бизнес уже на последнем этапе.")

    if unmet := [condition for condition in outlook.conditions if not condition.is_met]:
        details = "; ".join(_describe_condition(condition) for condition in unmet)

        raise ActionRefusedError(f"Условия перехода не выполнены: {details}.", unmet=[condition.title for condition in unmet])

    target = outlook.next_stage
    first_store_id = min(state.stores)
    store_id = first_store_id if target is Stage.SHOP else None
    Ledger(state, journal).invest(store_id, f"Переход на этап «{STAGE_TITLES[target]}»", outlook.cost)
    state.stage = target

    for store in state.stores.values():
        _add_stage_products(state, store)

    journal.add_event(
        Event(
            kind=EventKind.STAGE_CHANGED,
            day=state.day,
            details={"stage": target.value, "title": STAGE_TITLES[target], "unlocks": list(outlook.unlocks)},
        )
    )

    return describe_growth(state)


def open_store(state: GameState, journal: Journal, name: str) -> Store:
    """Open a new store of the chain with empty shelves, market prices and neutral demand."""
    name = name.strip()

    if not 1 <= len(name) <= MAX_STORE_NAME_LENGTH:
        raise InvalidInputError(f"Название точки должно быть от 1 до {MAX_STORE_NAME_LENGTH} символов.", field="name")

    if state.stage is not Stage.CHAIN:
        raise ActionRefusedError(f"Новые точки открываются на этапе «{STAGE_TITLES[Stage.CHAIN]}».")

    if len(state.stores) >= state.profile.max_stores:
        raise ActionRefusedError(f"В сети уже {len(state.stores)} точки — это предел.", max_stores=state.profile.max_stores)

    if any(store.name.casefold() == name.casefold() for store in state.stores.values()):
        raise InvalidInputError(f"Точка «{name}» уже есть.", field="name")

    store = Store(id=max(state.stores) + 1, name=name, opened_day=state.day, items={})

    try:
        Ledger(state, journal).invest(store.id, f"Открытие точки «{name}»", STORE_OPENING_COST)

    except ActionRefusedError:
        # The refusal is saved while the store is not, so it must not point to the store.
        journal.events[-1].store_id = None

        raise

    _add_stage_products(state, store)
    # A store opened while the shop is open gets its first customers on the next day.
    state.stores[store.id] = store
    journal.new_stores.append(store.id)
    journal.add_event(Event(kind=EventKind.STORE_OPENED, day=state.day, store_id=store.id, details={"name": name}))

    return store


def _add_stage_products(state: GameState, store: Store) -> None:
    """Put the products of the current stage that the store does not sell yet on its shelves."""

    for product in get_stage_products(state.stage):
        if product.code not in store.items:
            store.items[product.code] = StoreItem(product_code=product.code, stock=0, sell_price=product.market_price)


def _describe_condition(condition: Condition) -> str:
    """Condition progress like "Деньги компании: 4 200,00 из 15 000,00"."""

    if condition.is_money:
        return f"{condition.title}: {format_amount(condition.current)} из {format_amount(condition.required)}"

    return f"{condition.title}: {condition.current} из {condition.required}"
