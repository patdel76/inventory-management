"""
Tests for restocking endpoints (GET /api/restocking/recommendations, POST /api/orders).
"""
from datetime import datetime

import pytest

from main import RESTOCK_LEAD_TIME_DAYS
from mock_data import orders as orders_store


@pytest.fixture
def restore_orders():
    """Snapshot the in-memory orders list and restore it after the test.

    POST /api/orders mutates this list. Without restoration the mutation would
    leak into other tests, since FastAPI's TestClient shares module state.
    """
    snapshot = list(orders_store)
    yield
    orders_store.clear()
    orders_store.extend(snapshot)


class TestRestockingRecommendations:
    """Test suite for GET /api/restocking/recommendations."""

    def test_zero_budget_returns_empty(self, client):
        response = client.get("/api/restocking/recommendations?budget=0")
        assert response.status_code == 200
        assert response.json() == []

    def test_large_budget_returns_recommendations(self, client):
        response = client.get("/api/restocking/recommendations?budget=10000000")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0

        first = data[0]
        assert set(first.keys()) >= {
            "sku", "item_name", "current_demand", "forecasted_demand",
            "quantity", "unit_cost", "line_total", "warehouse", "category",
        }

    def test_recommendations_sorted_by_demand_gap_desc(self, client):
        response = client.get("/api/restocking/recommendations?budget=10000000")
        data = response.json()
        gaps = [r["forecasted_demand"] - r["current_demand"] for r in data]
        assert gaps == sorted(gaps, reverse=True)

    def test_recommendations_have_positive_gaps_only(self, client):
        response = client.get("/api/restocking/recommendations?budget=10000000")
        for r in response.json():
            assert r["quantity"] > 0
            assert r["forecasted_demand"] > r["current_demand"]

    def test_quantity_matches_demand_gap(self, client):
        response = client.get("/api/restocking/recommendations?budget=10000000")
        for r in response.json():
            assert r["quantity"] == r["forecasted_demand"] - r["current_demand"]

    def test_line_total_matches_quantity_times_unit_cost(self, client):
        response = client.get("/api/restocking/recommendations?budget=10000000")
        for r in response.json():
            assert abs(r["line_total"] - r["quantity"] * r["unit_cost"]) < 0.01

    def test_total_cost_does_not_exceed_budget(self, client):
        budget = 50000
        response = client.get(f"/api/restocking/recommendations?budget={budget}")
        data = response.json()
        total = sum(r["line_total"] for r in data)
        assert total <= budget + 0.01

    def test_negative_budget_returns_400(self, client):
        response = client.get("/api/restocking/recommendations?budget=-100")
        assert response.status_code == 400

    def test_missing_budget_returns_422(self, client):
        response = client.get("/api/restocking/recommendations")
        assert response.status_code == 422


class TestCreateRestockingOrder:
    """Test suite for POST /api/orders (restocking submission)."""

    def test_create_order_returns_submitted_status(self, client, restore_orders):
        payload = {
            "items": [
                {"sku": "PCB-001", "name": "Single Layer PCB Assembly",
                 "quantity": 10, "unit_price": 24.99},
            ]
        }
        response = client.post("/api/orders", json=payload)
        assert response.status_code == 201

        order = response.json()
        assert order["status"] == "Submitted"
        assert order["customer"] == "Internal Restocking"
        assert len(order["items"]) == 1
        assert order["items"][0]["sku"] == "PCB-001"

    def test_total_value_calculation(self, client, restore_orders):
        payload = {
            "items": [
                {"sku": "PCB-001", "name": "Item A", "quantity": 10, "unit_price": 24.99},
                {"sku": "PCB-003", "name": "Item B", "quantity": 5, "unit_price": 34.5},
            ]
        }
        response = client.post("/api/orders", json=payload)
        assert response.status_code == 201

        order = response.json()
        expected_total = round(10 * 24.99 + 5 * 34.5, 2)
        assert abs(order["total_value"] - expected_total) < 0.01

    def test_expected_delivery_is_lead_time_after_order_date(self, client, restore_orders):
        payload = {"items": [{"sku": "PCB-001", "name": "A", "quantity": 1, "unit_price": 10.0}]}
        response = client.post("/api/orders", json=payload)
        order = response.json()

        order_dt = datetime.fromisoformat(order["order_date"])
        expected_dt = datetime.fromisoformat(order["expected_delivery"])
        delta_days = (expected_dt - order_dt).days
        assert delta_days == RESTOCK_LEAD_TIME_DAYS

    def test_order_appears_in_get_orders(self, client, restore_orders):
        payload = {"items": [{"sku": "PCB-001", "name": "A", "quantity": 1, "unit_price": 10.0}]}
        post_response = client.post("/api/orders", json=payload)
        new_order_id = post_response.json()["id"]

        get_response = client.get("/api/orders")
        all_orders = get_response.json()
        ids = [o["id"] for o in all_orders]
        assert new_order_id in ids

    def test_order_findable_via_status_filter(self, client, restore_orders):
        payload = {"items": [{"sku": "PCB-001", "name": "A", "quantity": 1, "unit_price": 10.0}]}
        post_response = client.post("/api/orders", json=payload)
        new_order_id = post_response.json()["id"]

        get_response = client.get("/api/orders?status=Submitted")
        submitted = get_response.json()
        ids = [o["id"] for o in submitted]
        assert new_order_id in ids
        for o in submitted:
            assert o["status"].lower() == "submitted"

    def test_empty_items_returns_400(self, client, restore_orders):
        response = client.post("/api/orders", json={"items": []})
        assert response.status_code == 400

    def test_denormalizes_warehouse_from_first_item(self, client, restore_orders):
        payload = {
            "items": [
                {"sku": "PCB-001", "name": "A", "quantity": 1, "unit_price": 10.0},
            ]
        }
        response = client.post("/api/orders", json=payload)
        order = response.json()
        assert order["warehouse"] is not None
        assert order["category"] is not None
