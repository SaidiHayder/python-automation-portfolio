"""E-commerce price monitor.

Reads product pages, extracts name / price / old price / stock with per-site
CSS selectors, compares with the last saved check and exports what changed.

    python monitor.py demo                              # two-day demo on the bundled pages
    python monitor.py check --pages sample_pages/day1   # one check on local HTML files
    python monitor.py check --live                      # one check on the real URLs in config/

Outputs: output/price_changes.csv, output/price_report.xlsx and the running
history in the history CSV (one row per product per check).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import time
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
from urllib import robotparser
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.workbook.properties import CalcProperties

ROOT = Path(__file__).resolve().parent
TND = '#,##0.000'


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------
@dataclass
class Snapshot:
    checked_at: str
    product_id: str
    site: str
    name: str = ""
    price: float | None = None
    old_price: float | None = None
    in_stock: bool | None = None
    status: str = "ok"            # ok | parse_error | fetch_error
    error: str = ""
    url: str = ""


@dataclass
class Change:
    product_id: str
    name: str
    site: str
    kind: str                     # price_drop | price_increase | out_of_stock | back_in_stock | new_product | parse_error
    previous_price: float | None
    new_price: float | None
    checked_at: str
    detail: str = ""
    url: str = ""


KIND_LABELS = {
    "price_drop": "Price drop",
    "price_increase": "Price increase",
    "out_of_stock": "Out of stock",
    "back_in_stock": "Back in stock",
    "new_product": "First check",
    "parse_error": "Page could not be read",
}
# The Excel report is in French, like the sales report; the console stays in English.
KIND_LABELS_FR = {
    "price_drop": "Baisse de prix",
    "price_increase": "Hausse de prix",
    "out_of_stock": "Rupture de stock",
    "back_in_stock": "De retour en stock",
    "new_product": "Premier relevé",
    "parse_error": "Page illisible",
}
STATUS_FR = {"ok": "OK", "parse_error": "Erreur de lecture", "fetch_error": "Erreur de téléchargement"}
HISTORY_HEADERS_FR = {
    "checked_at": "Relevé le", "product_id": "Réf. produit", "site": "Boutique", "name": "Produit",
    "price": "Prix (TND)", "old_price": "Ancien prix (TND)", "in_stock": "En stock", "status": "Statut",
    "error": "Erreur", "url": "URL",
}


def _detail_fr(text: str) -> str:
    """French wording of the detail messages produced by this script."""
    if not text:
        return ""
    if text == "promo shown on page":
        return "promo affichée sur la page"
    if text == "blocked by the site's robots.txt":
        return "bloqué par le robots.txt du site"
    m = re.match(r"price not found with selector '(.*)' \(page layout changed\?\)$", text)
    if m:
        return f"prix introuvable avec le sélecteur '{m.group(1)}' (mise en page modifiée ?)"
    return text


def _print_setup(ws) -> None:
    """A4 landscape, scaled to the page width."""
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = "1:1"
    ws.page_margins.left = ws.page_margins.right = 0.4


KIND_COLORS = {
    "price_drop": "E2EFDA", "price_increase": "FCE4D6", "out_of_stock": "FFF2CC",
    "back_in_stock": "DDEBF7", "parse_error": "EDEDED", "new_product": "FFFFFF",
}


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------
def parse_price(text: str | None) -> float | None:
    """'649,000 DT', '1 299,900 TND', '89.9' -> 649.0, 1299.9, 89.9 (TND has 3 decimals)."""
    if not text:
        return None
    cleaned = re.sub(r"(?i)tnd|dt|د\.ت|[^\d.,]", "", text).replace(",", ".")
    if cleaned.count(".") > 1:
        whole, dec = cleaned.rsplit(".", 1)
        cleaned = whole.replace(".", "") + "." + dec
    try:
        return round(float(cleaned), 3)
    except ValueError:
        return None


def parse_page(html: str, selectors: dict) -> dict:
    """Extracts the fields with the site's CSS selectors. Raises ValueError if the price is missing."""
    soup = BeautifulSoup(html, "html.parser")

    def text(key: str) -> str | None:
        node = soup.select_one(selectors[key]) if selectors.get(key) else None
        return node.get_text(" ", strip=True) if node else None

    price = parse_price(text("price"))
    if price is None:
        raise ValueError(f"price not found with selector '{selectors.get('price')}' (page layout changed?)")
    stock_text = (text("stock") or "").lower()
    out_words = selectors.get("out_of_stock_words", [])
    return {
        "name": text("title") or "",
        "price": price,
        "old_price": parse_price(text("old_price")),
        "in_stock": not any(word in stock_text for word in out_words),
    }


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------
class LocalPages:
    """Reads saved HTML files: used for the demo and for testing selectors."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def get(self, product: dict) -> str:
        return (self.folder / product["page"]).read_text(encoding="utf-8")


class HttpPages:
    """Downloads live pages politely: robots.txt respected, delay between requests."""

    def __init__(self, delay_seconds: float = 3.0, timeout: int = 20):
        import requests  # only needed in live mode

        self.session = requests.Session()
        self.session.headers["User-Agent"] = "Mozilla/5.0 (compatible; PriceMonitor/1.0)"
        self.delay = delay_seconds
        self.timeout = timeout
        self._robots: dict[str, robotparser.RobotFileParser] = {}
        self._last = 0.0

    def _allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self._robots:
            rp = robotparser.RobotFileParser(base + "/robots.txt")
            try:
                rp.read()
            except Exception:
                rp = None
            self._robots[base] = rp
        rp = self._robots[base]
        return rp is None or rp.can_fetch(self.session.headers["User-Agent"], url)

    def get(self, product: dict) -> str:
        url = product["url"]
        if not self._allowed(url):
            raise PermissionError("blocked by the site's robots.txt")
        wait = self.delay - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        response = self.session.get(url, timeout=self.timeout)
        self._last = time.monotonic()
        response.raise_for_status()
        return response.text


def take_snapshot(products: list[dict], sites: dict, source, checked_at: str) -> list[Snapshot]:
    snapshots = []
    for product in products:
        snap = Snapshot(checked_at, product["id"], product["site"], url=product.get("url", ""))
        try:
            html = source.get(product)
        except Exception as exc:
            snap.status, snap.error = "fetch_error", str(exc)
        else:
            try:
                for key, value in parse_page(html, sites[product["site"]]).items():
                    setattr(snap, key, value)
            except ValueError as exc:
                snap.status, snap.error = "parse_error", str(exc)
        snapshots.append(snap)
    return snapshots


# ---------------------------------------------------------------------------
# History and comparison
# ---------------------------------------------------------------------------
HISTORY_FIELDS = [f.name for f in fields(Snapshot)]


def load_last_snapshot(history_path: Path) -> dict[str, Snapshot]:
    """Last successful reading of each product."""
    last: dict[str, Snapshot] = {}
    if not history_path.exists():
        return last
    with history_path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row["status"] != "ok":
                continue
            last[row["product_id"]] = Snapshot(
                checked_at=row["checked_at"], product_id=row["product_id"], site=row["site"],
                name=row["name"], price=float(row["price"]),
                old_price=float(row["old_price"]) if row["old_price"] else None,
                in_stock=row["in_stock"] == "True", url=row["url"],
            )
    return last


def append_history(history_path: Path, snapshots: list[Snapshot]) -> None:
    new_file = not history_path.exists()
    history_path.parent.mkdir(parents=True, exist_ok=True)
    with history_path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=HISTORY_FIELDS)
        if new_file:
            writer.writeheader()
        for snap in snapshots:
            row = asdict(snap)
            writer.writerow({k: ("" if v is None else v) for k, v in row.items()})


def compare(previous: dict[str, Snapshot], current: list[Snapshot]) -> list[Change]:
    changes = []
    for snap in current:
        before = previous.get(snap.product_id)
        name = snap.name or (before.name if before else snap.product_id)
        base = dict(product_id=snap.product_id, name=name, site=snap.site,
                    checked_at=snap.checked_at, url=snap.url)
        if snap.status != "ok":
            changes.append(Change(kind="parse_error", previous_price=before.price if before else None,
                                  new_price=None, detail=snap.error, **base))
            continue
        if before is None:
            changes.append(Change(kind="new_product", previous_price=None, new_price=snap.price, **base))
            continue
        if snap.price < before.price:
            detail = "promo shown on page" if snap.old_price else ""
            changes.append(Change(kind="price_drop", previous_price=before.price, new_price=snap.price,
                                  detail=detail, **base))
        elif snap.price > before.price:
            changes.append(Change(kind="price_increase", previous_price=before.price, new_price=snap.price, **base))
        if before.in_stock and not snap.in_stock:
            changes.append(Change(kind="out_of_stock", previous_price=before.price, new_price=snap.price, **base))
        elif not before.in_stock and snap.in_stock:
            changes.append(Change(kind="back_in_stock", previous_price=before.price, new_price=snap.price, **base))
    return changes


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------
def export_csv(changes: list[Change], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as fh:   # utf-8-sig: opens cleanly in Excel
        writer = csv.DictWriter(fh, fieldnames=[f.name for f in fields(Change)])
        writer.writeheader()
        for change in changes:
            writer.writerow({k: ("" if v is None else v) for k, v in asdict(change).items()})


def _header(ws, labels: list[str]) -> None:
    ws.append(labels)
    for cell in ws[1]:
        cell.font = Font(name="Arial", bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3864")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"


def _text(cell, value) -> None:
    """Text taken from web pages is stored as text, never as a formula."""
    cell.value = "" if value is None else str(value)
    cell.data_type = "s"


def export_excel(changes: list[Change], latest: list[Snapshot], history_path: Path, path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Changements"
    _header(ws, ["Relevé le", "Produit", "Boutique", "Changement", "Ancien prix (TND)",
                 "Nouveau prix (TND)", "Écart (TND)", "Écart %", "Détail", "URL"])
    shown = [c for c in changes if c.kind != "new_product"]
    for r, ch in enumerate(shown, start=2):
        _text(ws.cell(r, 1), ch.checked_at)
        _text(ws.cell(r, 2), ch.name)
        _text(ws.cell(r, 3), ch.site)
        ws.cell(r, 4, KIND_LABELS_FR[ch.kind])
        ws.cell(r, 5, ch.previous_price).number_format = TND
        ws.cell(r, 6, ch.new_price).number_format = TND
        ws.cell(r, 7, f'=IF(AND(ISNUMBER(E{r}),ISNUMBER(F{r})),F{r}-E{r},"")').number_format = '+#,##0.000;-#,##0.000;0.000'
        ws.cell(r, 8, f'=IF(AND(ISNUMBER(E{r}),ISNUMBER(F{r}),E{r}<>0),F{r}/E{r}-1,"")').number_format = '+0.0%;-0.0%;0.0%'
        _text(ws.cell(r, 9), _detail_fr(ch.detail))
        ws.cell(r, 9).alignment = Alignment(wrap_text=True, vertical="top")   # long messages wrap, never cut
        _text(ws.cell(r, 10), ch.url)
        fill = PatternFill("solid", fgColor=KIND_COLORS[ch.kind])
        for c in range(1, 11):
            ws.cell(r, c).fill = fill
            ws.cell(r, c).font = Font(name="Arial")
        for c in (1, 2, 3, 4, 5, 6, 7, 8, 10):
            ws.cell(r, c).alignment = Alignment(vertical="top")
        if len(ws.cell(r, 9).value) > 45:   # openpyxl can't autofit: give long details a second line
            ws.row_dimensions[r].height = 30
    if not shown:
        ws.append(["", "Aucun changement depuis le dernier relevé"])
    for col, width in zip("ABCDEFGHIJ", [17, 28, 13, 20, 13, 13, 13, 12, 45, 40]):
        ws.column_dimensions[col].width = width

    latest_ws = wb.create_sheet("Derniers prix")
    _header(latest_ws, ["Produit", "Boutique", "Prix (TND)", "Ancien prix affiché (TND)", "En stock", "Statut", "Relevé le"])
    for r, s in enumerate(latest, start=2):
        _text(latest_ws.cell(r, 1), s.name or s.product_id)
        _text(latest_ws.cell(r, 2), s.site)
        latest_ws.cell(r, 3, s.price).number_format = TND
        latest_ws.cell(r, 4, s.old_price).number_format = TND
        latest_ws.cell(r, 5, "" if s.in_stock is None else ("Oui" if s.in_stock else "Non"))
        latest_ws.cell(r, 6, STATUS_FR.get(s.status, s.status))
        _text(latest_ws.cell(r, 7), s.checked_at)
        for c in range(1, 8):
            latest_ws.cell(r, c).font = Font(name="Arial")
    for col, width in zip("ABCDEFG", [28, 13, 12, 14, 9, 12, 17]):
        latest_ws.column_dimensions[col].width = width

    hist_ws = wb.create_sheet("Historique")
    _header(hist_ws, [HISTORY_HEADERS_FR.get(f, f) for f in HISTORY_FIELDS])
    with history_path.open(encoding="utf-8") as fh:
        for r, row in enumerate(csv.DictReader(fh), start=2):
            for c, key in enumerate(HISTORY_FIELDS, start=1):
                value = row[key]
                cell = hist_ws.cell(r, c)
                if key in ("price", "old_price") and value:
                    cell.value = float(value)
                    cell.number_format = TND
                elif key == "in_stock":
                    _text(cell, {"True": "Oui", "False": "Non"}.get(value, value))
                elif key == "status":
                    _text(cell, STATUS_FR.get(value, value))
                elif key == "error":
                    _text(cell, _detail_fr(value))
                else:
                    _text(cell, value)
                cell.font = Font(name="Arial")
    for i, width in enumerate([17, 15, 13, 28, 11, 11, 9, 11, 40, 38], start=1):
        hist_ws.column_dimensions[hist_ws.cell(1, i).column_letter].width = width

    for sheet in (ws, latest_ws, hist_ws):
        _print_setup(sheet)

    wb.calculation = CalcProperties(fullCalcOnLoad=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------
def load_config(config_dir: Path) -> tuple[list[dict], dict]:
    products = json.loads((config_dir / "products.json").read_text(encoding="utf-8"))
    sites = json.loads((config_dir / "sites.json").read_text(encoding="utf-8"))
    return products, sites


def run_check(source, history: Path, out_dir: Path, config_dir: Path, checked_at: str | None = None) -> list[Change]:
    products, sites = load_config(config_dir)
    checked_at = checked_at or datetime.now().strftime("%Y-%m-%d %H:%M")
    previous = load_last_snapshot(history)
    current = take_snapshot(products, sites, source, checked_at)
    changes = compare(previous, current)
    append_history(history, current)
    export_csv([c for c in changes if c.kind != "new_product"], out_dir / "price_changes.csv")
    export_excel(changes, current, history, out_dir / "price_report.xlsx")
    return changes


def print_changes(changes: list[Change]) -> None:
    for c in changes:
        if c.kind == "new_product":
            print(f"  First check     {c.name:<30} {c.new_price:>9.3f} TND")
        elif c.kind == "parse_error":
            print(f"  Read error      {c.name:<30} {c.detail}")
        else:
            prices = f"{c.previous_price:.3f} -> {c.new_price:.3f} TND"
            print(f"  {KIND_LABELS[c.kind]:<15} {c.name:<30} {prices}  {c.detail}".rstrip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="E-commerce price monitor")
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("demo", help="run day 1 then day 2 on the bundled sample pages")
    check = sub.add_parser("check", help="one check, compared with the saved history")
    where = check.add_mutually_exclusive_group(required=True)
    where.add_argument("--pages", type=Path, help="folder of saved HTML pages")
    where.add_argument("--live", action="store_true", help="download the URLs in config/products.json")
    check.add_argument("--history", type=Path, default=ROOT / "data" / "price_history.csv")
    check.add_argument("--out", type=Path, default=ROOT / "output")
    check.add_argument("--delay", type=float, default=3.0, help="seconds between live requests")
    args = parser.parse_args(argv)
    config_dir = ROOT / "config"

    if args.mode == "demo":
        out = ROOT / "output"
        history = out / "demo_price_history.csv"
        history.unlink(missing_ok=True)
        for day, stamp in (("day1", "2026-12-09 09:00"), ("day2", "2026-12-10 09:00")):
            print(f"\n=== Check of {stamp} ({day}) ===")
            changes = run_check(LocalPages(ROOT / "sample_pages" / day), history, out, config_dir, stamp)
            print_changes(changes)
        print("\nSaved: output/price_changes.csv, output/price_report.xlsx, output/demo_price_history.csv")
        return 0

    source = LocalPages(args.pages) if args.pages else HttpPages(delay_seconds=args.delay)
    changes = run_check(source, args.history, args.out, config_dir)
    print_changes(changes)
    print(f"Saved: {args.out / 'price_changes.csv'}, {args.out / 'price_report.xlsx'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
