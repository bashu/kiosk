import threading

import pytest

from shopgame import service as service_module
from shopgame.domain.errors import ActionRefusedError, InvalidInputError
from shopgame.domain.ledger import InsufficientFundsError, Ledger
from shopgame.domain.reports import reconcile
from shopgame.service import GameOverError, GameService, NoGameError
from shopgame.storage.database import Database
from shopgame.rules import Stage
from shopgame.storage.repositories import EventFilter, EventQueries, OperationFilter
from tests.fake_clock import FakeClock


@pytest.fixture
def game_service(database: Database, clock: FakeClock) -> GameService:
    """A service on a fake clock with a new game started with seed 11."""
    game_service = GameService(database, clock)
    game_service.start_game(11)

    return game_service


def stock_shelves(game_service: GameService) -> None:
    """Put 15 of every kiosk product on the shelves of the first store."""
    game_service.execute(
        lambda state, journal: Ledger(state, journal).deliver(1, [(code, 15) for code in state.stores[1].items])
    )


def walk(game_service: GameService, clock: FakeClock, seconds: int) -> None:
    """Let the day go on for some seconds while the page polls once a second."""

    for _second in range(seconds):
        clock.advance(1_000)
        game_service.read(lambda state, _queries: state)


def count_operations(game_service: GameService) -> int:
    """Number of operations in the journal."""
    return game_service.read(lambda _state, queries: queries.sum_operations(OperationFilter()).count)


def test_reading_without_game_reports_it(database: Database):
    with pytest.raises(NoGameError, match="не начата"):
        GameService(database).read(lambda state, _queries: state)


def test_run_days_saves_every_day_and_reconciles(game_service: GameService):
    game_service.execute(lambda state, journal: Ledger(state, journal).deliver(1, [("water", 20), ("milk", 20)]))

    summary, state = game_service.run_days(5)

    assert [day.day for day in summary.days] == [1, 2, 3, 4, 5]
    assert state.day == 6
    assert game_service.read(reconcile).matches


@pytest.mark.parametrize("days", [0, 366, True])
def test_run_days_rejects_out_of_range(game_service: GameService, days: object):
    with pytest.raises(InvalidInputError, match="от 1 до 365"):
        game_service.run_days(days)


def test_interrupted_run_keeps_closed_days(game_service: GameService, monkeypatch: pytest.MonkeyPatch):
    original_play_day = service_module.play_day
    calls: list[int] = []

    def fail_on_third_day(state, journal, now_ms):
        calls.append(state.day)

        if len(calls) == 3:
            raise RuntimeError("power cut")

        return original_play_day(state, journal, now_ms)

    monkeypatch.setattr(service_module, "play_day", fail_on_third_day)

    with pytest.raises(RuntimeError, match="power cut"):
        game_service.run_days(10)

    state = game_service.read(lambda state, _queries: state)
    assert state.day == 3
    assert game_service.read(reconcile).matches


def test_refused_action_keeps_only_refusal_event(game_service: GameService):
    operations_before = count_operations(game_service)

    with pytest.raises(InsufficientFundsError):
        game_service.execute(
            lambda state, journal: Ledger(state, journal).deliver(1, [("chocolate", 30), ("milk", 30), ("water", 30)])
        )

    refusals = game_service.read(lambda _state, queries: queries.count_events("refused", 1, 1, None))
    assert (count_operations(game_service), refusals) == (operations_before, 1)
    assert game_service.read(lambda state, _queries: state.cash) == 5_000_00


def test_game_continues_after_restart_mid_day(database: Database, game_service: GameService, clock: FakeClock):
    stock_shelves(game_service)
    game_service.open_shop()
    walk(game_service, clock, 10)
    before = game_service.read(lambda state, _queries: state)

    restarted = GameService(Database(database.path), clock)
    after = restarted.read(lambda state, _queries: state)

    assert after == before
    assert (after.elapsed_ms, after.stores[1].arrived_customers > 0) == (10_000, True)


def test_long_absence_pauses_the_day(game_service: GameService, clock: FakeClock):
    game_service.open_shop()
    walk(game_service, clock, 10)
    clock.advance(3_600_000)

    state = game_service.read(lambda state, _queries: state)

    assert (state.day, state.elapsed_ms) == (1, 13_000)


def test_reading_report_sees_sales_of_the_running_day(game_service: GameService, clock: FakeClock):
    stock_shelves(game_service)
    game_service.open_shop()
    clock.advance(1_000)
    game_service.read(lambda state, _queries: state)

    for _second in range(29):
        clock.advance(1_000)

    sales = game_service.read(lambda _state, queries: queries.sum_operations(OperationFilter(kind="sale")).count)
    state = game_service.read(lambda state, _queries: state)

    assert sales > 0
    assert state.elapsed_ms == 4_000


def test_reading_closed_shop_writes_nothing(game_service: GameService, clock: FakeClock):
    clock.advance(30_000)

    state = game_service.read(lambda state, _queries: state)

    assert (state.clock_seen_ms, state.elapsed_ms) == (0, 0)


def test_opening_twice_and_unknown_speed_are_refused(game_service: GameService):
    game_service.open_shop()

    with pytest.raises(ActionRefusedError, match="уже открыт"):
        game_service.open_shop()

    with pytest.raises(InvalidInputError, match="×1, ×2, ×4"):
        game_service.set_speed(3)


def test_early_close_ends_day_without_remaining_customers(game_service: GameService, clock: FakeClock):
    stock_shelves(game_service)
    game_service.open_shop()
    walk(game_service, clock, 20)
    arrived = game_service.read(lambda state, _queries: state.stores[1].arrived_customers)

    summary, state, _journal = game_service.close_day()

    assert summary.sales + summary.lost_sales == arrived
    assert (state.day, state.phase.value) == (2, "closed")


def test_run_from_open_day_finishes_it_first(game_service: GameService, clock: FakeClock):
    stock_shelves(game_service)
    game_service.open_shop()
    walk(game_service, clock, 20)
    expected = game_service.read(lambda state, _queries: state.stores[1].expected_customers)

    summary, state = game_service.run_days(2)

    assert summary.days[0].sales + summary.days[0].lost_sales == expected
    assert (state.day, state.phase.value) == (3, "closed")


def test_new_rule_fires_at_once_when_stock_is_low(game_service: GameService):
    game_service.execute(lambda state, _journal: setattr(state, "stage", Stage.SHOP))

    rule = game_service.create_rule(store_id=1, product_code="water", threshold=5, target_level=20)

    state = game_service.read(lambda state, _queries: state)
    fired = game_service.read(lambda _state, queries: queries.count_events("rule_fired", 1, 1, None))
    assert (state.stores[1].items["water"].stock, fired, rule.id) == (20, 1, 1)


def test_parallel_commands_do_not_lose_updates(game_service: GameService):
    game_service.execute(lambda state, journal: Ledger(state, journal).deliver(1, [("water", 30)]))
    errors: list[Exception] = []

    def withdraw_many() -> None:
        try:
            for _attempt in range(20):
                game_service.execute(lambda state, journal: Ledger(state, journal).withdraw(1_00))

        except Exception as error:  # noqa: BLE001 - collected for the assertion below
            errors.append(error)

    threads = [threading.Thread(target=withdraw_many) for _thread in range(4)]

    for thread in threads:
        thread.start()

    runner = threading.Thread(target=game_service.run_days, args=(3,))
    runner.start()

    for thread in [*threads, runner]:
        thread.join()

    state = game_service.read(lambda state, _queries: state)
    assert errors == []
    assert state.owner_wallet == 80 * 1_00
    assert game_service.read(reconcile).matches


def test_new_game_deletes_previous_one(game_service: GameService):
    game_service.run_days(2)

    state = game_service.start_game(5)

    assert (state.day, state.seed) == (1, 5)
    assert count_operations(game_service) == 0


def test_rule_history_survives_rule_deletion(game_service: GameService):
    game_service.execute(lambda state, _journal: setattr(state, "stage", Stage.SHOP))
    rule = game_service.create_rule(store_id=1, product_code="water", threshold=5, target_level=20)
    game_service.run_days(3)
    updated = game_service.update_rule(rule.id, threshold=2, target_level=25, enabled=False)
    game_service.delete_rule(rule.id)

    history = game_service.read(
        lambda _state, queries: EventQueries(queries.session).list_events(EventFilter(rule_id=rule.id), 1, 50)
    )

    assert (updated.threshold, updated.target_level, updated.enabled) == (2, 25, False)
    assert history.total_count >= 1
    assert {event.kind for event in history.rows} <= {"rule_fired", "rule_refused"}
    assert game_service.read(lambda state, _queries: state.rules) == {}
    assert game_service.create_rule(store_id=1, product_code="water", threshold=5, target_level=20).id != rule.id


def test_demo_preset_reaches_chain_with_history(database: Database, clock: FakeClock):
    game_service = GameService(database, clock)

    state = game_service.start_demo()

    fired_rules = game_service.read(lambda _state, queries: queries.count_events("rule_fired", 1, state.day, None))
    assert state.stage is Stage.CHAIN
    assert len(state.stores) == 3
    assert state.owner_wallet > 0
    assert fired_rules > 0
    assert any(item.demand_coefficient != 1.0 for store in state.stores.values() for item in store.items.values())
    assert game_service.read(reconcile).matches


def bankrupt_soon(game_service: GameService) -> None:
    """Empty the shelves and the till so that the company goes bankrupt on the third closed day."""
    game_service.execute(lambda state, journal: Ledger(state, journal).withdraw(state.cash))


def test_run_stops_on_bankruptcy_and_game_refuses_actions(game_service: GameService):
    bankrupt_soon(game_service)

    summary, state = game_service.run_days(30)

    assert [day.is_bankrupt for day in summary.days] == [False, False, True]
    assert state.over_day == 3

    with pytest.raises(GameOverError, match="обанкротилась на 3-й день"):
        game_service.close_day()

    with pytest.raises(GameOverError):
        game_service.open_shop()

    assert game_service.read(reconcile).matches


def test_new_game_after_bankruptcy_starts_over(game_service: GameService):
    bankrupt_soon(game_service)
    game_service.run_days(5)

    state = game_service.start_game(8)

    assert (state.over_day, state.day, state.cash) == (None, 1, 5_000_00)
