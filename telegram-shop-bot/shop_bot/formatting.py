"""Turns orders and alerts into short, phone-friendly Telegram messages."""
from __future__ import annotations

from datetime import datetime

from .alerts import Alert
from .store import JsonStore, Order

PAYMENT_LABELS = {
    "cash_on_delivery": "Cash on delivery",
    "bank_transfer": "Bank transfer",
}


def format_order(order: Order) -> str:
    lines = [
        f"🧾 Order {order.id}  [{order.status.upper()}]",
        f"👤 {order.customer.get('name')}  📍 {order.city}  📞 {order.customer.get('phone')}",
        f"🕒 {order.created_at:%d/%m/%Y %H:%M}  💳 {PAYMENT_LABELS.get(order.payment, order.payment)}",
    ]
    for line in order.lines:
        if line.known:
            lines.append(f"  • {line.qty} × {line.name}  = {line.total:.3f} TND")
        else:
            lines.append(f"  • {line.qty} × ⚠️ unknown product '{line.sku}'")
    lines.append(f"💰 Total: {order.total:.3f} TND")
    return "\n".join(lines)


def format_alert(alert: Alert) -> str:
    return f"{alert.icon} {alert.message}"


def format_order_list(orders: list[Order]) -> str:
    if not orders:
        return "No open orders 🎉"
    rows = [f"📦 {len(orders)} open order(s):"]
    for o in orders:
        rows.append(f"  {o.id}  {o.status:<9} {o.city:<8} {o.total:>9.3f} TND")
    return "\n".join(rows)


def format_stock(store: JsonStore) -> str:
    rows = ["📊 Stock (in stock / promised / available):"]
    for sku, p in store.products.items():
        rows.append(f"  {p.name}: {p.stock} / {store.reserved_qty(sku)} / {store.available(sku)}")
    return "\n".join(rows)


def daily_summary(store: JsonStore, alerts: list[Alert], day: datetime) -> dict:
    todays = store.orders_on(day)
    revenue = round(sum(o.total for o in todays if o.status != "cancelled"), 3)
    by_city: dict[str, float] = {}
    for o in todays:
        by_city[o.city] = round(by_city.get(o.city, 0) + o.total, 3)
    return {
        "date": day.date().isoformat(),
        "orders_today": len(todays),
        "revenue_today_tnd": revenue,
        "open_orders": len(store.open_orders()),
        "revenue_by_city_tnd": dict(sorted(by_city.items(), key=lambda kv: -kv[1])),
        "alerts": {level: sum(a.level == level for a in alerts) for level in ("urgent", "warning", "info")},
    }


def format_summary(summary: dict) -> str:
    cities = ", ".join(f"{c} {v:.3f}" for c, v in summary["revenue_by_city_tnd"].items()) or "none"
    a = summary["alerts"]
    return (
        f"📅 Daily summary {summary['date']}\n"
        f"  Orders today: {summary['orders_today']}\n"
        f"  Revenue today: {summary['revenue_today_tnd']:.3f} TND\n"
        f"  By city: {cities}\n"
        f"  Open orders: {summary['open_orders']}\n"
        f"  Alerts: {a['urgent']} urgent, {a['warning']} warning, {a['info']} info"
    )
