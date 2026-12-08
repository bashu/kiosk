import pytest

from shopgame.domain.day import (
    DaySummary,
    advance_clock,
    finish_day,
    open_shop,
    plan_arrivals,
    play_day,
    set_speed,
)
from shopgame.domain.errors import ActionRefusedError, InvalidInputError
from shopgame.domain.game import create_game
from shopgame.domain.ledger import Ledger
from shopgame.domain.state import DayPhase, EventKind, GameState, Journal, OperationKind, RestockRule
from shopgame.rules import DAY_LENGTH_MS, STAGE_PROFILES, Stage

START_MS = 1_000_000


def stocked_game(seed: int = 7) -> GameState:
    """A new game with every kiosk product stocked to 10."""
    state = create_game(seed)
    Ledger(state, Journal()).deliver(1, [(code, 10) for code in state.stores[1].items])

    return state


def opened_game(seed: int = 7) -> tuple[GameState, Journal]:
    """A stocked game with the shop opened at START_MS."""
    state = stocked_game(seed)
    journal = Journal()
    open_shop(state, journal, START_MS)

    return state, journal


def walk_clock(state: GameState, journal: Journal, until_ms: int, step_ms: int) -> None:
    """Advance the clock from its last reading to until_ms in steps, like a page that polls the server."""

    for now_ms in range(state.clock_seen_ms + step_ms, until_ms + 1, step_ms):
        advance_clock(state, journal, now_ms)


def snapshot(state: GameState) -> tuple:
    """Values that must not depend on how often the clock was advanced."""
    store = state.stores[1]

    return (
        state.day,
        state.cash,
        state.elapsed_ms,
        store.arrived_customers,
        {code: (item.stock, item.sold_today, item.lost_today) for code, item in store.items.items()},
    )


def test_new_game_starts_with_closed_shop_at_normal_speed():
    state = create_game(42)

    assert (state.day, state.stage, state.seed) == (1, Stage.KIOSK, 42)
    assert (state.phase, state.speed, state.stores[1].expected_customers) == (DayPhase.CLOSED, 1, 0)


def test_opening_plans_customers_and_checks_rules():
    state = stocked_game()
    state.stage = Stage.SHOP
    state.rules[1] = RestockRule(id=1, store_id=1, product_code="water", threshold=10, target_level=40)
    journal = Journal()

    open_shop(state, journal, START_MS)

    assert (state.phase, state.elapsed_ms, state.clock_seen_ms) == (DayPhase.OPEN, 0, START_MS)
    assert state.stores[1].expected_customers > 0
    assert [event.kind for event in journal.events] == [EventKind.SHOP_OPENED, EventKind.RULE_FIRED]
    assert state.stores[1].items["water"].stock == 40


def test_opening_twice_is_refused():
    state, journal = opened_game()

    with pytest.raises(ActionRefusedError, match="день идёт"):
        open_shop(state, journal, START_MS)


def test_customers_come_as_the_day_goes():
    state, journal = opened_game()
    store = state.stores[1]

    walk_clock(state, journal, START_MS + 20_000, 1_000)

    expected = sum(moment <= 20_000 for moment in plan_arrivals(state, store))
    assert (state.elapsed_ms, store.arrived_customers) == (20_000, expected)
    assert 0 < store.arrived_customers < store.expected_customers


def test_catching_up_at_once_gives_same_day_as_frequent_updates():
    frequent, frequent_journal = opened_game()
    rare, rare_journal = opened_game()

    walk_clock(frequent, frequent_journal, START_MS + 30_000, 500)
    walk_clock(rare, rare_journal, START_MS + 30_000, 3_000)

    assert snapshot(frequent) == snapshot(rare)
    assert len(frequent_journal.operations) == len(rare_journal.operations)


@pytest.mark.parametrize(
    ("gap_ms", "elapsed_ms"),
    [
        pytest.param(3_600_000, 3_000, id="long-pause-counts-as-three-seconds"),
        pytest.param(-5_000, 0, id="clock-went-back"),
    ],
)
def test_gap_between_updates_is_limited(gap_ms: int, elapsed_ms: int):
    state, journal = opened_game()

    advance_clock(state, journal, START_MS + gap_ms)

    assert state.elapsed_ms == elapsed_ms


def test_speed_change_affects_only_the_rest_of_the_day():
    state, journal = opened_game()
    walk_clock(state, journal, START_MS + 30_000, 1_000)
    set_speed(state, 2)

    walk_clock(state, journal, START_MS + 30_000 + 14_000, 1_000)
    elapsed_before_end = state.elapsed_ms
    result = advance_clock(state, journal, START_MS + 30_000 + 15_000)

    assert elapsed_before_end == 58_000
    assert result.summary is not None
    assert (state.phase, state.day) == (DayPhase.CLOSED, 2)


def test_unknown_speed_is_rejected():
    with pytest.raises(InvalidInputError, match="×1, ×2, ×4"):
        set_speed(create_game(1), 3)


def test_day_closes_itself_when_time_is_up():
    state, journal = opened_game()
    expected_customers = state.stores[1].expected_customers

    walk_clock(state, journal, START_MS + 60_000, 3_000)

    closed = [event for event in journal.events if event.kind is EventKind.DAY_CLOSED]
    assert len(closed) == 1
    assert closed[0].details["sales"] + closed[0].details["lost_sales"] == expected_customers
    assert (state.phase, state.day, state.elapsed_ms, state.stores[1].expected_customers) == (DayPhase.CLOSED, 2, 0, 0)


def test_clock_does_not_run_while_shop_is_closed():
    state = stocked_game()
    journal = Journal()

    result = advance_clock(state, journal, START_MS + 30_000)

    assert (result.visits, result.summary, state.elapsed_ms, journal.events) == ([], None, 0, [])


def test_early_close_leaves_remaining_customers_out():
    state, journal = opened_game()
    walk_clock(state, journal, START_MS + 20_000, 1_000)
    arrived = state.stores[1].arrived_customers

    summary = finish_day(state, journal)

    assert summary.sales + summary.lost_sales == arrived
    assert summary.expenses == STAGE_PROFILES[Stage.KIOSK].daily_expenses_total
    assert state.day == 2


def test_close_without_opening_charges_expenses_and_keeps_demand():
    state = stocked_game()
    journal = Journal()

    summary = finish_day(state, journal)

    assert (summary.sales, summary.lost_sales, summary.demand_changes) == (0, 0, 0)
    assert summary.expenses == STAGE_PROFILES[Stage.KIOSK].daily_expenses_total
    assert {item.demand_coefficient for item in state.stores[1].items.values()} == {1.0}


def test_customer_without_stock_is_a_lost_sale():
    state = create_game(3)
    journal = Journal()
    open_shop(state, journal, START_MS)

    result = advance_clock(state, journal, START_MS + 3_000)

    assert result.visits
    assert not any(visit.is_sale for visit in result.visits)
    assert {event.kind for event in journal.events} == {EventKind.SHOP_OPENED, EventKind.LOST_SALE}


def test_sale_down_to_threshold_fires_rule_right_after_it():
    state = stocked_game()
    state.stage = Stage.SHOP
    state.rules[1] = RestockRule(id=1, store_id=1, product_code="water", threshold=9, target_level=40)
    journal = Journal()

    play_day(state, journal, START_MS)

    first_water_sale = next(
        index
        for index, operation in enumerate(journal.operations)
        if operation.kind is OperationKind.SALE and operation.lines[0].product_code == "water"
    )
    following = journal.operations[first_water_sale + 1]
    assert (following.kind, following.rule_id) == (OperationKind.DELIVERY, 1)


def test_play_day_from_open_shop_finishes_the_day():
    state, journal = opened_game()
    walk_clock(state, journal, START_MS + 20_000, 1_000)
    expected = state.stores[1].expected_customers

    summary = play_day(state, journal, START_MS + 21_000)

    assert summary.sales + summary.lost_sales == expected
    assert (state.phase, state.day) == (DayPhase.CLOSED, 2)


def test_summary_rebuilds_from_day_closed_event():
    state = stocked_game()
    journal = Journal()

    summary = play_day(state, journal, START_MS)

    closed = next(event for event in journal.events if event.kind is EventKind.DAY_CLOSED)
    assert DaySummary.from_details(closed.day, closed.details) == summary


def test_profitable_streak_counts_and_resets():
    state = stocked_game()

    first = play_day(state, Journal(), START_MS)
    streak_after_first = state.profitable_streak
    second = play_day(state, Journal(), START_MS)

    assert (first.profit > 0, streak_after_first) == (True, 1)
    assert (second.profit < 0, state.profitable_streak) == (True, 0)


def indebted_game(debt_days: int) -> GameState:
    """A game with empty shelves, no money and the given number of days already in debt."""
    state = create_game(5)
    state.cash = -1_00
    state.debt_days = debt_days

    return state


def test_debt_repaid_in_time_resets_counter():
    state = stocked_game()
    state.cash = -1_00
    state.debt_days = 2

    summary = play_day(state, Journal(), START_MS)

    assert (summary.is_bankrupt, summary.debt_days, state.debt_days) == (False, 0, 0)
    assert state.day == 2


def test_first_day_in_debt_counts_towards_bankruptcy():
    state = indebted_game(0)

    summary = finish_day(state, Journal())

    assert (summary.debt_days, summary.is_bankrupt, state.day) == (1, False, 2)


def test_third_day_in_debt_ends_game_without_preparing_next_day():
    state = indebted_game(2)
    journal = Journal()

    summary = finish_day(state, journal)

    assert summary.is_bankrupt
    assert (state.over_day, state.day, state.phase) == (1, 1, DayPhase.CLOSED)
    assert journal.events[-1].kind is EventKind.BANKRUPTCY
    assert journal.events[-1].details["debt"] == -state.cash


def test_day_length_is_one_minute():
    assert DAY_LENGTH_MS == 60_000
