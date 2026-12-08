from collections.abc import Callable

import pytest

from shopgame.domain.errors import InvalidInputError
from shopgame.domain.ledger import CapacityError, DebtError, InsufficientFundsError, Ledger, OutOfStockError
from shopgame.domain.state import EventKind, GameState, Journal, OperationKind, Source


@pytest.fixture
def make_ledger(make_state: Callable[..., GameState]) -> Callable[..., tuple[Ledger, GameState, Journal]]:
    """Build a ledger over a fresh state; keyword arguments go to make_state."""

    def make(**state_options: object) -> tuple[Ledger, GameState, Journal]:
        state = make_state(**state_options)
        journal = Journal()

        return Ledger(state, journal), state, journal

    return make


def test_delivery_raises_stock_and_spends_purchase_cost(make_ledger):
    ledger, state, journal = make_ledger(cash=5_000_00)

    operation = ledger.deliver(1, [("milk", 15), ("bread", 10)])

    assert state.stores[1].items["milk"].stock == 15
    assert state.stores[1].items["bread"].stock == 10
    assert state.cash == 5_000_00 - (15 * 60_00 + 10 * 35_00)
    assert operation.kind is OperationKind.DELIVERY
    assert [(line.product_code, line.quantity_delta, line.unit_price) for line in operation.lines] == [
        ("milk", 15, 60_00),
        ("bread", 10, 35_00),
    ]
    assert [event.kind for event in journal.events] == [EventKind.DELIVERY]


def test_sale_lowers_stock_and_earns_current_price(make_ledger):
    ledger, state, _journal = make_ledger(cash=0, stock=5)
    state.stores[1].items["bread"].sell_price = 50_00

    operation = ledger.sell(1, "bread", 2)
    state.stores[1].items["bread"].sell_price = 70_00

    assert state.stores[1].items["bread"].stock == 3
    assert state.cash == 100_00
    assert operation.lines[0].amount == 100_00
    assert operation.lines[0].unit_cost == 35_00
    assert (state.day_revenue, state.day_cost) == (100_00, 70_00)


def test_sales_of_small_amounts_add_up_exactly(make_ledger):
    ledger, state, _journal = make_ledger(cash=0, stock=30)
    state.stores[1].items["water"].sell_price = 10

    for _sale_number in range(30):
        ledger.sell(1, "water", 1)

    assert state.cash == 300


def test_withdrawal_moves_money_to_owner(make_ledger):
    ledger, state, _journal = make_ledger(cash=3_000_00)

    operation = ledger.withdraw(1_000_00)

    assert (state.cash, state.owner_wallet) == (2_000_00, 1_000_00)
    assert (operation.cash_delta, operation.owner_delta) == (-1_000_00, 1_000_00)


def test_expense_may_put_company_into_debt(make_ledger):
    ledger, state, _journal = make_ledger(cash=200_00)

    ledger.charge_expense(1, "Аренда", 500_00)

    assert state.cash == -300_00
    assert state.day_expenses == 500_00


def test_sale_without_enough_stock_is_refused_and_changes_nothing(make_ledger):
    ledger, state, journal = make_ledger(cash=0, stock=1)

    with pytest.raises(OutOfStockError, match="нужно 2, на складе 1"):
        ledger.sell(1, "water", 2)

    assert (state.cash, state.stores[1].items["water"].stock) == (0, 1)
    assert journal.operations == []


def test_delivery_without_enough_money_is_refused_whole_and_recorded(make_ledger):
    ledger, state, journal = make_ledger(cash=700_00)

    with pytest.raises(InsufficientFundsError, match="нужно 1 200,00, доступно 700,00"):
        ledger.deliver(1, [("milk", 20)])

    assert state.cash == 700_00
    assert state.stores[1].items["milk"].stock == 0
    assert journal.operations == []
    assert journal.events[0].kind is EventKind.REFUSED
    assert journal.events[0].details["needed"] == 1_200_00


def test_withdrawal_above_company_money_is_refused(make_ledger):
    ledger, state, _journal = make_ledger(cash=3_000_00)

    with pytest.raises(InsufficientFundsError, match="изъятие"):
        ledger.withdraw(5_000_00)

    assert (state.cash, state.owner_wallet) == (3_000_00, 0)


@pytest.mark.parametrize(
    "spend",
    [
        pytest.param(lambda ledger: ledger.deliver(1, [("water", 1)]), id="delivery"),
        pytest.param(lambda ledger: ledger.withdraw(1), id="withdrawal"),
    ],
)
def test_debt_blocks_purchases_and_withdrawals(make_ledger, spend: Callable[[Ledger], object]):
    ledger, _state, _journal = make_ledger(cash=-300_00)

    with pytest.raises(DebtError, match="долг"):
        spend(ledger)


def test_delivery_above_capacity_is_refused_with_allowed_quantity(make_ledger):
    ledger, state, _journal = make_ledger(cash=5_000_00, stock=10)

    with pytest.raises(CapacityError, match="не больше 20") as error_info:
        ledger.deliver(1, [("water", 50)])

    assert error_info.value.details["max_quantity"] == 20
    assert state.stores[1].items["water"].stock == 10


@pytest.mark.parametrize(
    ("quantities", "message"),
    [
        pytest.param([("water", 0)], "больше нуля", id="zero"),
        pytest.param([("caviar", 1)], "Неизвестный товар", id="unknown-product"),
        pytest.param([], "нет ни одного товара", id="empty"),
    ],
)
def test_delivery_rejects_invalid_lines(make_ledger, quantities: list, message: str):
    ledger, _state, _journal = make_ledger()

    with pytest.raises(InvalidInputError, match=message):
        ledger.deliver(1, quantities)


def test_rule_delivery_refusal_is_recorded_as_rule_event(make_ledger):
    ledger, _state, journal = make_ledger(cash=100)

    with pytest.raises(InsufficientFundsError):
        ledger.deliver(1, [("water", 5)], source=Source.RULE, rule_id=7)

    assert (journal.events[0].kind, journal.events[0].rule_id) == (EventKind.RULE_REFUSED, 7)
