"""The game day in real time: the shop opens, customers come on a clock, the day closes by time or early."""

from dataclasses import dataclass

from ..rules import BANKRUPTCY_DEBT_DAYS, DAY_LENGTH_MS, GAME_SPEEDS, MAX_CLOCK_GAP_MS
from .automation import check_all_rules, check_item_rule
from .demand import choose_wish, derive_random, plan_customers, update_coefficients
from .errors import ActionRefusedError, InvalidInputError
from .ledger import Ledger, OutOfStockError
from .state import DayPhase, Event, EventKind, GameState, Journal, Operation, Store


@dataclass(frozen=True, slots=True)
class Visit:
    """One customer's visit: a sale or a lost sale."""

    store_id: int
    customer_number: int
    product_code: str
    quantity: int
    operation: Operation | None

    @property
    def is_sale(self) -> bool:
        """Whether the customer bought what they wanted."""
        return self.operation is not None


@dataclass(frozen=True, slots=True)
class DaySummary:
    """Results of a closed day; stored in the details of its day_closed event."""

    day: int
    revenue: int
    cost_of_goods_sold: int
    expenses: int
    profit: int
    sales: int
    lost_sales: int
    rules_fired: int
    rules_refused: int
    demand_changes: int
    cash_after: int
    debt_days: int
    is_bankrupt: bool

    @classmethod
    def from_details(cls, day: int, details: dict[str, object]) -> "DaySummary":
        """Rebuild a summary from a day_closed event."""
        return cls(day=day, **{name: details[name] for name in cls.__slots__ if name != "day"})

    def to_details(self) -> dict[str, object]:
        """Event details of the day_closed event."""
        return {name: getattr(self, name) for name in self.__slots__ if name != "day"}


@dataclass(frozen=True, slots=True)
class ClockResult:
    """What happened while the clock caught up with the current moment."""

    visits: list[Visit]
    summary: DaySummary | None


def open_shop(state: GameState, journal: Journal, now_ms: int) -> None:
    """Open the shop for the current day: plan customers, start the clock and check restock rules."""

    if state.is_open:
        raise ActionRefusedError("Магазин уже открыт: день идёт.")

    state.phase = DayPhase.OPEN
    state.elapsed_ms = 0
    state.clock_seen_ms = now_ms

    for store in state.stores.values():
        store.expected_customers = plan_customers(state, store)
        store.arrived_customers = 0

    journal.add_event(
        Event(
            kind=EventKind.SHOP_OPENED,
            day=state.day,
            details={"customers": {str(store.id): store.expected_customers for store in state.stores.values()}},
        )
    )
    check_all_rules(state, Ledger(state, journal))


def set_speed(state: GameState, speed: int) -> None:
    """Change how fast the day goes; the part of the day that has passed stays as it is."""

    if speed not in GAME_SPEEDS:
        allowed = ", ".join(f"×{value}" for value in GAME_SPEEDS)

        raise InvalidInputError(f"Скорость может быть только {allowed}.", field="speed")

    state.speed = speed


def advance_clock(state: GameState, journal: Journal, now_ms: int) -> ClockResult:
    """Move the open day to the current moment: serve customers whose time has come, close the day at its end.

    Only the time while the game is watched counts: a gap between two calls longer than MAX_CLOCK_GAP_MS counts as
    MAX_CLOCK_GAP_MS, and a negative gap (the machine clock went back) counts as zero.
    """

    if not state.is_open:
        return ClockResult(visits=[], summary=None)

    gap = min(max(now_ms - state.clock_seen_ms, 0), MAX_CLOCK_GAP_MS)
    state.clock_seen_ms = now_ms
    state.elapsed_ms = min(state.elapsed_ms + gap * state.speed, DAY_LENGTH_MS)
    visits = serve_due_customers(state, journal, state.elapsed_ms)
    summary = finish_day(state, journal) if state.elapsed_ms >= DAY_LENGTH_MS else None

    return ClockResult(visits=visits, summary=summary)


def plan_arrivals(state: GameState, store: Store) -> list[int]:
    """Moments of the day, in milliseconds, when the customers of a store come; sorted."""
    generator = derive_random(state.seed, "arrivals", state.day, store.id)

    return sorted(generator.randrange(DAY_LENGTH_MS) for _customer in range(store.expected_customers))


def serve_due_customers(state: GameState, journal: Journal, until_ms: int) -> list[Visit]:
    """Serve every customer who has come by the given moment, in the order of arrival across all stores."""
    due: list[tuple[int, int]] = []

    for store in state.stores.values():
        arrivals = plan_arrivals(state, store)
        due.extend((moment, store.id) for moment in arrivals[store.arrived_customers :] if moment <= until_ms)

    ledger = Ledger(state, journal)

    return [_serve_customer(state, ledger, state.stores[store_id]) for _moment, store_id in sorted(due)]


def finish_day(state: GameState, journal: Journal) -> DaySummary:
    """Close the current day and prepare the next one with the shop closed.

    Customers who have not come yet do not come. Order: daily expenses, demand adaptation, profitable streak, debt.
    After the last day of debt allowed the company goes bankrupt and no next day is prepared.
    """
    ledger = Ledger(state, journal)

    for store in state.stores.values():
        for title, amount in state.profile.daily_expenses:
            ledger.charge_expense(store.id, title, amount)

    items = [item for store in state.stores.values() for item in store.items.values()]
    demand_changes = update_coefficients(state, journal)
    profit = state.day_revenue - state.day_cost - state.day_expenses
    state.profitable_streak = state.profitable_streak + 1 if profit > 0 else 0
    state.debt_days = state.debt_days + 1 if state.is_in_debt else 0

    if state.debt_days >= BANKRUPTCY_DEBT_DAYS:
        state.over_day = state.day

    summary = DaySummary(
        day=state.day,
        revenue=state.day_revenue,
        cost_of_goods_sold=state.day_cost,
        expenses=state.day_expenses,
        profit=profit,
        sales=sum(item.sold_today for item in items),
        lost_sales=sum(item.lost_today for item in items),
        rules_fired=state.day_rules_fired,
        rules_refused=state.day_rules_refused,
        demand_changes=len(demand_changes),
        cash_after=state.cash,
        debt_days=state.debt_days,
        is_bankrupt=state.is_over,
    )
    journal.add_event(Event(kind=EventKind.DAY_CLOSED, day=state.day, details=summary.to_details()))
    state.phase = DayPhase.CLOSED

    if state.is_over:
        journal.add_event(
            Event(
                kind=EventKind.BANKRUPTCY,
                day=state.day,
                details={"debt": -state.cash, "debt_days": state.debt_days, "stage": state.stage.value},
            )
        )

        return summary

    state.day += 1
    prepare_day(state)

    return summary


def prepare_day(state: GameState) -> None:
    """Reset the daily counters of a new day; customers are planned when the shop opens."""
    state.phase = DayPhase.CLOSED
    state.elapsed_ms = 0
    state.day_revenue = state.day_cost = state.day_expenses = 0
    state.day_rules_fired = state.day_rules_refused = 0

    for store in state.stores.values():
        store.expected_customers = store.arrived_customers = 0

        for item in store.items.values():
            item.sold_today = item.lost_today = 0


def play_day(state: GameState, journal: Journal, now_ms: int) -> DaySummary:
    """Play the current day at once: open the shop if needed, serve every customer, close the day."""

    if not state.is_open:
        open_shop(state, journal, now_ms)

    serve_due_customers(state, journal, DAY_LENGTH_MS)

    return finish_day(state, journal)


def _serve_customer(state: GameState, ledger: Ledger, store: Store) -> Visit:
    """Serve the next customer of a store: sell if the product is in stock, otherwise record a lost sale.

    After a sale the restock rule of the product is checked at once.
    """
    customer_number = store.arrived_customers
    store.arrived_customers += 1
    wish = choose_wish(state, store, customer_number)

    try:
        operation = ledger.sell(store.id, wish.product_code, wish.quantity)

    except OutOfStockError as error:
        item = store.items[wish.product_code]
        item.lost_today += 1
        ledger.journal.add_event(
            Event(
                kind=EventKind.LOST_SALE,
                day=state.day,
                store_id=store.id,
                product_code=wish.product_code,
                details={"quantity": wish.quantity, "available": error.details["available"]},
            )
        )

        return Visit(store.id, customer_number, wish.product_code, wish.quantity, operation=None)

    check_item_rule(state, ledger, store.id, wish.product_code)

    return Visit(store.id, customer_number, wish.product_code, wish.quantity, operation=operation)
