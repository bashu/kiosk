"""Starting a new game."""

import math
import secrets

from ..rules import FIRST_STORE_NAME, INITIAL_CASH, STORE_OPENING_COST, Stage, get_stage_products
from .demand import set_sell_price
from .errors import InvalidInputError
from .growth import advance_stage, describe_growth, open_store
from .ledger import Ledger
from .state import GameState, Journal, Store, StoreItem

MAX_SEED = 2**31 - 1


def choose_seed() -> int:
    """Pick a random seed for a new game."""
    return secrets.randbelow(MAX_SEED) + 1


def create_game(seed: int) -> GameState:
    """Create the state of a new game: day one, a kiosk with empty shelves and market prices."""

    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= MAX_SEED:
        raise InvalidInputError(f"Seed должен быть целым числом от 0 до {MAX_SEED}.")

    items = {
        product.code: StoreItem(product_code=product.code, stock=0, sell_price=product.market_price)
        for product in get_stage_products(Stage.KIOSK)
    }
    state = GameState(
        seed=seed,
        day=1,
        stage=Stage.KIOSK,
        cash=INITIAL_CASH,
        owner_wallet=0,
        initial_cash=INITIAL_CASH,
        profitable_streak=0,
        stores={1: Store(id=1, name=FIRST_STORE_NAME, opened_day=1, items=items)},
        rules={},
    )

    return state


DEMO_SEED = 2026
DEMO_STORE_NAMES = ("Магазин у вокзала", "Магазин в спальном районе")
DEMO_CASH_RESERVE = 3_000_00
DEMO_WITHDRAWAL = 5_000_00
DEMO_UNITS_PER_CUSTOMER = 1.35
DEMO_PRICE_RATIOS: dict[str, float] = {"milk": 1.3, "coffee": 2.0, "chocolate": 1.8}


def plan_demo_day(state: GameState, journal: Journal) -> None:
    """Make the decisions of the scripted demo player for the current day.

    The script grows the business with ordinary player actions: prices, deliveries, moving to the next stage,
    opening stores and one withdrawal. Restock rules are added by the caller, because they need stored ids.
    """
    ledger = Ledger(state, journal)

    if describe_growth(state).can_advance:
        advance_stage(state, journal)

    if state.stage is Stage.CHAIN and len(state.stores) <= len(DEMO_STORE_NAMES):
        name = DEMO_STORE_NAMES[len(state.stores) - 1]

        if state.cash >= STORE_OPENING_COST + DEMO_CASH_RESERVE * 3:
            open_store(state, journal, name)

    if state.stage is Stage.CHAIN and state.owner_wallet == 0 and state.cash >= DEMO_WITHDRAWAL + DEMO_CASH_RESERVE * 3:
        ledger.withdraw(DEMO_WITHDRAWAL)

    for store in state.stores.values():
        for item in store.items.values():
            if (ratio := DEMO_PRICE_RATIOS.get(item.product_code)) is not None:
                set_sell_price(state, store.id, item.product_code, round(item.product.purchase_price * ratio))

    if state.profile.automation:
        return

    for store in state.stores.values():
        for item in store.items.values():
            affordable = (state.cash - DEMO_CASH_RESERVE) // item.product.purchase_price
            quantity = min(state.profile.capacity - item.stock, affordable)

            if quantity > 0:
                ledger.deliver(store.id, [(item.product_code, quantity)])


def list_missing_demo_rules(state: GameState) -> list[tuple[int, str, int, int]]:
    """Restock rules the demo player wants but does not have yet: (store, product, threshold, target).

    The demo player sizes each rule by the expected daily sales of the product: reorder at one and a half days
    of sales, fill up to three days.
    """

    if not state.profile.automation:
        return []

    existing = {(rule.store_id, rule.product_code) for rule in state.rules.values()}
    capacity = state.profile.capacity
    rules: list[tuple[int, str, int, int]] = []

    for store in state.stores.values():
        total_popularity = sum(item.product.popularity for item in store.items.values())

        for item in store.items.values():
            if (store.id, item.product_code) in existing:
                continue

            daily_units = state.profile.base_customers * DEMO_UNITS_PER_CUSTOMER * item.product.popularity / total_popularity
            target_level = min(math.ceil(daily_units * 3), capacity)
            threshold = min(math.ceil(daily_units * 1.5), target_level - 1)
            rules.append((store.id, item.product_code, threshold, target_level))

    return rules


def is_demo_complete(state: GameState) -> bool:
    """Whether the demo has reached a chain with all scripted stores and some history after it."""
    return state.stage is Stage.CHAIN and len(state.stores) > len(DEMO_STORE_NAMES) and state.owner_wallet > 0
