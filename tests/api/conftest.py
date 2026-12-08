from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from shopgame.api.app import create_app
from shopgame.storage.database import Database
from tests.fake_clock import FakeClock


@pytest.fixture
def client(database: Database, clock: FakeClock) -> Iterator[TestClient]:
    """API client over an empty database on a fake clock, without the built web client."""

    with TestClient(create_app(database, static_directory=None, clock=clock)) as test_client:
        yield test_client


@pytest.fixture
def started_client(client: TestClient) -> TestClient:
    """API client with a new game started with seed 11."""
    client.post("/api/game", json={"seed": 11}).raise_for_status()

    return client


@pytest.fixture
def make_static_directory(tmp_path: Path) -> Callable[[str], Path]:
    """Create a directory that looks like the built web client."""

    def make(html: str) -> Path:
        directory = tmp_path / "static"
        directory.mkdir()
        (directory / "index.html").write_text(html)

        return directory

    return make
