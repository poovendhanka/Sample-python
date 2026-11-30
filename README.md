# Sample Python FastAPI — Order Fulfillment API

A simple, clean Python + FastAPI project demonstrating a meaningful stateful workflow: **catalog management, stock reservation, payment, shipment, and cancellation with inventory restoration**.

## Workflow Overview

```text
  POST /orders        POST /orders/{id}/pay       POST /orders/{id}/ship
 [reserve stock] ──▶ pending ──────────────▶ paid ─────────────────▶ shipped
                        │                     │
                        │ POST .../cancel     │ POST .../cancel
                        ▼                     ▼
                    cancelled             cancelled
                        └────── [restore stock] ──────┘
```

### Rules Enforced
- Creating an order validates all items exist (`404`) and checks stock atomically (`409`) before reserving inventory.
- Duplicate product lines in a single order are merged before checking stock.
- An order can only be **shipped** after it has been **paid**.
- Cancelling a `pending` or `paid` order automatically restores reserved units back to product stock.
- `shipped` and `cancelled` orders cannot be modified further.

## Project Structure

```text
Sample-python/
├── app/
│   ├── __init__.py
│   ├── main.py         # FastAPI app, routes, and exception handlers
│   ├── models.py       # Pydantic schemas and OrderStatus enum
│   └── store.py        # In-memory store and order lifecycle rules
├── tests/
│   ├── __init__.py
│   └── test_order_flow.py
├── pyproject.toml
└── requirements.txt
```

## Quick Start

### 1. Create a virtual environment and install dependencies

Using **uv**:
```bash
uv venv
uv pip install -r requirements.txt
```

Or using standard **venv + pip**:
```bash
python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows PowerShell:
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

### 2. Run the API server

```bash
uvicorn app.main:app --reload
```

Once running, open interactive API docs at:
- Swagger UI: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health

### 3. Run the tests

```bash
pytest -v
```

## Example Flow (curl)

```bash
# 1. Check pre-seeded products
curl http://127.0.0.1:8000/products

# 2. Place an order (reserves 2 Notebooks)
curl -X POST http://127.0.0.1:8000/orders \
  -H "Content-Type: application/json" \
  -d '{"customer_name": "Alice", "items": [{"product_id": 1, "quantity": 2}]}'

# 3. Pay for order #1
curl -X POST http://127.0.0.1:8000/orders/1/pay \
  -H "Content-Type: application/json" \
  -d '{"payment_method": "card"}'

# 4. Ship order #1
curl -X POST http://127.0.0.1:8000/orders/1/ship \
  -H "Content-Type: application/json" \
  -d '{"tracking_number": "TRK-1001"}'
```
