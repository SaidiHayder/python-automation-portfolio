"""Generates the fake shop pages in sample_pages/day1 and sample_pages/day2.

Two imaginary shops with different HTML layouts, so the demo shows how one
config file per site handles different markup. Day 2 contains a price drop,
a price increase, a promo, a product going out of stock, one coming back,
an unchanged price and one page whose layout changed (parser must report it).
"""
from pathlib import Path

ROOT = Path(__file__).parent / "sample_pages"

ELECTRO = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>{name} | ElectroDemo</title></head>
<body>
  <header><a href="/">ElectroDemo.tn</a></header>
  <main class="product-page">
    <h1 class="product-title">{name}</h1>
    <div class="price-box">
      {old}<span class="price-current">{price}</span>
    </div>
    <p class="stock-status">{stock}</p>
    <ul class="specs"><li>Garantie 1 an</li><li>Livraison 48h</li></ul>
  </main>
</body></html>
"""

MODE = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>{name} - ModeDemo</title></head>
<body>
  <div id="product" data-sku="{sku}">
    <div class="info">
      <h2 itemprop="name">{name}</h2>
      {price_block}
      <div class="availability {avail_class}">{avail}</div>
    </div>
  </div>
</body></html>
"""


def electro(name, price, stock="En stock", old=None):
    old_html = f'<span class="price-old">{old}</span> ' if old else ""
    return ELECTRO.format(name=name, price=price, stock=stock, old=old_html)


def mode(sku, name, price, available=True, old=None, broken=False):
    if broken:   # the shop redesigned the page: price is now in an unknown element
        block = f'<div class="new-pricing-widget">{price}</div>'
    else:
        old_html = f'<del class="was">{old}</del>' if old else ""
        block = f'<p class="product-price">{old_html}<ins class="now">{price}</ins></p>'
    return MODE.format(sku=sku, name=name, price_block=block,
                       avail="Disponible" if available else "Épuisé",
                       avail_class="in" if available else "out")


DAY1 = {
    "electro-phone-x5.html": electro("Smartphone X5 128 Go", "649,000 DT"),
    "electro-earbuds-bt20.html": electro("Écouteurs sans fil BT-20", "89,900 DT"),
    "electro-usb-64.html": electro("Clé USB 64 Go", "25,500 DT"),
    "electro-printer-ij200.html": electro("Imprimante jet d'encre IJ-200", "329,000 DT"),
    "mode-leather-jacket.html": mode("VC-01", "Veste en cuir", "459,000 TND"),
    "mode-running-shoes.html": mode("BR-42", "Baskets running", "189,000 TND", available=False),
    "mode-handbag.html": mode("SM-07", "Sac à main", "145,500 TND"),
}

DAY2 = {
    "electro-phone-x5.html": electro("Smartphone X5 128 Go", "599,000 DT", old="649,000 DT"),
    "electro-earbuds-bt20.html": electro("Écouteurs sans fil BT-20", "89,900 DT"),
    "electro-usb-64.html": electro("Clé USB 64 Go", "27,900 DT"),
    "electro-printer-ij200.html": electro("Imprimante jet d'encre IJ-200", "329,000 DT", stock="Rupture de stock"),
    "mode-leather-jacket.html": mode("VC-01", "Veste en cuir", "389,000 TND", old="459,000 TND"),
    "mode-running-shoes.html": mode("BR-42", "Baskets running", "189,000 TND", available=True),
    "mode-handbag.html": mode("SM-07", "Sac à main", "149,000 TND", broken=True),
}

if __name__ == "__main__":
    for day, pages in (("day1", DAY1), ("day2", DAY2)):
        folder = ROOT / day
        folder.mkdir(parents=True, exist_ok=True)
        for filename, html in pages.items():
            (folder / filename).write_text(html, encoding="utf-8")
    print(f"Wrote {len(DAY1) + len(DAY2)} pages to {ROOT}")
