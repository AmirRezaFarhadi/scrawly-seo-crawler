"""Domain J per-page checks: J01-J13 (J14/J15 live in test_j14_j15.py)."""
import json
from typing import Any

from sentinelseo.checks.domain_j.checks import (
    check_J01,
    check_J02,
    check_J03,
    check_J04,
    check_J05,
    check_J06,
    check_J07,
    check_J08,
    check_J09,
    check_J10,
    check_J11,
    check_J12,
    check_J13,
)
from sentinelseo.checks.registry import CrawlContext

URL = "https://example.com/page"


def _ld(*objects: Any) -> str:
    blocks = []
    for obj in objects:
        blocks.append(
            '<script type="application/ld+json">'
            + (obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False))
            + "</script>"
        )
    return "".join(blocks)


def _html(body: str = "", head: str = "", *schema: Any) -> str:
    return f"<html><head>{head}{_ld(*schema)}</head><body>{body}</body></html>"


def _ctx(html: str, url: str = URL, **kw: Any) -> CrawlContext:
    return CrawlContext(url=url, raw_html=html, **kw)


ARTICLE_FULL = {
    "@context": "https://schema.org",
    "@type": "Article",
    "headline": "A complete article",
    "author": {"@type": "Person", "name": "Ada"},
    "datePublished": "2026-01-02",
    "image": "https://example.com/cover.jpg",
    "dateModified": "2026-01-03",
    "publisher": {"@type": "Organization", "name": "Example"},
    "mainEntityOfPage": "https://example.com/blog/a",
}


# --- J01 missing required property -------------------------------------------
def test_J01_positive() -> None:
    html = _html("", "", {"@type": "Article", "headline": "Only a headline"})
    res = check_J01(_ctx(html))
    assert res is not None and res.check_id == "J01"
    missing = res.evidence["missing_required"][0]
    assert missing["type"] == "Article"
    assert set(missing["missing"]) == {"author", "datePublished", "image"}


def test_J01_negative() -> None:
    assert check_J01(_ctx(_html("", "", ARTICLE_FULL))) is None


def test_J01_aggregate_rating_requires_count() -> None:
    html = _html("", "", {"@type": "AggregateRating", "ratingValue": 4.5})
    res = check_J01(_ctx(html))
    assert res is not None
    assert "reviewCount|ratingCount" in res.evidence["missing_required"][0]["missing"]
    ok = {"@type": "AggregateRating", "ratingValue": 4.5, "ratingCount": 12}
    assert check_J01(_ctx(_html("", "", ok))) is None


# --- J02 missing recommended property ----------------------------------------
def test_J02_positive() -> None:
    node = {"@type": "Article", "headline": "T", "author": "A", "datePublished": "2026-01-01", "image": "i.jpg"}
    res = check_J02(_ctx(_html("", "", node)))
    assert res is not None and res.check_id == "J02"
    assert set(res.evidence["missing_recommended"][0]["missing"]) == {
        "dateModified", "publisher", "mainEntityOfPage",
    }


def test_J02_negative() -> None:
    assert check_J02(_ctx(_html("", "", ARTICLE_FULL))) is None


# --- J03 invalid JSON-LD syntax ----------------------------------------------
def test_J03_positive_syntax_error() -> None:
    html = _html("", "", '{"@type": "Article", "headline": }')
    res = check_J03(_ctx(html))
    assert res is not None and res.check_id == "J03"
    assert res.evidence["count"] == 1


def test_J03_positive_missing_type() -> None:
    res = check_J03(_ctx(_html("", "", {"name": "No type here"})))
    assert res is not None
    assert "no @type" in res.evidence["jsonld_errors"][0]["error"]


def test_J03_negative() -> None:
    assert check_J03(_ctx(_html("", "", ARTICLE_FULL))) is None


# --- J04 legacy Microdata / RDFa ---------------------------------------------
def test_J04_positive_microdata_only() -> None:
    html = '<html><body><div itemscope itemtype="https://schema.org/Product">X</div></body></html>'
    res = check_J04(_ctx(html))
    assert res is not None and res.check_id == "J04"
    assert "Product" in res.evidence["microdata"]


def test_J04_negative_when_jsonld_present() -> None:
    html = (
        '<html><head>' + _ld(ARTICLE_FULL) + '</head>'
        '<body><div itemscope itemtype="https://schema.org/Product">X</div></body></html>'
    )
    assert check_J04(_ctx(html)) is None


def test_J04_negative_no_structured_data() -> None:
    assert check_J04(_ctx("<html><body><p>Plain</p></body></html>")) is None


# --- J05 schema type mismatch with content -----------------------------------
def test_J05_product_without_price() -> None:
    node = {"@type": "Product", "name": "Widget"}
    res = check_J05(_ctx(_html("<p>Just a widget page.</p>", "", node)))
    assert res is not None and res.check_id == "J05"
    assert res.evidence["mismatches"][0]["reason"] == "product_without_price"


def test_J05_product_with_offer_is_fine() -> None:
    node = {"@type": "Product", "name": "Widget", "offers": {"@type": "Offer", "price": "10"}}
    assert check_J05(_ctx(_html("<p>Just a widget page.</p>", "", node))) is None


def test_J05_faq_without_questions() -> None:
    node = {"@type": "FAQPage"}
    res = check_J05(_ctx(_html("<p>Welcome to our site.</p>", "", node)))
    assert res is not None
    assert res.evidence["mismatches"][0]["reason"] == "faq_without_questions"
    with_q = {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": "Why?"}]}
    assert check_J05(_ctx(_html("<p>Welcome.</p>", "", with_q))) is None


# --- J06 duplicate / conflicting @id -----------------------------------------
def test_J06_conflicting_type() -> None:
    a = {"@type": "Organization", "@id": "https://example.com/#org", "name": "X"}
    b = {"@type": "Person", "@id": "https://example.com/#org", "name": "X"}
    res = check_J06(_ctx(_html("", "", a, b)))
    assert res is not None and res.check_id == "J06"
    assert res.evidence["conflicts"][0]["reason"] == "conflicting_type"


def test_J06_conflicting_content() -> None:
    a = {"@type": "Person", "@id": "https://example.com/#p", "name": "Ada"}
    b = {"@type": "Person", "@id": "https://example.com/#p", "name": "Grace"}
    res = check_J06(_ctx(_html("", "", a, b)))
    assert res is not None
    assert res.evidence["conflicts"][0]["reason"] == "conflicting_content"


def test_J06_negative_identical_or_unique() -> None:
    a = {"@type": "Person", "@id": "https://example.com/#p", "name": "Ada"}
    assert check_J06(_ctx(_html("", "", a, dict(a)))) is None
    b = {"@type": "Person", "@id": "https://example.com/#q", "name": "Grace"}
    assert check_J06(_ctx(_html("", "", a, b))) is None


# --- J07 homepage organization / website schema ------------------------------
def test_J07_positive_homepage_without_org() -> None:
    res = check_J07(_ctx(_html("<h1>Home</h1>"), url="https://example.com/"))
    assert res is not None and res.check_id == "J07"


def test_J07_negative_with_org_and_non_homepage() -> None:
    org = {"@type": "Organization", "name": "Example", "url": "https://example.com"}
    assert check_J07(_ctx(_html("", "", org), url="https://example.com/")) is None
    assert check_J07(_ctx(_html(""), url="https://example.com/about")) is None


# --- J08 breadcrumb schema on inner pages ------------------------------------
def test_J08_positive_inner_page() -> None:
    res = check_J08(_ctx(_html("<p>About</p>"), url="https://example.com/about"))
    assert res is not None and res.check_id == "J08"


def test_J08_negative_with_breadcrumb_and_homepage() -> None:
    crumbs = {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Home"}]}
    assert check_J08(_ctx(_html("", "", crumbs), url="https://example.com/about")) is None
    assert check_J08(_ctx(_html(""), url="https://example.com/")) is None
    assert check_J08(_ctx(_html(""), url="https://example.com/file.pdf")) is None


# --- J09 article schema / author / date --------------------------------------
def test_J09_article_path_missing_schema() -> None:
    res = check_J09(_ctx(_html("<p>Post</p>"), url="https://example.com/blog/my-post"))
    assert res is not None and res.check_id == "J09"
    assert res.evidence["reason"] == "missing_article_schema"


def test_J09_article_missing_author_and_date() -> None:
    node = {"@type": "BlogPosting", "headline": "T", "image": "i.jpg"}
    res = check_J09(_ctx(_html("", "", node), url="https://example.com/blog/my-post"))
    assert res is not None
    assert res.evidence["reason"] == "missing_article_fields"
    assert set(res.evidence["missing"]) == {"author", "datePublished"}


def test_J09_negative_complete_or_not_article() -> None:
    assert check_J09(_ctx(_html("", "", ARTICLE_FULL), url="https://example.com/blog/my-post")) is None
    assert check_J09(_ctx(_html("<p>About us</p>"), url="https://example.com/about")) is None


# --- J10 applicable content without matching schema --------------------------
def test_J10_faq_and_product_content_without_schema() -> None:
    body = "<h2>FAQ</h2><h2>Is it good?</h2><p>Buy now for $10</p>"
    res = check_J10(_ctx(_html(body)))
    assert res is not None and res.check_id == "J10"
    missing = set(res.evidence["applicable_missing_schema"])
    assert {"FAQPage", "Product"} <= missing


def test_J10_negative_with_matching_schema() -> None:
    body = "<h2>FAQ</h2><h2>Is it good?</h2><p>Buy now for $10</p>"
    faq = {"@type": "FAQPage", "mainEntity": []}
    prod = {"@type": "Product", "name": "X"}
    assert check_J10(_ctx(_html(body, "", faq, prod))) is None


def test_J10_negative_plain_page() -> None:
    assert check_J10(_ctx(_html("<h2>Welcome</h2><p>Hello world.</p>"))) is None


# --- J11 NAP consistency ------------------------------------------------------
def _local_business() -> dict[str, Any]:
    return {
        "@type": "LocalBusiness",
        "name": "Cafe X",
        "telephone": "+1 555 123 4567",
        "address": {"@type": "PostalAddress", "streetAddress": "123 Main St", "addressLocality": "Tehran"},
    }


def test_J11_positive_mismatch() -> None:
    res = check_J11(_ctx(_html("<p>Welcome to our website.</p>", "", _local_business())))
    assert res is not None and res.check_id == "J11"
    assert set(res.evidence["nap_mismatches"][0]["mismatched"]) == {
        "name", "telephone", "streetAddress", "addressLocality",
    }


def test_J11_negative_matching_visible_text() -> None:
    body = "<p>Cafe X, 123 Main St, Tehran. Call +1 555 123 4567.</p>"
    assert check_J11(_ctx(_html(body, "", _local_business()))) is None


def test_J11_negative_no_local_business() -> None:
    assert check_J11(_ctx(_html("<p>Hello</p>", "", ARTICLE_FULL))) is None


# --- J12 fabricated / self-serving ratings -----------------------------------
def test_J12_self_serving_org_and_bad_range() -> None:
    node = {
        "@type": "Organization",
        "name": "Example",
        "url": "https://example.com",
        "aggregateRating": {"@type": "AggregateRating", "ratingValue": 6, "reviewCount": 0},
    }
    res = check_J12(_ctx(_html("<p>Welcome</p>", "", node)))
    assert res is not None and res.check_id == "J12"
    issues = {i["issue"] for i in res.evidence["rating_issues"]}
    assert "rating_out_of_range" in issues
    assert "zero_review_count" in issues
    assert "self_serving_organization_rating" in issues


def test_J12_review_without_author_or_date() -> None:
    node = {"@type": "Product", "name": "X", "review": {"@type": "Review", "reviewRating": {"@type": "Rating", "ratingValue": 4}}}
    res = check_J12(_ctx(_html("<p>reviews</p>", "", node)))
    assert res is not None
    issues = {i["issue"] for i in res.evidence["rating_issues"]}
    assert {"review_without_author", "review_without_date"} <= issues


def test_J12_negative_genuine_review() -> None:
    node = {
        "@type": "Product",
        "name": "X",
        "aggregateRating": {"@type": "AggregateRating", "ratingValue": 4.5, "reviewCount": 12},
        "review": {
            "@type": "Review",
            "author": {"@type": "Person", "name": "Ada"},
            "datePublished": "2026-01-01",
            "reviewRating": {"@type": "Rating", "ratingValue": 5},
            "itemReviewed": {"@type": "Product", "name": "X"},
        },
    }
    assert check_J12(_ctx(_html("<p>Customer reviews: 4.5/5</p>", "", node))) is None


# --- J13 schema differs between response and render --------------------------
def test_J13_added_in_render() -> None:
    raw = _html("<p>Body</p>", "", ARTICLE_FULL)
    crumbs = {"@type": "BreadcrumbList", "itemListElement": []}
    rendered = _html("<p>Body</p>", "", ARTICLE_FULL, crumbs)
    res = check_J13(_ctx(raw, rendered_html=rendered))
    assert res is not None and res.check_id == "J13"
    assert res.evidence["added_in_render"] == ["BreadcrumbList"]


def test_J13_negative_identical_or_not_rendered() -> None:
    raw = _html("<p>Body</p>", "", ARTICLE_FULL)
    assert check_J13(_ctx(raw, rendered_html=raw)) is None
    assert check_J13(_ctx(raw)) is None
