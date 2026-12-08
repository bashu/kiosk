from fastapi.testclient import TestClient


def test_rules_are_refused_at_kiosk(started_client: TestClient):
    response = started_client.post(
        "/api/rules", json={"store_id": 1, "product_code": "milk", "threshold": 5, "target_level": 20}
    )

    assert response.status_code == 409
    assert "Магазин" in response.json()["error"]["message"]


def test_demand_history_and_reset(started_client: TestClient):
    started_client.post("/api/day/run", json={"days": 2})

    history = started_client.get("/api/demand/1/milk").json()
    reset = started_client.post("/api/demand/reset").json()

    assert history["initial"] == 1.0
    assert history["changes"]
    assert {item["demand_coefficient"] for item in reset["game"]["stores"][0]["items"]} == {1.0}
    assert reset["events"][-1]["kind"] == "demand_reset"
