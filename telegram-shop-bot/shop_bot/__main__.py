"""Command-line entry point.

    python -m shop_bot demo                 # full offline demo, no token needed
    python -m shop_bot cmd "/order TN-1002" # try one bot command offline
    python -m shop_bot run                  # live bot (needs TELEGRAM_BOT_TOKEN)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime

from .alerts import run_all_rules
from .commands import CommandHandler
from .config import Settings
from .formatting import daily_summary, format_alert, format_order, format_summary
from .notifier import ConsoleNotifier, TelegramNotifier
from .store import JsonStore

# Fixed clock for the demo so the sample output is always the same.
DEMO_NOW = datetime(2026, 12, 10, 12, 0)


def _now(arg: str | None) -> datetime:
    return datetime.fromisoformat(arg) if arg else DEMO_NOW


def run_demo(settings: Settings, now: datetime) -> int:
    store = JsonStore(settings.data_dir)
    out = settings.output_dir
    notifier = ConsoleNotifier(out / "alerts_log.txt")

    print(f"=== Shop bot demo (clock set to {now:%d/%m/%Y %H:%M}) ===\n")

    # 1) Alerts the owner would receive on Telegram
    alerts = run_all_rules(store, settings, now)
    for alert in alerts:
        notifier.send(format_alert(alert))

    # 2) A full order card for each new order
    for order in store.open_orders():
        if order.status == "new":
            notifier.send(format_order(order))

    # 3) The owner answers from the chat
    handler = CommandHandler(store, settings, now)
    for command in ("/orders", "/status TN-1004 shipped", "/stock"):
        notifier.send(f"> {command}\n{handler.handle(command)}")

    # 4) Daily summary, also saved as JSON for a dashboard or a Google Sheet
    summary = daily_summary(store, run_all_rules(store, settings, now), now)
    notifier.send(format_summary(summary))

    (out / "daily_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    store.save_orders(out / "orders_after_demo.json")  # the original data/ file is left untouched
    print("\nSaved: output/alerts_log.txt, output/daily_summary.json, output/orders_after_demo.json")
    return 0


def run_command(settings: Settings, now: datetime, text: str) -> int:
    store = JsonStore(settings.data_dir)
    print(CommandHandler(store, settings, now).handle(text))
    return 0


def run_live(settings: Settings, poll_seconds: int = 30) -> int:
    """Long-polls Telegram for commands and pushes alerts to the admin chat."""
    if not settings.telegram_token or not settings.admin_chat_id:
        print("Live mode needs TELEGRAM_BOT_TOKEN and ADMIN_CHAT_ID (see .env.example).\n"
              "Use `python -m shop_bot demo` to try the bot without a token.")
        return 1

    bot = TelegramNotifier(settings.telegram_token, settings.admin_chat_id)
    store = JsonStore(settings.data_dir)
    already_alerted: set[str] = set()
    offset = None
    last_check = 0.0
    print("Bot running. Press Ctrl+C to stop.")

    while True:
        try:
            # Commands: only the admin chat is allowed to control the shop.
            updates = bot.call("getUpdates", timeout=20, **({"offset": offset} if offset else {}))
            for update in updates:
                offset = update["update_id"] + 1
                message = update.get("message") or {}
                chat_id = str(message.get("chat", {}).get("id", ""))
                text = message.get("text", "")
                if not text.startswith("/"):
                    continue
                if chat_id != str(settings.admin_chat_id):
                    bot.send("Sorry, this bot is private.", chat_id=chat_id)
                    continue
                store.load()
                handler = CommandHandler(store, settings, datetime.now())
                bot.send(handler.handle(text))
                store.save_orders()

            # Alerts: re-read the orders file and send anything new.
            if time.monotonic() - last_check >= poll_seconds:
                last_check = time.monotonic()
                store.load()
                for alert in run_all_rules(store, settings, datetime.now()):
                    key = f"{alert.kind}:{alert.order_id or alert.message}"
                    if key not in already_alerted:
                        already_alerted.add(key)
                        bot.send(format_alert(alert))
        except KeyboardInterrupt:
            print("Stopped.")
            return 0
        except Exception as exc:  # keep the bot alive on network hiccups
            print(f"Error: {exc}. Retrying in 10s", file=sys.stderr)
            time.sleep(10)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="shop_bot", description="Telegram shop order & alert bot")
    sub = parser.add_subparsers(dest="mode", required=True)

    demo = sub.add_parser("demo", help="offline demo with the sample JSON orders")
    demo.add_argument("--now", help="clock to use, e.g. 2026-12-10T12:00")

    cmd = sub.add_parser("cmd", help="run one bot command offline")
    cmd.add_argument("text", help='e.g. "/order TN-1002"')
    cmd.add_argument("--now")

    live = sub.add_parser("run", help="live Telegram bot (needs a token)")
    live.add_argument("--poll-seconds", type=int, default=30)

    args = parser.parse_args(argv)
    settings = Settings.from_env()

    if args.mode == "demo":
        return run_demo(settings, _now(args.now))
    if args.mode == "cmd":
        return run_command(settings, _now(args.now), args.text)
    return run_live(settings, args.poll_seconds)


if __name__ == "__main__":
    raise SystemExit(main())
