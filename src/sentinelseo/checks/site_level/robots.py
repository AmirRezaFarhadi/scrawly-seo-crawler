"""Domain L (site level): robots.txt checks.

L02 important directories disallowed, L03 CSS/JS/asset paths disallowed,
L04 wildcard/pattern errors, L06 sitemap directive missing. L01, L05 and L07
live in checks.py.
"""
from __future__ import annotations

import re
from typing import Any, Iterable
from urllib.parse import urlparse

from sentinelseo.audit.context import SiteContext
from sentinelseo.checks._common import make_finding, page_dom
from sentinelseo.checks.registry import CheckSpec, Finding
from sentinelseo.checks.site_level.registry import register_site_level

_KNOWN_DIRECTIVES = {
    "user-agent", "disallow", "allow", "sitemap", "crawl-delay", "host",
    "clean-param", "request-rate", "visit-time", "noindex", "useragent",
}
_IMPORTANT_DIR_NAMES = {
    "blog", "news", "articles", "article", "magazine", "products", "product",
    "shop", "store", "category", "categories", "collections", "services",
    "service", "about", "contact", "faq", "docs", "wiki", "portfolio",
    "courses", "course", "tutorials", "guides", "resources", "media", "images",
    "uploads", "pricing", "team", "mag", "وبلاگ", "محصولات", "خدمات", "درباره",
}
_ASSET_PROBES = (
    "/wp-content/themes/a/style.css", "/wp-includes/js/app.js",
    "/wp-content/uploads/app.js", "/assets/app.css", "/assets/app.js",
    "/static/app.js", "/static/css/app.css", "/css/style.css", "/js/app.js",
    "/_next/static/app.js", "/build/app.js", "/dist/app.js", "/media/app.js",
)
_ASSET_PATH_RE = re.compile(
    r"(\.(css|js|mjs|map|woff2?|ttf|eot|png|jpe?g|gif|webp|avif|svg|ico|mp4|webm)$)|"
    r"(^|/)(assets|static|css|js|_next|build|dist|wp-content|wp-includes|media|fonts)(/|$)",
    re.I,
)
_REGEX_CHARS_RE = re.compile(r"[\[\]()|+^?]")


def _robots(site: SiteContext) -> str:
    return site.robots_txt or ""


def _allow_all_probe(site: SiteContext) -> Any:
    from protego import Protego

    return Protego.parse(_robots(site))


def _directories_of_crawled_pages(site: SiteContext) -> set[str]:
    dirs: set[str] = set()
    for url, ctx in site.pages.items():
        row = getattr(ctx, "url_row", None)
        if row is not None and getattr(row, "status", None) != 200:
            continue
        path = urlparse(url).path or "/"
        seg = path.strip("/").split("/", 1)[0]
        if seg and "." not in seg:
            dirs.add("/" + seg + "/")
    return dirs


@register_site_level(CheckSpec(
    check_id="L02", domain="Robots",
    title="Important directories disallowed",
    description="Flags robots.txt rules that block directories holding crawled pages or well-known content sections (blog, products, services, and similar).",
    why_it_matters="Blocking an entire content directory removes those pages from search, often by accident when a staging rule ships to production.",
    default_severity="High", fix_tier="REVIEW", data_source="C",
))
def check_L02(site: SiteContext) -> Iterable[Finding]:
    robots = _robots(site)
    if not robots:
        return
    rp = _allow_all_probe(site)
    parsed = urlparse(site.base_url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    blocked_dirs: list[dict[str, Any]] = []
    for directory in sorted(_directories_of_crawled_pages(site)):
        if not rp.can_fetch(base + directory, "Googlebot"):
            blocked_dirs.append({"directory": directory, "source": "crawled_pages"})
    blocked_names = {d["directory"] for d in blocked_dirs}
    for line in robots.splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#") or ":" not in raw:
            continue
        key, _, value = raw.partition(":")
        if key.strip().lower() not in ("disallow", "allow"):
            continue
        rule = value.strip()
        if not rule.startswith("/"):
            continue
        segs = [s for s in rule.strip("/*$").split("/") if s and "*" not in s]
        if len(segs) != 1:
            continue
        name = segs[0].lower()
        directory = f"/{segs[0]}/"
        if name in _IMPORTANT_DIR_NAMES and directory not in blocked_names:
            # Only a Disallow rule blocks; an Allow rule on the same directory is fine.
            if key.strip().lower() == "disallow" and not rp.can_fetch(base + directory, "Googlebot"):
                blocked_names.add(directory)
                blocked_dirs.append({"directory": directory, "source": "robots_rule", "rule": raw})
    if blocked_dirs:
        yield make_finding(
            "L02", "High", "REVIEW", site.base_url,
            {"disallowed_directories": blocked_dirs[:20], "count": len(blocked_dirs)},
            "An important content directory is blocked in robots.txt.",
            "Remove or narrow the Disallow rule so Googlebot can crawl the directory's pages.",
        )


@register_site_level(CheckSpec(
    check_id="L03", domain="Robots",
    title="CSS/JS/asset paths disallowed",
    description="Flags robots.txt rules that block stylesheets, scripts or asset directories used by the crawled pages.",
    why_it_matters="When Googlebot cannot fetch CSS and JavaScript it renders pages as a plain document, which hurts indexing and Core Web Vitals assessment.",
    default_severity="High", fix_tier="REVIEW", data_source="C",
))
def check_L03(site: SiteContext) -> Iterable[Finding]:
    robots = _robots(site)
    if not robots:
        return
    rp = _allow_all_probe(site)
    parsed = urlparse(site.base_url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    blocked: set[str] = set()
    # 1) Real assets referenced by crawled pages.
    for ctx in site.pages.values():
        try:
            dom = page_dom(ctx)
        except Exception:  # noqa: BLE001
            continue
        for sel, attr in (
            ("link[rel~=stylesheet][href]", "href"),
            ("script[src]", "src"),
        ):
            for node in dom.css(sel):
                raw = (node.attributes.get(attr) or "").strip()
                if not raw or raw.startswith("data:"):
                    continue
                path = urlparse(raw).path or "/"
                if not _ASSET_PATH_RE.search(path):
                    continue
                full = raw if raw.startswith("http") else base + path
                if urlparse(full).netloc != parsed.netloc:
                    continue
                if not rp.can_fetch(full, "Googlebot"):
                    blocked.add(urlparse(full).path)
                if len(blocked) >= 20:
                    break
    # 2) Well-known asset locations, when the rule blocks them.
    for probe in _ASSET_PROBES:
        if not rp.can_fetch(base + probe, "Googlebot"):
            blocked.add(probe)
    if blocked:
        yield make_finding(
            "L03", "High", "REVIEW", site.base_url,
            {"blocked_asset_paths": sorted(blocked)[:20], "count": len(blocked)},
            "Blocking CSS or JavaScript prevents search engines from rendering the page properly.",
            "Allow CSS, JavaScript and asset directories in robots.txt.",
        )


@register_site_level(CheckSpec(
    check_id="L04", domain="Robots",
    title="Wildcard/pattern errors",
    description="Flags malformed robots.txt lines, rules that block everything via wildcards, and regex-like syntax robots.txt does not support.",
    why_it_matters="Malformed or overly broad patterns either block the whole site or silently do nothing, and robots.txt has no error reporting.",
    default_severity="Medium", fix_tier="FLAG", data_source="C",
))
def check_L04(site: SiteContext) -> Iterable[Finding]:
    robots = _robots(site)
    if not robots:
        return
    issues: list[dict[str, Any]] = []
    saw_agent = False
    for lineno, line in enumerate(robots.splitlines(), start=1):
        raw = line.strip()
        if not raw or raw.startswith("#"):
            continue
        if ":" not in raw:
            issues.append({"line": lineno, "text": raw[:120], "issue": "missing_colon"})
            continue
        key, _, value = raw.partition(":")
        directive = key.strip().lower()
        val = value.strip()
        if directive not in _KNOWN_DIRECTIVES:
            issues.append({"line": lineno, "text": raw[:120], "issue": "unknown_directive"})
            continue
        if directive == "user-agent":
            saw_agent = True
            continue
        if not saw_agent:
            issues.append({"line": lineno, "text": raw[:120], "issue": "rule_before_user_agent"})
        if directive in ("disallow", "allow") and val:
            if val in ("*", "/*", "*/") or val.startswith("*"):
                issues.append({"line": lineno, "text": raw[:120], "issue": "wildcard_blocks_everything"})
            elif _REGEX_CHARS_RE.search(val):
                issues.append({"line": lineno, "text": raw[:120], "issue": "regex_syntax_unsupported"})
            elif "$" in val[:-1]:
                issues.append({"line": lineno, "text": raw[:120], "issue": "anchor_not_at_end"})
    if issues:
        yield make_finding(
            "L04", "Medium", "FLAG", site.base_url,
            {"pattern_issues": issues[:20], "count": len(issues)},
            "Malformed or overly broad robots.txt patterns silently misbehave.",
            "Use only supported robots.txt syntax: literal paths with optional * and a trailing $.",
        )


@register_site_level(CheckSpec(
    check_id="L06", domain="Robots",
    title="Sitemap directive missing",
    description="Flags robots.txt files that do not declare a Sitemap: line even though sitemaps exist.",
    why_it_matters="The Sitemap directive in robots.txt is the most reliable way to tell crawlers where the sitemap lives.",
    default_severity="Low", fix_tier="REVIEW", data_source="C",
))
def check_L06(site: SiteContext) -> Iterable[Finding]:
    robots = _robots(site)
    if not robots or not site.sitemap_files:
        return
    if re.search(r"(?im)^\s*sitemap\s*:", robots):
        return
    yield make_finding(
        "L06", "Low", "REVIEW", site.base_url,
        {"sitemaps_found": list(site.sitemap_files.keys())[:5], "in_robots_txt": False},
        "robots.txt does not point crawlers at the sitemap.",
        "Add a line like `Sitemap: https://example.com/sitemap.xml` to robots.txt.",
    )
