"""WS8: e-commerce checks X01-X10 on a deliberate-error WooCommerce fixture."""
from __future__ import annotations

from sentinelseo.checks.domain_x.checks import (
    check_X01,
    check_X02,
    check_X03,
    check_X04,
    check_X05,
    check_X06,
    check_X07,
    check_X08,
    check_X09,
    check_X10,
)
from sentinelseo.checks.registry import CrawlContext
from sentinelseo.crawl.parser import parse_html


def _ctx(url: str, html: str, canonical: str | None = None,
         meta_robots: str = "") -> CrawlContext:
    row, images, _sd = parse_html(url, html)
    if canonical is not None:
        row.canonical = canonical
    row.meta_robots = meta_robots
    return CrawlContext(
        url=url, title=row.title, url_row=row, images=images,
        structured_data=row.jsonld, raw_html=html,
    )


def _product_html(script: str | None = None, body: str = "<p>Product page</p>",
                  canonical: str = "") -> str:
    return (
        "<html><head><title>Product</title>"
        + (f'<link rel="canonical" href="{canonical}">' if canonical else "")
        + (f'<script type="application/ld+json">{script}</script>' if script else "")
        + "</head><body>" + body + "</body></html>"
    )


def test_x01_incomplete_product_schema() -> None:
    script = '{"@context":"https://schema.org","@type":"Product","name":"Chair"}'
    ctx = _ctx("https://shop.test/p/1", _product_html(script=script))
    finding = check_X01(ctx)
    assert finding and finding.check_id == "X01"
    assert "offers" in finding.evidence["missing"]


def test_x02_price_and_availability_mismatch() -> None:
    script = ('{"@context":"https://schema.org","@type":"Product","name":"Chair",'
              '"image":"https://shop.test/i.jpg","sku":"1",'
              '"offers":{"price":"999","priceCurrency":"USD","availability":"https://schema.org/InStock"}}')
    html = _product_html(script=script, body="<p>Price 49 USD. Out of stock.</p>")
    finding = check_X02(_ctx("https://shop.test/p/2", html))
    assert finding and set(finding.evidence["mismatches"]) >= {"price", "availability"}
    assert finding.tier == "FLAG"


def test_x03_out_of_stock_handling() -> None:
    html = _product_html(body="<p>Sold out. Out of stock.</p>")
    ctx = _ctx("https://shop.test/p/3", html, canonical="https://shop.test/p/3")
    assert check_X03(ctx) is not None
    ctx2 = _ctx("https://shop.test/p/4", html, canonical="https://shop.test/p/4",
                meta_robots="noindex,follow")
    finding = check_X03(ctx2)
    assert finding is None or finding.evidence["keep_or_redirect"] == []


def test_x04_variation_canonical() -> None:
    html = _product_html(canonical="https://shop.test/p/5?variant=2")
    assert check_X04(_ctx("https://shop.test/p/5?variant=2", html)) is not None


def test_x05_faceted_parameters() -> None:
    assert check_X05(_ctx("https://shop.test/c?filter_color=red&filter_size=xl", _product_html())) is not None
    assert check_X05(_ctx("https://shop.test/c", _product_html())) is None


def test_x06_pagination_canonical() -> None:
    html = _product_html(canonical="https://shop.test/c")
    assert check_X06(_ctx("https://shop.test/c?page=2", html)) is not None


def test_x07_breadcrumb_consistency() -> None:
    script = ('{"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":['
              '{"@type":"ListItem","item":{"name":"Nonexistent Crumb"}}]}')
    ctx = _ctx("https://shop.test/p/6", _product_html(script=script, body="<p>Product</p>"))
    assert check_X07(ctx) is not None


def test_x08_review_markup_honesty() -> None:
    script = '{"@context":"https://schema.org","@type":"AggregateRating","ratingValue":5}'
    ctx = _ctx("https://shop.test/p/7", _product_html(script=script))
    assert check_X08(ctx) is not None


def test_x09_feed_validation() -> None:
    ctx = _ctx("https://shop.test/products.xml", "<feed><item><title>x</title></item></feed>")
    finding = check_X09(ctx)
    assert finding and "<price>" in finding.evidence["missing"]


def test_x10_woocommerce_safe_tier() -> None:
    ctx = _ctx("https://shop.test/p/8", _product_html(body='<div class="woocommerce product">x</div>'))
    finding = check_X10(ctx)
    assert finding and finding.tier == "FLAG"
    assert "title" in finding.evidence["safe_fields"]
