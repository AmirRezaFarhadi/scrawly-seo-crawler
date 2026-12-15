"""Static-folder input source (WS4 mode 1).

Audits a folder of built static files with no network access: maps files to
URLs (index.html, trailing-slash rules, 404.html), reads local robots.txt and
sitemap.xml, parses hosting config files for redirects and headers
(_redirects, _headers, netlify.toml, vercel.json, .htaccess), checks every
internal link against the file tree, then runs the normal audit engine on the
synthesised pages. External link verification is opt-in and off by default, so
the whole mode works offline.
"""
from __future__ import annotations

import fnmatch
import json
import re
import shlex
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import asdict
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from sentinelseo.audit.context import SiteContext
from sentinelseo.audit.runner import run_audit
from sentinelseo.checks import load_all_checks
from sentinelseo.checks.registry import CrawlContext
from sentinelseo.crawl.models import URLRow
from sentinelseo.crawl.parser import parse_html

SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__", ".astro", ".next", "dist", "build"}
HTML_SUFFIXES = {".html", ".htm"}


# ---------------------------------------------------------------------------
# File tree -> URL mapping
# ---------------------------------------------------------------------------

def discover_html_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.relative_to(root).parts[:-1]):
            continue
        if p.suffix.lower() in HTML_SUFFIXES:
            files.append(p)
    return files


def url_for_file(root: Path, path: Path) -> str:
    rel = path.relative_to(root).as_posix()
    if rel == "index.html" or rel == "index.htm":
        return "/"
    if rel.endswith("/index.html") or rel.endswith("/index.htm"):
        return "/" + rel.rsplit("index.", 1)[0]
    return "/" + rel


def resolve_local_file(root: Path, url_path: str) -> Path | None:
    """Map a URL path to a file in the tree using static-host conventions."""
    path = unquote(url_path or "/")
    if not path.startswith("/"):
        path = "/" + path
    rel = path.lstrip("/")
    candidates: list[str] = []
    if not rel:
        candidates = ["index.html", "index.htm"]
    elif path.endswith("/"):
        candidates = [rel + "index.html", rel + "index.htm"]
    else:
        candidates = [rel, rel + ".html", rel + ".htm", rel + "/index.html", rel + "/index.htm"]
    for cand in candidates:
        target = (root / cand)
        try:
            target.resolve().relative_to(root.resolve())
        except ValueError:
            continue
        if target.is_file():
            return target
    return None


# ---------------------------------------------------------------------------
# Hosting config files: redirects & headers
# ---------------------------------------------------------------------------

def _norm_path(p: str) -> str:
    p = (p or "/").strip()
    if not p.startswith("/"):
        p = "/" + p
    return p


def parse_redirects(root: Path) -> list[dict[str, Any]]:
    """Redirects from _redirects, netlify.toml, vercel.json and .htaccess."""
    out: list[dict[str, Any]] = []

    def add(source: str, target: str, status: int, kind: str) -> None:
        if not source or not target:
            return
        out.append({"source": _norm_path(source), "target": target, "status": status, "kind": kind})

    # Netlify _redirects
    redirects_file = root / "_redirects"
    if redirects_file.is_file():
        for raw in redirects_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            status = 301
            if len(parts) >= 3:
                try:
                    status = int(parts[2])
                except ValueError:
                    status = 301
            add(parts[0], parts[1], status, "_redirects")

    # netlify.toml
    netlify = root / "netlify.toml"
    if netlify.is_file():
        try:
            import tomllib

            data = tomllib.loads(netlify.read_text(encoding="utf-8"))
            for item in data.get("redirects") or []:
                if isinstance(item, dict) and item.get("from") and item.get("to"):
                    status = int(item.get("status") or (301 if item.get("force") else 301))
                    add(str(item["from"]), str(item["to"]), status, "netlify.toml")
        except Exception:  # noqa: BLE001 - malformed config must not crash the audit
            pass

    # vercel.json
    vercel = root / "vercel.json"
    if vercel.is_file():
        try:
            data = json.loads(vercel.read_text(encoding="utf-8"))
            for item in data.get("redirects") or []:
                if isinstance(item, dict) and item.get("source") and item.get("destination"):
                    status = int(item.get("statusCode") or (308 if item.get("permanent") else 307))
                    add(str(item["source"]), str(item["destination"]), status, "vercel.json")
        except Exception:  # noqa: BLE001
            pass

    # .htaccess
    htaccess = root / ".htaccess"
    if htaccess.is_file():
        for raw in htaccess.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r"(?i)^Redirect\s+(permanent|temp|seeother|\d{3})?\s*(\S+)\s+(\S+)", line)
            if m:
                code = (m.group(1) or "301").lower()
                status = {"permanent": 301, "temp": 302, "seeother": 303}.get(code, 301)
                if code.isdigit():
                    status = int(code)
                add(m.group(2), m.group(3), status, ".htaccess")
                continue
            m = re.match(r"(?i)^RewriteRule\s+(\S+)\s+(\S+)\s*(.*)$", line)
            if m and "R" in (m.group(3) or ""):
                flag = re.search(r"(?i)R=(\d{3})", m.group(3) or "")
                status = int(flag.group(1)) if flag else 301
                src = m.group(1).lstrip("^").rstrip("$")
                add(src, m.group(2), status, ".htaccess")
    return out


def parse_headers(root: Path) -> list[dict[str, Any]]:
    """Header rules from _headers, netlify.toml, vercel.json and .htaccess."""
    out: list[dict[str, Any]] = []

    def add(pattern: str, headers: dict[str, str], kind: str) -> None:
        if pattern and headers:
            out.append({"pattern": _norm_path(pattern), "headers": headers, "kind": kind})

    headers_file = root / "_headers"
    if headers_file.is_file():
        current: str | None = None
        current_headers: dict[str, str] = {}
        for raw in headers_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not raw.strip() or raw.strip().startswith("#"):
                continue
            if not raw[0].isspace() and ":" not in raw:
                if current:
                    add(current, current_headers, "_headers")
                current = raw.strip()
                current_headers = {}
            elif current and ":" in raw:
                name, _, value = raw.strip().partition(":")
                current_headers[name.strip()] = value.strip()
        if current:
            add(current, current_headers, "_headers")

    netlify = root / "netlify.toml"
    if netlify.is_file():
        try:
            import tomllib

            data = tomllib.loads(netlify.read_text(encoding="utf-8"))
            for item in data.get("headers") or []:
                if isinstance(item, dict) and item.get("for"):
                    netlify_values = item.get("values") or {}
                    if isinstance(netlify_values, dict):
                        add(str(item["for"]), {str(k): str(v) for k, v in netlify_values.items()}, "netlify.toml")
        except Exception:  # noqa: BLE001
            pass

    vercel = root / "vercel.json"
    if vercel.is_file():
        try:
            data = json.loads(vercel.read_text(encoding="utf-8"))
            for item in data.get("headers") or []:
                if isinstance(item, dict) and item.get("source"):
                    vercel_values = {
                        str(h.get("key")): str(h.get("value"))
                        for h in item.get("headers") or []
                        if isinstance(h, dict) and h.get("key")
                    }
                    add(str(item["source"]), vercel_values, "vercel.json")
        except Exception:  # noqa: BLE001
            pass

    htaccess = root / ".htaccess"
    if htaccess.is_file():
        values: dict[str, str] = {}
        for raw in htaccess.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"(?i)^Header\s+(?:set|add)\s+(\S+)\s+\"?([^\"]+)\"?", raw.strip())
            if m:
                values[m.group(1)] = m.group(2).strip()
        if values:
            add("/*", values, ".htaccess")
    return out


def _pattern_matches(pattern: str, url_path: str) -> bool:
    pat = _norm_path(pattern)
    if pat in ("/*", "*"):
        return True
    if "*" in pat or "?" in pat:
        return fnmatch.fnmatch(url_path, pat)
    return url_path == pat or url_path.rstrip("/") == pat.rstrip("/")


def headers_for_url(rules: list[dict[str, Any]], url_path: str) -> dict[str, str]:
    merged: dict[str, str] = {}
    for rule in rules:
        if _pattern_matches(str(rule["pattern"]), url_path):
            merged.update({str(k): str(v) for k, v in (rule.get("headers") or {}).items()})
    return merged


def _redirect_match(redirects: list[dict[str, Any]], url_path: str) -> dict[str, Any] | None:
    for rule in redirects:
        src = str(rule["source"])
        if "*" in src:
            prefix = src.split("*", 1)[0]
            if url_path.startswith(prefix):
                return rule
        elif _pattern_matches(src, url_path):
            return rule
    return None


# ---------------------------------------------------------------------------
# Local robots.txt and sitemap.xml
# ---------------------------------------------------------------------------

def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_sitemap(text: str, sitemap_url: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "pages": [], "lastmods": {}, "image_pages": set(), "hreflang": {}, "errors": [],
    }
    try:
        root = ET.fromstring(text.strip())
    except ET.ParseError as exc:
        result["errors"].append({"url": sitemap_url, "error": str(exc)})
        return result
    if _local_tag(root.tag) != "urlset" and _local_tag(root.tag) != "sitemapindex":
        result["errors"].append({"url": sitemap_url, "error": f"unexpected root element <{root.tag}>"})
        return result
    for url_el in root:
        if _local_tag(url_el.tag) != "url":
            continue
        loc = ""
        lastmod = ""
        has_image = False
        alternates: list[tuple[str, str]] = []
        for child in url_el:
            tag = _local_tag(child.tag)
            if tag == "loc":
                loc = (child.text or "").strip()
            elif tag == "lastmod":
                lastmod = (child.text or "").strip()
            elif tag == "image":
                has_image = True
            elif tag == "link" and child.attrib.get("rel") == "alternate" and child.attrib.get("hreflang"):
                alternates.append((child.attrib["hreflang"].strip().lower(), child.attrib.get("href", "")))
        if not loc:
            continue
        result["pages"].append(loc)
        if lastmod:
            result["lastmods"][loc] = lastmod
        if has_image:
            result["image_pages"].add(loc)
        if alternates:
            result["hreflang"][loc] = alternates
    return result


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------

def _row(address: str, status: int, **extra: Any) -> URLRow:
    row = URLRow(
        address=address, status=status, redirect_chain=[], title="", meta_desc="",
        canonical="", meta_robots="", x_robots="", h1=[], h2=[], h3=[], h4=[], h5=[], h6=[],
        word_count=0, content_hash="", near_dup_cluster="", ttfb=0.0, size=0,
        inlink_count=0, outlink_count=0, indexable=200 <= status < 300,
        indexability_reason=None if 200 <= status < 300 else f"status_{status}",
    )
    for k, v in extra.items():
        setattr(row, k, v)
    return row


def audit_directory(
    root: str | Path,
    base_url: str = "http://localhost",
    verify_external: bool = False,
    max_external: int = 100,
) -> dict[str, Any]:
    """Audit a static folder offline and return findings + structure report."""
    root_path = Path(root).resolve()
    if not root_path.is_dir():
        raise NotADirectoryError(f"Not a directory: {root_path}")
    base = base_url.rstrip("/") or "http://localhost"
    parsed_base = urlparse(base)
    base_host = parsed_base.netloc.lower()
    redirects = parse_redirects(root_path)
    header_rules = parse_headers(root_path)
    files = discover_html_files(root_path)
    load_all_checks()

    pages: dict[str, CrawlContext] = {}
    broken_links: list[dict[str, str]] = []
    redirect_hits: list[dict[str, str]] = []
    seen_missing: set[str] = set()
    external_urls: set[str] = set()

    for file_path in files:
        url_path = url_for_file(root_path, file_path)
        rel = file_path.relative_to(root_path).as_posix()
        status = 404 if rel == "404.html" else 200
        html = file_path.read_text(encoding="utf-8", errors="ignore")
        address = base + url_path
        headers = headers_for_url(header_rules, url_path)
        row, images, sd_rows = parse_html(address, html, status=status, headers=headers)
        row.headers = headers
        row.html_bytes = len(html.encode("utf-8"))
        row.size = row.html_bytes
        row.in_sitemap = False

        for link in row.internal_links:
            lp = urlparse(link)
            if lp.netloc and lp.netloc.lower() != base_host:
                continue
            link_path = lp.path or "/"
            if resolve_local_file(root_path, link_path) is not None:
                continue
            redirect = _redirect_match(redirects, link_path)
            if redirect is not None:
                redirect_hits.append({"from": link_path, "to": str(redirect["target"]), "status": str(redirect["status"])})
                continue
            broken_links.append({"source": url_path, "target": link_path, "url": link})
            if link_path not in seen_missing:
                seen_missing.add(link_path)
                missing_url = base + link_path
                pages[missing_url] = CrawlContext(
                    url=missing_url, title="", url_row=_row(missing_url, 404),
                    raw_html="<html><body></body></html>",
                )

        for ext in row.external_links:
            external_urls.add(ext)

        pages[address] = CrawlContext(
            url=address, title=row.title or "", url_row=row, images=images,
            structured_data=row.jsonld, raw_html=html,
        )

    # Mark sitemap membership and collect sitemap metadata.
    sitemap_files: dict[str, tuple[int, int]] = {}
    sitemap_errors: list[dict[str, Any]] = []
    sitemap_lastmods: dict[str, str] = {}
    sitemap_image_pages: set[str] = set()
    sitemap_hreflang: dict[str, list[tuple[str, str]]] = {}
    sitemap_urls: list[str] = []
    for candidate in ("sitemap.xml", "sitemap_index.xml"):
        sm_path = root_path / candidate
        if not sm_path.is_file():
            continue
        sm_url = base + "/" + candidate
        text = sm_path.read_text(encoding="utf-8", errors="ignore")
        parsed = _parse_sitemap(text, sm_url)
        sitemap_files[sm_url] = (len(parsed["pages"]), sm_path.stat().st_size)
        sitemap_errors.extend(parsed["errors"])
        sitemap_lastmods.update(parsed["lastmods"])
        sitemap_image_pages.update(parsed["image_pages"])
        sitemap_hreflang.update(parsed["hreflang"])
        sitemap_urls.extend(parsed["pages"])
        for page_url in parsed["pages"]:
            ctx = pages.get(page_url)
            if ctx is not None and ctx.url_row is not None:
                ctx.url_row.in_sitemap = True

    robots_path = root_path / "robots.txt"
    robots_txt = ""
    robots_status = 404
    if robots_path.is_file():
        robots_txt = robots_path.read_text(encoding="utf-8", errors="ignore")
        robots_status = 200

    external_status: dict[str, int] = {}
    if verify_external and external_urls:
        import httpx

        from sentinelseo.net import httpx_kwargs
        from sentinelseo.server.security import client_kwargs as _ssrf_client_kwargs

        with httpx.Client(
            follow_redirects=True, timeout=5.0,
            **httpx_kwargs(), **_ssrf_client_kwargs(),
        ) as client:
            for url in sorted(external_urls)[:max_external]:
                try:
                    r = client.head(url)
                    if r.status_code >= 400:
                        r = client.get(url)
                    external_status[url] = int(r.status_code)
                except Exception:  # noqa: BLE001
                    external_status[url] = 0

    site = SiteContext(
        base_url=base,
        pages=pages,
        sitemap_files=sitemap_files,
        robots_txt=robots_txt,
        robots_txt_status=robots_status,
        sitemap_errors=sitemap_errors,
        sitemap_lastmods=sitemap_lastmods,
        sitemap_image_pages=sitemap_image_pages,
        sitemap_hreflang=sitemap_hreflang,
        external_status=external_status,
    )
    findings = [asdict(f) for f in run_audit(site)]
    return {
        "mode": "directory",
        "root": str(root_path),
        "base_url": base,
        "pages": len(pages),
        "urls": sorted(pages),
        "findings": findings,
        "finding_count": len(findings),
        "broken_internal_links": broken_links,
        "redirect_hits": redirect_hits,
        "redirects": redirects,
        "headers": header_rules,
        "robots": {"present": robots_status == 200, "status": robots_status},
        "sitemap": {"present": bool(sitemap_files), "files": sorted(sitemap_files), "urls": sitemap_urls},
        "external_links": sorted(external_urls),
        "external_verified": bool(verify_external),
    }


# ---------------------------------------------------------------------------
# Static-site generator detection and (opt-in) build
# ---------------------------------------------------------------------------

GENERATOR_MARKERS: list[tuple[str, tuple[str, ...], str]] = [
    ("nextjs", ("next.config.js", "next.config.mjs", "next.config.ts"), "npm run build"),
    ("astro", ("astro.config.mjs", "astro.config.js", "astro.config.ts"), "npm run build"),
    ("nuxt", ("nuxt.config.ts", "nuxt.config.js"), "npm run generate"),
    ("hugo", ("hugo.toml", "hugo.yaml", "config.toml"), "hugo --minify"),
    ("jekyll", ("_config.yml", "_config.yaml"), "bundle exec jekyll build"),
    ("eleventy", (".eleventy.js", "eleventy.config.js", "eleventy.config.mjs"), "npx @11ty/eleventy"),
    ("gatsby", ("gatsby-config.js", "gatsby-config.ts"), "npm run build"),
]


def detect_generator(repo_dir: str | Path) -> dict[str, str]:
    """Detect a static-site generator from its config files."""
    root = Path(repo_dir)
    for name, markers, command in GENERATOR_MARKERS:
        for marker in markers:
            if (root / marker).exists():
                return {"generator": name, "marker": marker, "build_command": command}
    pkg = root / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
            scripts = data.get("scripts") or {}
            if "build" in scripts:
                return {"generator": "node", "marker": "package.json", "build_command": "npm run build"}
        except Exception:  # noqa: BLE001
            pass
    return {"generator": "unknown", "marker": "", "build_command": ""}


def build_static_site(
    repo_dir: str | Path,
    build_command: str = "",
    approved: bool = False,
    output_subdir: str = "",
    timeout: int = 300,
) -> dict[str, Any]:
    """Run a user-approved build command in a temporary copy of the repo.

    Refuses to run unless `approved=True`. The command runs in a copied
    directory (so the original repo is untouched) and returns the build output
    directory ready for audit_directory()."""
    if not approved:
        raise PermissionError("Building a repository requires explicit user approval (approved=True).")
    source = Path(repo_dir).resolve()
    if not source.is_dir():
        raise NotADirectoryError(f"Not a directory: {source}")
    info = detect_generator(source)
    command = (build_command or info["build_command"]).strip()
    if not command:
        raise ValueError("No build command given and none could be detected.")
    workdir = Path(tempfile.mkdtemp(prefix="scrawly-build-"))
    target = workdir / source.name
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(".git", "node_modules", ".venv"))
    proc = subprocess.run(  # noqa: S603 - command is explicit and user-approved
        shlex.split(command), cwd=str(target), capture_output=True, text=True, timeout=timeout,
    )
    out_dir = target / output_subdir if output_subdir else target
    if not output_subdir:
        for guess in ("dist", "build", "_site", "public", "out"):
            if (target / guess).is_dir():
                out_dir = target / guess
                break
    return {
        "ok": proc.returncode == 0,
        "generator": info["generator"],
        "command": command,
        "returncode": proc.returncode,
        "stdout": (proc.stdout or "")[-2000:],
        "stderr": (proc.stderr or "")[-2000:],
        "output_dir": str(out_dir),
    }
