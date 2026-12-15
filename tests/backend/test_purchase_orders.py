"""Tests for the /api/purchase-orders endpoints."""
import pytest

import main


@pytest.fixture(autouse=True)
def reset_purchase_orders():
    # purchase_orders is the list loaded at startup; restore it after each test
    original = list(main.purchase_orders)
    yield
    main.purchase_orders[:] = original


def _payload(backlog_item_id="1"):
    return {
        "backlog_item_id": backlog_item_id,
        "supplier_name": "Acme Supply",
        "quantity": 350,
        "unit_cost": 9.25,
        "expected_delivery_date": "2026-01-15",
        "notes": "rush",
    }


def test_create_and_get_purchase_order(client):
    response = client.post("/api/purchase-orders", json=_payload())
    assert response.status_code == 201
    po = response.json()
    assert po["status"] == "Pending"
    assert client.get(f"/api/purchase-orders/{po['id']}").json() == po
    assert po in client.get("/api/purchase-orders").json()


def test_backlog_reflects_purchase_order(client):
    po = client.post("/api/purchase-orders", json=_payload("1")).json()
    item = next(b for b in client.get("/api/backlog").json() if b["id"] == "1")
    assert item["has_purchase_order"] is True
    assert item["purchase_order_id"] == po["id"]


def test_duplicate_po_rejected(client):
    client.post("/api/purchase-orders", json=_payload())
    assert client.post("/api/purchase-orders", json=_payload()).status_code == 400


def test_unknown_backlog_item(client):
    assert client.post("/api/purchase-orders", json=_payload("nope")).status_code == 404


def test_invalid_quantity(client):
    bad = _payload()
    bad["quantity"] = 0
    assert client.post("/api/purchase-orders", json=bad).status_code == 400


def test_unknown_po_returns_404(client):
    assert client.get("/api/purchase-orders/nope").status_code == 404
