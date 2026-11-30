"""In-memory store and business rules for the order fulfillment workflow."""

from collections import defaultdict
from datetime import datetime, timezone

from app.models import Order, OrderCreate, OrderItem, OrderStatus, Product, ProductCreate


class NotFoundError(Exception):
    """Raised when a requested product or order does not exist."""


class ConflictError(Exception):
    """Raised when stock is insufficient or an order transition is invalid."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class OrderStore:
    """Manages products, inventory reservations, and order state transitions."""

    def __init__(self) -> None:
        self._products: dict[int, Product] = {}
        self._orders: dict[int, Order] = {}
        self._next_product_id = 1
        self._next_order_id = 1
        self.reset()

    def reset(self) -> None:
        """Reset store state and load sample catalog items."""
        self._products.clear()
        self._orders.clear()
        self._next_product_id = 1
        self._next_order_id = 1

        seed_products = [
            ProductCreate(name="Notebook", price=12.50, stock=20),
            ProductCreate(name="Mechanical Keyboard", price=79.00, stock=10),
            ProductCreate(name="USB-C Hub", price=35.00, stock=15),
        ]
        for item in seed_products:
            self.create_product(item)

    def list_products(self) -> list[Product]:
        """Return all catalog products."""
        return [product.model_copy() for product in self._products.values()]

    def get_product(self, product_id: int) -> Product:
        """Fetch a single product by ID or raise NotFoundError."""
        product = self._products.get(product_id)
        if product is None:
            raise NotFoundError(f"Product {product_id} not found.")
        return product.model_copy()

    def create_product(self, payload: ProductCreate) -> Product:
        """Add a new product to the catalog."""
        name = payload.name.strip()
        if not name:
            raise ConflictError("Product name cannot be blank.")

        product = Product(
            id=self._next_product_id,
            name=name,
            price=round(payload.price, 2),
            stock=payload.stock,
        )
        self._products[product.id] = product
        self._next_product_id += 1
        return product.model_copy()

    def list_orders(self, status: OrderStatus | None = None) -> list[Order]:
        """Return all orders, optionally filtered by status."""
        orders = self._orders.values()
        if status is not None:
            orders = (order for order in orders if order.status == status)
        return [order.model_copy(deep=True) for order in orders]

    def get_order(self, order_id: int) -> Order:
        """Fetch an order by ID or raise NotFoundError."""
        order = self._orders.get(order_id)
        if order is None:
            raise NotFoundError(f"Order {order_id} not found.")
        return order.model_copy(deep=True)

    def create_order(self, payload: OrderCreate) -> Order:
        """Validate stock, reserve inventory, and create a pending order."""
        customer_name = payload.customer_name.strip()
        if not customer_name:
            raise ConflictError("Customer name cannot be blank.")

        # Merge duplicate product lines so stock checks see total requested quantity.
        requested_quantities: dict[int, int] = defaultdict(int)
        for item in payload.items:
            requested_quantities[item.product_id] += item.quantity

        # Validate all products and stock before mutating inventory.
        resolved_products: list[tuple[Product, int]] = []
        for product_id, qty in requested_quantities.items():
            product = self._products.get(product_id)
            if product is None:
                raise NotFoundError(f"Product {product_id} not found.")
            if product.stock < qty:
                raise ConflictError(
                    f"Insufficient stock for '{product.name}': "
                    f"requested {qty}, available {product.stock}."
                )
            resolved_products.append((product, qty))

        order_items: list[OrderItem] = []
        for product, qty in resolved_products:
            product.stock -= qty
            line_total = round(product.price * qty, 2)
            order_items.append(
                OrderItem(
                    product_id=product.id,
                    product_name=product.name,
                    quantity=qty,
                    unit_price=product.price,
                    line_total=line_total,
                )
            )

        total_amount = round(sum(item.line_total for item in order_items), 2)
        order = Order(
            id=self._next_order_id,
            customer_name=customer_name,
            status=OrderStatus.PENDING,
            items=order_items,
            total_amount=total_amount,
            created_at=_utc_now(),
        )
        self._orders[order.id] = order
        self._next_order_id += 1
        return order.model_copy(deep=True)

    def pay_order(self, order_id: int, payment_method: str = "card") -> Order:
        """Transition a pending order to paid."""
        order = self._require_order(order_id)
        self._ensure_status(order, expected={OrderStatus.PENDING}, action="pay")

        method = payment_method.strip()
        if not method:
            raise ConflictError("Payment method cannot be blank.")

        order.status = OrderStatus.PAID
        order.payment_method = method
        order.paid_at = _utc_now()
        return order.model_copy(deep=True)

    def ship_order(self, order_id: int, tracking_number: str | None = None) -> Order:
        """Transition a paid order to shipped."""
        order = self._require_order(order_id)
        self._ensure_status(order, expected={OrderStatus.PAID}, action="ship")

        resolved_tracking = (tracking_number or f"TRK-{order.id:05d}").strip()
        if not resolved_tracking:
            raise ConflictError("Tracking number cannot be blank.")

        order.status = OrderStatus.SHIPPED
        order.tracking_number = resolved_tracking
        order.shipped_at = _utc_now()
        return order.model_copy(deep=True)

    def cancel_order(self, order_id: int) -> Order:
        """Cancel a pending or paid order and restore reserved stock."""
        order = self._require_order(order_id)
        self._ensure_status(
            order,
            expected={OrderStatus.PENDING, OrderStatus.PAID},
            action="cancel",
        )

        for item in order.items:
            product = self._products.get(item.product_id)
            if product is not None:
                product.stock += item.quantity

        order.status = OrderStatus.CANCELLED
        order.cancelled_at = _utc_now()
        return order.model_copy(deep=True)

    def _require_order(self, order_id: int) -> Order:
        order = self._orders.get(order_id)
        if order is None:
            raise NotFoundError(f"Order {order_id} not found.")
        return order

    @staticmethod
    def _ensure_status(order: Order, expected: set[OrderStatus], action: str) -> None:
        if order.status not in expected:
            allowed = ", ".join(sorted(status.value for status in expected))
            raise ConflictError(
                f"Cannot {action} order {order.id} in '{order.status.value}' status; "
                f"allowed from: {allowed}."
            )
