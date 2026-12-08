import pytest

from shopgame.domain.errors import ActionRefusedError, InvalidInputError
from shopgame.domain.game import create_game
from shopgame.domain.day import finish_day, open_shop
from shopgame.domain.growth import advance_stage, describe_growth, open_store
from shopgame.domain.ledger import InsufficientFundsError
from shopgame.domain.state import EventKind, GameState, Journal, OperationKind
from shopgame.rules import STORE_OPENING_COST, TRANSITIONS, Stage


def ready_game(stage: Stage = Stage.KIOSK, cash: int = 100_000_00) -> GameState:
    """A game on the given stage that meets the money and streak conditions of the next one."""
    state = create_game(1)
    state.stage = stage
    state.cash = state.initial_cash = cash
    state.profitable_streak = 10

    return state


def test_outlook_shows_progress_cost_and_unlocks():
    state = create_game(1)
    state.profitable_streak = 3

    outlook = describe_growth(state)

    assert outlook.next_stage is Stage.SHOP
    assert [(condition.current, condition.required, condition.is_met) for condition in outlook.conditions] == [
        (state.cash, TRANSITIONS[Stage.KIOSK].min_cash, False),
        (3, TRANSITIONS[Stage.KIOSK].min_profitable_streak, False),
    ]
    assert outlook.cost == TRANSITIONS[Stage.KIOSK].cost
    assert "правила автозаказа" in outlook.unlocks
    assert not outlook.can_advance


def test_advancing_pays_investment_and_adds_products():
    state = ready_game()
    journal = Journal()

    advance_stage(state, journal)

    assert state.stage is Stage.SHOP
    assert state.cash == 100_000_00 - TRANSITIONS[Stage.KIOSK].cost
    assert len(state.stores[1].items) == 12
    assert [operation.kind for operation in journal.operations] == [OperationKind.INVESTMENT]
    assert journal.events[-1].kind is EventKind.STAGE_CHANGED


def test_advancing_with_unmet_conditions_lists_them_and_keeps_money():
    state = ready_game()
    state.profitable_streak = 2

    with pytest.raises(ActionRefusedError, match="Прибыльных дней подряд: 2 из 5"):
        advance_stage(state, Journal())

    assert (state.stage, state.cash) == (Stage.KIOSK, 100_000_00)


def test_last_stage_cannot_advance():
    with pytest.raises(ActionRefusedError, match="последнем этапе"):
        advance_stage(ready_game(Stage.CHAIN), Journal())


def test_opening_store_gives_empty_shelves_market_prices_and_neutral_demand():
    state = ready_game(Stage.CHAIN)
    journal = Journal()

    store = open_store(state, journal, "  Точка у вокзала ")

    assert (store.id, store.name) == (2, "Точка у вокзала")
    assert {(item.stock, item.demand_coefficient) for item in store.items.values()} == {(0, 1.0)}
    assert all(item.sell_price == item.product.market_price for item in store.items.values())
    assert state.cash == 100_000_00 - STORE_OPENING_COST


def test_store_opened_during_the_day_gets_customers_from_the_next_day():
    state = ready_game(Stage.CHAIN)
    journal = Journal()
    open_shop(state, journal, 1_000)

    store = open_store(state, journal, "Точка у вокзала")
    customers_today = store.expected_customers
    finish_day(state, journal)
    open_shop(state, journal, 2_000)

    assert (customers_today, store.expected_customers > 0) == (0, True)


@pytest.mark.parametrize(
    ("stage", "stores_to_open", "error", "message"),
    [
        pytest.param(Stage.SHOP, 0, ActionRefusedError, "на этапе «Сеть»", id="before-chain"),
        pytest.param(Stage.CHAIN, 3, ActionRefusedError, "это предел", id="limit"),
    ],
)
def test_opening_store_is_refused(stage: Stage, stores_to_open: int, error: type, message: str):
    state = ready_game(stage)

    for number in range(stores_to_open):
        open_store(state, Journal(), f"Точка {number}")

    with pytest.raises(error, match=message):
        open_store(state, Journal(), "Ещё одна")


@pytest.mark.parametrize("name", ["", "   ", "x" * 41, "ларёк на садовой"])
def test_opening_store_rejects_bad_names(name: str):
    with pytest.raises(InvalidInputError, match="Название точки|уже есть"):
        open_store(ready_game(Stage.CHAIN), Journal(), name)


def test_store_refused_for_money_leaves_refusal_without_store():
    state = ready_game(Stage.CHAIN, cash=1_000_00)
    journal = Journal()

    with pytest.raises(InsufficientFundsError):
        open_store(state, journal, "Дорогая точка")

    assert len(state.stores) == 1
    assert (journal.events[-1].kind, journal.events[-1].store_id) == (EventKind.REFUSED, None)
