from fastapi.testclient import TestClient

from tests.fake_clock import FakeClock

KIOSK_PRODUCTS = ("water", "bread", "milk", "chips", "chocolate")


def stock_and_open(client: TestClient) -> None:
    """Put 10 of every kiosk product on the shelves and open the shop."""
    lines = [{"product_code": code, "quantity": 10} for code in KIOSK_PRODUCTS]
    client.post("/api/stores/1/deliveries", json={"lines": lines}).raise_for_status()
    client.post("/api/day/open").raise_for_status()


def test_opening_shop_starts_the_day(started_client: TestClient):
    response = started_client.post("/api/day/open")

    game = response.json()["game"]
    assert response.status_code == 200
    assert (game["phase"], game["elapsed_ms"], game["day_length_ms"]) == ("open", 0, 60_000)
    assert game["stores"][0]["expected_customers"] > 0


def test_opening_open_shop_is_refused(started_client: TestClient):
    started_client.post("/api/day/open")

    response = started_client.post("/api/day/open")

    assert (response.status_code, response.json()["error"]["code"]) == (409, "refused")


def test_live_follows_customers_after_cursor(started_client: TestClient, clock: FakeClock):
    stock_and_open(started_client)
    cursor = started_client.get("/api/day/live").json()["last_event_id"]

    for _second in range(10):
        clock.advance(1_000)
        live = started_client.get("/api/day/live", params={"after_event_id": cursor}).json()

        assert {visit["kind"] for visit in live["visits"]} <= {"sale", "lost_sale"}
        assert live["visit_count"] >= len(live["visits"])
        cursor = live["last_event_id"]

    assert live["game"]["elapsed_ms"] == 10_000
    assert live["game"]["stores"][0]["arrived_customers"] > 0


def test_live_reports_day_closed_by_time(started_client: TestClient, clock: FakeClock):
    stock_and_open(started_client)
    cursor = started_client.get("/api/day/live").json()["last_event_id"]

    for _second in range(20):
        clock.advance(3_000)
        started_client.get("/api/day/live", params={"after_event_id": 10**9})

    live = started_client.get("/api/day/live", params={"after_event_id": cursor}).json()

    assert [summary["day"] for summary in live["closed_days"]] == [1]
    assert (live["game"]["day"], live["game"]["phase"]) == (2, "closed")
    assert live["visit_count"] == live["closed_days"][0]["sales"] + live["closed_days"][0]["lost_sales"]


def test_speed_change(started_client: TestClient):
    response = started_client.put("/api/day/speed", json={"speed": 4})

    assert response.json()["game"]["speed"] == 4


def test_unknown_speed_is_rejected(started_client: TestClient):
    response = started_client.put("/api/day/speed", json={"speed": 3})

    assert (response.status_code, response.json()["error"]["code"]) == (422, "invalid_input")


def test_close_day_early_returns_summary_of_arrived_customers(started_client: TestClient, clock: FakeClock):
    stock_and_open(started_client)
    clock.advance(2_000)
    arrived = started_client.get("/api/day/live").json()["game"]["stores"][0]["arrived_customers"]

    response = started_client.post("/api/day/close")

    body = response.json()
    assert (body["summary"]["day"], body["game"]["day"], body["game"]["phase"]) == (1, 2, "closed")
    assert body["summary"]["sales"] + body["summary"]["lost_sales"] == arrived


def test_run_reports_each_day(started_client: TestClient):
    response = started_client.post("/api/day/run", json={"days": 2})

    body = response.json()
    assert [line["day"] for line in body["days"]] == [1, 2]
    assert body["stopped_by_bankruptcy"] is False
    assert body["game"]["phase"] == "closed"


def test_run_limit_is_enforced(started_client: TestClient):
    assert started_client.post("/api/day/run", json={"days": 366}).status_code == 422


def test_actions_after_bankruptcy_are_refused(started_client: TestClient):
    started_client.post("/api/owner/withdrawals", json={"amount": 5_000_00})
    started_client.post("/api/day/run", json={"days": 3})

    response = started_client.post("/api/day/open")

    assert (response.status_code, response.json()["error"]["code"]) == (409, "game_over")
