"""WS4 tests: static folder audit (offline), WordPress REST drift, URL/sitemap
inputs, platform detection and static-generator detection."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from sentinelseo.detect.fingerprint import detect_from_response
from sentinelseo.input_sources import static_site, url_sources, wordpress_rest


# --- static folder mode -------------------------------------------------------
def _make_site(root: Path) -> None:
    (root / "about").mkdir(parents=True)
    (root / "index.html").write_text(
        '<html><head><title>Home page title</title>'
        '<meta name="description" content="A useful description of the home page for visitors.">'
        '</head><body><h1>Home</h1>'
        '<a href="/about/">About</a> <a href="/missing/">Missing</a> '
        '<a href="/old-page">Old</a> <img src="/logo.png"></body></html>',
        encoding="utf-8",
    )
    (root / "about" / "index.html").write_text(
        '<html><head><title>About page title</title>'
        '<link rel="canonical" href="https://example.com/about/">'
        '</head><body><h1>About</h1><a href="/">Home</a></body></html>',
        encoding="utf-8",
    )
    (root / "robots.txt").write_text(
        "User-agent: *\nAllow: /\nSitemap: https://example.com/sitemap.xml\n", encoding="utf-8",
    )
    (root / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">'
        "<url><loc>https://example.com/</loc><lastmod>2026-01-01</lastmod></url>"
        "<url><loc>https://example.com/about/</loc><lastmod>2026-01-02</lastmod>"
        "<image:image><image:loc>https://example.com/a.png</image:loc></image:image></url>"
        "</urlset>",
        encoding="utf-8",
    )
    (root / "_redirects").write_text("/old-page /about/ 301\n", encoding="utf-8")
    (root / "_headers").write_text(
        "/*\n  X-Frame-Options: DENY\n/about/\n  Cache-Control: max-age=60\n", encoding="utf-8",
    )


def test_static_folder_audit_offline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _make_site(tmp_path)

    # Network must not be touched when verify_external is off.
    class _Boom:
        def __init__(self, *a: Any, **k: Any) -> None:
            raise AssertionError("network access attempted in offline directory audit")

    monkeypatch.setattr(httpx, "Client", _Boom)

    report = static_site.audit_directory(tmp_path, base_url="https://example.com")
    assert report["mode"] == "directory"
    assert report["pages"] >= 3  # /, /about/, synthetic /missing/
    assert "https://example.com/" in report["urls"]
    assert "https://example.com/about/" in report["urls"]
    assert any(b["target"] == "/missing/" for b in report["broken_internal_links"])
    assert any(r["from"] == "/old-page" for r in report["redirect_hits"])
    assert report["robots"]["present"] is True
    assert report["sitemap"]["present"] is True
    assert "https://example.com/about/" in report["sitemap"]["urls"]
    assert report["finding_count"] > 0
    check_ids = {f["check_id"] for f in report["findings"]}
    assert "H01" in check_ids  # <img> without alt on the home page
    # Hosting headers were parsed and attached to the matching URL.
    assert report["headers"]
    assert any(r["pattern"] == "/*" for r in report["headers"])
    assert any(r["source"] == "/old-page" and r["status"] == 301 for r in report["redirects"])


def test_static_file_mapping_and_resolution(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    (tmp_path / "about").mkdir()
    (tmp_path / "about" / "index.html").write_text("x", encoding="utf-8")
    (tmp_path / "post.html").write_text("x", encoding="utf-8")
    assert static_site.url_for_file(tmp_path, tmp_path / "index.html") == "/"
    assert static_site.url_for_file(tmp_path, tmp_path / "about" / "index.html") == "/about/"
    assert static_site.url_for_file(tmp_path, tmp_path / "post.html") == "/post.html"
    assert static_site.resolve_local_file(tmp_path, "/") == tmp_path / "index.html"
    assert static_site.resolve_local_file(tmp_path, "/about") == tmp_path / "about" / "index.html"
    assert static_site.resolve_local_file(tmp_path, "/about/") == tmp_path / "about" / "index.html"
    assert static_site.resolve_local_file(tmp_path, "/post") == tmp_path / "post.html"
    assert static_site.resolve_local_file(tmp_path, "/nope") is None


def test_redirect_and_header_config_parsers(tmp_path: Path) -> None:
    (tmp_path / "netlify.toml").write_text(
        '[[redirects]]\nfrom = "/a"\nto = "/b"\nstatus = 302\n'
        '[[headers]]\nfor = "/*"\n[headers.values]\nX-Test = "yes"\n',
        encoding="utf-8",
    )
    (tmp_path / "vercel.json").write_text(json.dumps({
        "redirects": [{"source": "/v1", "destination": "/v2", "permanent": True}],
        "headers": [{"source": "/api/*", "headers": [{"key": "X-V", "value": "1"}]}],
    }), encoding="utf-8")
    (tmp_path / ".htaccess").write_text(
        "Redirect 301 /old /new\nRewriteRule ^legacy$ /new [R=302,L]\nHeader set X-H \"1\"\n",
        encoding="utf-8",
    )
    redirects = static_site.parse_redirects(tmp_path)
    sources = {r["source"]: r for r in redirects}
    assert sources["/a"]["target"] == "/b" and sources["/a"]["status"] == 302
    assert sources["/v1"]["status"] == 308
    assert sources["/old"]["target"] == "/new"
    assert sources["/legacy"]["status"] == 302
    headers = static_site.parse_headers(tmp_path)
    assert static_site.headers_for_url(headers, "/anything")["X-Test"] == "yes"
    assert static_site.headers_for_url(headers, "/api/x")["X-V"] == "1"
    assert static_site.headers_for_url(headers, "/x")["X-H"] == "1"


def test_generator_detection_and_approval_gate(tmp_path: Path) -> None:
    (tmp_path / "astro.config.mjs").write_text("export default {}\n", encoding="utf-8")
    info = static_site.detect_generator(tmp_path)
    assert info["generator"] == "astro"
    assert info["build_command"]
    with pytest.raises(PermissionError):
        static_site.build_static_site(tmp_path, "echo hi", approved=False)

    (tmp_path / "build.py").write_text(
        "import pathlib\npathlib.Path('dist').mkdir(exist_ok=True)\n"
        "pathlib.Path('dist/index.html').write_text('<html><head><title>Built</title></head><body>Hi</body></html>')\n",
        encoding="utf-8",
    )
    result = static_site.build_static_site(
        tmp_path, f'"{sys.executable}" build.py', approved=True,
    )
    assert result["ok"] is True
    assert Path(result["output_dir"]).name == "dist"
    assert (Path(result["output_dir"]) / "index.html").is_file()


# --- WordPress REST mode ------------------------------------------------------
WP = "https://wp.example.com"


def _wp_post() -> dict[str, Any]:
    return {
        "id": 7,
        "link": f"{WP}/hello/",
        "title": {"rendered": "Hello world"},
        "modified": "2026-01-01T10:00:00",
        "status": "publish",
        "yoast_head_json": {
            "title": "Stored SEO title",
            "description": "Stored description",
            "canonical": f"{WP}/hello/",
            "robots": {"index": "index", "follow": "follow"},
        },
    }


@respx.mock
def test_wordpress_rest_audit_and_drift() -> None:
    respx.get(f"{WP}/wp-json/wp/v2/posts").mock(return_value=httpx.Response(
        200, json=[_wp_post()], headers={"X-WP-TotalPages": "1"},
    ))
    respx.get(f"{WP}/wp-json/wp/v2/pages").mock(return_value=httpx.Response(200, json=[]))
    respx.get(f"{WP}/wp-json/wp/v2/categories").mock(return_value=httpx.Response(200, json=[]))
    respx.get(f"{WP}/wp-json/wp/v2/media").mock(return_value=httpx.Response(200, json=[]))
    respx.get(f"{WP}/wp-json/wc/v3/products").mock(return_value=httpx.Response(404, json={}))
    respx.get(f"{WP}/hello/").mock(return_value=httpx.Response(200, text=(
        "<html><head><title>Rendered SEO title</title>"
        '<meta name="description" content="Stored description">'
        f'<link rel="canonical" href="{WP}/hello/">'
        '<meta name="robots" content="index, follow">'
        "</head><body>Hello</body></html>"
    )))
    report = wordpress_rest.audit_wordpress_rest(WP, username="u", app_password="app-pass")
    assert report["mode"] == "wordpress_rest"
    assert report["counts"]["posts"] == 1
    assert report["counts"]["products"] == 0
    assert report["drift_count"] == 1
    assert report["drift"][0]["field"] == "title"
    assert report["drift"][0]["stored"] == "Stored SEO title"
    assert report["drift"][0]["rendered"] == "Rendered SEO title"
    assert any(i["check"] == "seo_meta_drift" for i in report["issues"])


@respx.mock
def test_wordpress_rest_auth_error() -> None:
    respx.get(f"{WP}/wp-json/wp/v2/posts").mock(return_value=httpx.Response(401, json={"code": "rest_forbidden"}))
    with pytest.raises(wordpress_rest.WordPressRestError):
        wordpress_rest.audit_wordpress_rest(WP, username="u", app_password="bad")


def test_rendered_and_stored_seo_helpers() -> None:
    html = ('<title>T</title><meta content="D" name="description">'
            '<link href="https://e.com/c" rel="canonical"><meta name="robots" content="noindex">')
    # Attribute order can differ from the simple regexes; test the canonical form too.
    html2 = ('<title>T</title><meta name="description" content="D">'
             '<link rel="canonical" href="https://e.com/c"><meta name="robots" content="noindex">')
    out = wordpress_rest.rendered_seo(html2)
    assert out == {"title": "T", "description": "D", "canonical": "https://e.com/c", "robots": "noindex"}
    assert wordpress_rest.rendered_seo(html)["title"] == "T"
    item = {"yoast_head_json": {"title": "S", "description": "SD", "canonical": "https://e.com/c"}}
    stored = wordpress_rest.stored_seo(item)
    assert stored["title"] == "S"
    drift = wordpress_rest.compare_seo_meta(item, html2)
    assert {d["field"] for d in drift} == {"title", "description"}


# --- URL list & sitemap modes -------------------------------------------------
def test_parse_url_list_and_input_modes(tmp_path: Path) -> None:
    raw = "# comment\nhttps://a.com/x#frag\na.com/y\nhttps://a.com/x\n\n/relative\nftp://bad\n"
    urls = url_sources.parse_url_list(raw, base_url="https://base.com")
    assert urls == ["https://a.com/x", "https://a.com/y", "https://base.com/relative"]
    list_file = tmp_path / "urls.txt"
    list_file.write_text("https://one.com/\nhttps://two.com/\n", encoding="utf-8")
    assert url_sources.collect_input_urls("list", str(list_file)) == ["https://one.com/", "https://two.com/"]
    assert url_sources.collect_input_urls("url", "example.com") == ["https://example.com"]
    assert url_sources.detect_input_mode(str(tmp_path)) == "directory"
    assert url_sources.detect_input_mode("https://e.com/sitemap.xml") == "sitemap"
    assert url_sources.detect_input_mode("https://e.com/") == "url"


@respx.mock
def test_sitemap_only_mode() -> None:
    index = (
        '<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<sitemap><loc>https://e.com/sitemap-posts.xml</loc></sitemap></sitemapindex>"
    )
    child = (
        '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url><loc>https://e.com/a</loc></url><url><loc>https://e.com/b</loc></url></urlset>"
    )
    respx.get("https://e.com/sitemap.xml").mock(return_value=httpx.Response(200, text=index))
    respx.get("https://e.com/sitemap-posts.xml").mock(return_value=httpx.Response(200, text=child))
    result = url_sources.fetch_sitemap_urls("https://e.com/sitemap.xml")
    assert result["urls"] == ["https://e.com/a", "https://e.com/b"]
    assert result["errors"] == []
    assert url_sources.collect_input_urls("sitemap_only", "https://e.com/sitemap.xml") == [
        "https://e.com/a", "https://e.com/b",
    ]


# --- platform detection -------------------------------------------------------
def test_new_platform_markers() -> None:
    cases = [
        ("nuxt", "<script>window.__NUXT__={}</script>"),
        ("astro", '<astro-island uid="x"></astro-island>'),
        ("hugo", '<meta name="generator" content="Hugo 0.120.0">'),
        ("gatsby", '<div id="___gatsby"></div>'),
        ("jekyll", '<meta name="generator" content="Jekyll v4.3">'),
        ("eleventy", '<meta name="generator" content="Eleventy v3.0">'),
        ("salla", '<link href="https://cdn.salla.sa/x.css">'),
        ("zid", '<link href="https://cdn.zid.store/x.css">'),
    ]
    for stack, html in cases:
        res = detect_from_response("https://e.com", {}, html)
        assert res.stack == stack, (stack, res.stack)
        assert res.confidence > 0


def test_presets_include_new_stacks() -> None:
    from sentinelseo.crawl.presets import resolve

    for stack in ("nuxt", "astro", "hugo", "gatsby", "jekyll", "eleventy", "salla", "zid"):
        data = resolve(stack)
        assert data and data["exclude_patterns"], stack
