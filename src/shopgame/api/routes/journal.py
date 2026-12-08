"""Operations table, event feed, reports and reconciliation."""

from typing import Annotated

from fastapi import APIRouter, Query

from ...domain.reports import build_period_report, reconcile
from ...domain.state import EventKind, GameState, OperationKind, Source
from ...storage.repositories import EventFilter, EventQueries, JournalQueries, OperationFilter
from ..dependencies import Service
from ..schemas import EventPage, EventView, OperationPage, PeriodReportView, ReconciliationView

router = APIRouter(tags=["journal"])

Page = Annotated[int, Query(ge=1, le=100_000)]
PageSize = Annotated[int, Query(ge=1, le=200)]
Day = Annotated[int | None, Query(ge=1)]


@router.get("/operations")
def list_operations(
    service: Service,
    kind: OperationKind | None = None,
    store_id: int | None = None,
    product_code: Annotated[str | None, Query(max_length=32)] = None,
    source: Source | None = None,
    rule_id: int | None = None,
    operation_id: int | None = None,
    day_from: Day = None,
    day_to: Day = None,
    page: Page = 1,
    page_size: PageSize = 50,
) -> OperationPage:
    """One page of operations, newest first, with totals over the whole filtered selection."""
    filters = OperationFilter(
        kind=kind.value if kind else None,
        store_id=store_id,
        product_code=product_code,
        source=source.value if source else None,
        day_from=day_from,
        day_to=day_to,
        rule_id=rule_id,
        operation_id=operation_id,
    )

    return service.read(
        lambda _state, queries: OperationPage.from_page(
            queries.list_operations(filters, page, page_size), queries.sum_operations(filters)
        )
    )


@router.get("/events")
def list_events(
    service: Service,
    kinds: Annotated[list[EventKind] | None, Query()] = None,
    store_id: int | None = None,
    rule_id: int | None = None,
    day_from: Day = None,
    day_to: Day = None,
    page: Page = 1,
    page_size: PageSize = 50,
) -> EventPage:
    """One page of the event feed, newest first."""
    filters = EventFilter(
        kinds=tuple(kind.value for kind in kinds) if kinds else None,
        store_id=store_id,
        rule_id=rule_id,
        day_from=day_from,
        day_to=day_to,
    )

    def build_page(_state: GameState, queries: JournalQueries) -> EventPage:
        events = EventQueries(queries.session).list_events(filters, page, page_size)

        return EventPage(
            rows=[EventView.from_record(record) for record in events.rows],
            total_count=events.total_count,
            page=events.page,
            page_size=events.page_size,
        )

    return service.read(build_page)


@router.get("/reports/period")
def read_period_report(
    service: Service,
    day_from: Annotated[int, Query(ge=1)],
    day_to: Annotated[int, Query(ge=1)],
    store_id: int | None = None,
) -> PeriodReportView:
    """Profit and cash flow over a range of days, for one store or the whole chain."""
    return service.read(
        lambda state, queries: PeriodReportView.from_report(build_period_report(state, queries, day_from, day_to, store_id))
    )


@router.get("/reports/reconciliation")
def read_reconciliation(service: Service) -> ReconciliationView:
    """Money and stock recomputed from the journal next to the current values."""
    return service.read(lambda state, queries: ReconciliationView.from_reconciliation(reconcile(state, queries)))
