"""Domain H per-page checks: H01-H10 (H11 is site-level)."""
from types import SimpleNamespace

from sentinelseo.checks.domain_h.checks import (
    check_H01,
    check_H02,
    check_H03,
    check_H04,
    check_H05,
    check_H06,
    check_H07,
    check_H08,
    check_H09,
    check_H10,
)
from sentinelseo.checks.registry import CrawlContext

URL = "https://example.com/page"


def _ctx(html: str, **kw) -> CrawlContext:
    return CrawlContext(url=URL, raw_html=html, **kw)


def _ref(**kw) -> SimpleNamespace:
    base: dict[str, object] = {
        "src": "https://example.com/a.jpg", "alt": "A", "bytes": None, "natural_w": None,
        "natural_h": None, "rendered_w": None, "rendered_h": None, "loading": None,
        "is_background": False, "srcset": None, "status": None, "content_type": None,
    }
    base.update(kw)
    return SimpleNamespace(**base)


# --- H01 missing alt ---------------------------------------------------------
def test_H01_positive() -> None:
    res = check_H01(_ctx('<img src="/a.jpg">'))
    assert res is not None and res.check_id == "H01"
    assert res.evidence["count"] == 1


def test_H01_negative() -> None:
    assert check_H01(_ctx('<img src="/a.jpg" alt="A cat on a mat">')) is None
    assert check_H01(_ctx('<img src="/a.jpg" alt="">')) is None


def test_H01_edge_decorative_and_pixel() -> None:
    assert check_H01(_ctx('<img src="/a.jpg" role="presentation">')) is None
    assert check_H01(_ctx('<img src="/a.jpg" aria-hidden="true">')) is None
    assert check_H01(_ctx('<img src="/pixel.gif" width="1" height="1">')) is None


# --- H02 decorative missing empty alt ---------------------------------------
def test_H02_positive() -> None:
    res = check_H02(_ctx('<img src="/a.jpg" role="presentation">'))
    assert res is not None and res.check_id == "H02"


def test_H02_negative() -> None:
    assert check_H02(_ctx('<img src="/a.jpg" role="presentation" alt="">')) is None
    assert check_H02(_ctx('<img src="/a.jpg" alt="Meaningful">')) is None


def test_H02_edge_aria_hidden() -> None:
    assert check_H02(_ctx('<img src="/a.jpg" aria-hidden="true">')) is not None
    assert check_H02(_ctx('<img src="/a.jpg" aria-hidden="true" alt="">')) is None


# --- H03 alt too long / stuffed ---------------------------------------------
def test_H03_positive() -> None:
    long_alt = "A " + "very " * 30 + "long description"
    res = check_H03(_ctx(f'<img src="/a.jpg" alt="{long_alt}">'))
    assert res is not None and res.check_id == "H03"
    assert res.evidence["stuffed_alt"][0]["reason"] == "too_long"


def test_H03_negative() -> None:
    assert check_H03(_ctx('<img src="/a.jpg" alt="A red bicycle leaning on a wall">')) is None


def test_H03_edge_stuffing_variants() -> None:
    stuffed = '<img src="/a.jpg" alt="seo services seo services seo services">'
    res = check_H03(_ctx(stuffed))
    assert res is not None and res.evidence["stuffed_alt"][0]["reason"] == "repeated_keyword"
    filename = check_H03(_ctx('<img src="/a.jpg" alt="hero-image-2024.jpg">'))
    assert filename is not None and filename.evidence["stuffed_alt"][0]["reason"] == "filename"
    assert check_H03(_ctx('<img src="/a.jpg" alt="">')) is None


# --- H04 heavy images --------------------------------------------------------
def test_H04_positive() -> None:
    ctx = _ctx('<img src="https://example.com/a.jpg" alt="x">',
               images=[_ref(bytes=250 * 1024)])
    res = check_H04(ctx)
    assert res is not None and res.check_id == "H04"
    assert res.evidence["heavy_images"][0]["kb"] == 250.0


def test_H04_negative() -> None:
    ctx = _ctx('<img src="https://example.com/a.jpg" alt="x">',
               images=[_ref(bytes=40 * 1024)])
    assert check_H04(ctx) is None


def test_H04_edge_unknown_size() -> None:
    ctx = _ctx('<img src="https://example.com/a.jpg" alt="x">', images=[_ref(bytes=None)])
    assert check_H04(ctx) is None


# --- H05 missing width/height -----------------------------------------------
def test_H05_positive() -> None:
    res = check_H05(_ctx('<img src="/a.jpg" alt="x" width="100">'))
    assert res is not None and res.check_id == "H05"


def test_H05_negative() -> None:
    assert check_H05(_ctx('<img src="/a.jpg" alt="x" width="100" height="50">')) is None


def test_H05_edge_tracking_pixel() -> None:
    assert check_H05(_ctx('<img src="/pixel.gif" width="1" height="1">')) is None


# --- H06 broken image src ----------------------------------------------------
def test_H06_positive() -> None:
    ctx = _ctx('<img src="https://example.com/a.jpg" alt="x">',
               images=[_ref(status=404)])
    res = check_H06(ctx)
    assert res is not None and res.check_id == "H06"
    assert res.evidence["broken_images"][0]["status"] == 404


def test_H06_negative() -> None:
    ctx = _ctx('<img src="https://example.com/a.jpg" alt="x">',
               images=[_ref(status=200)])
    assert check_H06(ctx) is None


def test_H06_edge_unprobed() -> None:
    ctx = _ctx('<img src="https://example.com/a.jpg" alt="x">', images=[_ref(status=None)])
    assert check_H06(ctx) is None


# --- H07 next-gen format -----------------------------------------------------
def test_H07_positive() -> None:
    res = check_H07(_ctx('<img src="/photo.png" alt="x">'))
    assert res is not None and res.check_id == "H07"
    assert res.evidence["count"] == 1


def test_H07_negative() -> None:
    assert check_H07(_ctx('<img src="/photo.webp" alt="x">')) is None
    assert check_H07(_ctx('<img src="/logo.svg" alt="x">')) is None


def test_H07_edge_picture_element() -> None:
    html = '<picture><source srcset="/a.webp" type="image/webp"><img src="/a.jpg" alt="x"></picture>'
    assert check_H07(_ctx(html)) is None


# --- H08 lazy loading --------------------------------------------------------
def test_H08_positive() -> None:
    html = (
        '<img src="/hero.jpg" alt="Hero" width="800" height="400">'
        '<img src="/below.jpg" alt="Below" width="400" height="300">'
    )
    res = check_H08(_ctx(html))
    assert res is not None and res.check_id == "H08"
    assert res.evidence["count"] == 1


def test_H08_negative() -> None:
    html = (
        '<img src="/hero.jpg" alt="Hero" width="800" height="400">'
        '<img src="/below.jpg" alt="Below" width="400" height="300" loading="lazy">'
    )
    assert check_H08(_ctx(html)) is None


def test_H08_edge_single_image_and_high_priority() -> None:
    assert check_H08(_ctx('<img src="/hero.jpg" alt="Hero" width="800" height="400">')) is None
    html = (
        '<img src="/hero.jpg" alt="Hero" width="800" height="400">'
        '<img src="/promo.jpg" alt="Promo" width="400" height="300" fetchpriority="high">'
    )
    assert check_H08(_ctx(html)) is None


# --- H09 LCP fetchpriority ---------------------------------------------------
def test_H09_positive() -> None:
    res = check_H09(_ctx('<img src="/hero.jpg" alt="Hero" width="900" height="500">'))
    assert res is not None and res.check_id == "H09"
    assert res.evidence["lcp_image"] == "https://example.com/hero.jpg"


def test_H09_negative() -> None:
    html = '<img src="/hero.jpg" alt="Hero" width="900" height="500" fetchpriority="high">'
    assert check_H09(_ctx(html)) is None


def test_H09_edge_no_images() -> None:
    assert check_H09(_ctx('<p>No images here</p>')) is None


# --- H10 oversized images ----------------------------------------------------
def test_H10_positive() -> None:
    ctx = _ctx('<img src="https://example.com/a.jpg" alt="x">',
               images=[_ref(natural_w=1600, rendered_w=400)])
    res = check_H10(ctx)
    assert res is not None and res.check_id == "H10"
    assert res.evidence["oversized_images"][0]["natural_w"] == 1600


def test_H10_negative() -> None:
    ctx = _ctx('<img src="https://example.com/a.jpg" alt="x">',
               images=[_ref(natural_w=500, rendered_w=400)])
    assert check_H10(ctx) is None


def test_H10_edge_missing_dimensions() -> None:
    ctx = _ctx('<img src="https://example.com/a.jpg" alt="x">',
               images=[_ref(natural_w=1600, rendered_w=None)])
    assert check_H10(ctx) is None
