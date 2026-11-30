"""End-to-end tests for the FastAPI order fulfillment flow."""

import pytest
from fastapi.testclient import TestClient

from app.main import app, store

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_store() -> None:
    """Keep each test isolated with fresh seeded products."""
    store.reset()


def test_health_and_seeded_products() -> None:
    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json() == {"status": "ok"}

    products_res = client.get("/products")
    assert products_res.status_code == 200
    products = products_res.json()
    assert len(products) == 3
    assert products[0]["name"] == "Notebook"
    assert products[0]["stock"] == 20


def test_full_order_fulfillment_flow() -> None:
    # 1. Add a new product to the catalog
    create_prod = client.post(
        "/products",
        json={"name": "Desk Lamp", "price": 45.0, "stock": 5},
    )
    assert create_prod.status_code == 201
    lamp_id = create_prod.json()["id"]

    # 2. Place an order combining a seeded item and the new item
    order_res = client.post(
        "/orders",
        json={
            "customer_name": "Alice",
            "items": [
                {"product_id": 1, "quantity": 2},
                {"product_id": lamp_id, "quantity": 1},
            ],
        },
    )
    assert order_res.status_code == 201
    order = order_res.json()
    assert order["status"] == "pending"
    assert order["total_amount"] == 70.0  # (2 * 12.50) + (1 * 45.00)

    # Stock should be reserved immediately upon order creation
    assert client.get("/products/1").json()["stock"] == 18
    assert client.get(f"/products/{lamp_id}").json()["stock"] == 4

    # 3. Pay for the order
    pay_res = client.post(f"/orders/{order['id']}/pay", json={"payment_method": "card"})
    assert pay_res.status_code == 200
    paid_order = pay_res.json()
    assert paid_order["status"] == "paid"
    assert paid_order["payment_method"] == "card"
    assert paid_order["paid_at"] is not None

    # 4. Ship the paid order
    ship_res = client.post(
        f"/orders/{order['id']}/ship",
        json={"tracking_number": "TRACK-9001"},
    )
    assert ship_res.status_code == 200
    shipped_order = ship_res.json()
    assert shipped_order["status"] == "shipped"
    assert shipped_order["tracking_number"] == "TRACK-9001"
    assert shipped_order["shipped_at"] is not None

    # 5. Filter orders by status
    shipped_list = client.get("/orders", params={"status": "shipped"}).json()
    assert len(shipped_list) == 1
    assert shipped_list[0]["id"] == order["id"]


def test_cancel_order_restores_reserved_stock() -> None:
    order_res = client.post(
        "/orders",
        json={
            "customer_name": "Bob",
            "items": [{"product_id": 2, "quantity": 4}],
        },
    )
    assert order_res.status_code == 201
    order_id = order_res.json()["id"]
    assert client.get("/products/2").json()["stock"] == 6

    # Pay, then cancel before shipping
    assert client.post(f"/orders/{order_id}/pay").status_code == 200
    cancel_res = client.post(f"/orders/{order_id}/cancel")
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"
    assert cancel_res.json()["cancelled_at"] is not None

    # Reserved units must be returned to inventory
    assert client.get("/products/2").json()["stock"] == 10


def test_invalid_transitions_are_rejected() -> None:
    order_id = client.post(
        "/orders",
        json={"customer_name": "Carol", "items": [{"product_id": 1, "quantity": 1}]},
    ).json()["id"]

    # Cannot ship before payment
    ship_before_pay = client.post(f"/orders/{order_id}/ship")
    assert ship_before_pay.status_code == 409

    # Pay and ship
    assert client.post(f"/orders/{order_id}/pay").status_code == 200
    assert client.post(f"/orders/{order_id}/ship").status_code == 200

    # Cannot pay again or cancel after shipping
    assert client.post(f"/orders/{order_id}/pay").status_code == 409
    assert client.post(f"/orders/{order_id}/cancel").status_code == 409


def test_insufficient_stock_is_atomic_and_handles_duplicate_lines() -> None:
    # Product 2 starts with stock 10. Combining 6 + 6 = 12 must fail without touching product 1.
    res = client.post(
        "/orders",
        json={
            "customer_name": "Dave",
            "items": [
                {"product_id": 1, "quantity": 3},
                {"product_id": 2, "quantity": 6},
                {"product_id": 2, "quantity": 6},
            ],
        },
    )
    assert res.status_code == 409
    assert client.get("/products/1").json()["stock"] == 20
    assert client.get("/products/2").json()["stock"] == 10


def test_missing_resources_return_404() -> None:
    assert client.get("/products/999").status_code == 404
    assert client.get("/orders/999").status_code == 404
    assert client.post(
        "/orders",
        json={"customer_name": "Eve", "items": [{"product_id": 999, "quantity": 1}]},
    ).status_code == 404
