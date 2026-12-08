"""Request and response schemas of the JSON API. Money values are kopecks."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..domain.day import DaySummary
from ..domain.demand import get_price_limits
from ..domain.growth import GrowthOutlook, describe_growth
from ..domain.reports import ItemRow, PeriodReport, Reconciliation, list_store_items
from ..domain.state import DemandChange, Event, GameState, RestockRule, Store
from ..rules import (
    BANKRUPTCY_DEBT_DAYS,
    DAY_LENGTH_MS,
    GAME_SPEEDS,
    MAX_RUN_DAYS,
    MAX_STORE_NAME_LENGTH,
    PRODUCTS,
    STAGE_TITLES,
)
from ..storage.models import DemandChangeRow
from ..storage.repositories import EventRecord, OperationRecord, OperationTotals, Page

Kopecks = Annotated[int, Field(description="Money amount in kopecks")]
PositiveCount = Annotated[int, Field(gt=0, le=10_000)]


class Schema(BaseModel):
    """Base of all schemas: unknown fields in requests are rejected."""

    model_config = ConfigDict(extra="forbid")


class ErrorBody(Schema):
    """Why a request was refused."""

    code: str
    message: str
    details: dict[str, object] = {}


class ErrorResponse(Schema):
    """Error envelope."""

    error: ErrorBody


class ProductView(Schema):
    """A catalog product."""

    code: str
    name: str
    purchase_price: Kopecks
    market_price: Kopecks
    min_price: Kopecks
    max_price: Kopecks
    min_stage: str


class ItemView(Schema):
    """A product in a store."""

    store_id: int
    product_code: str
    name: str
    stock: int
    capacity: int
    purchase_price: Kopecks
    market_price: Kopecks
    sell_price: Kopecks
    demand_coefficient: float
    is_low: bool

    @classmethod
    def from_row(cls, row: ItemRow) -> "ItemView":
        """Convert a domain product row."""
        return cls(
            store_id=row.store_id,
            product_code=row.product_code,
            name=row.name,
            stock=row.stock,
            capacity=row.capacity,
            purchase_price=row.purchase_price,
            market_price=row.market_price,
            sell_price=row.sell_price,
            demand_coefficient=row.demand_coefficient,
            is_low=row.is_low,
        )


class StoreView(Schema):
    """A store with its shelves and today's customers."""

    id: int
    name: str
    opened_day: int
    expected_customers: int
    arrived_customers: int
    remaining_customers: int
    items: list[ItemView]

    @classmethod
    def from_store(cls, state: GameState, store: Store) -> "StoreView":
        """Convert a domain store."""
        return cls(
            id=store.id,
            name=store.name,
            opened_day=store.opened_day,
            expected_customers=store.expected_customers,
            arrived_customers=store.arrived_customers,
            remaining_customers=store.remaining_customers,
            items=[ItemView.from_row(row) for row in list_store_items(state, store.id)],
        )


class RuleView(Schema):
    """A restock rule."""

    id: int
    store_id: int
    product_code: str
    threshold: int
    target_level: int
    enabled: bool

    @classmethod
    def from_rule(cls, rule: RestockRule) -> "RuleView":
        """Convert a domain rule."""
        return cls(
            id=rule.id,
            store_id=rule.store_id,
            product_code=rule.product_code,
            threshold=rule.threshold,
            target_level=rule.target_level,
            enabled=rule.enabled,
        )


class ConditionView(Schema):
    """Progress towards one condition of the next stage."""

    title: str
    current: int
    required: int
    is_money: bool
    is_met: bool


class GrowthView(Schema):
    """Where the business is and what the next stage needs and gives."""

    stage: str
    stage_title: str
    next_stage: str | None
    next_stage_title: str | None
    conditions: list[ConditionView]
    cost: Kopecks
    unlocks: list[str]
    can_advance: bool
    store_count: int
    max_stores: int
    store_opening_cost: Kopecks
    automation: bool

    @classmethod
    def from_outlook(cls, outlook: GrowthOutlook, automation: bool) -> "GrowthView":
        """Convert the domain outlook."""
        return cls(
            stage=outlook.stage.value,
            stage_title=STAGE_TITLES[outlook.stage],
            next_stage=outlook.next_stage.value if outlook.next_stage else None,
            next_stage_title=STAGE_TITLES[outlook.next_stage] if outlook.next_stage else None,
            conditions=[
                ConditionView(
                    title=condition.title,
                    current=condition.current,
                    required=condition.required,
                    is_money=condition.is_money,
                    is_met=condition.is_met,
                )
                for condition in outlook.conditions
            ],
            cost=outlook.cost,
            unlocks=list(outlook.unlocks),
            can_advance=outlook.can_advance,
            store_count=outlook.store_count,
            max_stores=outlook.max_stores,
            store_opening_cost=outlook.store_opening_cost,
            automation=automation,
        )


class GameView(Schema):
    """Everything the main screen shows."""

    seed: int
    day: int
    stage: str
    stage_title: str
    cash: Kopecks
    owner_wallet: Kopecks
    initial_cash: Kopecks
    is_in_debt: bool
    debt_days: int
    days_to_bankruptcy: int | None
    over_day: int | None
    profitable_streak: int
    day_revenue: Kopecks
    day_cost: Kopecks
    day_expenses: Kopecks
    day_profit: Kopecks
    daily_expenses: list[tuple[str, int]]
    stores: list[StoreView]
    rules: list[RuleView]
    growth: GrowthView
    max_run_days: int
    phase: str
    elapsed_ms: int
    day_length_ms: int
    speed: int
    speeds: list[int]

    @classmethod
    def from_state(cls, state: GameState) -> "GameView":
        """Convert the domain state."""
        days_to_bankruptcy = BANKRUPTCY_DEBT_DAYS - state.debt_days if state.is_in_debt and not state.is_over else None

        return cls(
            seed=state.seed,
            day=state.day,
            stage=state.stage.value,
            stage_title=STAGE_TITLES[state.stage],
            cash=state.cash,
            owner_wallet=state.owner_wallet,
            initial_cash=state.initial_cash,
            is_in_debt=state.is_in_debt,
            debt_days=state.debt_days,
            days_to_bankruptcy=days_to_bankruptcy,
            over_day=state.over_day,
            profitable_streak=state.profitable_streak,
            day_revenue=state.day_revenue,
            day_cost=state.day_cost,
            day_expenses=state.day_expenses,
            day_profit=state.day_revenue - state.day_cost - state.day_expenses,
            daily_expenses=list(state.profile.daily_expenses),
            stores=[StoreView.from_store(state, store) for store in state.stores.values()],
            rules=[RuleView.from_rule(rule) for rule in sorted(state.rules.values(), key=lambda rule: rule.id)],
            growth=GrowthView.from_outlook(describe_growth(state), state.profile.automation),
            max_run_days=MAX_RUN_DAYS,
            phase=state.phase.value,
            elapsed_ms=state.elapsed_ms,
            day_length_ms=DAY_LENGTH_MS,
            speed=state.speed,
            speeds=list(GAME_SPEEDS),
        )


class EventView(Schema):
    """A journal event."""

    id: int | None
    day: int
    kind: str
    store_id: int | None
    product_code: str | None
    rule_id: int | None
    operation_id: int | None
    details: dict[str, object]

    @classmethod
    def from_event(cls, event: Event) -> "EventView":
        """Convert an event produced by a command."""
        return cls(
            id=event.id,
            day=event.day,
            kind=event.kind.value,
            store_id=event.store_id,
            product_code=event.product_code,
            rule_id=event.rule_id,
            operation_id=event.operation.id if event.operation else None,
            details=event.details,
        )

    @classmethod
    def from_record(cls, record: EventRecord) -> "EventView":
        """Convert a stored event."""
        return cls(
            id=record.id,
            day=record.day,
            kind=record.kind,
            store_id=record.store_id,
            product_code=record.product_code,
            rule_id=record.rule_id,
            operation_id=record.operation_id,
            details=record.details,
        )


class CommandResult(Schema):
    """Result of a command: the new state and the events to show."""

    game: GameView
    events: list[EventView]


class DemandChangeView(Schema):
    """A change of a demand coefficient and its signals."""

    day: int
    store_id: int
    product_code: str
    old_value: float
    new_value: float
    sold: int
    lost: int
    reason: str

    @classmethod
    def from_change(cls, change: DemandChange | DemandChangeRow) -> "DemandChangeView":
        """Convert a domain change or a stored row."""
        return cls(
            day=change.day,
            store_id=change.store_id,
            product_code=change.product_code,
            old_value=change.old_value,
            new_value=change.new_value,
            sold=change.sold,
            lost=change.lost,
            reason=change.reason,
        )


class DaySummaryView(Schema):
    """Results of a closed day."""

    day: int
    revenue: Kopecks
    cost_of_goods_sold: Kopecks
    expenses: Kopecks
    profit: Kopecks
    sales: int
    lost_sales: int
    rules_fired: int
    rules_refused: int
    demand_changes: int
    cash_after: Kopecks
    debt_days: int
    is_bankrupt: bool

    @classmethod
    def from_summary(cls, summary: DaySummary) -> "DaySummaryView":
        """Convert a domain summary."""
        return cls(day=summary.day, **summary.to_details())


class DayResult(CommandResult):
    """Result of closing a day."""

    summary: DaySummaryView


class RunDayLine(Schema):
    """Short line of one day in a run."""

    day: int
    revenue: Kopecks
    profit: Kopecks
    sales: int
    lost_sales: int
    rules_fired: int
    rules_refused: int
    cash_after: Kopecks
    is_bankrupt: bool


class LiveView(Schema):
    """What changed since the last update: the state now, the latest customers and the days that closed."""

    game: GameView
    visits: list[EventView]
    visit_count: int
    closed_days: list[DaySummaryView]
    last_event_id: int


class RunResult(Schema):
    """Result of running several days."""

    game: GameView
    requested_days: int
    days: list[RunDayLine]
    revenue: Kopecks
    profit: Kopecks
    stopped_by_bankruptcy: bool


class NewGameRequest(Schema):
    """Start a new game; a random seed is chosen when none is given."""

    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)


class SpeedRequest(Schema):
    """Speed of the game clock."""

    speed: int


class RunRequest(Schema):
    """How many days to run."""

    days: int = Field(ge=1, le=MAX_RUN_DAYS)


class DeliveryLine(Schema):
    """A product to order: a quantity, or "fill" to order up to the warehouse capacity at the moment of delivery."""

    product_code: str = Field(max_length=32)
    quantity: PositiveCount | None = None
    fill: bool = False

    @model_validator(mode="after")
    def check_amount(self) -> "DeliveryLine":
        """Exactly one of quantity and fill must be given."""

        if (self.quantity is None) == (not self.fill):
            raise ValueError("give either quantity or fill")

        return self


class DeliveryRequest(Schema):
    """Products to order for a store."""

    lines: list[DeliveryLine] = Field(min_length=1, max_length=50)


class PriceRequest(Schema):
    """New sell price."""

    price: Kopecks = Field(gt=0)


class OpenStoreRequest(Schema):
    """Name of a new store."""

    name: str = Field(min_length=1, max_length=MAX_STORE_NAME_LENGTH)


class WithdrawalRequest(Schema):
    """Amount to take out of the company."""

    amount: Kopecks = Field(gt=0)


class RuleCreateRequest(Schema):
    """A new restock rule."""

    store_id: int
    product_code: str = Field(max_length=32)
    threshold: int = Field(ge=0, le=10_000)
    target_level: int = Field(ge=1, le=10_000)


class RuleUpdateRequest(Schema):
    """New parameters of a restock rule."""

    threshold: int = Field(ge=0, le=10_000)
    target_level: int = Field(ge=1, le=10_000)
    enabled: bool


class OperationLineView(Schema):
    """A product line of an operation."""

    product_code: str
    quantity_delta: int
    unit_price: Kopecks
    amount: Kopecks


class OperationView(Schema):
    """An operation in the table."""

    id: int
    day: int
    kind: str
    source: str
    store_id: int | None
    rule_id: int | None
    title: str
    cash_delta: Kopecks
    owner_delta: Kopecks
    lines: list[OperationLineView]

    @classmethod
    def from_record(cls, record: OperationRecord) -> "OperationView":
        """Convert a stored operation."""
        return cls(
            id=record.id,
            day=record.day,
            kind=record.kind,
            source=record.source,
            store_id=record.store_id,
            rule_id=record.rule_id,
            title=record.title,
            cash_delta=record.cash_delta,
            owner_delta=record.owner_delta,
            lines=[OperationLineView(**line) for line in record.lines],
        )


class OperationTotalsView(Schema):
    """Sums over the whole filtered selection."""

    count: int
    cash_delta: Kopecks
    owner_delta: Kopecks
    quantity_delta: int

    @classmethod
    def from_totals(cls, totals: OperationTotals) -> "OperationTotalsView":
        """Convert domain totals."""
        return cls(
            count=totals.count,
            cash_delta=totals.cash_delta,
            owner_delta=totals.owner_delta,
            quantity_delta=totals.quantity_delta,
        )


class OperationPage(Schema):
    """One page of operations with totals of the whole selection."""

    rows: list[OperationView]
    total_count: int
    page: int
    page_size: int
    totals: OperationTotalsView

    @classmethod
    def from_page(cls, page: Page[OperationRecord], totals: OperationTotals) -> "OperationPage":
        """Convert a stored page."""
        return cls(
            rows=[OperationView.from_record(record) for record in page.rows],
            total_count=page.total_count,
            page=page.page,
            page_size=page.page_size,
            totals=OperationTotalsView.from_totals(totals),
        )


class EventPage(Schema):
    """One page of the event feed."""

    rows: list[EventView]
    total_count: int
    page: int
    page_size: int


class PeriodReportView(Schema):
    """Profit and cash flow over a range of days."""

    day_from: int
    day_to: int
    store_id: int | None
    revenue: Kopecks
    cost_of_goods_sold: Kopecks
    expenses: Kopecks
    profit: Kopecks
    purchases: Kopecks
    investments: Kopecks
    withdrawals: Kopecks
    sales_count: int
    lost_sales_count: int
    opening_cash: Kopecks | None
    closing_cash: Kopecks | None

    @classmethod
    def from_report(cls, report: PeriodReport) -> "PeriodReportView":
        """Convert a domain report."""
        return cls(
            day_from=report.day_from,
            day_to=report.day_to,
            store_id=report.store_id,
            revenue=report.revenue,
            cost_of_goods_sold=report.cost_of_goods_sold,
            expenses=report.expenses,
            profit=report.profit,
            purchases=report.purchases,
            investments=report.investments,
            withdrawals=report.withdrawals,
            sales_count=report.sales_count,
            lost_sales_count=report.lost_sales_count,
            opening_cash=report.opening_cash,
            closing_cash=report.closing_cash,
        )


class ReconciliationLineView(Schema):
    """A value from the journal next to the stored one."""

    title: str
    store_id: int | None
    product_code: str | None
    journal_value: int
    state_value: int
    matches: bool


class ReconciliationView(Schema):
    """All reconciled values."""

    matches: bool
    lines: list[ReconciliationLineView]

    @classmethod
    def from_reconciliation(cls, reconciliation: Reconciliation) -> "ReconciliationView":
        """Convert a domain reconciliation."""
        return cls(
            matches=reconciliation.matches,
            lines=[
                ReconciliationLineView(
                    title=line.title,
                    store_id=line.store_id,
                    product_code=line.product_code,
                    journal_value=line.journal_value,
                    state_value=line.state_value,
                    matches=line.matches,
                )
                for line in reconciliation.lines
            ],
        )


class DemandHistoryView(Schema):
    """Demand coefficient of one product in one store and how it got there."""

    store_id: int
    product_code: str
    coefficient: float
    initial: float
    changes: list[DemandChangeView]


def build_catalog() -> list[ProductView]:
    """All products with their price limits."""
    products: list[ProductView] = []

    for product in PRODUCTS:
        lowest, highest = get_price_limits(product.code)
        products.append(
            ProductView(
                code=product.code,
                name=product.name,
                purchase_price=product.purchase_price,
                market_price=product.market_price,
                min_price=lowest,
                max_price=highest,
                min_stage=product.min_stage.value,
            )
        )

    return products
