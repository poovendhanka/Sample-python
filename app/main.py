"""FastAPI application exposing the order and inventory fulfillment workflow."""

from fastapi import FastAPI, Query, Request, status
from fastapi.responses import JSONResponse

from app.models import (
    Order,
    OrderCreate,
    OrderStatus,
    PayOrderRequest,
    Product,
    ProductCreate,
    ShipOrderRequest,
)
from app.store import ConflictError, NotFoundError, OrderStore

app = FastAPI(
    title="Order Fulfillment API",
    description=(
        "A simple FastAPI service demonstrating a stateful order workflow: "
        "browse/create products, place an order (reserving stock), pay, ship, "
        "or cancel (restoring stock)."
    ),
    version="0.1.0",
)

store = OrderStore()


@app.exception_handler(NotFoundError)
def handle_not_found(_request: Request, exc: NotFoundError) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})


@app.exception_handler(ConflictError)
def handle_conflict(_request: Request, exc: ConflictError) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})


@app.get("/", tags=["meta"])
def root() -> dict[str, str]:
    """API entry point with quick navigation links."""
    return {
        "message": "Order Fulfillment API is running.",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health", tags=["meta"])
def health_check() -> dict[str, str]:
    """Liveness probe endpoint."""
    return {"status": "ok"}
    
@app.get("/healthv1", tags=["meta"])
def health_check() -> dict[str, str]:
    """Liveness probe endpoint."""
    return {"status": "ok"}

@app.get("/products", response_model=list[Product], tags=["products"])
def list_products() -> list[Product]:
    """List all products and their current available stock."""
    return store.list_products()


@app.get("/products/{product_id}", response_model=Product, tags=["products"])
def get_product(product_id: int) -> Product:
    """Get details for a single product."""
    return store.get_product(product_id)


@app.post(
    "/products",
    response_model=Product,
    status_code=status.HTTP_201_CREATED,
    tags=["products"],
)
def create_product(payload: ProductCreate) -> Product:
    """Add a new product to the catalog."""
    return store.create_product(payload)


@app.get("/orders", response_model=list[Order], tags=["orders"])
def list_orders(
    order_status: OrderStatus | None = Query(default=None, alias="status"),
) -> list[Order]:
    """List orders, optionally filtered by lifecycle status."""
    return store.list_orders(status=order_status)


@app.get("/orders/{order_id}", response_model=Order, tags=["orders"])
def get_order(order_id: int) -> Order:
    """Retrieve a single order by ID."""
    return store.get_order(order_id)


@app.post(
    "/orders",
    response_model=Order,
    status_code=status.HTTP_201_CREATED,
    tags=["orders"],
)
def create_order(payload: OrderCreate) -> Order:
    """Create a pending order and reserve inventory for all requested items."""
    return store.create_order(payload)


@app.post("/orders/{order_id}/pay", response_model=Order, tags=["orders"])
def pay_order(order_id: int, payload: PayOrderRequest | None = None) -> Order:
    """Pay for a pending order to unlock shipment."""
    method = payload.payment_method if payload else "card"
    return store.pay_order(order_id, payment_method=method)


@app.post("/orders/{order_id}/ship", response_model=Order, tags=["orders"])
def ship_order(order_id: int, payload: ShipOrderRequest | None = None) -> Order:
    """Ship a paid order with an optional custom tracking number."""
    tracking = payload.tracking_number if payload else None
    return store.ship_order(order_id, tracking_number=tracking)


@app.post("/orders/{order_id}/cancel", response_model=Order, tags=["orders"])
def cancel_order(order_id: int) -> Order:
    """Cancel a pending or paid order and restore reserved stock."""
    return store.cancel_order(order_id)
