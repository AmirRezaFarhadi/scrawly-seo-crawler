"""Domain G per-page checks: G01, G03, G04, G05, G06 (G02 is site-level)."""
from sentinelseo.checks.domain_g.checks import (
    check_G01,
    check_G03,
    check_G04,
    check_G05,
    check_G06,
)
from sentinelseo.checks.registry import CrawlContext

URL = "https://example.com/page"


def _ctx(html: str, **kw) -> CrawlContext:
    return CrawlContext(url=URL, raw_html=html, **kw)


# --- G01 broken outbound links ------------------------------------------------
def test_G01_positive() -> None:
    html = '<a href="https://dead.example/x">Dead</a><a href="https://ok.example/">OK</a>'
    ctx = _ctx(html, external_status={"https://dead.example/x": 404, "https://ok.example/": 200})
    res = check_G01(ctx)
    assert res is not None and res.check_id == "G01"
    assert res.evidence["count"] == 1
    assert res.evidence["broken_outbound"][0]["url"] == "https://dead.example/x"


def test_G01_negative() -> None:
    html = '<a href="https://ok.example/">OK</a>'
    ctx = _ctx(html, external_status={"https://ok.example/": 200})
    assert check_G01(ctx) is None


def test_G01_edge_unreachable_and_internal() -> None:
    html = '<a href="https://slow.example/">Slow</a><a href="/internal-404">Internal</a>'
    ctx = _ctx(html, external_status={"https://slow.example/": 0, "https://example.com/internal-404": 404})
    res = check_G01(ctx)
    assert res is not None
    assert res.evidence["count"] == 1  # internal links are not outbound
    # Without a status map nothing can be verified.
    assert check_G01(_ctx(html)) is None


# --- G03 insecure HTTP links --------------------------------------------------
def test_G03_positive() -> None:
    html = '<a href="http://plain.example/page">Plain</a>'
    res = check_G03(_ctx(html))
    assert res is not None and res.check_id == "G03"
    assert res.evidence["insecure_links"][0]["url"] == "http://plain.example/page"


def test_G03_negative() -> None:
    html = '<a href="https://secure.example/page">Secure</a><a href="/local">Local</a>'
    assert check_G03(_ctx(html)) is None


def test_G03_edge_mixed_content_internal_link() -> None:
    html = '<a href="http://example.com/other">Internal over HTTP on HTTPS page</a>'
    res = check_G03(_ctx(html))
    assert res is not None
    assert res.evidence["insecure_links"][0]["scope"] == "internal-mixed-content"
    # On an HTTP page an internal http link is not mixed content.
    ctx = CrawlContext(url="http://example.com/page", raw_html=html)
    assert check_G03(ctx) is None


# --- G04 sponsored / UGC rel ------------------------------------------------
def test_G04_positive() -> None:
    html = '<a href="https://shop.example/item?aff_id=42">Buy</a>'
    res = check_G04(_ctx(html))
    assert res is not None and res.check_id == "G04"
    assert res.evidence["count"] == 1


def test_G04_negative() -> None:
    html = (
        '<a href="https://shop.example/item?aff_id=42" rel="sponsored">Buy</a>'
        '<a href="https://example.org/docs">Docs</a>'
    )
    assert check_G04(_ctx(html)) is None


def test_G04_edge_nofollow_and_utm() -> None:
    html = '<a href="https://shop.example/item?aff_id=42" rel="nofollow">Buy</a>'
    assert check_G04(_ctx(html)) is None
    html2 = '<a href="https://partner.example/landing?utm_source=affiliate">Partner</a>'
    assert check_G04(_ctx(html2)) is not None


# --- G05 spam / malware blocklist -------------------------------------------
def test_G05_positive() -> None:
    html = '<a href="https://bad.example/x">Bad</a><a href="https://good.example/">Good</a>'
    ctx = _ctx(html, spam_domains={"bad.example"})
    res = check_G05(ctx)
    assert res is not None and res.check_id == "G05"
    assert res.evidence["count"] == 1


def test_G05_negative() -> None:
    html = '<a href="https://good.example/">Good</a>'
    assert check_G05(_ctx(html, spam_domains={"bad.example"})) is None


def test_G05_edge_subdomain_and_disabled() -> None:
    html = '<a href="https://cdn.bad.example/x">Bad CDN</a>'
    assert check_G05(_ctx(html, spam_domains={"bad.example"})) is not None
    # Without a configured blocklist the optional check stays silent.
    assert check_G05(_ctx(html)) is None


# --- G06 target=_blank without noopener -------------------------------------
def test_G06_positive() -> None:
    html = '<a href="https://other.example/" target="_blank">Other</a>'
    res = check_G06(_ctx(html))
    assert res is not None and res.check_id == "G06"
    assert res.evidence["count"] == 1


def test_G06_negative() -> None:
    html = '<a href="https://other.example/" target="_blank" rel="noopener">Other</a>'
    assert check_G06(_ctx(html)) is None


def test_G06_edge_noreferrer_and_self() -> None:
    assert check_G06(_ctx('<a href="https://other.example/" target="_blank" rel="noreferrer">x</a>')) is None
    assert check_G06(_ctx('<a href="https://other.example/" target="_self">x</a>')) is None
