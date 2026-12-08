from collections.abc import Callable

import pytest

from shopgame.domain.errors import InvalidInputError
from shopgame.domain.ledger import Ledger
from shopgame.domain.reports import build_period_report, list_store_items, reconcile
from shopgame.domain.state import GameState, Journal
from shopgame.storage.database import Database
from shopgame.storage.repositories import GameRepository, JournalQueries


@pytest.fixture
def play_days(database: Database, make_state: Callable[..., GameState]) -> Callable[..., GameState]:
    """Run a list of per-day actions on a fresh state, saving each day, and return the state."""

    def play(*day_actions: Callable[[Ledger], object], cash: int = 5_000_00) -> GameState:
        state = make_state(cash=cash)

        for day_number, actions in enumerate(day_actions, start=1):
            state.day = day_number
            journal = Journal()
            actions(Ledger(state, journal))

            with database.begin() as session:
                GameRepository(session).save(state, journal)

        return state

    return play


def trade_day(ledger: Ledger) -> None:
    """Buy 10 milk, sell 4 of them, pay rent."""
    ledger.deliver(1, [("milk", 10)])

    for _customer in range(4):
        ledger.sell(1, "milk", 1)

    ledger.charge_expense(1, "Аренда", 50_00)


def test_profit_counts_cost_of_goods_sold_not_purchases(database: Database, play_days):
    state = play_days(trade_day)

    with database.begin() as session:
        report = build_period_report(state, JournalQueries(session), 1, 1)

    assert (report.revenue, report.cost_of_goods_sold, report.expenses) == (4 * 90_00, 4 * 60_00, 50_00)
    assert report.profit == 4 * 90_00 - 4 * 60_00 - 50_00
    assert report.purchases == 10 * 60_00
    assert report.sales_count == 4


def test_cash_flow_adds_up_to_closing_cash_and_ignores_withdrawals_in_profit(database: Database, play_days):
    state = play_days(trade_day, lambda ledger: ledger.withdraw(1_000_00), trade_day)

    with database.begin() as session:
        queries = JournalQueries(session)
        whole_period = build_period_report(state, queries, 1, 3)
        second_day = build_period_report(state, queries, 2, 2)

    assert whole_period.withdrawals == 1_000_00
    assert whole_period.profit == 2 * (4 * 90_00 - 4 * 60_00 - 50_00)
    assert whole_period.opening_cash + (
        whole_period.revenue
        - whole_period.purchases
        - whole_period.expenses
        - whole_period.investments
        - whole_period.withdrawals
    ) == whole_period.closing_cash == state.cash
    assert second_day.opening_cash == 5_000_00 - 10 * 60_00 + 4 * 90_00 - 50_00
    assert second_day.profit == 0


def test_store_report_has_no_shared_cash_balances(database: Database, play_days):
    state = play_days(trade_day)

    with database.begin() as session:
        report = build_period_report(state, JournalQueries(session), 1, 1, store_id=1)

    assert (report.opening_cash, report.closing_cash) == (None, None)


def test_report_rejects_reversed_period(database: Database, play_days):
    state = play_days(trade_day)

    with database.begin() as session, pytest.raises(InvalidInputError, match="Начало периода"):
        build_period_report(state, JournalQueries(session), 3, 1)


def test_reconciliation_matches_journal_and_detects_drift(database: Database, play_days):
    state = play_days(trade_day, lambda ledger: ledger.withdraw(100_00))

    with database.begin() as session:
        clean = reconcile(state, JournalQueries(session))
        state.stores[1].items["milk"].stock += 1
        drifted = reconcile(state, JournalQueries(session))

    assert clean.matches
    assert not drifted.matches
    assert [line.product_code for line in drifted.lines if not line.matches] == ["milk"]


def test_store_items_search_by_name_ignores_case(make_state: Callable[..., GameState]):
    state = make_state(stock=3)

    rows = list_store_items(state, store_id=1, search="МОЛ")

    assert [(row.product_code, row.stock, row.is_low) for row in rows] == [("milk", 3, True)]
