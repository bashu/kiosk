from collections.abc import Callable
from pathlib import Path

from fastapi.testclient import TestClient

from shopgame.api.app import create_app
from shopgame.storage.database import Database


def test_reading_before_game_starts_is_not_found(client: TestClient):
    response = client.get("/api/game")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "no_game"


def test_refusal_is_conflict_with_player_message(started_client: TestClient):
    response = started_client.post("/api/stores/1/deliveries", json={"lines": [{"product_code": "milk", "quantity": 31}]})

    assert response.status_code == 409
    assert response.json()["error"] == {
        "code": "capacity",
        "message": "«Молоко» не поместится на склад: можно заказать не больше 30 шт.",
        "details": {"product": "milk", "max_quantity": 30},
    }


def test_malformed_request_names_fields_without_echoing_input(started_client: TestClient):
    response = started_client.post("/api/day/run", json={"days": "<script>"})

    assert response.status_code == 422
    assert response.json()["error"]["details"] == {"fields": ["days"]}
    assert "<script>" not in response.text


def test_unknown_request_fields_are_rejected(started_client: TestClient):
    response = started_client.post("/api/owner/withdrawals", json={"amount": 100, "to": "elsewhere"})

    assert response.status_code == 422


def test_root_serves_built_client_and_docs_are_available(
    database: Database, make_static_directory: Callable[[str], Path]
):
    static_directory = make_static_directory("<title>Shopgame</title>")

    with TestClient(create_app(database, static_directory=static_directory)) as client:
        page = client.get("/")
        docs = client.get("/docs")

    assert page.status_code == 200 and "Shopgame" in page.text
    assert docs.status_code == 200


def test_root_explains_missing_client(client: TestClient):
    assert "not built" in client.get("/").text
