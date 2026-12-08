"""Random play must never break the ledger: the journal reconciles and stock never goes negative."""

import random

import pytest

from shopgame.domain.demand import set_sell_price
from shopgame.domain.errors import GameError
from shopgame.domain.growth import advance_stage, describe_growth, open_store
from shopgame.domain.ledger import Ledger
from shopgame.domain.reports import reconcile
from shopgame.rules import PRODUCTS_BY_CODE
from shopgame.service import GameService
from shopgame.storage.database import Database
from tests.fake_clock import FakeClock


def play_random_step(game_service: GameService, clock: FakeClock, chooser: random.Random) -> None:
    """Perform one random player action; refusals are part of normal play."""
    state = game_service.read(lambda state, _queries: state)
    store_id = chooser.choice(list(state.stores))
    product_code = chooser.choice(list(state.stores[store_id].items))
    purchase_price = PRODUCTS_BY_CODE[product_code].purchase_price
    actions = [
        lambda: game_service.execute(
            lambda state, journal: Ledger(state, journal).deliver(store_id, [(product_code, chooser.randint(1, 40))])
        ),
        lambda: game_service.open_shop(),
        lambda: game_service.set_speed(chooser.choice([1, 2, 4])),
        lambda: (clock.advance(chooser.randint(0, 5_000)), game_service.read(lambda state, _queries: state)),
        lambda: game_service.close_day(),
        lambda: game_service.run_days(chooser.randint(1, 4)),
        lambda: game_service.execute(
            lambda state, _journal: set_sell_price(
                state, store_id, product_code, chooser.randint(purchase_price, purchase_price * 3)
            )
        ),
        lambda: game_service.execute(lambda state, journal: Ledger(state, journal).withdraw(chooser.randint(1, 2_000_00))),
        lambda: game_service.execute(
            lambda state, journal: advance_stage(state, journal) if describe_growth(state).can_advance else None
        ),
        lambda: game_service.execute(lambda state, journal: open_store(state, journal, f"Точка {chooser.randint(1, 999)}")),
        lambda: game_service.create_rule(
            store_id=store_id, product_code=product_code, threshold=chooser.randint(0, 10), target_level=chooser.randint(11, 30)
        ),
    ]

    try:
        chooser.choice(actions)()

    except GameError:
        pass


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_random_play_keeps_ledger_consistent(database: Database, clock: FakeClock, seed: int):
    game_service = GameService(database, clock)
    game_service.start_game(seed)
    chooser = random.Random(seed)

    for _step in range(80):
        play_random_step(game_service, clock, chooser)

    state = game_service.read(lambda state, _queries: state)
    assert game_service.read(reconcile).matches
    assert all(item.stock >= 0 for store in state.stores.values() for item in store.items.values())
