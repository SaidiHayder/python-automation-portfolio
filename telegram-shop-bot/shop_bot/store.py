"""Order and product storage backed by local JSON files.

In a real project this class is the only thing you swap out
(for a Google Sheet, a WooCommerce/Shopify export, or a database).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

VALID_STATUSES = ("new", "confirmed", "shipped", "delivered", "cancelled")
OPEN_STATUSES = ("new", "confirmed")


@dataclass
class Product:
    sku: str
    name: str
    price_tnd: float
    stock: int


@dataclass
class OrderLine:
    sku: str
    qty: int
    name: str = "?"
    unit_price: float = 0.0
    known: bool = True

    @property
    def total(self) -> float:
        return round(self.qty * self.unit_price, 3)


@dataclass
class Order:
    id: str
    created_at: datetime
    customer: dict
    payment: str
    status: str
    lines: list[OrderLine] = field(default_factory=list)

    @property
    def total(self) -> float:
        return round(sum(line.total for line in self.lines), 3)

    @property
    def city(self) -> str:
        return self.customer.get("city", "?")


class JsonStore:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.products: dict[str, Product] = {}
        self.orders: dict[str, Order] = {}
        self._raw_orders: list[dict] = []
        self.load()

    # ---------- loading / saving ----------
    def load(self) -> None:
        products = json.loads((self.data_dir / "products.json").read_text(encoding="utf-8"))
        self.products = {p["sku"]: Product(**p) for p in products}

        self._raw_orders = json.loads((self.data_dir / "orders.json").read_text(encoding="utf-8"))
        self.orders = {o["id"]: self._build_order(o) for o in self._raw_orders}

    def _build_order(self, raw: dict) -> Order:
        lines = []
        for item in raw["items"]:
            product = self.products.get(item["sku"])
            if product:
                lines.append(OrderLine(item["sku"], int(item["qty"]), product.name, product.price_tnd))
            else:
                lines.append(OrderLine(item["sku"], int(item["qty"]), known=False))
        return Order(
            id=raw["id"],
            created_at=datetime.fromisoformat(raw["created_at"]),
            customer=raw["customer"],
            payment=raw.get("payment", "unknown"),
            status=raw.get("status", "new"),
            lines=lines,
        )

    def save_orders(self, path: Path | None = None) -> Path:
        """Write orders back (with updated statuses). Demo writes to output/."""
        for raw in self._raw_orders:
            raw["status"] = self.orders[raw["id"]].status
        target = path or self.data_dir / "orders.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self._raw_orders, ensure_ascii=False, indent=2), encoding="utf-8")
        return target

    # ---------- queries ----------
    def open_orders(self) -> list[Order]:
        return sorted(
            (o for o in self.orders.values() if o.status in OPEN_STATUSES),
            key=lambda o: o.created_at,
        )

    def reserved_qty(self, sku: str) -> int:
        """Units promised to open orders (not shipped yet)."""
        return sum(
            line.qty
            for order in self.open_orders()
            for line in order.lines
            if line.sku == sku
        )

    def available(self, sku: str) -> int:
        return self.products[sku].stock - self.reserved_qty(sku)

    def orders_on(self, day: datetime) -> list[Order]:
        return [o for o in self.orders.values() if o.created_at.date() == day.date()]

    # ---------- updates ----------
    def set_status(self, order_id: str, status: str) -> Order:
        status = status.lower()
        if status not in VALID_STATUSES:
            raise ValueError(f"Unknown status '{status}'. Use one of: {', '.join(VALID_STATUSES)}")
        order = self.orders.get(order_id.upper())
        if order is None:
            raise KeyError(f"Order {order_id} not found")
        order.status = status
        return order
