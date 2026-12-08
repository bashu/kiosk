"""Database tables. Money columns hold kopecks."""

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base class of all tables."""


class GameRow(Base):
    """The single row with the overall game state."""

    __tablename__ = "game"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    seed: Mapped[int] = mapped_column(Integer)
    day: Mapped[int] = mapped_column(Integer)
    stage: Mapped[str] = mapped_column(String(16))
    cash: Mapped[int] = mapped_column(Integer)
    owner_wallet: Mapped[int] = mapped_column(Integer)
    initial_cash: Mapped[int] = mapped_column(Integer)
    profitable_streak: Mapped[int] = mapped_column(Integer)
    day_revenue: Mapped[int] = mapped_column(Integer)
    day_cost: Mapped[int] = mapped_column(Integer)
    day_expenses: Mapped[int] = mapped_column(Integer)
    day_rules_fired: Mapped[int] = mapped_column(Integer)
    day_rules_refused: Mapped[int] = mapped_column(Integer)
    debt_days: Mapped[int] = mapped_column(Integer)
    over_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    phase: Mapped[str] = mapped_column(String(16))
    elapsed_ms: Mapped[int] = mapped_column(Integer)
    speed: Mapped[int] = mapped_column(Integer)
    clock_seen_ms: Mapped[int] = mapped_column(Integer)


class StoreRow(Base):
    """A selling point and its customer counters for the current day."""

    __tablename__ = "store"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    opened_day: Mapped[int] = mapped_column(Integer)
    expected_customers: Mapped[int] = mapped_column(Integer)
    arrived_customers: Mapped[int] = mapped_column(Integer)


class StoreItemRow(Base):
    """Stock, price and demand of one product in one store."""

    __tablename__ = "store_item"

    store_id: Mapped[int] = mapped_column(ForeignKey("store.id"), primary_key=True)
    product_code: Mapped[str] = mapped_column(String(32), primary_key=True)
    stock: Mapped[int] = mapped_column(Integer)
    sell_price: Mapped[int] = mapped_column(Integer)
    demand_coefficient: Mapped[float] = mapped_column(Float)
    sold_today: Mapped[int] = mapped_column(Integer)
    lost_today: Mapped[int] = mapped_column(Integer)


class OperationRow(Base):
    """An immutable ledger operation."""

    __tablename__ = "operation"
    __table_args__ = (
        Index("ix_operation_day", "day"),
        Index("ix_operation_kind_day", "kind", "day"),
        Index("ix_operation_store_day", "store_id", "day"),
        Index("ix_operation_rule", "rule_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[int] = mapped_column(Integer)
    store_id: Mapped[int | None] = mapped_column(ForeignKey("store.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(16))
    rule_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String(128))
    cash_delta: Mapped[int] = mapped_column(Integer)
    owner_delta: Mapped[int] = mapped_column(Integer)


class OperationLineRow(Base):
    """A product line of an operation."""

    __tablename__ = "operation_line"
    __table_args__ = (
        Index("ix_operation_line_operation", "operation_id"),
        Index("ix_operation_line_product", "product_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    operation_id: Mapped[int] = mapped_column(ForeignKey("operation.id"))
    product_code: Mapped[str] = mapped_column(String(32))
    quantity_delta: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[int] = mapped_column(Integer)
    unit_cost: Mapped[int] = mapped_column(Integer)
    amount: Mapped[int] = mapped_column(Integer)


class EventRow(Base):
    """A journal event shown in the event feed."""

    __tablename__ = "event"
    __table_args__ = (
        Index("ix_event_day", "day"),
        Index("ix_event_rule", "rule_id"),
        Index("ix_event_kind_day", "kind", "day"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(32))
    store_id: Mapped[int | None] = mapped_column(ForeignKey("store.id"), nullable=True)
    product_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    rule_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    operation_id: Mapped[int | None] = mapped_column(ForeignKey("operation.id"), nullable=True)
    details: Mapped[dict] = mapped_column(JSON)


class DemandChangeRow(Base):
    """History of demand coefficient changes."""

    __tablename__ = "demand_change"
    __table_args__ = (Index("ix_demand_change_item", "store_id", "product_code", "day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[int] = mapped_column(Integer)
    store_id: Mapped[int] = mapped_column(ForeignKey("store.id"))
    product_code: Mapped[str] = mapped_column(String(32))
    old_value: Mapped[float] = mapped_column(Float)
    new_value: Mapped[float] = mapped_column(Float)
    sold: Mapped[int] = mapped_column(Integer)
    lost: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(16))


class RestockRuleRow(Base):
    """A restock rule; operations and events keep its id after it is deleted."""

    __tablename__ = "restock_rule"
    __table_args__ = (
        UniqueConstraint("store_id", "product_code", name="uq_restock_rule_item"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("store.id"))
    product_code: Mapped[str] = mapped_column(String(32))
    threshold: Mapped[int] = mapped_column(Integer)
    target_level: Mapped[int] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean)
    refused_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
