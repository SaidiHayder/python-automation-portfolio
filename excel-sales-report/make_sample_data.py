"""Generates data/sales_raw.csv: a deliberately messy sales export.

It imitates what small shops really send: a French-locale Excel export with
";" separators, mixed date formats, prices written as "35,000 DT", city names
typed in different ways, duplicate rows, blank lines and a TOTAL row at the end.
Run it once; the generated file is already included in the repo.
"""
from __future__ import annotations

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)

PRODUCTS = {  # name: (category, unit price TND)
    "T-shirt basique": ("Vêtements", 35.000),
    "Sweat à capuche": ("Vêtements", 89.900),
    "Casquette": ("Accessoires", 22.500),
    "Mug personnalisé": ("Maison", 18.000),
    "Tote bag": ("Accessoires", 15.500),
    "Coussin imprimé": ("Maison", 29.900),
}
CITIES = ["Tunis", "Sfax", "Sousse", "Gafsa", "Nabeul", "Bizerte", "Monastir"]
CITY_TYPOS = {
    "Tunis": ["tunis", " Tunis", "TUNIS", "Tunis "],
    "Sfax": ["sfax", "SFAX", "Sfax "],
    "Sousse": ["sousse", "Soussa"],
    "Gafsa": ["gafsa", "GAFSA"],
    "Nabeul": ["nabeul"],
    "Bizerte": ["Binzart", "bizerte"],
    "Monastir": ["monastir"],
}
DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d/%m/%Y %H:%M"]


def messy_price(price: float) -> str:
    style = random.random()
    if style < 0.35:
        return f"{price:.3f}".replace(".", ",") + " DT"   # 35,000 DT
    if style < 0.60:
        return f"{price:.3f} TND"                         # 35.000 TND
    if style < 0.80:
        return f"{price:.3f}".replace(".", ",")           # 35,000
    return f"{price:g}"                                   # 35 or 89.9


def messy_city(city: str) -> str:
    return random.choice(CITY_TYPOS[city]) if random.random() < 0.35 else city


def messy_product(name: str) -> str:
    r = random.random()
    if r < 0.15:
        return name.upper()
    if r < 0.30:
        return f"  {name.lower()} "
    return name


def main() -> None:
    start = datetime(2026, 12, 1, 9, 0)
    rows = []
    order_no = 5001
    for day in range(10):
        for _ in range(random.randint(14, 28)):
            ts = start + timedelta(days=day, minutes=random.randint(0, 11 * 60))
            product = random.choices(list(PRODUCTS), weights=[30, 12, 18, 14, 16, 10])[0]
            city = random.choices(CITIES, weights=[35, 18, 14, 8, 10, 8, 7])[0]
            qty = random.choices([1, 2, 3, 4, 5], weights=[50, 25, 12, 8, 5])[0]
            rows.append([
                f"CMD-{order_no}",
                ts.strftime(random.choice(DATE_FORMATS)),
                messy_city(city),
                messy_product(product),
                f" {qty} " if random.random() < 0.1 else str(qty),
                messy_price(PRODUCTS[product][1]),
                random.choice(["Livraison", "Retrait", "livraison"]),
            ])
            order_no += 1

    # Problems a real export would have
    for i in random.sample(range(len(rows)), 6):        # missing unit price
        rows[i][5] = ""
    for i in random.sample(range(len(rows)), 3):        # missing quantity
        rows[i][4] = ""
    rows[17][4] = "-1"                                  # a return typed as a negative sale
    rows[40][1] = "date inconnue"                       # unreadable date
    duplicates = [list(rows[i]) for i in random.sample(range(len(rows)), 8)]
    for dup in duplicates:                              # same order exported twice
        rows.insert(random.randint(0, len(rows)), dup)
    rows.insert(60, [""] * 7)                           # blank lines
    rows.insert(130, [""] * 7)

    header = ["N° Commande ", "DATE", "ville client", "Produit", "Qté", "Prix unitaire", "mode"]
    out = Path(__file__).parent / "data" / "sales_raw.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(header)
        writer.writerows(rows)
        writer.writerow(["TOTAL", "", "", "", "", "", ""])
    print(f"Wrote {out} ({len(rows)} rows + header + total line)")


if __name__ == "__main__":
    main()
