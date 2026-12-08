"""In-memory game state and the records an action produces.

A command loads the state, changes it through the ledger and the other domain modules, and the storage layer
saves the changed state together with the new records in one transaction.
"""

from dataclasses import dataclass, field
from enum import StrEnum

from ..rules import DEMAND_INITIAL, PRODUCTS_BY_CODE, STAGE_PROFILES, Product, Stage, StageProfile
from .errors import NotFoundError


class OperationKind(StrEnum):
    """Type of a ledger operation; each type has a fixed effect on stock and money."""

    DELIVERY = "delivery"
    SALE = "sale"
    EXPENSE = "expense"
    INVESTMENT = "investment"
    WITHDRAWAL = "withdrawal"


class Source(StrEnum):
    """Who caused an operation or an event."""

    PLAYER = "player"
    CUSTOMER = "customer"
    RULE = "rule"
    SYSTEM = "system"


class DayPhase(StrEnum):
    """Whether the shop is open for customers on the current day."""

    CLOSED = "closed"
    OPEN = "open"


class EventKind(StrEnum):
    """Things worth showing to the player that are not always operations."""

    SALE = "sale"
    LOST_SALE = "lost_sale"
    DELIVERY = "delivery"
    REFUSED = "refused"
    EXPENSE = "expense"
    WITHDRAWAL = "withdrawal"
    RULE_FIRED = "rule_fired"
    RULE_REFUSED = "rule_refused"
    DEMAND_CHANGED = "demand_changed"
    DEMAND_RESET = "demand_reset"
    STAGE_CHANGED = "stage_changed"
    STORE_OPENED = "store_opened"
    SHOP_OPENED = "shop_opened"
    DAY_CLOSED = "day_closed"
    BANKRUPTCY = "bankruptcy"


@dataclass(slots=True)
class StoreItem:
    """A product on the shelves of one store."""

    product_code: str
    stock: int
    sell_price: int
    demand_coefficient: float = DEMAND_INITIAL
    sold_today: int = 0
    lost_today: int = 0

    @property
    def product(self) -> Product:
        """Catalog entry of this product."""
        return PRODUCTS_BY_CODE[self.product_code]


@dataclass(slots=True)
class Store:
    """A selling point with its own stock, prices and demand."""

    id: int
    name: str
    opened_day: int
    items: dict[str, StoreItem]
    expected_customers: int = 0
    arrived_customers: int = 0

    @property
    def remaining_customers(self) -> int:
        """Customers of the current day who have not come yet."""
        return max(self.expected_customers - self.arrived_customers, 0)

    def get_item(self, product_code: str) -> StoreItem:
        """Return the store item or raise NotFoundError if the store does not sell the product."""

        if (item := self.items.get(product_code)) is None:
            raise NotFoundError(f"В точке «{self.name}» нет товара «{product_code}».", product=product_code)

        return item


@dataclass(slots=True)
class RestockRule:
    """Order a product up to the target level when its stock drops to the threshold."""

    id: int
    store_id: int
    product_code: str
    threshold: int
    target_level: int
    enabled: bool = True
    refused_day: int | None = None


@dataclass(slots=True)
class GameState:
    """Everything the game needs to decide the next action."""

    seed: int
    day: int
    stage: Stage
    cash: int
    owner_wallet: int
    initial_cash: int
    profitable_streak: int
    stores: dict[int, Store]
    rules: dict[int, RestockRule]
    day_revenue: int = 0
    day_cost: int = 0
    day_expenses: int = 0
    day_rules_fired: int = 0
    day_rules_refused: int = 0
    debt_days: int = 0
    over_day: int | None = None
    phase: DayPhase = DayPhase.CLOSED
    elapsed_ms: int = 0
    speed: int = 1
    clock_seen_ms: int = 0

    @property
    def is_over(self) -> bool:
        """Whether the company went bankrupt and the game has ended."""
        return self.over_day is not None

    @property
    def is_open(self) -> bool:
        """Whether the shop is open and customers are coming."""
        return self.phase is DayPhase.OPEN

    @property
    def profile(self) -> StageProfile:
        """Parameters of the current stage."""
        return STAGE_PROFILES[self.stage]

    @property
    def is_in_debt(self) -> bool:
        """Whether company money is below zero."""
        return self.cash < 0

    def get_store(self, store_id: int) -> Store:
        """Return the store or raise NotFoundError."""

        if (store := self.stores.get(store_id)) is None:
            raise NotFoundError(f"Точка #{store_id} не найдена.", store=store_id)

        return store

    def get_rule(self, rule_id: int) -> RestockRule:
        """Return the restock rule or raise NotFoundError."""

        if (rule := self.rules.get(rule_id)) is None:
            raise NotFoundError(f"Правило #{rule_id} не найдено.", rule=rule_id)

        return rule


@dataclass(slots=True)
class OperationLine:
    """One product in an operation. Sales carry the purchase price as unit cost for the cost of goods sold."""

    product_code: str
    quantity_delta: int
    unit_price: int
    amount: int
    unit_cost: int = 0


@dataclass(slots=True)
class Operation:
    """An immutable ledger record. Money deltas are signed: negative means money leaves."""

    kind: OperationKind
    day: int
    store_id: int | None
    source: Source
    cash_delta: int
    owner_delta: int = 0
    rule_id: int | None = None
    title: str = ""
    lines: list[OperationLine] = field(default_factory=list)
    id: int | None = None


@dataclass(slots=True)
class Event:
    """A journal event; may point to the operation it describes."""

    kind: EventKind
    day: int
    store_id: int | None = None
    product_code: str | None = None
    rule_id: int | None = None
    details: dict[str, object] = field(default_factory=dict)
    operation: Operation | None = None
    id: int | None = None


@dataclass(slots=True)
class DemandChange:
    """A change of a demand coefficient and the data that caused it."""

    day: int
    store_id: int
    product_code: str
    old_value: float
    new_value: float
    sold: int
    lost: int
    reason: str


@dataclass(slots=True)
class Journal:
    """Records produced by one transaction, in the order they happened."""

    operations: list[Operation] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    demand_changes: list[DemandChange] = field(default_factory=list)
    new_stores: list[int] = field(default_factory=list)

    def add_event(self, event: Event) -> Event:
        """Append an event and return it."""
        self.events.append(event)

        return event
