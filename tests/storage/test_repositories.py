from collections.abc import Callable

import pytest

from shopgame.domain.ledger import Ledger
from shopgame.domain.state import DayPhase, GameState, Journal, RestockRule
from shopgame.storage.database import Database
from shopgame.storage.repositories import GameRepository, JournalQueries, OperationFilter


@pytest.fixture
def saved_state(database: Database, make_state: Callable[..., GameState]) -> GameState:
    """A game with one delivery and three sales, saved to the database."""
    state = make_state(cash=5_000_00)
    journal = Journal()
    ledger = Ledger(state, journal)
    ledger.deliver(1, [("milk", 10), ("water", 10)])

    for product_code in ("milk", "milk", "water"):
        ledger.sell(1, product_code, 1)

    with database.begin() as session:
        GameRepository(session).save(state, journal)

    return state


def test_saved_state_loads_back_unchanged(database: Database, saved_state: GameState):
    with database.begin() as session:
        loaded = GameRepository(session).load_state()

    assert loaded == saved_state


def test_clock_and_rule_refusal_load_back(database: Database, saved_state: GameState):
    rule = RestockRule(id=0, store_id=1, product_code="milk", threshold=2, target_level=10)

    with database.begin() as session:
        rule.id = GameRepository(session).insert_rule(rule)

    saved_state.rules[rule.id] = rule
    saved_state.phase = DayPhase.OPEN
    saved_state.elapsed_ms = 12_500
    saved_state.speed = 4
    saved_state.clock_seen_ms = 1_700_000_000_000
    rule.refused_day = 1

    with database.begin() as session:
        GameRepository(session).save(saved_state, Journal())

    with database.begin() as session:
        loaded = GameRepository(session).load_state()

    assert loaded == saved_state


def test_failed_transaction_saves_nothing(database: Database, saved_state: GameState):
    journal = Journal()
    Ledger(saved_state, journal).deliver(1, [("bread", 5)])

    with pytest.raises(RuntimeError, match="disk failure"):
        with database.begin() as session:
            GameRepository(session).save(saved_state, journal)

            raise RuntimeError("disk failure")

    with database.begin() as session:
        loaded = GameRepository(session).load_state()
        operation_count = JournalQueries(session).sum_operations(OperationFilter()).count

    assert loaded.stores[1].items["bread"].stock == 0
    assert operation_count == 4


def test_operation_filters_and_totals_cover_whole_selection(database: Database, saved_state: GameState):
    filters = OperationFilter(kind="sale", product_code="milk", day_from=1, day_to=1)

    with database.begin() as session:
        queries = JournalQueries(session)
        first_page = queries.list_operations(filters, page=1, page_size=1)
        second_page = queries.list_operations(filters, page=2, page_size=1)
        totals = queries.sum_operations(filters)

    assert first_page.total_count == 2
    assert [len(first_page.rows), len(second_page.rows)] == [1, 1]
    assert first_page.rows[0].id > second_page.rows[0].id
    assert (totals.count, totals.cash_delta, totals.quantity_delta) == (2, 2 * 90_00, -2)


def test_page_past_the_end_is_empty(database: Database, saved_state: GameState):
    with database.begin() as session:
        page = JournalQueries(session).list_operations(OperationFilter(), page=5, page_size=10)

    assert (page.rows, page.total_count) == ([], 4)
