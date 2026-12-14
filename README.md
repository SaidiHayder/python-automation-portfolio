# Python Automation Portfolio

Three small, documented Python projects that show the work I offer as a freelancer:
Telegram bots, Excel/CSV pipelines and web price monitoring. Each one runs offline on
bundled sample data, has tests, and includes its sample output.


> **FR :** trois petits projets Python documentés (bot Telegram, rapport Excel automatique, suivi de prix), qui tournent hors-ligne sur des données d'exemple, avec tests.

![Aperçu du tableau de bord Excel généré / Excel dashboard preview](assets/dashboard_preview.png)

| Project | What it shows | Run it |
|---|---|---|
| [**Telegram Shop Order & Alert Bot**](telegram-shop-bot/) | Order alerts (new, high-value, oversold, low stock, late shipment), chat commands to manage orders, token read only from the environment | `python -m shop_bot demo` |
| [**Daily Excel Sales Report Generator**](excel-sales-report/) | Cleans a messy French-locale CSV with pandas, writes a formatted Excel dashboard with live formulas, charts and a data-quality sheet | `python sales_report.py data/sales_raw.csv` |
| [**E-Commerce Price Monitor**](price-monitor/) | Per-site CSS selectors, price history, change detection (drops, increases, stock), CSV and Excel export, polite live mode | `python monitor.py demo` |

The sample data uses Tunisian context: prices in TND with 3 decimals, cities like Tunis,
Sfax and Sousse, French-locale exports. All names, phone numbers and shops in the
sample data are made up.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install pandas openpyxl beautifulsoup4 requests pytest

cd telegram-shop-bot   && python -m shop_bot demo                      && python -m pytest -q && cd ..
cd excel-sales-report  && python sales_report.py data/sales_raw.csv    && python -m pytest -q && cd ..
cd price-monitor       && python monitor.py demo                       && python -m pytest -q && cd ..
```

Tested with Python 3.13, pandas 3.0, openpyxl 3.1 and BeautifulSoup 4.15 (Python 3.10+ should work).

## Principles in all three projects

- **No secrets in code.** The only credential (the Telegram bot token) is read from
  the environment; `.env.example` holds a placeholder and `.env` is git-ignored.
- **Demo first.** Every project runs without accounts or internet, so a client can try
  it in a minute.
- **Readable and testable.** Small functions, a README per project, pytest tests,
  per-client settings grouped at the top or in config files.
- **Honest about data.** Cleaning steps are logged, rejected rows are listed with a
  reason, and a page that can't be read is reported instead of silently skipped.

## Also in this package

- [`offer-and-profiles/offre_services_AR_FR.md`](offer-and-profiles/offre_services_AR_FR.md):
  one-page local services offer in Tunisian Arabic and French, 3 fixed-price packages in TND
