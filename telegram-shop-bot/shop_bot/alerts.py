"""Business rules that decide when the shop owner should be alerted.

Each rule is a small pure function, so adding a new rule for a client
(e.g. "alert me for every order from Sfax") is a few lines of code.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .config import Settings
from .store import JsonStore, Order


@dataclass(frozen=True)
class Alert:
    level: str      # "info", "warning" or "urgent"
    kind: str       # short machine-friendly name
    message: str
    order_id: str | None = None

    @property
    def icon(self) -> str:
        return {"info": "🛒", "warning": "⚠️", "urgent": "🚨"}.get(self.level, "•")


def new_order_alerts(store: JsonStore) -> list[Alert]:
    return [
        Alert("info", "new_order", f"New order {o.id} from {o.customer.get('name')} ({o.city}): {o.total:.3f} TND", o.id)
        for o in store.open_orders()
        if o.status == "new"
    ]


def high_value_alerts(store: JsonStore, settings: Settings) -> list[Alert]:
    return [
        Alert("warning", "high_value", f"High-value order {o.id}: {o.total:.3f} TND, call the customer to confirm", o.id)
        for o in store.open_orders()
        if o.total >= settings.high_value_order_tnd
    ]


def unknown_product_alerts(store: JsonStore) -> list[Alert]:
    alerts = []
    for o in store.open_orders():
        for line in o.lines:
            if not line.known:
                alerts.append(Alert("urgent", "unknown_sku", f"Order {o.id} has an unknown product code '{line.sku}'", o.id))
    return alerts


def stock_alerts(store: JsonStore, settings: Settings) -> list[Alert]:
    alerts = []
    for sku, product in store.products.items():
        available = store.available(sku)
        if available < 0:
            alerts.append(Alert(
                "urgent", "oversold",
                f"{product.name}: open orders need {store.reserved_qty(sku)} but only {product.stock} in stock "
                f"(short by {-available})",
            ))
        elif available <= settings.low_stock_threshold:
            alerts.append(Alert("warning", "low_stock", f"Low stock: {product.name}, {available} left after open orders"))
    return alerts


def delayed_order_alerts(store: JsonStore, settings: Settings, now: datetime) -> list[Alert]:
    limit = timedelta(hours=settings.delayed_after_hours)
    return [
        Alert("warning", "delayed",
              f"Order {o.id} confirmed {int((now - o.created_at).total_seconds() // 3600)}h ago and not shipped yet", o.id)
        for o in store.open_orders()
        if o.status == "confirmed" and now - o.created_at > limit
    ]


def run_all_rules(store: JsonStore, settings: Settings, now: datetime) -> list[Alert]:
    """All alerts, most urgent first."""
    alerts = (
        new_order_alerts(store)
        + high_value_alerts(store, settings)
        + unknown_product_alerts(store)
        + stock_alerts(store, settings)
        + delayed_order_alerts(store, settings, now)
    )
    order = {"urgent": 0, "warning": 1, "info": 2}
    return sorted(alerts, key=lambda a: order.get(a.level, 9))


def order_needs_attention(order: Order, alerts: list[Alert]) -> bool:
    return any(a.order_id == order.id and a.level != "info" for a in alerts)
