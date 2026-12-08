import pytest

from shopgame.domain.automation import build_rule, check_all_rules, check_item_rule
from shopgame.domain.errors import ActionRefusedError, InvalidInputError
from shopgame.domain.game import create_game
from shopgame.domain.ledger import Ledger
from shopgame.domain.state import EventKind, GameState, Journal, RestockRule, Source
from shopgame.rules import Stage


def shop_game(*, cash: int = 50_000_00, milk_stock: int = 6) -> GameState:
    """A shop-stage game with some milk and a rule "milk: at 8 or less order up to 30"."""
    state = create_game(1)
    state.stage = Stage.SHOP
    state.cash = cash
    state.stores[1].items["milk"].stock = milk_stock
    state.rules[1] = RestockRule(id=1, store_id=1, product_code="milk", threshold=8, target_level=30)

    return state


def run_rules(state: GameState) -> tuple[list, Journal]:
    """Check all rules once and return the outcomes and the journal."""
    journal = Journal()

    return check_all_rules(state, Ledger(state, journal)), journal


def test_rule_orders_up_to_target_level():
    state = shop_game()

    outcomes, journal = run_rules(state)

    assert [(outcome.fired, outcome.quantity, outcome.stock_before, outcome.stock_after) for outcome in outcomes] == [
        (True, 24, 6, 30)
    ]
    assert outcomes[0].amount == 24 * 60_00
    assert (journal.operations[0].source, journal.operations[0].rule_id) == (Source.RULE, 1)
    assert journal.events[0].kind is EventKind.RULE_FIRED
    assert journal.events[0].details["stock_before"] == 6


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda state: setattr(state.stores[1].items["milk"], "stock", 9), id="above-threshold"),
        pytest.param(lambda state: setattr(state.rules[1], "enabled", False), id="disabled"),
    ],
)
def test_rule_does_nothing(change):
    state = shop_game()
    change(state)

    outcomes, journal = run_rules(state)

    assert (outcomes, journal.operations) == ([], [])


@pytest.mark.parametrize(
    ("cash", "message"),
    [
        pytest.param(700_00, "нужно 1 440,00, доступно 700,00", id="short-of-money"),
        pytest.param(-10_00, "долг", id="debt"),
    ],
)
def test_rule_refusal_is_recorded_and_rule_stays_enabled(cash: int, message: str):
    state = shop_game(cash=cash)

    outcomes, journal = run_rules(state)

    assert (outcomes[0].fired, outcomes[0].stock_after) == (False, 6)
    assert message in outcomes[0].refusal
    assert journal.operations == []
    assert (journal.events[0].kind, journal.events[0].rule_id, journal.events[0].product_code) == (
        EventKind.RULE_REFUSED,
        1,
        "milk",
    )
    assert state.rules[1].enabled


def test_refusal_is_recorded_once_a_day():
    state = shop_game(cash=700_00)
    journal = Journal()
    ledger = Ledger(state, journal)

    first = check_item_rule(state, ledger, 1, "milk")
    second = check_item_rule(state, ledger, 1, "milk")
    state.day += 1
    next_day = check_item_rule(state, ledger, 1, "milk")

    assert (first.fired, second, next_day.fired) == (False, None, False)
    assert [event.kind for event in journal.events] == [EventKind.RULE_REFUSED, EventKind.RULE_REFUSED]
    assert (state.rules[1].refused_day, state.day_rules_refused) == (2, 2)


def test_refused_rule_fires_once_money_comes_in():
    state = shop_game(cash=700_00)
    journal = Journal()
    ledger = Ledger(state, journal)
    check_item_rule(state, ledger, 1, "milk")
    state.cash = 5_000_00

    outcome = check_item_rule(state, ledger, 1, "milk")

    assert (outcome.fired, outcome.stock_after, state.day_rules_fired) == (True, 30, 1)


def test_product_without_rule_is_not_checked():
    state = shop_game()

    assert check_item_rule(state, Ledger(state, Journal()), 1, "bread") is None


def test_rule_order_is_cut_to_capacity():
    state = shop_game()
    state.rules[1].target_level = 150

    outcomes, journal = run_rules(state)

    assert (outcomes[0].quantity, outcomes[0].stock_after) == (94, 100)
    assert journal.events[0].details["cut_to_capacity"] is True


@pytest.mark.parametrize(
    ("threshold", "target_level", "message"),
    [
        pytest.param(10, 10, "больше порога", id="target-not-above-threshold"),
        pytest.param(-1, 10, "отрицательным", id="negative-threshold"),
        pytest.param(10, 101, "вместимость склада", id="above-capacity"),
    ],
)
def test_rule_with_invalid_parameters_is_rejected(threshold: int, target_level: int, message: str):
    with pytest.raises(InvalidInputError, match=message):
        build_rule(shop_game(), rule_id=0, store_id=1, product_code="bread", threshold=threshold, target_level=target_level)


def test_second_rule_for_same_item_is_refused():
    with pytest.raises(ActionRefusedError, match="уже есть правило #1"):
        build_rule(shop_game(), rule_id=0, store_id=1, product_code="milk", threshold=1, target_level=5)


def test_rules_are_closed_at_kiosk_stage():
    state = create_game(1)

    with pytest.raises(ActionRefusedError, match="на этапе «Магазин»"):
        build_rule(state, rule_id=0, store_id=1, product_code="milk", threshold=1, target_level=5)
