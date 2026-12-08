from fastapi.testclient import TestClient


def test_new_game_with_seed(client: TestClient):
    response = client.post("/api/game", json={"seed": 42})

    game = response.json()
    assert (game["seed"], game["day"], game["stage"], game["cash"]) == (42, 1, "kiosk", 5_000_00)
    assert game["growth"]["next_stage"] == "shop"


def test_catalog_lists_price_limits(client: TestClient):
    milk = next(product for product in client.get("/api/game/catalog").json() if product["code"] == "milk")

    assert (milk["min_price"], milk["max_price"]) == (60_00, 180_00)
