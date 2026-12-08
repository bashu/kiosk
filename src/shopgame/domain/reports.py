"""Period reports, reconciliation of the state with the journal, and the product list."""

from dataclasses import dataclass
from typing import Protocol

from .errors import InvalidInputError
from .state import EventKind, GameState, OperationKind


class JournalTotals(Protocol):
    """Sums over the journal that reports are built from."""

    def sum_cash_by_kind(self, day_from: int, day_to: int, store_id: int | None) -> dict[str, int]: ...

    def sum_cost_of_goods_sold(self, day_from: int, day_to: int, store_id: int | None) -> int: ...

    def count_events(self, kind: str, day_from: int, day_to: int, store_id: int | None) -> int: ...

    def sum_cash_before(self, day: int) -> int: ...

    def sum_balances(self) -> tuple[int, int]: ...

    def sum_stock(self) -> dict[tuple[int, str], int]: ...


@dataclass(frozen=True, slots=True)
class PeriodReport:
    """Profit and cash flow over a range of days.

    Profit counts what the business earned: revenue minus the purchase cost of the goods actually sold and
    minus expenses. Cash flow shows where the money went, including stock purchases, investments and
    withdrawals. Opening and closing cash exist only for the whole chain, because money is shared.
    """

    day_from: int
    day_to: int
    store_id: int | None
    revenue: int
    cost_of_goods_sold: int
    expenses: int
    profit: int
    purchases: int
    investments: int
    withdrawals: int
    sales_count: int
    lost_sales_count: int
    opening_cash: int | None
    closing_cash: int | None


@dataclass(frozen=True, slots=True)
class ReconciliationLine:
    """A value recomputed from the journal next to the stored one."""

    title: str
    store_id: int | None
    product_code: str | None
    journal_value: int
    state_value: int

    @property
    def matches(self) -> bool:
        """Whether the journal and the state agree."""
        return self.journal_value == self.state_value


@dataclass(frozen=True, slots=True)
class Reconciliation:
    """All reconciled values."""

    lines: list[ReconciliationLine]

    @property
    def matches(self) -> bool:
        """Whether every value agrees."""
        return all(line.matches for line in self.lines)


def build_period_report(
    state: GameState, totals: JournalTotals, day_from: int, day_to: int, store_id: int | None = None
) -> PeriodReport:
    """Compute profit and cash flow for a range of days, for one store or the whole chain."""

    if not 1 <= day_from <= day_to:
        raise InvalidInputError("Начало периода должно быть не позже конца и не раньше первого дня.")

    if store_id is not None:
        state.get_store(store_id)

    cash_by_kind = totals.sum_cash_by_kind(day_from, day_to, store_id)
    revenue = cash_by_kind.get(OperationKind.SALE, 0)
    cost_of_goods_sold = totals.sum_cost_of_goods_sold(day_from, day_to, store_id)
    expenses = -cash_by_kind.get(OperationKind.EXPENSE, 0)
    opening_cash = closing_cash = None

    if store_id is None:
        opening_cash = state.initial_cash + totals.sum_cash_before(day_from)
        closing_cash = opening_cash + sum(cash_by_kind.values())

    return PeriodReport(
        day_from=day_from,
        day_to=day_to,
        store_id=store_id,
        revenue=revenue,
        cost_of_goods_sold=cost_of_goods_sold,
        expenses=expenses,
        profit=revenue - cost_of_goods_sold - expenses,
        purchases=-cash_by_kind.get(OperationKind.DELIVERY, 0),
        investments=-cash_by_kind.get(OperationKind.INVESTMENT, 0),
        withdrawals=-cash_by_kind.get(OperationKind.WITHDRAWAL, 0),
        sales_count=totals.count_events(EventKind.SALE, day_from, day_to, store_id),
        lost_sales_count=totals.count_events(EventKind.LOST_SALE, day_from, day_to, store_id),
        opening_cash=opening_cash,
        closing_cash=closing_cash,
    )


def reconcile(state: GameState, totals: JournalTotals) -> Reconciliation:
    """Recompute money and stock from the journal and compare them with the current state."""
    cash_delta, owner_delta = totals.sum_balances()
    stock_by_item = totals.sum_stock()
    lines = [
        ReconciliationLine("Деньги компании", None, None, state.initial_cash + cash_delta, state.cash),
        ReconciliationLine("Кошелёк владельца", None, None, owner_delta, state.owner_wallet),
    ]

    for store in state.stores.values():
        for item in store.items.values():
            journal_stock = stock_by_item.get((store.id, item.product_code), 0)
            lines.append(ReconciliationLine("Остаток", store.id, item.product_code, journal_stock, item.stock))

    return Reconciliation(lines=lines)


@dataclass(frozen=True, slots=True)
class ItemRow:
    """A product of a store as shown in the products table."""

    store_id: int
    product_code: str
    name: str
    stock: int
    capacity: int
    purchase_price: int
    market_price: int
    sell_price: int
    demand_coefficient: float
    is_low: bool


def list_store_items(state: GameState, store_id: int | None = None, search: str = "") -> list[ItemRow]:
    """List products of one or all stores, filtered by a case-insensitive part of the product name."""
    needle = search.strip().casefold()
    stores = [state.get_store(store_id)] if store_id is not None else list(state.stores.values())
    capacity = state.profile.capacity
    low_level = max(capacity // 5, 1)
    rows: list[ItemRow] = []

    for store in stores:
        for item in store.items.values():
            product = item.product

            if needle and needle not in product.name.casefold():
                continue

            rows.append(
                ItemRow(
                    store_id=store.id,
                    product_code=item.product_code,
                    name=product.name,
                    stock=item.stock,
                    capacity=capacity,
                    purchase_price=product.purchase_price,
                    market_price=product.market_price,
                    sell_price=item.sell_price,
                    demand_coefficient=item.demand_coefficient,
                    is_low=item.stock <= low_level,
                )
            )

    return rows
