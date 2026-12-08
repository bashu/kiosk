"""Loading and saving the game state, and read-only queries for tables and reports."""

from dataclasses import dataclass

from sqlalchemy import Select, bindparam, delete, func, insert, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from ..domain.state import DayPhase, GameState, Journal, RestockRule, Store, StoreItem
from ..rules import Stage
from .models import (
    DemandChangeRow,
    EventRow,
    GameRow,
    OperationLineRow,
    OperationRow,
    RestockRuleRow,
    StoreItemRow,
    StoreRow,
)

GAME_ROW_ID = 1

class GameRepository:
    """Reads and writes the game state within the caller's transaction."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def load_state(self) -> GameState | None:
        """Load the whole game state, or None when no game has been started."""
        session = self.session

        if (game := session.get(GameRow, GAME_ROW_ID)) is None:
            return None

        stores: dict[int, Store] = {}

        for store_row in session.scalars(select(StoreRow).order_by(StoreRow.id)):
            stores[store_row.id] = Store(
                id=store_row.id,
                name=store_row.name,
                opened_day=store_row.opened_day,
                items={},
                expected_customers=store_row.expected_customers,
                arrived_customers=store_row.arrived_customers,
            )

        for item_row in session.scalars(select(StoreItemRow)):
            stores[item_row.store_id].items[item_row.product_code] = StoreItem(
                product_code=item_row.product_code,
                stock=item_row.stock,
                sell_price=item_row.sell_price,
                demand_coefficient=item_row.demand_coefficient,
                sold_today=item_row.sold_today,
                lost_today=item_row.lost_today,
            )

        rules = {
            rule_row.id: RestockRule(
                id=rule_row.id,
                store_id=rule_row.store_id,
                product_code=rule_row.product_code,
                threshold=rule_row.threshold,
                target_level=rule_row.target_level,
                enabled=rule_row.enabled,
                refused_day=rule_row.refused_day,
            )
            for rule_row in session.scalars(select(RestockRuleRow).order_by(RestockRuleRow.id))
        }

        return GameState(
            seed=game.seed,
            day=game.day,
            stage=Stage(game.stage),
            cash=game.cash,
            owner_wallet=game.owner_wallet,
            initial_cash=game.initial_cash,
            profitable_streak=game.profitable_streak,
            stores=stores,
            rules=rules,
            day_revenue=game.day_revenue,
            day_cost=game.day_cost,
            day_expenses=game.day_expenses,
            day_rules_fired=game.day_rules_fired,
            day_rules_refused=game.day_rules_refused,
            debt_days=game.debt_days,
            over_day=game.over_day,
            phase=DayPhase(game.phase),
            elapsed_ms=game.elapsed_ms,
            speed=game.speed,
            clock_seen_ms=game.clock_seen_ms,
        )

    def save(self, state: GameState, journal: Journal) -> None:
        """Write the changed state and append the journal records."""
        self._save_game(state)
        self._save_stores(state)
        self._save_rule_refusals(state)
        self.append_journal(journal)

    def insert_rule(self, rule: RestockRule) -> int:
        """Store a new restock rule and return its id; ids of deleted rules are never reused."""
        row = RestockRuleRow(
            store_id=rule.store_id,
            product_code=rule.product_code,
            threshold=rule.threshold,
            target_level=rule.target_level,
            enabled=rule.enabled,
            refused_day=rule.refused_day,
        )
        self.session.add(row)
        self.session.flush()

        return row.id

    def update_rule(self, rule: RestockRule) -> None:
        """Store changed parameters of a restock rule."""
        self.session.execute(
            update(RestockRuleRow)
            .where(RestockRuleRow.id == rule.id)
            .values(threshold=rule.threshold, target_level=rule.target_level, enabled=rule.enabled)
        )

    def delete_rule(self, rule_id: int) -> None:
        """Delete a restock rule; its history stays in operations and events."""
        self.session.execute(delete(RestockRuleRow).where(RestockRuleRow.id == rule_id))

    def _save_game(self, state: GameState) -> None:
        """Insert or update the single game row."""
        values = {
            "id": GAME_ROW_ID,
            "seed": state.seed,
            "day": state.day,
            "stage": state.stage.value,
            "cash": state.cash,
            "owner_wallet": state.owner_wallet,
            "initial_cash": state.initial_cash,
            "profitable_streak": state.profitable_streak,
            "day_revenue": state.day_revenue,
            "day_cost": state.day_cost,
            "day_expenses": state.day_expenses,
            "day_rules_fired": state.day_rules_fired,
            "day_rules_refused": state.day_rules_refused,
            "debt_days": state.debt_days,
            "over_day": state.over_day,
            "phase": state.phase.value,
            "elapsed_ms": state.elapsed_ms,
            "speed": state.speed,
            "clock_seen_ms": state.clock_seen_ms,
        }
        statement = sqlite_insert(GameRow).values(values)
        self.session.execute(statement.on_conflict_do_update(index_elements=["id"], set_=values))

    def _save_rule_refusals(self, state: GameState) -> None:
        """Store the day of the last refusal of every rule; rules refuse during customer service."""

        if not state.rules:
            return

        statement = (
            update(RestockRuleRow)
            .where(RestockRuleRow.id == bindparam("rule_id"))
            .values(refused_day=bindparam("refused_day"))
        )
        rows = [{"rule_id": rule.id, "refused_day": rule.refused_day} for rule in state.rules.values()]
        self.session.connection().execute(statement, rows)

    def _save_stores(self, state: GameState) -> None:
        """Insert new stores and items and update the existing ones."""
        store_values = [
            {
                "id": store.id,
                "name": store.name,
                "opened_day": store.opened_day,
                "expected_customers": store.expected_customers,
                "arrived_customers": store.arrived_customers,
            }
            for store in state.stores.values()
        ]
        item_values = [
            {
                "store_id": store.id,
                "product_code": item.product_code,
                "stock": item.stock,
                "sell_price": item.sell_price,
                "demand_coefficient": item.demand_coefficient,
                "sold_today": item.sold_today,
                "lost_today": item.lost_today,
            }
            for store in state.stores.values()
            for item in store.items.values()
        ]

        if store_values:
            statement = sqlite_insert(StoreRow)
            self.session.execute(
                statement.on_conflict_do_update(
                    index_elements=["id"],
                    set_={
                        "name": statement.excluded.name,
                        "expected_customers": statement.excluded.expected_customers,
                        "arrived_customers": statement.excluded.arrived_customers,
                    },
                ),
                store_values,
            )

        if item_values:
            statement = sqlite_insert(StoreItemRow)
            self.session.execute(
                statement.on_conflict_do_update(
                    index_elements=["store_id", "product_code"],
                    set_={
                        "stock": statement.excluded.stock,
                        "sell_price": statement.excluded.sell_price,
                        "demand_coefficient": statement.excluded.demand_coefficient,
                        "sold_today": statement.excluded.sold_today,
                        "lost_today": statement.excluded.lost_today,
                    },
                ),
                item_values,
            )

    def append_journal(self, journal: Journal) -> None:
        """Insert operations, lines, events and demand changes in batches.

        Ids are assigned here so that events can point to operations without a round trip per row;
        this is safe because all writes go through one lock.
        """
        session = self.session
        next_operation_id = (session.scalar(select(func.max(OperationRow.id))) or 0) + 1
        operation_values: list[dict] = []
        line_values: list[dict] = []

        for operation in journal.operations:
            operation.id = next_operation_id
            next_operation_id += 1
            operation_values.append(
                {
                    "id": operation.id,
                    "day": operation.day,
                    "store_id": operation.store_id,
                    "kind": operation.kind.value,
                    "source": operation.source.value,
                    "rule_id": operation.rule_id,
                    "title": operation.title,
                    "cash_delta": operation.cash_delta,
                    "owner_delta": operation.owner_delta,
                }
            )
            line_values.extend(
                {
                    "operation_id": operation.id,
                    "product_code": line.product_code,
                    "quantity_delta": line.quantity_delta,
                    "unit_price": line.unit_price,
                    "unit_cost": line.unit_cost,
                    "amount": line.amount,
                }
                for line in operation.lines
            )

        event_values = [
            {
                "day": event.day,
                "kind": event.kind.value,
                "store_id": event.store_id,
                "product_code": event.product_code,
                "rule_id": event.rule_id,
                "operation_id": event.operation.id if event.operation else None,
                "details": event.details,
            }
            for event in journal.events
        ]
        demand_values = [
            {
                "day": change.day,
                "store_id": change.store_id,
                "product_code": change.product_code,
                "old_value": change.old_value,
                "new_value": change.new_value,
                "sold": change.sold,
                "lost": change.lost,
                "reason": change.reason,
            }
            for change in journal.demand_changes
        ]

        connection = session.connection()

        for model, values in (
            (OperationRow, operation_values),
            (OperationLineRow, line_values),
            (EventRow, event_values),
            (DemandChangeRow, demand_values),
        ):
            if values:
                connection.execute(insert(model.__table__), values)


@dataclass(frozen=True, slots=True)
class OperationFilter:
    """Filters of the operations table; None means "any"."""

    kind: str | None = None
    store_id: int | None = None
    product_code: str | None = None
    source: str | None = None
    day_from: int | None = None
    day_to: int | None = None
    rule_id: int | None = None
    operation_id: int | None = None


@dataclass(frozen=True, slots=True)
class Page[RowType]:
    """One page of a list plus facts about the whole selection."""

    rows: list[RowType]
    total_count: int
    page: int
    page_size: int


@dataclass(frozen=True, slots=True)
class OperationRecord:
    """An operation with its lines, as shown in the operations table."""

    id: int
    day: int
    kind: str
    source: str
    store_id: int | None
    rule_id: int | None
    title: str
    cash_delta: int
    owner_delta: int
    lines: list[dict]


@dataclass(frozen=True, slots=True)
class OperationTotals:
    """Sums over the whole filtered selection, not just the current page."""

    count: int
    cash_delta: int
    owner_delta: int
    quantity_delta: int


class JournalQueries:
    """Read-only queries over the journal for tables, feeds and reports."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_operations(self, filters: OperationFilter, page: int, page_size: int) -> Page[OperationRecord]:
        """Return one page of operations, newest first."""
        statement = self._filter_operations(select(OperationRow), filters)
        total_count = self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        operation_rows = list(
            self.session.scalars(
                statement.order_by(OperationRow.id.desc()).offset((page - 1) * page_size).limit(page_size)
            )
        )
        lines_by_operation: dict[int, list[dict]] = {row.id: [] for row in operation_rows}

        if lines_by_operation:
            line_rows = self.session.scalars(
                select(OperationLineRow)
                .where(OperationLineRow.operation_id.in_(lines_by_operation))
                .order_by(OperationLineRow.id)
            )

            for line_row in line_rows:
                lines_by_operation[line_row.operation_id].append(
                    {
                        "product_code": line_row.product_code,
                        "quantity_delta": line_row.quantity_delta,
                        "unit_price": line_row.unit_price,
                        "amount": line_row.amount,
                    }
                )

        records = [
            OperationRecord(
                id=row.id,
                day=row.day,
                kind=row.kind,
                source=row.source,
                store_id=row.store_id,
                rule_id=row.rule_id,
                title=row.title,
                cash_delta=row.cash_delta,
                owner_delta=row.owner_delta,
                lines=lines_by_operation[row.id],
            )
            for row in operation_rows
        ]

        return Page(rows=records, total_count=total_count, page=page, page_size=page_size)

    def sum_operations(self, filters: OperationFilter) -> OperationTotals:
        """Sum money and, when a product is chosen, quantity over the whole filtered selection."""
        money_statement = self._filter_operations(
            select(
                func.count(OperationRow.id),
                func.coalesce(func.sum(OperationRow.cash_delta), 0),
                func.coalesce(func.sum(OperationRow.owner_delta), 0),
            ),
            filters,
        )
        count, cash_delta, owner_delta = self.session.execute(money_statement).one()
        quantity_statement = self._filter_operations(
            select(func.coalesce(func.sum(OperationLineRow.quantity_delta), 0)).join(
                OperationRow, OperationRow.id == OperationLineRow.operation_id
            ),
            filters,
            join_lines=False,
        )

        if filters.product_code is not None:
            quantity_statement = quantity_statement.where(OperationLineRow.product_code == filters.product_code)

        quantity_delta = self.session.scalar(quantity_statement) or 0

        return OperationTotals(count=count, cash_delta=cash_delta, owner_delta=owner_delta, quantity_delta=quantity_delta)

    def _filter_operations(self, statement: Select, filters: OperationFilter, *, join_lines: bool = True) -> Select:
        """Apply the table filters to an operations query."""
        conditions = []

        if filters.kind is not None:
            conditions.append(OperationRow.kind == filters.kind)

        if filters.store_id is not None:
            conditions.append(OperationRow.store_id == filters.store_id)

        if filters.source is not None:
            conditions.append(OperationRow.source == filters.source)

        if filters.rule_id is not None:
            conditions.append(OperationRow.rule_id == filters.rule_id)

        if filters.operation_id is not None:
            conditions.append(OperationRow.id == filters.operation_id)

        if filters.day_from is not None:
            conditions.append(OperationRow.day >= filters.day_from)

        if filters.day_to is not None:
            conditions.append(OperationRow.day <= filters.day_to)

        if filters.product_code is not None and join_lines:
            conditions.append(
                OperationRow.id.in_(
                    select(OperationLineRow.operation_id).where(OperationLineRow.product_code == filters.product_code)
                )
            )

        return statement.where(*conditions)

    def sum_cash_by_kind(self, day_from: int, day_to: int, store_id: int | None) -> dict[str, int]:
        """Sum company money changes by operation type over a range of days."""
        statement = (
            select(OperationRow.kind, func.sum(OperationRow.cash_delta))
            .where(OperationRow.day >= day_from, OperationRow.day <= day_to)
            .group_by(OperationRow.kind)
        )

        if store_id is not None:
            statement = statement.where(OperationRow.store_id == store_id)

        return {kind: total for kind, total in self.session.execute(statement)}

    def sum_cost_of_goods_sold(self, day_from: int, day_to: int, store_id: int | None) -> int:
        """Sum the purchase cost of goods sold over a range of days."""
        statement = (
            select(func.coalesce(func.sum(-OperationLineRow.quantity_delta * OperationLineRow.unit_cost), 0))
            .join(OperationRow, OperationRow.id == OperationLineRow.operation_id)
            .where(OperationRow.kind == "sale", OperationRow.day >= day_from, OperationRow.day <= day_to)
        )

        if store_id is not None:
            statement = statement.where(OperationRow.store_id == store_id)

        return self.session.scalar(statement) or 0

    def count_events(self, kind: str, day_from: int, day_to: int, store_id: int | None) -> int:
        """Count events of one kind over a range of days."""
        statement = select(func.count(EventRow.id)).where(
            EventRow.kind == kind, EventRow.day >= day_from, EventRow.day <= day_to
        )

        if store_id is not None:
            statement = statement.where(EventRow.store_id == store_id)

        return self.session.scalar(statement) or 0

    def sum_cash_before(self, day: int) -> int:
        """Sum company money changes of all days before the given one."""
        statement = select(func.coalesce(func.sum(OperationRow.cash_delta), 0)).where(OperationRow.day < day)

        return self.session.scalar(statement) or 0

    def sum_balances(self) -> tuple[int, int]:
        """Sum company and owner money changes over the whole journal."""
        statement = select(
            func.coalesce(func.sum(OperationRow.cash_delta), 0),
            func.coalesce(func.sum(OperationRow.owner_delta), 0),
        )
        cash_delta, owner_delta = self.session.execute(statement).one()

        return cash_delta, owner_delta

    def sum_stock(self) -> dict[tuple[int, str], int]:
        """Sum quantity changes per store and product over the whole journal."""
        statement = (
            select(OperationRow.store_id, OperationLineRow.product_code, func.sum(OperationLineRow.quantity_delta))
            .join(OperationRow, OperationRow.id == OperationLineRow.operation_id)
            .group_by(OperationRow.store_id, OperationLineRow.product_code)
        )

        return {(store_id, product_code): quantity for store_id, product_code, quantity in self.session.execute(statement)}


@dataclass(frozen=True, slots=True)
class EventFilter:
    """Filters of the event feed; None means "any"."""

    kinds: tuple[str, ...] | None = None
    store_id: int | None = None
    rule_id: int | None = None
    day_from: int | None = None
    day_to: int | None = None
    after_id: int | None = None


@dataclass(frozen=True, slots=True)
class EventRecord:
    """An event as shown in the feed."""

    id: int
    day: int
    kind: str
    store_id: int | None
    product_code: str | None
    rule_id: int | None
    operation_id: int | None
    details: dict


class EventQueries:
    """Read-only queries over the event feed and the demand history."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_events(self, filters: EventFilter, page: int, page_size: int) -> Page[EventRecord]:
        """Return one page of events, newest first."""
        conditions = []

        if filters.kinds is not None:
            conditions.append(EventRow.kind.in_(filters.kinds))

        if filters.store_id is not None:
            conditions.append(EventRow.store_id == filters.store_id)

        if filters.rule_id is not None:
            conditions.append(EventRow.rule_id == filters.rule_id)

        if filters.day_from is not None:
            conditions.append(EventRow.day >= filters.day_from)

        if filters.day_to is not None:
            conditions.append(EventRow.day <= filters.day_to)

        if filters.after_id is not None:
            conditions.append(EventRow.id > filters.after_id)

        total_count = self.session.scalar(select(func.count(EventRow.id)).where(*conditions)) or 0
        statement = select(EventRow).where(*conditions).order_by(EventRow.id.desc())
        rows = self.session.scalars(statement.offset((page - 1) * page_size).limit(page_size))
        records = [
            EventRecord(
                id=row.id,
                day=row.day,
                kind=row.kind,
                store_id=row.store_id,
                product_code=row.product_code,
                rule_id=row.rule_id,
                operation_id=row.operation_id,
                details=row.details,
            )
            for row in rows
        ]

        return Page(rows=records, total_count=total_count, page=page, page_size=page_size)

    def get_last_event_id(self) -> int:
        """Id of the newest event, or 0 when the journal is empty."""
        return self.session.scalar(select(func.max(EventRow.id))) or 0

    def list_demand_changes(self, store_id: int, product_code: str, limit: int) -> list[DemandChangeRow]:
        """Return the latest demand changes of one product in one store, newest first."""
        statement = (
            select(DemandChangeRow)
            .where(DemandChangeRow.store_id == store_id, DemandChangeRow.product_code == product_code)
            .order_by(DemandChangeRow.id.desc())
            .limit(limit)
        )

        return list(self.session.scalars(statement))
