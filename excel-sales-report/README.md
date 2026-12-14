# Automated Daily Excel Sales Report Generator

Turns a messy sales export (CSV) into a clean, formatted Excel dashboard in one command.
Built for small shops and distributors who today copy-paste their sales into Excel by hand.

> **Portfolio demo.** Runs on a bundled sample file. No internet, accounts or keys needed.

## What it does

1. **Reads the export as it is**: `;` or `,` separators (French-locale Excel uses `;`),
   odd column names (`N° Commande `, `Qté`, `ville client` …).
2. **Cleans it with pandas** and logs every fix:
   - mixed dates (`2026-12-03`, `03/12/2026`, `03-12-2026 16:49`), read day-first like in Tunisia
   - prices written as `35,000 DT`, `89.900 TND`, `1 299,900` → numbers in TND (3 decimals)
   - city and product typos (`' TUNIS'`, `Soussa`, `  tote bag `) → one spelling
   - duplicate orders, blank lines, the `TOTAL` footer line
   - missing prices filled with the product's usual price; rows with no quantity,
     a negative quantity or an unreadable date set aside for review
3. **Writes an Excel dashboard with openpyxl**:
   - **Tableau de bord**: KPI tiles (revenue, orders, average basket, units, today's
     revenue and orders), sales by product, by city and by day, a daily revenue line
     chart and a product bar chart
   - **Données nettoyées**: the clean data as a filterable Excel table
   - **Contrôle qualité**: what was fixed, and every rejected row with its reason

Every number on the dashboard is a live Excel formula (`SUMIFS`, `COUNTIFS` …) on the
clean data, so the client can correct a row or change the yellow **report date** cell and
the dashboard updates by itself.

## Run it

```bash
cd excel-sales-report
pip install -r requirements.txt
python sales_report.py data/sales_raw.csv
# -> output/sales_report_2026-12-10.xlsx

python sales_report.py data/sales_raw.csv --date 2026-12-09 -o output/report_9dec.xlsx
python sales_report.py data/sales_raw.csv --generated-at "2026-12-10 18:00"   # fixed "généré le" (sample output)
python -m pytest -q          # 5 tests: price/date parsing, cleaning, CSV formats
```

`make_sample_data.py` regenerates the messy sample file (fixed random seed).

## Sample input and output

Input, [`data/sales_raw.csv`](data/sales_raw.csv) (232 lines, 10 days of sales):

```
N° Commande ;DATE;ville client;Produit;Qté;Prix unitaire;mode
CMD-5003;01-12-2026;TUNIS;TOTE BAG;1;15.500 TND;Retrait
CMD-5008;2026-12-01;nabeul;  tote bag ;1;15.5;livraison
CMD-5009;01/12/2026 16:49;Tunis ;T-shirt basique;2;35,000 DT;Livraison
...
TOTAL;;;;;;
```

Output, [`sample_output/sales_report_2026-12-10.xlsx`](sample_output/sales_report_2026-12-10.xlsx),
and this console summary:

```
   232  Lignes lues dans le fichier
     3  Lignes vides et ligne TOTAL supprimées
     8  Doublons supprimés (même n° de commande)
     1  Date illisible : ligne écartée
     3  Quantité manquante : ligne écartée
     1  Quantité négative ou nulle (retour ?) : ligne écartée
     6  Prix manquant complété avec le prix habituel du produit
   216  Lignes propres dans le rapport
```

Dashboard headline numbers for the sample: 14,138.100 TND revenue, 216 orders,
65.454 TND average basket, 1,847.900 TND on 10/12/2026.

## How it's built

```
sales_report.py
  COLUMN_ALIASES, CITY_ALIASES, CATEGORIES   per-client settings at the top
  load_raw()        detects the separator, maps column names
  clean()           returns clean data + a log + rejected rows
  write_workbook()  dashboard, charts, data table and quality sheet
make_sample_data.py generates the messy demo file
tests/              pytest tests
```

The sheet labels are in French because that is what most Tunisian businesses use;
they are plain strings and easy to switch to English or Arabic.

## How I'd adapt this for your business

- **Your export, as it comes:** POS system, e-commerce back office, accounting software
  or a shared Excel. I map your column names once in `COLUMN_ALIASES`.
- **Your KPIs:** margin per product, sales per seller, payment method, unpaid orders,
  stock to reorder.
- **Fully automatic:** run it every evening (Windows Task Scheduler or cron), and have the
  report emailed or sent to a Telegram group (see the Telegram bot project).
- **Several files at once:** merge one export per branch or per month into one report.
