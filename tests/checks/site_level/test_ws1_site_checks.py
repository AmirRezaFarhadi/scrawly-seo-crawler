"""Tests for the WS1 site-level checks: I02-I08, G02, H11, K07-K10,
L02-L04, L06, A12 and C02."""
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from typing import Any

import sentinelseo.checks.site_level.canonical  # noqa: F401
import sentinelseo.checks.site_level.hreflang  # noqa: F401
import sentinelseo.checks.site_level.images  # noqa: F401
import sentinelseo.checks.site_level.outbound  # noqa: F401
import sentinelseo.checks.site_level.robots  # noqa: F401
import sentinelseo.checks.site_level.sitemap  # noqa: F401
from sentinelseo.audit.context import SiteContext
from sentinelseo.checks.registry import CrawlContext
from sentinelseo.checks.site_level.hreflang import is_valid_hreflang
from sentinelseo.checks.site_level.registry import get_site_level_checks
from sentinelseo.crawl.models import URLRow

BASE = "https://example.com"


def _row(**kwargs: Any) -> URLRow:
    row = URLRow(
        address=BASE, status=200, redirect_chain=[], title="", meta_desc="",
        canonical="", meta_robots="", x_robots="", h1=[], h2=[], h3=[], h4=[], h5=[], h6=[],
        word_count=0, content_hash="", near_dup_cluster="", ttfb=0.0, size=0,
        inlink_count=0, outlink_count=0, indexable=True, indexability_reason=None,
    )
    for k, v in kwargs.items():
        setattr(row, k, v)
    return row


def _page(url: str, html: str = "", **row_kw: Any) -> CrawlContext:
    row = _row(address=url, **row_kw)
    return CrawlContext(url=url, raw_html=html or "<html><body></body></html>", url_row=row)


def _run(check_id: str, site: SiteContext) -> list[Any]:
    fn = get_site_level_checks()[check_id][1]
    return list(fn(site))


# --- hreflang helpers ---------------------------------------------------------
def test_is_valid_hreflang() -> None:
    for ok in ("en", "en-US", "fa-IR", "zh-Hans", "zh-Hans-CN", "x-default", "en-us"):
        assert is_valid_hreflang(ok), ok
    for bad in ("", "english", "en_US", "xx", "en-ZZ", "en-USA", "e"):
        assert not is_valid_hreflang(bad), bad


# --- I02 hreflang to non-canonical / non-200 ---------------------------------
def test_I02_non_200_target() -> None:
    site = SiteContext(BASE, {
        f"{BASE}/en/": _page(f"{BASE}/en/", hreflang=[("en", f"{BASE}/en/"), ("fa", f"{BASE}/fa/")]),
        f"{BASE}/fa/": _page(f"{BASE}/fa/", status=404),
    })
    res = _run("I02", site)
    assert len(res) == 1
    assert res[0].evidence["bad_hreflang_targets"][0]["reason"] == "status_404"


def test_I02_non_canonical_target_and_negative() -> None:
    site = SiteContext(BASE, {
        f"{BASE}/en/": _page(f"{BASE}/en/", hreflang=[("en", f"{BASE}/en/"), ("fa", f"{BASE}/fa/")]),
        f"{BASE}/fa/": _page(f"{BASE}/fa/", canonical=f"{BASE}/fa-new/"),
    })
    res = _run("I02", site)
    assert res and res[0].evidence["bad_hreflang_targets"][0]["reason"] == "non_canonical"
    good = SiteContext(BASE, {
        f"{BASE}/en/": _page(f"{BASE}/en/", hreflang=[("en", f"{BASE}/en/"), ("fa", f"{BASE}/fa/")]),
        f"{BASE}/fa/": _page(f"{BASE}/fa/", canonical=f"{BASE}/fa/"),
    })
    assert _run("I02", good) == []


# --- I03 invalid codes --------------------------------------------------------
def test_I03_invalid_code() -> None:
    site = SiteContext(BASE, {
        f"{BASE}/en/": _page(f"{BASE}/en/", hreflang=[("en", f"{BASE}/en/"), ("english", f"{BASE}/fa/")]),
    })
    res = _run("I03", site)
    assert res and "english" in res[0].evidence["invalid_codes"]


# --- I04 x-default ------------------------------------------------------------
def test_I04_missing_x_default() -> None:
    entries = [("en", f"{BASE}/en/"), ("fa", f"{BASE}/fa/")]
    site = SiteContext(BASE, {f"{BASE}/en/": _page(f"{BASE}/en/", hreflang=entries)})
    assert _run("I04", site)
    entries.append(("x-default", f"{BASE}/en/"))
    site2 = SiteContext(BASE, {f"{BASE}/en/": _page(f"{BASE}/en/", hreflang=entries)})
    assert _run("I04", site2) == []


# --- I05 hreflang + canonical conflict ---------------------------------------
def test_I05_canonical_conflict() -> None:
    entries = [("en", f"{BASE}/en/"), ("fa", f"{BASE}/fa/")]
    site = SiteContext(BASE, {
        f"{BASE}/en/": _page(f"{BASE}/en/", hreflang=entries, canonical=f"{BASE}/fa/"),
    })
    res = _run("I05", site)
    assert res and res[0].evidence["canonical"] == f"{BASE}/fa/"
    ok = SiteContext(BASE, {
        f"{BASE}/en/": _page(f"{BASE}/en/", hreflang=entries, canonical=f"{BASE}/en/"),
    })
    assert _run("I05", ok) == []


# --- I06 duplicate locale -----------------------------------------------------
def test_I06_duplicate_locale() -> None:
    entries = [("en", f"{BASE}/en/"), ("en", f"{BASE}/en-2/")]
    site = SiteContext(BASE, {f"{BASE}/en/": _page(f"{BASE}/en/", hreflang=entries)})
    res = _run("I06", site)
    assert res and "en" in res[0].evidence["duplicate_locales"]


# --- I07 HTML vs header vs sitemap mismatch ----------------------------------
def test_I07_header_and_sitemap_mismatch() -> None:
    entries = [("en", f"{BASE}/en/"), ("fa", f"{BASE}/fa/")]
    link_header = f'<{BASE}/fa/>; rel="alternate"; hreflang="fa"'
    site = SiteContext(
        BASE,
        {f"{BASE}/en/": _page(f"{BASE}/en/", hreflang=entries, headers={"Link": link_header})},
        sitemap_hreflang={f"{BASE}/en/": [("en", f"{BASE}/en/"), ("de", f"{BASE}/de/")]},
    )
    res = _run("I07", site)
    assert res
    mismatches = res[0].evidence["mismatches"]
    assert "header" in mismatches and "sitemap" in mismatches


def test_I07_consistent_sources() -> None:
    entries = [("en", f"{BASE}/en/"), ("fa", f"{BASE}/fa/")]
    link_header = f'<{BASE}/en/>; rel="alternate"; hreflang="en", <{BASE}/fa/>; rel="alternate"; hreflang="fa"'
    site = SiteContext(
        BASE,
        {f"{BASE}/en/": _page(f"{BASE}/en/", hreflang=entries, headers={"Link": link_header})},
        sitemap_hreflang={f"{BASE}/en/": entries},
    )
    assert _run("I07", site) == []


# --- I08 self-reference -------------------------------------------------------
def test_I08_missing_self_reference() -> None:
    site = SiteContext(BASE, {
        f"{BASE}/en/": _page(f"{BASE}/en/", hreflang=[("fa", f"{BASE}/fa/")]),
    })
    assert _run("I08", site)
    ok = SiteContext(BASE, {
        f"{BASE}/en/": _page(f"{BASE}/en/", hreflang=[("en", f"{BASE}/en/"), ("fa", f"{BASE}/fa/")]),
    })
    assert _run("I08", ok) == []


# --- G02 outbound redirects ---------------------------------------------------
def test_G02_redirecting_outbound_link() -> None:
    html = '<a href="https://out.example/old">Old</a>'
    site = SiteContext(
        BASE, {f"{BASE}/": _page(f"{BASE}/", html)},
        external_redirects={"https://out.example/old": "https://out.example/new"},
    )
    res = _run("G02", site)
    assert res and res[0].evidence["redirecting_outbound"][0]["redirects_to"] == "https://out.example/new"


def test_G02_status_fallback_and_negative() -> None:
    html = '<a href="https://out.example/old">Old</a><a href="https://out.example/ok">OK</a>'
    site = SiteContext(
        BASE, {f"{BASE}/": _page(f"{BASE}/", html)},
        external_status={"https://out.example/old": 301, "https://out.example/ok": 200},
    )
    res = _run("G02", site)
    assert res and res[0].evidence["count"] == 1
    assert _run("G02", SiteContext(BASE, {f"{BASE}/": _page(f"{BASE}/", html)})) == []


# --- H11 missing image sitemap entries ---------------------------------------
def test_H11_missing_image_sitemap_entry() -> None:
    html = '<img src="/a.jpg" alt="A">'
    page = _page(f"{BASE}/gallery/", html, in_sitemap=True)
    site = SiteContext(BASE, {f"{BASE}/gallery/": page}, sitemap_files={f"{BASE}/sitemap.xml": (1, 200)})
    res = _run("H11", site)
    assert res and res[0].evidence["images_on_page"] == 1
    covered = SiteContext(
        BASE, {f"{BASE}/gallery/": page}, sitemap_files={f"{BASE}/sitemap.xml": (1, 200)},
        sitemap_image_pages={f"{BASE}/gallery/"},
    )
    assert _run("H11", covered) == []
    no_sitemap = SiteContext(BASE, {f"{BASE}/gallery/": page})
    assert _run("H11", no_sitemap) == []


# --- K07 malformed sitemap ----------------------------------------------------
def test_K07_parse_error() -> None:
    site = SiteContext(BASE, {}, sitemap_errors=[{"url": f"{BASE}/sitemap.xml", "error": "unclosed token"}])
    res = _run("K07", site)
    assert res and res[0].evidence["sitemap"] == f"{BASE}/sitemap.xml"


# --- K08 lastmod missing / inaccurate ----------------------------------------
def test_K08_missing_lastmod() -> None:
    page = _page(f"{BASE}/a/", in_sitemap=True)
    site = SiteContext(BASE, {f"{BASE}/a/": page}, sitemap_files={f"{BASE}/sitemap.xml": (1, 200)})
    res = _run("K08", site)
    assert res and f"{BASE}/a/" in res[0].evidence["missing_lastmod"]


def test_K08_future_and_older_than_header() -> None:
    future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    page = _page(f"{BASE}/a/", in_sitemap=True)
    site = SiteContext(
        BASE, {f"{BASE}/a/": page}, sitemap_files={f"{BASE}/sitemap.xml": (1, 200)},
        sitemap_lastmods={f"{BASE}/a/": future},
    )
    res = _run("K08", site)
    assert res and res[0].evidence["reason"] == "future_date"

    old = datetime.now(timezone.utc) - timedelta(days=30)
    newer_header = format_datetime(old + timedelta(days=5), usegmt=True)
    page2 = _page(f"{BASE}/a/", in_sitemap=True, headers={"Last-Modified": newer_header})
    site2 = SiteContext(
        BASE, {f"{BASE}/a/": page2}, sitemap_files={f"{BASE}/sitemap.xml": (1, 200)},
        sitemap_lastmods={f"{BASE}/a/": old.isoformat()},
    )
    res2 = _run("K08", site2)
    assert res2 and res2[0].evidence["reason"] == "older_than_page"


def test_K08_negative_accurate() -> None:
    now = datetime.now(timezone.utc)
    header = format_datetime(now - timedelta(days=2), usegmt=True)
    page = _page(f"{BASE}/a/", in_sitemap=True, headers={"Last-Modified": header})
    site = SiteContext(
        BASE, {f"{BASE}/a/": page}, sitemap_files={f"{BASE}/sitemap.xml": (1, 200)},
        sitemap_lastmods={f"{BASE}/a/": (now - timedelta(days=1)).isoformat()},
    )
    assert _run("K08", site) == []


# --- K09 orphan sitemap URLs --------------------------------------------------
def test_K09_orphan_sitemap_url() -> None:
    page = _page(f"{BASE}/orphan/", in_sitemap=True, inlink_count=0)
    site = SiteContext(BASE, {f"{BASE}/orphan/": page})
    res = _run("K09", site)
    assert res and res[0].affected_urls == [f"{BASE}/orphan/"]
    linked = SiteContext(BASE, {f"{BASE}/orphan/": _page(f"{BASE}/orphan/", in_sitemap=True, inlink_count=3)})
    assert _run("K09", linked) == []
    home = SiteContext(BASE, {f"{BASE}/": _page(f"{BASE}/", in_sitemap=True, inlink_count=0)})
    assert _run("K09", home) == []


# --- K10 sitemap stale / lagging ---------------------------------------------
def test_K10_lagging_and_stale() -> None:
    now = datetime.now(timezone.utc)
    header = format_datetime(now - timedelta(days=1), usegmt=True)
    page = _page(f"{BASE}/a/", headers={"Last-Modified": header})
    lagging = SiteContext(
        BASE, {f"{BASE}/a/": page}, sitemap_files={f"{BASE}/sitemap.xml": (1, 200)},
        sitemap_lastmods={f"{BASE}/a/": (now - timedelta(days=30)).isoformat()},
    )
    res = _run("K10", lagging)
    assert res and res[0].evidence["lagging_count"] == 1

    stale = SiteContext(
        BASE, {f"{BASE}/a/": page}, sitemap_files={f"{BASE}/sitemap.xml": (1, 200)},
        sitemap_lastmods={f"{BASE}/a/": "2020-01-01T00:00:00Z"},
    )
    assert _run("K10", stale)


def test_K10_negative_fresh() -> None:
    now = datetime.now(timezone.utc)
    header = format_datetime(now - timedelta(days=2), usegmt=True)
    page = _page(f"{BASE}/a/", headers={"Last-Modified": header})
    site = SiteContext(
        BASE, {f"{BASE}/a/": page}, sitemap_files={f"{BASE}/sitemap.xml": (1, 200)},
        sitemap_lastmods={f"{BASE}/a/": (now - timedelta(days=1)).isoformat()},
    )
    assert _run("K10", site) == []


# --- L02 important directories disallowed ------------------------------------
def test_L02_crawled_directory_blocked() -> None:
    site = SiteContext(
        BASE, {f"{BASE}/blog/post/": _page(f"{BASE}/blog/post/")},
        robots_txt="User-agent: *\nDisallow: /blog/",
    )
    res = _run("L02", site)
    assert res and res[0].evidence["disallowed_directories"][0]["directory"] == "/blog/"


def test_L02_important_dir_rule_without_crawled_page() -> None:
    site = SiteContext(BASE, {}, robots_txt="User-agent: *\nDisallow: /products/")
    assert _run("L02", site)
    ok = SiteContext(BASE, {}, robots_txt="User-agent: *\nDisallow: /admin/")
    assert _run("L02", ok) == []


# --- L03 asset paths blocked --------------------------------------------------
def test_L03_asset_directory_blocked() -> None:
    site = SiteContext(BASE, {}, robots_txt="User-agent: *\nDisallow: /assets/")
    res = _run("L03", site)
    assert res and "/assets/app.css" in res[0].evidence["blocked_asset_paths"]


def test_L03_referenced_stylesheet_blocked_and_negative() -> None:
    html = '<html><head><link rel="stylesheet" href="/theme/style.css"></head><body></body></html>'
    page = _page(f"{BASE}/", html)
    blocked = SiteContext(BASE, {f"{BASE}/": page}, robots_txt="User-agent: *\nDisallow: /theme/style.css")
    res = _run("L03", blocked)
    assert res and "/theme/style.css" in res[0].evidence["blocked_asset_paths"]
    ok = SiteContext(BASE, {f"{BASE}/": page}, robots_txt="User-agent: *\nDisallow:")
    assert _run("L03", ok) == []


# --- L04 wildcard / pattern errors -------------------------------------------
def test_L04_malformed_rules() -> None:
    site = SiteContext(
        BASE, {},
        robots_txt=(
            "User-agent: *\n"
            "Disallow: *\n"
            "Disallow: /(a|b)/\n"
            "Disallow: /foo$/bar\n"
            "BadLineWithoutColon\n"
            "Unknown-Directive: x\n"
        ),
    )
    res = _run("L04", site)
    assert res
    issues = {i["issue"] for i in res[0].evidence["pattern_issues"]}
    assert {"wildcard_blocks_everything", "regex_syntax_unsupported",
            "anchor_not_at_end", "missing_colon", "unknown_directive"} <= issues


def test_L04_rule_before_user_agent() -> None:
    site = SiteContext(BASE, {}, robots_txt="Disallow: /admin/\nUser-agent: *\nAllow: /")
    res = _run("L04", site)
    assert res and any(i["issue"] == "rule_before_user_agent" for i in res[0].evidence["pattern_issues"])


def test_L04_negative_clean_robots() -> None:
    site = SiteContext(
        BASE, {},
        robots_txt="User-agent: *\nDisallow: /admin/\nAllow: /\nSitemap: https://example.com/sitemap.xml\n",
    )
    assert _run("L04", site) == []


# --- L06 sitemap directive missing -------------------------------------------
def test_L06_missing_sitemap_directive() -> None:
    site = SiteContext(
        BASE, {}, robots_txt="User-agent: *\nAllow: /",
        sitemap_files={f"{BASE}/sitemap.xml": (1, 200)},
    )
    assert _run("L06", site)
    ok = SiteContext(
        BASE, {}, robots_txt="User-agent: *\nAllow: /\nSitemap: https://example.com/sitemap.xml",
        sitemap_files={f"{BASE}/sitemap.xml": (1, 200)},
    )
    assert _run("L06", ok) == []
    no_sitemaps = SiteContext(BASE, {}, robots_txt="User-agent: *\nAllow: /")
    assert _run("L06", no_sitemaps) == []


# --- A12 non-indexable page receiving internal links -------------------------
def test_A12_non_indexable_linked_page() -> None:
    source = _page(f"{BASE}/", internal_links=[f"{BASE}/private/"])
    target = _page(f"{BASE}/private/", indexable=False, indexability_reason="noindex", inlink_count=1)
    site = SiteContext(BASE, {f"{BASE}/": source, f"{BASE}/private/": target})
    res = _run("A12", site)
    assert res and res[0].affected_urls == [f"{BASE}/private/"]
    assert f"{BASE}/" in res[0].evidence["linked_from"]


def test_A12_negative_indexable_or_unlinked() -> None:
    source = _page(f"{BASE}/", internal_links=[f"{BASE}/private/"])
    ok = SiteContext(BASE, {
        f"{BASE}/": source,
        f"{BASE}/private/": _page(f"{BASE}/private/", indexable=True, inlink_count=1),
    })
    assert _run("A12", ok) == []
    unlinked = SiteContext(BASE, {
        f"{BASE}/private/": _page(f"{BASE}/private/", indexable=False, inlink_count=0),
    })
    assert _run("A12", unlinked) == []


# --- C02 non-self-referential canonical --------------------------------------
def test_C02_target_missing() -> None:
    site = SiteContext(BASE, {
        f"{BASE}/a/": _page(f"{BASE}/a/", canonical=f"{BASE}/b/"),
    })
    res = _run("C02", site)
    assert res and res[0].evidence["problem"] == "target_not_crawled"


def test_C02_target_problems() -> None:
    page_a = _page(f"{BASE}/a/", canonical=f"{BASE}/b/")
    status = SiteContext(BASE, {f"{BASE}/a/": page_a, f"{BASE}/b/": _page(f"{BASE}/b/", status=404)})
    res = _run("C02", status)
    assert res and res[0].evidence["problem"] == "target_status_404"

    noindex = SiteContext(BASE, {f"{BASE}/a/": page_a, f"{BASE}/b/": _page(f"{BASE}/b/", indexable=False)})
    res = _run("C02", noindex)
    assert res and res[0].evidence["problem"] == "target_non_indexable"

    chained = SiteContext(BASE, {
        f"{BASE}/a/": page_a,
        f"{BASE}/b/": _page(f"{BASE}/b/", canonical=f"{BASE}/c/"),
    })
    res = _run("C02", chained)
    assert res and res[0].evidence["problem"] == "target_canonicalizes_elsewhere"


def test_C02_negative_self_and_cross_domain() -> None:
    self_ref = SiteContext(BASE, {
        f"{BASE}/a/": _page(f"{BASE}/a/", canonical=f"{BASE}/a/"),
    })
    assert _run("C02", self_ref) == []
    cross = SiteContext(BASE, {
        f"{BASE}/a/": _page(f"{BASE}/a/", canonical="https://other.example/a/"),
    })
    assert _run("C02", cross) == []
    good_target = SiteContext(BASE, {
        f"{BASE}/a/": _page(f"{BASE}/a/", canonical=f"{BASE}/b/"),
        f"{BASE}/b/": _page(f"{BASE}/b/", canonical=f"{BASE}/b/"),
    })
    assert _run("C02", good_target) == []
