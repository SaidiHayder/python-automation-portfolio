# E-Commerce Price Monitor

Watches product pages, records the price and stock of each product at every check,
and exports what changed (price drops, increases, out of stock, back in stock) to CSV
and a colour-coded Excel report.

Useful for shops that track competitors, resellers that watch supplier prices, and
buyers waiting for a promo.

> **Portfolio demo.** The demo runs on bundled HTML pages of two imaginary shops, so it
> needs no internet. The product URLs in `config/products.json` use the reserved
> `shop.example` domain as placeholders.

## What it does

- **One small config per website**: CSS selectors for name, price, old price and stock
  live in [`config/sites.json`](config/sites.json). The two demo shops use different
  HTML layouts with the same code.
- **Reads Tunisian price formats**: `649,000 DT`, `1 299,900 TND`, `89.9` → TND with 3 decimals.
- **Keeps a history** (one CSV row per product per check) and compares each check with
  the last good reading.
- **Reports changes**: price drop (and whether the page shows a promo), price increase,
  out of stock, back in stock.
- **Says when a page can't be read** instead of failing silently, for example when a
  shop redesigns its product page. The last good price is kept.
- **Polite live mode**: respects `robots.txt`, waits between requests (3 s by default),
  timeouts and clear errors.

## Run the demo

```bash
cd price-monitor
pip install -r requirements.txt
python monitor.py demo
python -m pytest -q        # 4 tests: price parsing, both layouts, two-day changes, read errors
```

The demo runs a check on `sample_pages/day1`, then on `sample_pages/day2`:

```
=== Check of 2026-12-10 09:00 (day2) ===
  Price drop      Smartphone X5 128 Go           649.000 -> 599.000 TND  promo shown on page
  Price increase  Clé USB 64 Go                  25.500 -> 27.900 TND
  Out of stock    Imprimante jet d'encre IJ-200  329.000 -> 329.000 TND
  Price drop      Veste en cuir                  459.000 -> 389.000 TND  promo shown on page
  Back in stock   Baskets running                189.000 -> 189.000 TND
  Read error      Sac à main                     price not found with selector 'p.product-price ins.now' (page layout changed?)
```

Outputs (copies in [`sample_output/`](sample_output/)):

- `price_changes.csv` – one line per change, opens cleanly in Excel
- `price_report.xlsx` (in French, like the sales report) – **Changements** (colour-coded,
  difference in TND and %), **Derniers prix**, **Historique**
- `demo_price_history.csv` – the running history

## Use it on your own files or real pages

```bash
# Saved HTML pages (e.g. to test selectors)
python monitor.py check --pages path/to/saved_pages

# Real pages: put the real URLs in config/products.json and the site's selectors in config/sites.json
python monitor.py check --live --delay 5
```

Each run appends to `data/price_history.csv` and rewrites `output/`. To run it every
morning, schedule it with cron or Windows Task Scheduler.

Only monitor sites whose terms allow it, and keep the delay between requests reasonable.

## Project structure

```
monitor.py            parsing, fetching (local or live), history, comparison, CSV/Excel export
config/sites.json     CSS selectors and "out of stock" words per site
config/products.json  products to watch (site, URL, saved page name for the demo)
make_sample_pages.py  generates the two days of demo pages
sample_pages/         day1/ and day2/ HTML pages
tests/                pytest tests
```

## How I'd adapt this for your business

- **Your list of products and competitors**: I write the selectors for each site
  (usually 15–30 minutes per site) and test them on saved pages first.
- **Alerts where you look**: a Telegram message for each price drop (see the Telegram
  bot project), or a daily email with the Excel file.
- **Your rules**: only alert when a competitor is cheaper than you, or when a drop is
  over 10 %.
- **Sites built with JavaScript**: a headless browser (Playwright) can replace the
  simple downloader where a site needs it.
