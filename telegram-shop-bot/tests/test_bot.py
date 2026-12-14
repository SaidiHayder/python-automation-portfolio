from datetime import datetime
from pathlib import Path

from shop_bot.alerts import run_all_rules
from shop_bot.commands import CommandHandler
from shop_bot.config import Settings
from shop_bot.store import JsonStore

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 10, 12, 0)


def make():
    settings = Settings(data_dir=ROOT / "data", output_dir=ROOT / "output",
                        telegram_token=None, admin_chat_id=None)
    return JsonStore(settings.data_dir), settings


def test_order_total_uses_product_prices():
    store, _ = make()
    # 3 hoodies at 89.900 + 4 t-shirts at 35.000
    assert store.orders["TN-1002"].total == 409.7


def test_alert_kinds():
    store, settings = make()
    kinds = {a.kind for a in run_all_rules(store, settings, NOW)}
    assert {"new_order", "high_value", "unknown_sku", "oversold", "delayed"} <= kinds


def test_oversold_product_is_urgent():
    store, settings = make()
    oversold = [a for a in run_all_rules(store, settings, NOW) if a.kind == "oversold"]
    assert any("Mug" in a.message for a in oversold)
    assert all(a.level == "urgent" for a in oversold)


def test_status_command_changes_status():
    store, settings = make()
    handler = CommandHandler(store, settings, NOW)
    assert "SHIPPED" in handler.handle("/status tn-1004 shipped")
    assert store.orders["TN-1004"].status == "shipped"
    assert "Unknown status" in handler.handle("/status TN-1004 lost")


def test_unknown_command():
    store, settings = make()
    assert "Unknown command" in CommandHandler(store, settings, NOW).handle("/pizza")
