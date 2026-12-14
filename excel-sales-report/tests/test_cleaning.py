from datetime import date
from pathlib import Path

import pandas as pd

from sales_report import clean, load_raw, normalise_header, parse_date, parse_price, tidy_city

ROOT = Path(__file__).resolve().parent.parent


def test_parse_price_tunisian_formats():
    assert parse_price("35,000 DT") == 35.0
    assert parse_price("89.900 TND") == 89.9
    assert parse_price("1 299,900") == 1299.9
    assert parse_price("1.299.900") == 1299.9
    assert parse_price("22.5") == 22.5
    assert parse_price("") is None
    assert parse_price("gratuit") is None


def test_parse_date_mixed_formats_day_first():
    for text in ("2026-12-03", "03/12/2026", "03-12-2026", "2026/12/03", "03/12/2026 16:49"):
        assert parse_date(text) == date(2026, 12, 3)
    assert parse_date("date inconnue") is None


def test_headers_and_cities():
    assert normalise_header("N° Commande ") == "n commande"
    assert normalise_header("Qté") == "qte"
    assert tidy_city("  TUNIS ") == "Tunis"
    assert tidy_city("Soussa") == "Sousse"


def test_sample_file_cleaning():
    result = clean(load_raw(ROOT / "data" / "sales_raw.csv"))
    df = result.data
    assert df["order_id"].is_unique
    assert (df["qty"] > 0).all()
    assert df["unit_price"].notna().all()
    assert set(df["city"]) == {"Tunis", "Sfax", "Sousse", "Gafsa", "Nabeul", "Bizerte", "Monastir"}
    assert len(df) == 216
    assert len(result.rejected) == 13


def test_comma_separated_file(tmp_path):
    csv = tmp_path / "simple.csv"
    pd.DataFrame({"Order ID": ["A1"], "Date": ["2026-12-01"], "City": ["sfax"], "Product": ["Mug personnalisé"],
                  "Qty": ["2"], "Price": ["18,000"]}).to_csv(csv, index=False)
    df = clean(load_raw(csv)).data
    assert df.iloc[0]["city"] == "Sfax" and df.iloc[0]["unit_price"] == 18.0 and df.iloc[0]["category"] == "Maison"
