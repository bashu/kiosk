from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from shopgame.domain.state import GameState, Store, StoreItem
from shopgame.rules import INITIAL_CASH, Stage, get_stage_products
from shopgame.storage.database import Database
from tests.fake_clock import FakeClock


@pytest.fixture
def clock() -> FakeClock:
    """A fake wall clock for the game service."""
    return FakeClock()


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    """An empty prepared game database in a temporary directory."""
    database = Database(tmp_path / "data" / "game.sqlite3")
    database.prepare()

    yield database

    database.dispose()


@pytest.fixture
def make_state() -> Callable[..., GameState]:
    """Build a game state with one store selling the products of the given stage."""

    def make(*, cash: int = INITIAL_CASH, stage: Stage = Stage.KIOSK, stock: int = 0) -> GameState:
        items = {
            product.code: StoreItem(product_code=product.code, stock=stock, sell_price=product.market_price)
            for product in get_stage_products(stage)
        }
        store = Store(id=1, name="Ларёк", opened_day=1, items=items, expected_customers=30)

        return GameState(
            seed=1,
            day=1,
            stage=stage,
            cash=cash,
            owner_wallet=0,
            initial_cash=cash,
            profitable_streak=0,
            stores={store.id: store},
            rules={},
        )

    return make
