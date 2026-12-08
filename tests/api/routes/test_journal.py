from fastapi.testclient import TestClient


def test_operations_filter_and_totals(started_client: TestClient):
    started_client.post("/api/stores/1/deliveries", json={"lines": [{"product_code": "water", "quantity": 20}]})
    started_client.post("/api/day/run", json={"days": 2})

    response = started_client.get("/api/operations", params={"kind": "sale", "product_code": "water", "page_size": 2})

    body = response.json()
    assert len(body["rows"]) <= 2
    assert body["totals"]["count"] == body["total_count"]
    assert body["totals"]["quantity_delta"] < 0
    assert {row["kind"] for row in body["rows"]} == {"sale"}


def test_unknown_filter_value_is_rejected(started_client: TestClient):
    assert started_client.get("/api/operations", params={"kind": "theft"}).status_code == 422


def test_report_and_reconciliation(started_client: TestClient):
    started_client.post("/api/day/run", json={"days": 2})

    report = started_client.get("/api/reports/period", params={"day_from": 1, "day_to": 2}).json()
    reconciliation = started_client.get("/api/reports/reconciliation").json()

    assert report["closing_cash"] == started_client.get("/api/game").json()["cash"]
    assert reconciliation["matches"] is True


def test_event_feed_filters_by_kind(started_client: TestClient):
    started_client.post("/api/day/close")

    response = started_client.get("/api/events", params={"kinds": ["day_closed", "expense"]})

    assert {event["kind"] for event in response.json()["rows"]} == {"day_closed", "expense"}


def test_event_links_to_its_operation(started_client: TestClient):
    delivery = started_client.post("/api/stores/1/deliveries", json={"lines": [{"product_code": "milk", "quantity": 5}]})
    operation_id = delivery.json()["events"][0]["operation_id"]

    response = started_client.get("/api/operations", params={"operation_id": operation_id})

    assert [(row["id"], row["kind"]) for row in response.json()["rows"]] == [(operation_id, "delivery")]
