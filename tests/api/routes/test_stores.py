import pytest
from fastapi.testclient import TestClient


def test_price_change_is_saved_and_validated(started_client: TestClient):
    accepted = started_client.put("/api/stores/1/prices/milk", json={"price": 75_00})
    rejected = started_client.put("/api/stores/1/prices/milk", json={"price": 1_00})

    milk = next(item for item in accepted.json()["game"]["stores"][0]["items"] if item["product_code"] == "milk")
    assert milk["sell_price"] == 75_00
    assert rejected.status_code == 422
    assert "от 60,00 до 180,00" in rejected.json()["error"]["message"]


def test_withdrawal_moves_money_to_owner(started_client: TestClient):
    response = started_client.post("/api/owner/withdrawals", json={"amount": 1_000_00})

    game = response.json()["game"]
    assert (game["cash"], game["owner_wallet"]) == (4_000_00, 1_000_00)


def test_advancing_too_early_lists_unmet_conditions(started_client: TestClient):
    response = started_client.post("/api/growth/advance")

    assert response.status_code == 409
    assert "Условия перехода не выполнены" in response.json()["error"]["message"]


def test_items_search(started_client: TestClient):
    response = started_client.get("/api/items", params={"search": "хле"})

    assert [item["product_code"] for item in response.json()] == ["bread"]


def test_fill_orders_up_to_capacity_at_the_moment_of_delivery(started_client: TestClient):
    started_client.post("/api/stores/1/deliveries", json={"lines": [{"product_code": "water", "quantity": 12}]})

    response = started_client.post("/api/stores/1/deliveries", json={"lines": [{"product_code": "water", "fill": True}]})

    water = next(item for item in response.json()["game"]["stores"][0]["items"] if item["product_code"] == "water")
    assert (response.status_code, water["stock"]) == (200, 30)
    assert response.json()["events"][0]["details"]["amount"] == 18 * 30_00


def test_fill_of_full_shelf_is_refused(started_client: TestClient):
    started_client.post("/api/stores/1/deliveries", json={"lines": [{"product_code": "water", "fill": True}]})

    response = started_client.post("/api/stores/1/deliveries", json={"lines": [{"product_code": "water", "fill": True}]})

    assert (response.status_code, response.json()["error"]["message"]) == (409, "Склад уже заполнен: заказывать нечего.")


def test_fill_everything_without_money_is_refused_as_a_whole(started_client: TestClient):
    codes = ("water", "bread", "milk", "chips", "chocolate")
    lines = [{"product_code": code, "fill": True} for code in codes]

    response = started_client.post("/api/stores/1/deliveries", json={"lines": lines})

    assert response.status_code == 409
    assert "нужно 8\u00a0250,00, доступно 5\u00a0000,00" in response.json()["error"]["message"]


@pytest.mark.parametrize(
    "line",
    [
        pytest.param({"product_code": "water"}, id="neither"),
        pytest.param({"product_code": "water", "quantity": 5, "fill": True}, id="both"),
    ],
)
def test_delivery_line_needs_quantity_or_fill(started_client: TestClient, line: dict):
    response = started_client.post("/api/stores/1/deliveries", json={"lines": [line]})

    assert response.status_code == 422
