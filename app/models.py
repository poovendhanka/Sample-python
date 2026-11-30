"""Pydantic schemas and domain status types for the order fulfillment flow."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class OrderStatus(str, Enum):
    """Lifecycle states of an order: pending -> paid -> shipped (or cancelled)."""

    PENDING = "pending"
    PAID = "paid"
    SHIPPED = "shipped"
    CANCELLED = "cancelled"


class ProductCreate(BaseModel):
    """Payload to add a new product to the catalog."""

    name: str = Field(..., min_length=1, max_length=100, examples=["Wireless Mouse"])
    price: float = Field(..., gt=0, examples=[29.99])
    stock: int = Field(..., ge=0, examples=[25])


class Product(BaseModel):
    """A sellable product with available inventory."""

    id: int
    name: str
    price: float
    stock: int


class OrderItemRequest(BaseModel):
    """Single item requested when placing an order."""

    product_id: int = Field(..., ge=1, examples=[1])
    quantity: int = Field(..., gt=0, examples=[2])


class OrderCreate(BaseModel):
    """Payload to create a new order and reserve stock."""

    customer_name: str = Field(..., min_length=1, max_length=100, examples=["Alice"])
    items: list[OrderItemRequest] = Field(..., min_length=1)


class OrderItem(BaseModel):
    """Priced line item snapshot stored on an order."""

    product_id: int
    product_name: str
    quantity: int
    unit_price: float
    line_total: float


class PayOrderRequest(BaseModel):
    """Optional payment details when paying for a pending order."""

    payment_method: str = Field(default="card", min_length=1, max_length=50, examples=["card"])


class ShipOrderRequest(BaseModel):
    """Optional shipment tracking details when shipping a paid order."""

    tracking_number: str | None = Field(default=None, min_length=1, max_length=64)


class Order(BaseModel):
    """Order record tracking items, totals, and lifecycle timestamps."""

    id: int
    customer_name: str
    status: OrderStatus
    items: list[OrderItem]
    total_amount: float
    payment_method: str | None = None
    tracking_number: str | None = None
    created_at: datetime
    paid_at: datetime | None = None
    shipped_at: datetime | None = None
    cancelled_at: datetime | None = None
