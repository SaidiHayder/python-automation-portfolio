"""Chat commands the shop owner can type in Telegram.

The same handler is used in demo mode (commands typed in the terminal)
and in live mode (commands received from Telegram), so it can be tested
without a bot token.
"""
from __future__ import annotations

from datetime import datetime

from .alerts import run_all_rules
from .config import Settings
from .formatting import (daily_summary, format_alert, format_order, format_order_list,
                         format_stock, format_summary)
from .store import VALID_STATUSES, JsonStore

HELP = (
    "Commands:\n"
    "  /orders              open orders\n"
    "  /order TN-1001       order details\n"
    "  /status TN-1001 shipped   change status\n"
    "  /stock               stock and reserved units\n"
    "  /alerts              everything that needs attention\n"
    "  /summary             today's numbers"
)


class CommandHandler:
    def __init__(self, store: JsonStore, settings: Settings, now: datetime):
        self.store = store
        self.settings = settings
        self.now = now

    def handle(self, text: str) -> str:
        parts = text.strip().split()
        if not parts:
            return HELP
        cmd, args = parts[0].lower().split("@")[0], parts[1:]

        if cmd in ("/start", "/help"):
            return "👋 Shop assistant bot.\n" + HELP
        if cmd == "/orders":
            return format_order_list(self.store.open_orders())
        if cmd == "/order":
            if not args:
                return "Usage: /order TN-1001"
            order = self.store.orders.get(args[0].upper())
            return format_order(order) if order else f"Order {args[0]} not found"
        if cmd == "/status":
            if len(args) != 2:
                return f"Usage: /status TN-1001 <{'|'.join(VALID_STATUSES)}>"
            try:
                order = self.store.set_status(args[0], args[1])
            except (KeyError, ValueError) as exc:
                return f"❌ {exc.args[0]}"
            return f"✅ {order.id} is now {order.status.upper()}"
        if cmd == "/stock":
            return format_stock(self.store)
        if cmd == "/alerts":
            alerts = run_all_rules(self.store, self.settings, self.now)
            return "\n".join(format_alert(a) for a in alerts) or "Nothing needs attention ✅"
        if cmd == "/summary":
            alerts = run_all_rules(self.store, self.settings, self.now)
            return format_summary(daily_summary(self.store, alerts, self.now))
        return f"Unknown command {cmd}. Type /help"
