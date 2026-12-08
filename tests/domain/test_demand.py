from collections import Counter
from collections.abc import Callable

import pytest

from shopgame.domain.demand import (
    adapt_coefficient,
    choose_wish,
    plan_customers,
    reset_coefficients,
    set_sell_price,
    update_coefficients,
)
from shopgame.domain.errors import InvalidInputError
from shopgame.domain.state import EventKind, GameState, Journal
from shopgame.rules import DEMAND_MAX, DEMAND_MAX_STEP, DEMAND_MIN


def count_wishes(state: GameState, customers: int = 4000) -> Counter[str]:
    """Count wished products over many customers of store #1."""
    store = state.stores[1]

    return Counter(choose_wish(state, store, number).product_code for number in range(customers))


def test_same_seed_gives_same_customers(make_state: Callable[..., GameState]):
    first, second = make_state(), make_state()

    first_plan = [plan_customers(first, first.stores[1]), [choose_wish(first, first.stores[1], index) for index in range(20)]]
    second_plan = [
        plan_customers(second, second.stores[1]),
        [choose_wish(second, second.stores[1], index) for index in range(20)],
    ]

    assert first_plan == second_plan


def test_other_seed_gives_other_customers(make_state: Callable[..., GameState]):
    first, second = make_state(), make_state()
    second.seed = 2

    assert count_wishes(first, 200) != count_wishes(second, 200)


def test_higher_coefficient_is_chosen_proportionally_more_often(make_state: Callable[..., GameState]):
    state = make_state()
    items = state.stores[1].items
    baseline = count_wishes(state)
    items["milk"].demand_coefficient = 2.0
    boosted = count_wishes(state)

    milk_weight_ratio = (boosted["milk"] / boosted["bread"]) / (baseline["milk"] / baseline["bread"])

    assert boosted["milk"] > baseline["milk"]
    assert milk_weight_ratio == pytest.approx(2.0, rel=0.2)


def test_higher_price_lowers_demand_and_traffic(make_state: Callable[..., GameState]):
    state = make_state()
    baseline_wishes = count_wishes(state)
    baseline_traffic = plan_customers(state, state.stores[1])
    set_sell_price(state, 1, "milk", 150_00)

    assert count_wishes(state)["milk"] < baseline_wishes["milk"]
    assert plan_customers(state, state.stores[1]) < baseline_traffic


@pytest.mark.parametrize(
    "price",
    [
        pytest.param(59_99, id="below-purchase"),
        pytest.param(180_01, id="above-triple"),
        pytest.param(100.0, id="not-integer"),
    ],
)
def test_sell_price_outside_limits_is_rejected(make_state: Callable[..., GameState], price: object):
    state = make_state()

    with pytest.raises(InvalidInputError, match="от 60,00 до 180,00"):
        set_sell_price(state, 1, "milk", price)

    assert state.stores[1].items["milk"].sell_price == 90_00


@pytest.mark.parametrize(
    ("coefficient", "sold", "lost", "expected"),
    [
        pytest.param(1.0, 10, 0, 1.02, id="all-served-grows"),
        pytest.param(1.0, 9, 1, 1.0, id="target-share-stays"),
        pytest.param(1.0, 0, 10, 1.0 - DEMAND_MAX_STEP, id="shortage-falls-by-limited-step"),
        pytest.param(DEMAND_MAX - 0.01, 10, 0, DEMAND_MAX, id="upper-bound"),
        pytest.param(DEMAND_MIN + 0.01, 0, 10, DEMAND_MIN, id="lower-bound"),
    ],
)
def test_adapt_coefficient(coefficient: float, sold: int, lost: int, expected: float):
    assert adapt_coefficient(coefficient, sold, lost) == pytest.approx(expected)


def test_update_changes_only_items_with_customers_and_records_signals(make_state: Callable[..., GameState]):
    state = make_state()
    items = state.stores[1].items
    items["milk"].sold_today, items["milk"].lost_today = 3, 7
    journal = Journal()

    changes = update_coefficients(state, journal)

    assert [(change.product_code, change.sold, change.lost) for change in changes] == [("milk", 3, 7)]
    assert items["milk"].demand_coefficient == pytest.approx(1.0 - DEMAND_MAX_STEP)
    assert items["bread"].demand_coefficient == 1.0
    assert [event.kind for event in journal.events] == [EventKind.DEMAND_CHANGED]


def test_reset_returns_coefficients_to_initial_and_keeps_money(make_state: Callable[..., GameState]):
    state = make_state(stock=5)
    state.stores[1].items["milk"].demand_coefficient = 1.7
    journal = Journal()

    changes = reset_coefficients(state, journal)

    assert [(change.old_value, change.new_value, change.reason) for change in changes] == [(1.7, 1.0, "reset")]
    assert {item.demand_coefficient for item in state.stores[1].items.values()} == {1.0}
    assert (state.cash, state.stores[1].items["milk"].stock) == (state.initial_cash, 5)
    assert journal.operations == []
    assert journal.events[0].kind is EventKind.DEMAND_RESET


def test_grown_demand_brings_more_customers(make_state: Callable[..., GameState]):
    state = make_state()
    baseline = plan_customers(state, state.stores[1])

    for item in state.stores[1].items.values():
        item.demand_coefficient = 1.5

    assert plan_customers(state, state.stores[1]) > baseline
