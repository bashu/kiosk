"""The game day in real time: opening the shop, closing early, speed, live updates, running several days."""

from typing import Annotated

from fastapi import APIRouter, Query

from ...domain.day import DaySummary
from ...domain.state import EventKind, GameState
from ...storage.repositories import EventFilter, EventQueries, JournalQueries
from ..dependencies import Service
from ..schemas import (
    CommandResult,
    DayResult,
    DaySummaryView,
    EventView,
    GameView,
    LiveView,
    RunDayLine,
    RunRequest,
    RunResult,
    SpeedRequest,
)

router = APIRouter(prefix="/day", tags=["day"])

MAX_LIVE_VISITS = 20
MAX_LIVE_DAYS = 50
VISIT_KINDS = (EventKind.SALE.value, EventKind.LOST_SALE.value)


@router.post("/open")
def open_shop(service: Service) -> CommandResult:
    """Open the shop: the day starts and customers begin to come."""
    _result, state, journal = service.open_shop()

    return CommandResult(game=GameView.from_state(state), events=[EventView.from_event(event) for event in journal.events])


@router.post("/close")
def close_day(service: Service) -> DayResult:
    """Close the day now: customers who have not come yet do not come; expenses and adaptation follow."""
    summary, state, journal = service.close_day()

    return DayResult(
        game=GameView.from_state(state),
        events=[EventView.from_event(event) for event in journal.events],
        summary=DaySummaryView.from_summary(summary),
    )


@router.put("/speed")
def change_speed(request: SpeedRequest, service: Service) -> CommandResult:
    """Change the speed of the game clock."""
    _result, state, _journal = service.set_speed(request.speed)

    return CommandResult(game=GameView.from_state(state), events=[])


@router.get("/live")
def read_live(service: Service, after_event_id: Annotated[int, Query(ge=0)] = 0) -> LiveView:
    """Move the clock to now and report what happened after the given event: customers and closed days.

    With after_event_id 0 only the current state and the newest event id are returned, to start following.
    """

    def build_live(state: GameState, queries: JournalQueries) -> LiveView:
        events = EventQueries(queries.session)
        last_event_id = events.get_last_event_id()

        if after_event_id == 0:
            game = GameView.from_state(state)

            return LiveView(game=game, visits=[], visit_count=0, closed_days=[], last_event_id=last_event_id)

        visits = events.list_events(EventFilter(kinds=VISIT_KINDS, after_id=after_event_id), 1, MAX_LIVE_VISITS)
        closed = events.list_events(EventFilter(kinds=(EventKind.DAY_CLOSED.value,), after_id=after_event_id), 1, MAX_LIVE_DAYS)

        return LiveView(
            game=GameView.from_state(state),
            visits=[EventView.from_record(record) for record in reversed(visits.rows)],
            visit_count=visits.total_count,
            closed_days=[
                DaySummaryView.from_summary(DaySummary.from_details(record.day, record.details))
                for record in reversed(closed.rows)
            ],
            last_event_id=last_event_id,
        )

    return service.read(build_live)


@router.post("/run")
def run_days(request: RunRequest, service: Service) -> RunResult:
    """Play several days at once, starting with the current one; stops early if the company goes bankrupt."""
    summary, state = service.run_days(request.days)

    return RunResult(
        game=GameView.from_state(state),
        requested_days=request.days,
        days=[
            RunDayLine(
                day=day.day,
                revenue=day.revenue,
                profit=day.profit,
                sales=day.sales,
                lost_sales=day.lost_sales,
                rules_fired=day.rules_fired,
                rules_refused=day.rules_refused,
                cash_after=day.cash_after,
                is_bankrupt=day.is_bankrupt,
            )
            for day in summary.days
        ],
        revenue=summary.revenue,
        profit=summary.profit,
        stopped_by_bankruptcy=summary.days[-1].is_bankrupt,
    )
