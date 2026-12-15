"""Tests for the /api/restocking endpoints."""
import pytest

import main


@pytest.fixture(autouse=True)
def clear_orders():
    main.restock_orders.clear()
    yield
    main.restock_orders.clear()


def test_zero_budget_recommends_nothing(client):
    data = client.get("/api/restocking/recommendations?budget=0").json()
    assert data["items"] == []
    assert data["total_cost"] == 0


def test_recommendations_respect_budget(client):
    for budget in (500, 5000, 100000):
        data = client.get(f"/api/restocking/recommendations?budget={budget}").json()
        assert data["total_cost"] <= budget
        assert data["remaining"] == pytest.approx(budget - data["total_cost"])


def test_recommendations_only_growing_demand(client):
    data = client.get("/api/restocking/recommendations?budget=100000").json()
    assert data["items"]
    assert all(i["forecasted_demand"] > i["current_demand"] for i in data["items"])


def test_negative_budget_rejected(client):
    assert client.get("/api/restocking/recommendations?budget=-1").status_code == 400


def test_place_order_and_list(client):
    rec = client.get("/api/restocking/recommendations?budget=100000").json()
    lines = [{"sku": i["sku"], "quantity": i["quantity"]} for i in rec["items"]]
    response = client.post("/api/restocking-orders", json={"items": lines, "budget": 100000})
    assert response.status_code == 201
    order = response.json()
    assert order["status"] == "Submitted"
    assert order["lead_time_days"] == max(i["lead_time_days"] for i in order["items"])
    assert client.get("/api/restocking-orders").json() == [order]


def test_order_validation(client):
    assert client.post("/api/restocking-orders", json={"items": []}).status_code == 400
    bad_sku = {"items": [{"sku": "NOPE", "quantity": 1}]}
    assert client.post("/api/restocking-orders", json=bad_sku).status_code == 400
    zero_qty = {"items": [{"sku": "WDG-001", "quantity": 0}]}
    assert client.post("/api/restocking-orders", json=zero_qty).status_code == 400
    over = {"items": [{"sku": "WDG-001", "quantity": 100}], "budget": 10}
    assert client.post("/api/restocking-orders", json=over).status_code == 400
