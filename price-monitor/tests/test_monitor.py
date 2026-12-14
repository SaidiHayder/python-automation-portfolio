import json
from pathlib import Path

from monitor import LocalPages, compare, load_config, parse_page, parse_price, run_check, take_snapshot

ROOT = Path(__file__).resolve().parent.parent


def test_parse_price():
    assert parse_price("649,000 DT") == 649.0
    assert parse_price("1 299,900 TND") == 1299.9
    assert parse_price("1.299.900 DT") == 1299.9
    assert parse_price("Prix sur demande") is None


def test_parse_page_both_layouts():
    _, sites = load_config(ROOT / "config")
    html = (ROOT / "sample_pages/day2/electro-phone-x5.html").read_text(encoding="utf-8")
    data = parse_page(html, sites["electro-demo"])
    assert data == {"name": "Smartphone X5 128 Go", "price": 599.0, "old_price": 649.0, "in_stock": True}
    html = (ROOT / "sample_pages/day1/mode-running-shoes.html").read_text(encoding="utf-8")
    assert parse_page(html, sites["mode-demo"])["in_stock"] is False


def test_two_day_changes(tmp_path):
    history = tmp_path / "history.csv"
    run_check(LocalPages(ROOT / "sample_pages/day1"), history, tmp_path, ROOT / "config", "2026-12-09 09:00")
    changes = run_check(LocalPages(ROOT / "sample_pages/day2"), history, tmp_path, ROOT / "config", "2026-12-10 09:00")
    kinds = {(c.product_id, c.kind) for c in changes}
    assert kinds == {
        ("phone-x5", "price_drop"), ("usb-64", "price_increase"), ("printer-ij200", "out_of_stock"),
        ("leather-jacket", "price_drop"), ("running-shoes", "back_in_stock"), ("handbag", "parse_error"),
    }
    assert (tmp_path / "price_changes.csv").exists() and (tmp_path / "price_report.xlsx").exists()


def test_parse_error_keeps_last_good_price(tmp_path):
    history = tmp_path / "history.csv"
    for day in ("day1", "day2", "day2"):
        changes = run_check(LocalPages(ROOT / "sample_pages" / day), history, tmp_path, ROOT / "config", day)
    handbag = [c for c in changes if c.product_id == "handbag"][0]
    assert handbag.kind == "parse_error" and handbag.previous_price == 145.5
