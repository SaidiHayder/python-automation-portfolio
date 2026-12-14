# Telegram Shop Order & Alert Bot

A small Telegram assistant for an online shop (Instagram / Facebook / website sellers).
It reads the shop's orders and stock, sends the owner alerts on their phone, and lets
them manage orders from the chat with simple commands.

> **Portfolio demo.** It runs fully offline on mock JSON orders, so you can try it
> without a Telegram account or bot token. No secrets are stored in the code.

## What it does

| Alert | Example |
|---|---|
| 🛒 New order | `New order TN-1001 from Amira B. (Tunis): 92.500 TND` |
| ⚠️ High-value order | `High-value order TN-1002: 409.700 TND, call the customer to confirm` |
| 🚨 Oversold product | `Mug avec logo: open orders need 1 but only 0 in stock (short by 1)` |
| ⚠️ Low stock | `Low stock: T-shirt blanc (L), 2 left after open orders` |
| ⚠️ Late shipment | `Order TN-1004 confirmed 43h ago and not shipped yet` |
| 🚨 Unknown product code | `Order TN-1005 has an unknown product code 'XYZ-UNKNOWN'` |

Chat commands: `/orders`, `/order TN-1001`, `/status TN-1001 shipped`, `/stock`,
`/alerts`, `/summary`. Prices are in TND with 3 decimals (millimes).

## Run the demo (no token needed)

```bash
cd telegram-shop-bot
python -m shop_bot demo
```

Python 3.10+ only; the demo needs no extra package. It prints every message the
owner would receive and writes:

- `output/alerts_log.txt` – the messages, as sent
- `output/daily_summary.json` – today's numbers, ready for a dashboard or Google Sheet
- `output/orders_after_demo.json` – orders after the owner's `/status` change
  (the original `data/orders.json` is left untouched)

Try a single command offline:

```bash
python -m shop_bot cmd "/order TN-1002"
python -m shop_bot cmd "/stock"
```

Run the tests:

```bash
pip install -r requirements.txt
python -m pytest -q
```

## Sample input and output

Input: [`data/orders.json`](data/orders.json) (6 mock orders from Tunis, Sfax, Sousse,
Gafsa, Nabeul, Bizerte) and [`data/products.json`](data/products.json) (5 products with stock).

Output: [`sample_output/demo_console_output.txt`](sample_output/demo_console_output.txt). Excerpt:

```
🧾 Order TN-1002  [NEW]
👤 Karim S.  📍 Sfax  📞 +216 22 000 202
🕒 10/12/2026 09:15  💳 Bank transfer
  • 3 × Sweat à capuche gris (L)  = 269.700 TND
  • 4 × T-shirt blanc (L)  = 140.000 TND
💰 Total: 409.700 TND

📅 Daily summary 2026-12-10
  Orders today: 4
  Revenue today: 565.200 TND
  By city: Sfax 409.700, Tunis 92.500, Nabeul 45.000, Sousse 18.000
  Open orders: 4
  Alerts: 2 urgent, 3 warning, 3 info
```

## Live mode (real Telegram bot)

1. Create a bot with **@BotFather** and copy its token.
2. `cp .env.example .env` and put the token and your chat ID in `.env`
   (`.env` is git-ignored; the token is only ever read from the environment).
3. `pip install -r requirements.txt`
4. `python -m shop_bot run`

Only the chat set in `ADMIN_CHAT_ID` can control the bot; anyone else gets a polite refusal.
The bot re-reads the orders file every 30 seconds and sends each alert once.

## Project structure

```
shop_bot/
  config.py      settings from environment variables / .env (no hard-coded secrets)
  store.py       orders + products from JSON (the only part to swap for a real data source)
  alerts.py      business rules, one small function per alert type
  formatting.py  phone-friendly message layouts
  commands.py    /orders, /status ... (shared by demo and live mode)
  notifier.py    console output (demo) or Telegram Bot API (live)
  __main__.py    command line: demo | cmd | run
data/            mock orders and products
tests/           pytest tests for totals, alerts and commands
```

## How I'd adapt this for your business

- **Your data source:** replace `store.py` with your Google Sheet, WooCommerce or
  Shopify export, or the Excel file you already keep. The rest stays the same.
- **Your rules:** thresholds live in `.env` (low stock, high-value order, late
  shipment). New rules like "alert me for every order from Sfax" are a few lines.
- **Your team:** send alerts to a private group so the delivery person sees them too.
- **Your language:** messages can be in Arabic, French or both.
- **Extras on request:** daily summary at a fixed hour, an Excel export of the day's
  orders, or a delivery-company message ready to copy.
