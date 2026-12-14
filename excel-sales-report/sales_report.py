"""Daily Excel sales report generator.

Reads a messy sales export (CSV), cleans it with pandas and writes a formatted
Excel dashboard with openpyxl: KPIs, sales by product, by city and by day,
two charts, the cleaned data and a data-quality log.

    python sales_report.py data/sales_raw.csv -o output/sales_report.xlsx
    python sales_report.py data/sales_raw.csv --date 2026-12-09

All totals in the workbook are Excel formulas (SUMIFS, COUNTIFS ...) pointing
at the cleaned data, so the client can fix a row and the dashboard updates.
"""
from __future__ import annotations

import argparse
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.properties import CalcProperties
from openpyxl.worksheet.table import Table, TableStyleInfo

# ----------------------------------------------------------------------------
# Business configuration: the part to change for each client
# ----------------------------------------------------------------------------
COLUMN_ALIASES = {  # normalised raw header -> clean column name
    "n commande": "order_id", "no commande": "order_id", "commande": "order_id", "order id": "order_id",
    "date": "date", "date commande": "date",
    "ville client": "city", "ville": "city", "city": "city",
    "produit": "product", "article": "product", "product": "product",
    "qte": "qty", "quantite": "qty", "qty": "qty",
    "prix unitaire": "unit_price", "prix": "unit_price", "price": "unit_price",
    "mode": "channel", "livraison": "channel",
}
CITY_ALIASES = {"soussa": "Sousse", "binzart": "Bizerte", "tunis ville": "Tunis"}
CATEGORIES = {
    "T-shirt basique": "Vêtements", "Sweat à capuche": "Vêtements",
    "Casquette": "Accessoires", "Tote bag": "Accessoires",
    "Mug personnalisé": "Maison", "Coussin imprimé": "Maison",
}
REQUIRED = ["order_id", "date", "city", "product", "qty", "unit_price"]


# ----------------------------------------------------------------------------
# Cleaning
# ----------------------------------------------------------------------------
def _ascii(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text))
    return "".join(c for c in text if not unicodedata.combining(c))


def normalise_header(name: str) -> str:
    key = re.sub(r"[^a-z ]", " ", _ascii(name).lower())
    return re.sub(r"\s+", " ", key).strip()


def parse_price(value) -> float | None:
    """'35,000 DT', '35.000 TND', '1 299,900', '89.9' -> float (TND, 3 decimals)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = re.sub(r"(?i)tnd|dt|د\.ت|\s", "", str(value)).replace(",", ".")
    if not text:
        return None
    if text.count(".") > 1:                 # 1.299.900 -> keep the last dot as decimal
        whole, dec = text.rsplit(".", 1)
        text = whole.replace(".", "") + "." + dec
    try:
        return round(float(text), 3)
    except ValueError:
        return None


def parse_date(value) -> date | None:
    text = str(value or "").strip()
    if not text:
        return None
    # "2026-12-03" is year-first; "03/12/2026" is day-first (Tunisian / French habit).
    # pandas' dayfirst=True alone would read 2026-12-03 as 12 March, so we decide per value.
    year_first = bool(re.match(r"^\d{4}[-/.]", text))
    parsed = pd.to_datetime(text, dayfirst=not year_first, yearfirst=year_first,
                            errors="coerce", format="mixed")
    return None if pd.isna(parsed) else parsed.date()


def tidy_text(value) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text[:1].upper() + text[1:].lower() if text else ""


def tidy_city(value) -> str:
    city = tidy_text(value)
    return CITY_ALIASES.get(city.lower(), city)


@dataclass
class CleanResult:
    data: pd.DataFrame
    log: list[tuple[str, int, str]]          # (step, rows affected, detail)
    rejected: pd.DataFrame                    # rows removed, with the reason


def load_raw(path: Path) -> pd.DataFrame:
    # sep=None lets pandas detect ";" (French Excel) or "," automatically
    raw = pd.read_csv(path, sep=None, engine="python", dtype=str, encoding="utf-8-sig",
                      skip_blank_lines=True, keep_default_na=False)
    raw = raw.rename(columns=lambda c: COLUMN_ALIASES.get(normalise_header(c), normalise_header(c)))
    missing = [c for c in REQUIRED if c not in raw.columns]
    if missing:
        raise ValueError(f"Columns not found in the file: {missing}. Add them to COLUMN_ALIASES.")
    return raw


def clean(raw: pd.DataFrame) -> CleanResult:
    log: list[tuple[str, int, str]] = [("Lignes lues dans le fichier", len(raw), "")]
    rejected = []

    def reject(mask: pd.Series, reason: str) -> None:
        nonlocal df
        if mask.any():
            rejected.append(df[mask].assign(raison=reason))
            log.append((reason, int(mask.sum()), ""))
        df = df[~mask]

    df = raw.copy()
    # Blank lines and the "TOTAL" footer line
    blank = df[REQUIRED].apply(lambda col: col.str.strip() == "").all(axis=1)
    footer = df["order_id"].str.strip().str.upper().str.startswith("TOTAL")
    removed = int((blank | footer).sum())
    df = df[~(blank | footer)]
    log.append(("Lignes vides et ligne TOTAL supprimées", removed, ""))

    # Exact duplicates (same order exported twice)
    df["order_id"] = df["order_id"].str.strip().str.upper()
    reject(df.duplicated(subset="order_id", keep="first"), "Doublons supprimés (même n° de commande)")

    # Text fields
    before = df[["city", "product"]].copy()
    df["city"] = df["city"].map(tidy_city)
    df["product"] = df["product"].map(tidy_text)
    df["channel"] = df.get("channel", pd.Series("", index=df.index)).map(tidy_text)
    changed = int(((before["city"] != df["city"]) | (before["product"] != df["product"])).sum())
    log.append(("Villes et produits harmonisés (majuscules, espaces, variantes)", changed,
                "ex. ' Tunis', 'TUNIS' -> 'Tunis' ; 'Soussa' -> 'Sousse'"))

    # Dates (the raw text is kept so rejected rows show what the client typed)
    df["date_raw"] = df["date"]
    df["date"] = df["date"].map(parse_date)
    reject(df["date"].isna(), "Date illisible : ligne écartée")

    # Quantities
    df["qty"] = pd.to_numeric(df["qty"].str.strip(), errors="coerce")
    reject(df["qty"].isna(), "Quantité manquante : ligne écartée")
    reject(df["qty"] <= 0, "Quantité négative ou nulle (retour ?) : ligne écartée")
    df["qty"] = df["qty"].astype(int)

    # Prices: parse, then fill gaps with the product's usual price
    df["unit_price"] = df["unit_price"].map(parse_price)
    missing_price = df["unit_price"].isna()
    usual = df.groupby("product")["unit_price"].agg(lambda s: s.mode().iloc[0] if s.notna().any() else None)
    if missing_price.any():  # pandas 3.1 rejects an empty object-dtype assignment
        df.loc[missing_price, "unit_price"] = df.loc[missing_price, "product"].map(usual)
    log.append(("Prix manquant complété avec le prix habituel du produit", int(missing_price.sum()),
                "à vérifier avec le client"))
    reject(df["unit_price"].isna(), "Prix introuvable : ligne écartée")

    df["category"] = df["product"].map(CATEGORIES).fillna("Autre")
    df = df.sort_values(["date", "order_id"]).reset_index(drop=True)
    log.append(("Lignes propres dans le rapport", len(df), ""))

    rejected_df = pd.concat(rejected) if rejected else pd.DataFrame(columns=list(raw.columns) + ["raison"])
    if "date_raw" not in rejected_df:
        rejected_df["date_raw"] = None
    rejected_df["date_raw"] = rejected_df["date_raw"].fillna(rejected_df["date"].astype(str))
    cols = ["order_id", "date", "city", "product", "category", "channel", "qty", "unit_price"]
    return CleanResult(df[cols], log, rejected_df)


# ----------------------------------------------------------------------------
# Excel output
# ----------------------------------------------------------------------------
FONT = "Arial"
NAVY = "1F3864"
LIGHT = "D9E2F3"
TND = '#,##0.000'
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _font(**kw) -> Font:
    return Font(name=FONT, **kw)


def _header(ws, row: int, col: int, labels: list[str]) -> None:
    for i, label in enumerate(labels):
        c = ws.cell(row=row, column=col + i, value=label)
        c.font = _font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=NAVY)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BOX


def _title(ws, cell: str, text: str, size: int = 12) -> None:
    ws[cell] = text
    ws[cell].font = _font(bold=True, size=size, color=NAVY)


def _style_chart(chart) -> None:
    chart.roundedCorners = False
    if chart.legend is not None:
        chart.legend.overlay = False
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    chart.varyColors = False   # one colour for the whole series, not one per point


def _print_setup(ws, landscape: bool, one_page: bool) -> None:
    """A4, narrow margins, scaled to the page width (and height when one_page)."""
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "landscape" if landscape else "portrait"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1 if one_page else 0
    ws.print_options.horizontalCentered = True
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.page_margins.top = ws.page_margins.bottom = 0.5


def write_workbook(result: CleanResult, report_date: date, path: Path,
                   generated_at: datetime | None = None) -> Path:
    data = result.data
    wb = Workbook()
    dash = wb.active
    dash.title = "Tableau de bord"
    ds = wb.create_sheet("Données nettoyées")
    qa = wb.create_sheet("Contrôle qualité")

    # ---- Cleaned data sheet (source for every formula) ----
    headers = ["N° commande", "Date", "Ville", "Produit", "Catégorie", "Mode",
               "Qté", "Prix unitaire (TND)", "CA (TND)"]
    _header(ds, 1, 1, headers)
    for r, row in enumerate(data.itertuples(index=False), start=2):
        ds.cell(r, 1, row.order_id)
        ds.cell(r, 2, row.date).number_format = "dd/mm/yyyy"
        ds.cell(r, 3, row.city)
        ds.cell(r, 4, row.product)
        ds.cell(r, 5, row.category)
        ds.cell(r, 6, row.channel)
        ds.cell(r, 7, int(row.qty))
        ds.cell(r, 8, float(row.unit_price)).number_format = TND
        ds.cell(r, 9, f"=G{r}*H{r}").number_format = TND
    last = len(data) + 1
    for row in ds.iter_rows(min_row=2, max_row=last):
        for c in row:
            c.font = _font()
    table = Table(displayName="Ventes", ref=f"A1:I{last}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ds.add_table(table)
    ds.freeze_panes = "A2"
    for col, width in zip("ABCDEFGHI", [14, 12, 12, 20, 13, 11, 7, 14, 12]):
        ds.column_dimensions[col].width = width

    rng = lambda col: f"'Données nettoyées'!${col}$2:${col}${last}"  # noqa: E731
    REV, QTY, DATE, CITY, PROD, ORD = rng("I"), rng("G"), rng("B"), rng("C"), rng("D"), rng("A")

    # ---- Dashboard ----
    dash.sheet_view.showGridLines = False
    dash.merge_cells("A1:F1")
    _title(dash, "A1", "Rapport des ventes", size=18)
    start, end = data["date"].min(), data["date"].max()
    dash["A2"] = (f"Période : {start:%d/%m/%Y} au {end:%d/%m/%Y}  ·  "
                  f"{len(data)} commandes propres  ·  généré le {(generated_at or datetime.now()):%d/%m/%Y %H:%M}")
    dash["A2"].font = _font(italic=True, color="595959")

    dash["A4"] = "Date du rapport"
    dash["A4"].font = _font(bold=True)
    dash["B4"] = report_date
    dash["B4"].number_format = "dd/mm/yyyy"
    dash["B4"].font = _font(bold=True, color="0000FF")
    dash["B4"].fill = PatternFill("solid", fgColor="FFFF00")
    dash["C4"] = "← changez cette date : les chiffres du jour se mettent à jour"
    dash["C4"].font = _font(italic=True, size=9, color="595959")

    kpis = [
        ("Chiffre d'affaires (TND)", f"=SUM({REV})", TND),
        ("Commandes", f"=COUNTA({ORD})", "0"),
        ("Panier moyen (TND)", "=IF(B7=0,0,A7/B7)", TND),
        ("Unités vendues", f"=SUM({QTY})", "0"),
        ("CA du jour (TND)", f"=SUMIFS({REV},{DATE},$B$4)", TND),
        ("Commandes du jour", f"=COUNTIFS({DATE},$B$4)", "0"),
    ]
    for i, (label, formula, fmt) in enumerate(kpis, start=1):
        top = dash.cell(6, i, label)
        top.font = _font(bold=True, size=9, color="FFFFFF")
        top.fill = PatternFill("solid", fgColor=NAVY)
        top.alignment = Alignment(horizontal="center", wrap_text=True)
        val = dash.cell(7, i, formula)
        val.font = _font(bold=True, size=14, color=NAVY)
        val.fill = PatternFill("solid", fgColor=LIGHT)
        val.alignment = Alignment(horizontal="center")
        val.number_format = fmt
    dash.row_dimensions[6].height = 28
    dash.row_dimensions[7].height = 26

    # Sales by product (rows sorted by revenue; values are formulas)
    _title(dash, "A10", "Ventes par produit")
    _header(dash, 11, 1, ["Produit", "Catégorie", "Unités", "CA (TND)", "Part du CA"])
    by_product = (data.assign(rev=data.qty * data.unit_price)
                  .groupby(["product", "category"])["rev"].sum().sort_values(ascending=False))
    r = 12
    for (product, category), _ in by_product.items():
        dash.cell(r, 1, product)
        dash.cell(r, 2, category)
        dash.cell(r, 3, f"=SUMIFS({QTY},{PROD},A{r})").number_format = "0"
        dash.cell(r, 4, f"=SUMIFS({REV},{PROD},A{r})").number_format = TND
        dash.cell(r, 5, f"=IF($A$7=0,0,D{r}/$A$7)").number_format = "0.0%"
        r += 1
    p_first, p_last = 12, r - 1
    dash.cell(r, 1, "Total")
    dash.cell(r, 3, f"=SUM(C{p_first}:C{p_last})").number_format = "0"
    dash.cell(r, 4, f"=SUM(D{p_first}:D{p_last})").number_format = TND
    dash.cell(r, 5, f"=SUM(E{p_first}:E{p_last})").number_format = "0.0%"
    p_total = r

    # Sales by city
    _title(dash, "G10", "Ventes par ville")
    _header(dash, 11, 7, ["Ville", "Commandes", "CA (TND)", "Part du CA"])
    by_city = (data.assign(rev=data.qty * data.unit_price)
               .groupby("city")["rev"].sum().sort_values(ascending=False))
    r = 12
    for city in by_city.index:
        dash.cell(r, 7, city)
        dash.cell(r, 8, f"=COUNTIFS({CITY},G{r})").number_format = "0"
        dash.cell(r, 9, f"=SUMIFS({REV},{CITY},G{r})").number_format = TND
        dash.cell(r, 10, f"=IF($A$7=0,0,I{r}/$A$7)").number_format = "0.0%"
        r += 1
    c_first, c_last = 12, r - 1
    dash.cell(r, 7, "Total")
    dash.cell(r, 8, f"=SUM(H{c_first}:H{c_last})").number_format = "0"
    dash.cell(r, 9, f"=SUM(I{c_first}:I{c_last})").number_format = TND
    dash.cell(r, 10, f"=SUM(J{c_first}:J{c_last})").number_format = "0.0%"
    c_total = r

    # Sales by day
    d_title = max(p_total, c_total) + 3
    _title(dash, f"A{d_title}", "Ventes par jour")
    _header(dash, d_title + 1, 1, ["Date", "Commandes", "CA (TND)", "Écart vs veille"])
    r = d_title + 2
    d_first = r
    for day in sorted(data["date"].unique()):
        dash.cell(r, 1, day).number_format = "dd/mm/yyyy"
        dash.cell(r, 2, f"=COUNTIFS({DATE},A{r})").number_format = "0"
        dash.cell(r, 3, f"=SUMIFS({REV},{DATE},A{r})").number_format = TND
        dash.cell(r, 4, "" if r == d_first else f"=IF(C{r-1}=0,0,C{r}/C{r-1}-1)").number_format = "+0.0%;-0.0%;0.0%"
        r += 1
    d_last = r - 1
    dash.cell(r, 1, "Total")
    dash.cell(r, 2, f"=SUM(B{d_first}:B{d_last})").number_format = "0"
    dash.cell(r, 3, f"=SUM(C{d_first}:C{d_last})").number_format = TND
    d_total = r

    # Style the three tables
    for first, last_row, cols in ((p_first, p_total, range(1, 6)), (c_first, c_total, range(7, 11)),
                                   (d_first, d_total, range(1, 5))):
        for rr in range(first, last_row + 1):
            for cc in cols:
                cell = dash.cell(rr, cc)
                cell.border = BOX
                cell.font = _font(bold=(rr == last_row))
                if rr == last_row:
                    cell.fill = PatternFill("solid", fgColor=LIGHT)
    # Highlight the report date's row in the daily table
    for rr in range(d_first, d_last + 1):
        if dash.cell(rr, 1).value == report_date:
            for cc in range(1, 5):
                dash.cell(rr, cc).fill = PatternFill("solid", fgColor="FFF2CC")

    for col, width in zip("ABCDEFGHIJ", [22, 13, 15, 14, 13, 13, 12, 13, 14, 12]):
        dash.column_dimensions[col].width = width

    # Charts
    line = LineChart()
    line.title = "Chiffre d'affaires par jour (TND)"
    line.height, line.width = 7.5, 17
    line.add_data(Reference(dash, min_col=3, min_row=d_title + 1, max_row=d_last), titles_from_data=True)
    line.set_categories(Reference(dash, min_col=1, min_row=d_first, max_row=d_last))
    line.x_axis.number_format = "dd/mm"
    line.y_axis.number_format = "#,##0"
    line.series[0].smooth = False
    line.series[0].graphicalProperties.line.solidFill = NAVY
    line.series[0].graphicalProperties.line.width = 28575   # 2.25 pt
    line.legend = None
    _style_chart(line)
    dash.add_chart(line, f"F{d_title}")

    bar = BarChart()
    bar.type = "bar"
    bar.title = "CA par produit (TND)"
    bar.height, bar.width = 7.5, 17
    bar.add_data(Reference(dash, min_col=4, min_row=11, max_row=p_last), titles_from_data=True)
    bar.set_categories(Reference(dash, min_col=1, min_row=p_first, max_row=p_last))
    bar.y_axis.number_format = "#,##0"
    bar.series[0].graphicalProperties.solidFill = NAVY
    bar.series[0].graphicalProperties.line.solidFill = NAVY
    bar.legend = None
    _style_chart(bar)
    dash.add_chart(bar, "L3")

    # ---- Data-quality sheet ----
    qa.sheet_view.showGridLines = False
    _title(qa, "A1", "Contrôle qualité du fichier source", size=14)
    _header(qa, 3, 1, ["Étape", "Lignes", "Détail"])
    for i, (step, count, detail) in enumerate(result.log, start=4):
        qa.cell(i, 1, step).font = _font()
        qa.cell(i, 2, count).font = _font()
        qa.cell(i, 3, detail).font = _font(italic=True, color="595959")
        for cc in range(1, 4):
            qa.cell(i, cc).border = BOX
    row = len(result.log) + 6
    _title(qa, f"A{row}", "Lignes écartées (à vérifier avec le client)")
    rej = result.rejected
    rej_cols = ["order_id", "date_raw", "city", "product", "qty", "unit_price", "raison"]
    _header(qa, row + 1, 1, ["N° commande", "Date (brute)", "Ville", "Produit", "Qté", "Prix", "Raison"])
    for i, rec in enumerate(rej.reindex(columns=rej_cols).fillna("").itertuples(index=False), start=row + 2):
        for j, value in enumerate(rec, start=1):
            cell = qa.cell(i, j)
            cell.value = str(value)
            cell.data_type = "s"   # raw text from the client file is never run as a formula
            cell.font = _font()
            cell.border = BOX
    for col, width in zip("ABCDEFG", [58, 14, 48, 20, 6, 12, 45]):
        qa.column_dimensions[col].width = width

    # Printing: the dashboard fits on one landscape page, long sheets fit the page width
    _print_setup(dash, landscape=True, one_page=True)
    _print_setup(ds, landscape=False, one_page=False)
    ds.print_title_rows = "1:1"
    _print_setup(qa, landscape=True, one_page=False)

    # Excel recalculates all formulas when the file is opened
    wb.calculation = CalcProperties(fullCalcOnLoad=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Messy sales CSV -> formatted Excel dashboard")
    parser.add_argument("csv", type=Path, help="raw sales export (CSV, ';' or ',' separated)")
    parser.add_argument("-o", "--output", type=Path, help="output .xlsx (default: output/sales_report_<date>.xlsx)")
    parser.add_argument("--date", help="report date YYYY-MM-DD (default: last date in the data)")
    parser.add_argument("--generated-at", help='timestamp shown as "généré le", "YYYY-MM-DD HH:MM" (default: now)')
    args = parser.parse_args(argv)

    result = clean(load_raw(args.csv))
    report_date = date.fromisoformat(args.date) if args.date else result.data["date"].max()
    output = args.output or Path("output") / f"sales_report_{report_date:%Y-%m-%d}.xlsx"
    generated_at = datetime.strptime(args.generated_at, "%Y-%m-%d %H:%M") if args.generated_at else None
    write_workbook(result, report_date, output, generated_at)

    for step, count, _ in result.log:
        print(f"  {count:>4}  {step}")
    print(f"Report written to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
