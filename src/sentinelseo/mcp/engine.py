"""Engine operations behind the Scrawly MCP tools (WS5).

Every tool delegates here. Operations run in-process against the same database
and crawl pipeline the desktop app uses, so the MCP server works headless (no UI
open). When a running engine answers at ``SCRAWLY_API_URL`` (or the desktop
app's recorded local port), crawl lifecycle calls are sent to its HTTP API first
so workspace scope and live task tracking stay with the running process.
"""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy import func

from sentinelseo.db.models import URL, Client, ConfigProfile, Crawl, Issue
from sentinelseo.db.session import SessionLocal
from sentinelseo.input_sources.static_site import audit_directory as _audit_directory
from sentinelseo.input_sources.wordpress_rest import audit_wordpress_rest
from sentinelseo.report.differ import diff_crawls as _diff_crawls
from sentinelseo.report.generator import ReportGenerator

_SEV_ORDER = {"Critical": 5, "High": 4, "Medium": 3, "Low": 2, "Info": 1}
_MIGRATED = False
_TITLES: dict[str, str] | None = None


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _ensure_db() -> None:
    global _MIGRATED
    if _MIGRATED:
        return
    from sentinelseo.db.migrate import run_migrations
    from sentinelseo.db.session import engine

    run_migrations(engine)
    _MIGRATED = True


def normalize_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        raise ValueError("url is required")
    if raw.startswith("//"):
        raw = "https:" + raw
    elif not raw.lower().startswith(("http://", "https://")):
        raw = "https://" + raw.lstrip("/")
    parsed = urlparse(raw)
    if not parsed.netloc:
        raise ValueError(f"Invalid URL: {url}")
    return raw


def _trim(text: Any, limit: int = 300) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def _compact(value: Any, depth: int = 0) -> Any:
    """Keep tool payloads small enough for a model context window."""
    if depth > 3:
        return _trim(value, 120)
    if isinstance(value, str):
        return _trim(value, 240)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        items = list(value.items())[:15]
        return {str(k): _compact(v, depth + 1) for k, v in items}
    if isinstance(value, (list, tuple)):
        return [_compact(v, depth + 1) for v in list(value)[:15]]
    return _trim(value, 120)


def _check_titles() -> dict[str, str]:
    global _TITLES
    if _TITLES is not None:
        return _TITLES
    from sentinelseo.checks import load_all_checks
    from sentinelseo.checks.registry import get_all_checks
    from sentinelseo.checks.site_level.registry import get_site_level_checks

    load_all_checks()
    titles = {cid: spec.title for cid, (spec, _fn) in get_all_checks().items()}
    titles.update({cid: spec.title for cid, (spec, _fn) in get_site_level_checks().items()})
    _TITLES = titles
    return titles


def _severity_counts(findings: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0, "Info": 0}
    for f in findings:
        sev = str(f.get("severity") or "")
        counts[sev] = counts.get(sev, 0) + 1
    return counts


def _sort_findings(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    findings.sort(
        key=lambda f: (
            -_SEV_ORDER.get(str(f.get("severity") or ""), 0),
            str(f.get("check_id") or ""),
        )
    )
    return findings


def _format_findings(
    findings: list[Any], limit: int = 50
) -> tuple[list[dict[str, Any]], int]:
    titles = _check_titles()
    out: list[dict[str, Any]] = []
    for f in findings:
        affected = list(getattr(f, "affected_urls", None) or [])
        out.append({
            "check_id": f.check_id,
            "title": titles.get(f.check_id, f.check_id),
            "severity": f.severity,
            "tier": f.tier,
            "affected_count": len(affected),
            "affected_urls": affected[:10],
            "evidence": _compact(f.evidence if isinstance(f.evidence, dict) else {}),
            "why_it_matters": _trim(f.why_it_matters, 300),
            "recommended_fix": _trim(f.recommended_fix, 300),
        })
    _sort_findings(out)
    return out[:limit], len(out)


# --------------------------------------------------------------------------- #
# Running-engine HTTP API (preferred when an engine is up)
# --------------------------------------------------------------------------- #
def _engine_base() -> str:
    env = (os.environ.get("SCRAWLY_API_URL") or "").strip().rstrip("/")
    if env:
        return env
    try:
        from sentinelseo.desktop import _app_data_dir

        port_file = _app_data_dir() / "port"
        if port_file.is_file():
            port = int(port_file.read_text(encoding="utf-8").strip())
            if 1024 <= port <= 65535:
                return f"http://127.0.0.1:{port}"
    except Exception:  # noqa: BLE001 - discovery is best-effort
        pass
    return ""


def _api_call(
    method: str, path: str, payload: dict[str, Any] | None = None,
    timeout: float = 3.0,
) -> Any:
    base = _engine_base()
    if not base:
        return None
    headers: dict[str, str] = {}
    token = (os.environ.get("SCRAWLY_API_TOKEN") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with httpx.Client(base_url=base, timeout=timeout, headers=headers) as client:
            resp = client.request(method, path, json=payload)
            if resp.status_code >= 400:
                return None
            return resp.json()
    except (httpx.HTTPError, ValueError):
        return None


# --------------------------------------------------------------------------- #
# Crawl lifecycle
# --------------------------------------------------------------------------- #
def _profile_config(profile: str) -> dict[str, Any]:
    name = (profile or "").strip()
    if not name:
        return {}
    from sentinelseo.web.core import CRAWL_CONFIG_DEFAULTS

    _ensure_db()
    db = SessionLocal()
    try:
        row = (
            db.query(ConfigProfile)
            .filter(func.lower(ConfigProfile.name) == name.lower())
            .first()
        )
        if row and row.data:
            return {k: v for k, v in row.data.items() if k in CRAWL_CONFIG_DEFAULTS}
    finally:
        db.close()
    from sentinelseo.crawl.presets import resolve

    delta = resolve(name)
    if not delta:
        return {}
    out: dict[str, Any] = {"js_render": bool(delta.get("js_render", False))}
    if delta.get("exclude_patterns"):
        out["exclude_patterns"] = delta["exclude_patterns"]
    return out


def start_crawl(
    url: str, max_pages: int = 50, render_js: bool = False, profile: str = ""
) -> dict[str, Any]:
    target = normalize_url(url)
    max_pages = max(1, min(int(max_pages or 50), 2000))
    profile_cfg = _profile_config(profile)

    # Prefer the running engine's HTTP API when one is reachable.
    clients = _api_call("GET", "/api/clients")
    if isinstance(clients, list):
        client_id = None
        for c in clients:
            if isinstance(c, dict) and c.get("base_url") == target:
                client_id = c.get("id")
                break
        if client_id is None:
            created = _api_call(
                "POST", "/api/clients",
                {"name": urlparse(target).netloc or target, "base_url": target,
                 "connection_method": "url_only"},
            )
            if isinstance(created, dict):
                client_id = created.get("id")
        if client_id is not None:
            payload: dict[str, Any] = {
                "client_id": client_id, "max_pages": max_pages,
                "js_render": bool(render_js or profile_cfg.get("js_render")),
                "psi_enrich": False, "gsc_enrich": False,
            }
            if profile_cfg.get("exclude_patterns"):
                payload["exclude_patterns"] = profile_cfg["exclude_patterns"]
            started = _api_call("POST", "/api/audit/start", payload)
            if isinstance(started, dict) and started.get("crawl_id"):
                return {
                    "crawl_id": started["crawl_id"], "status": "started",
                    "url": target, "max_pages": max_pages, "via": "http",
                }

    # In-process fallback: works headless with no engine/UI running.
    from sentinelseo.web.core import CRAWL_CONFIG_DEFAULTS, active_tasks, do_audit

    config: dict[str, Any] = {
        **CRAWL_CONFIG_DEFAULTS,
        "max_pages": max_pages,
        "js_render": bool(render_js),
        "psi_enrich": False,
        "gsc_enrich": False,
    }
    config.update(profile_cfg)
    config["max_pages"] = max_pages
    if render_js:
        config["js_render"] = True

    _ensure_db()
    db = SessionLocal()
    try:
        client = db.query(Client).filter(Client.base_url == target).first()
        if client is None:
            client = Client(
                name=urlparse(target).netloc or target, base_url=target,
                wp_url=target, connection_method="url_only",
            )
            db.add(client)
            db.commit()
            db.refresh(client)
        crawl = Crawl(client_id=client.id, target_url=target, config=config)
        db.add(crawl)
        db.commit()
        db.refresh(crawl)
        crawl_id = int(crawl.id)
    finally:
        db.close()

    active_tasks[crawl_id] = {"status": "Starting...", "progress": 0}

    def _run() -> None:
        try:
            asyncio.run(do_audit(crawl_id, target, config, ""))
        except Exception as exc:  # noqa: BLE001 - surface in status, never crash MCP
            active_tasks.setdefault(crawl_id, {})
            active_tasks[crawl_id].update(
                status=f"Failed: {exc}", progress=0, phase="failed"
            )

    threading.Thread(
        target=_run, name=f"scrawly-crawl-{crawl_id}", daemon=True
    ).start()
    return {
        "crawl_id": crawl_id, "status": "started", "url": target,
        "max_pages": max_pages, "via": "local",
    }


def crawl_status(crawl_id: int) -> dict[str, Any]:
    cid = int(crawl_id)
    from sentinelseo.web.core import active_tasks

    _ensure_db()
    db = SessionLocal()
    try:
        crawl = db.query(Crawl).filter(Crawl.id == cid).first()
        task = active_tasks.get(cid)
        if crawl is None:
            remote = _api_call("GET", f"/api/audit/status/{cid}")
            if isinstance(remote, dict) and remote.get("status"):
                return {"crawl_id": cid, **remote}
            raise ValueError(f"Crawl {cid} not found")
        pages = db.query(URL).filter(URL.crawl_id == cid).count()
        issues = db.query(Issue).filter(Issue.crawl_id == cid).count()
        started = crawl.started_at.isoformat() if crawl.started_at else None
        if task is None:
            remote = _api_call("GET", f"/api/audit/status/{cid}")
            if (
                isinstance(remote, dict)
                and remote.get("status")
                and remote.get("phase") not in ("complete", "failed", "cancelled")
            ):
                return {
                    "crawl_id": cid, "status": remote.get("status"),
                    "progress": remote.get("progress", 0), "phase": remote.get("phase"),
                    "pages_crawled": pages, "issues": issues,
                    "target_url": crawl.target_url, "via": "http",
                }
            done = pages > 0
            return {
                "crawl_id": cid,
                "status": "Complete" if done else "Not running",
                "progress": 100 if done else 0,
                "phase": "complete" if done else "unknown",
                "pages_crawled": pages, "issues": issues,
                "target_url": crawl.target_url, "started_at": started,
            }
        return {
            "crawl_id": cid,
            "status": task.get("status", ""),
            "progress": task.get("progress", 0),
            "phase": task.get("phase", ""),
            "pages_crawled": pages,
            "pages_discovered": task.get("discovered", pages),
            "issues": issues,
            "cancelled": bool(task.get("cancelled")),
            "target_url": crawl.target_url,
            "started_at": started,
        }
    finally:
        db.close()


def cancel_crawl(crawl_id: int) -> dict[str, Any]:
    cid = int(crawl_id)
    from sentinelseo.web.core import cancel_crawl_task

    if cancel_crawl_task(cid):
        return {"crawl_id": cid, "status": "cancelling"}
    remote = _api_call("POST", f"/api/crawls/{cid}/cancel", {})
    if isinstance(remote, dict) and remote.get("status") == "cancelling":
        return {"crawl_id": cid, "status": "cancelling", "via": "http"}
    _ensure_db()
    db = SessionLocal()
    try:
        if db.query(Crawl).filter(Crawl.id == cid).first() is None:
            raise ValueError(f"Crawl {cid} not found")
        return {"crawl_id": cid, "status": "not_running"}
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Single page / snippet audits
# --------------------------------------------------------------------------- #
def _audit_single(
    html: str, url: str, status: int = 200, headers: dict[str, str] | None = None
) -> dict[str, Any]:
    from sentinelseo.audit.context import SiteContext
    from sentinelseo.audit.runner import run_audit
    from sentinelseo.checks import load_all_checks
    from sentinelseo.checks.registry import CrawlContext
    from sentinelseo.crawl.parser import parse_html

    load_all_checks()
    row, images, _sds = parse_html(url, html or "", status=status, headers=headers or {})
    ctx = CrawlContext(
        url=url, title=row.title or "", url_row=row, images=images,
        structured_data=list(row.jsonld or []), raw_html=html or "",
    )
    site = SiteContext(base_url=url, pages={url: ctx}, robots_txt_status=404)
    findings = run_audit(site)
    formatted, total = _format_findings(findings)
    counts = _severity_counts(
        [{"severity": f.severity} for f in findings]
    )
    return {
        "url": url, "status": status, "title": row.title,
        "finding_count": total, "counts_by_severity": counts,
        "findings": formatted,
    }


def audit_html_snippet(html: str, url: str = "https://example.com/") -> dict[str, Any]:
    target = normalize_url(url)
    result = _audit_single(html or "", target, 200, {})
    return {"mode": "html", **result}


def audit_url(url: str) -> dict[str, Any]:
    target = normalize_url(url)
    headers = {
        "User-Agent": "ScrawlyBot/1.0",
        "Accept": "text/html,application/xhtml+xml",
    }
    try:
        from sentinelseo.server.security import client_kwargs as _ssrf_client_kwargs

        with httpx.Client(
            follow_redirects=True, timeout=20.0, headers=headers, verify=False,
            **_ssrf_client_kwargs(),
        ) as client:
            resp = client.get(target)
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Could not fetch {target}: {exc}") from exc
    final_url = str(resp.url)
    content_type = resp.headers.get("content-type", "")
    lowered = content_type.lower()
    body = resp.text
    if lowered and "html" not in lowered and "xml" not in lowered and "<html" not in body[:500].lower():
        return {
            "mode": "url", "url": final_url, "status": int(resp.status_code),
            "content_type": content_type, "finding_count": 0,
            "counts_by_severity": _severity_counts([]), "findings": [],
            "note": "Response is not HTML; nothing to audit on-page.",
        }
    lower_headers = {str(k).lower(): str(v) for k, v in resp.headers.items()}
    result = _audit_single(body, final_url, int(resp.status_code), lower_headers)
    out: dict[str, Any] = {
        "mode": "url", **result, "content_type": content_type,
    }
    if final_url != target:
        out["redirected_from"] = target
    return out


# --------------------------------------------------------------------------- #
# WS4 input sources
# --------------------------------------------------------------------------- #
def audit_directory_folder(
    path: str, base_url: str = "", limit: int = 50, verify_external: bool = False
) -> dict[str, Any]:
    root = Path(path).expanduser()
    if not root.is_dir():
        raise ValueError(f"Not a directory: {path}")
    base = (base_url or "").strip() or "http://localhost"
    report = _audit_directory(root, base, verify_external=verify_external)
    titles = _check_titles()
    formatted: list[dict[str, Any]] = []
    for f in report.get("findings") or []:
        cid = str(f.get("check_id") or "")
        affected = list(f.get("affected_urls") or [])
        formatted.append({
            "check_id": cid,
            "title": titles.get(cid, cid),
            "severity": f.get("severity"),
            "tier": f.get("tier"),
            "affected_count": len(affected),
            "affected_urls": affected[:10],
            "evidence": _compact(f.get("evidence") or {}),
            "why_it_matters": _trim(f.get("why_it_matters"), 300),
            "recommended_fix": _trim(f.get("recommended_fix"), 300),
        })
    _sort_findings(formatted)
    total = len(formatted)
    limit = max(1, min(int(limit or 50), 200))
    sitemap = report.get("sitemap") or {}
    return {
        "mode": "directory",
        "root": report.get("root"),
        "base_url": report.get("base_url"),
        "pages": report.get("pages"),
        "finding_count": total,
        "counts_by_severity": _severity_counts(formatted),
        "findings": formatted[:limit],
        "truncated": total > limit,
        "broken_internal_links": list(report.get("broken_internal_links") or [])[:limit],
        "redirect_hits": list(report.get("redirect_hits") or [])[:limit],
        "robots": report.get("robots"),
        "sitemap": {"present": bool(sitemap.get("present")), "files": list(sitemap.get("files") or [])},
        "external_verified": bool(report.get("external_verified")),
    }


def audit_wordpress_tool(
    site_url: str,
    username: str = "",
    app_password: str = "",
    include_products: bool = True,
    fetch_html: bool = True,
    limit: int = 50,
) -> dict[str, Any]:
    url = normalize_url(site_url).rstrip("/")
    user = (username or os.environ.get("SCRAWLY_WP_USER") or "").strip()
    password = (app_password or os.environ.get("SCRAWLY_WP_APP_PASS") or "").strip()
    report = audit_wordpress_rest(
        url, username=user, app_password=password,
        include_products=include_products, fetch_html=fetch_html,
    )
    limit = max(1, min(int(limit or 50), 200))
    issues = list(report.get("issues") or [])
    drift = list(report.get("drift") or [])
    items = list(report.get("items") or [])
    return {
        "mode": "wordpress_rest",
        "site_url": report.get("site_url"),
        "counts": report.get("counts"),
        "issue_count": report.get("issue_count"),
        "drift_count": report.get("drift_count"),
        "issues": issues[:limit],
        "drift": drift[:limit],
        "items": items[:limit],
        "truncated": len(items) > limit or len(issues) > limit,
    }


# --------------------------------------------------------------------------- #
# Findings & summary
# --------------------------------------------------------------------------- #
def _issue_out(issue: Issue, titles: dict[str, str]) -> dict[str, Any]:
    return {
        "finding_id": issue.id,
        "check_id": issue.check_id,
        "title": titles.get(issue.check_id, issue.check_id),
        "severity": issue.severity,
        "tier": issue.tier,
        "status": issue.status,
        "affected_count": len(issue.affected_url_ids or []),
        "evidence": _compact(issue.evidence or {}),
        "why_it_matters": _trim(issue.why_it_matters, 300),
        "recommended_fix": _trim(issue.recommended_fix, 300),
    }


def get_site_summary(crawl_id: int) -> dict[str, Any]:
    cid = int(crawl_id)
    from sentinelseo.web.core import _category_for, _crawl_health

    _ensure_db()
    titles = _check_titles()
    db = SessionLocal()
    try:
        crawl = db.query(Crawl).filter(Crawl.id == cid).first()
        if crawl is None:
            raise ValueError(f"Crawl {cid} not found")
        urls = db.query(URL).filter(URL.crawl_id == cid).all()
        issues = db.query(Issue).filter(Issue.crawl_id == cid).all()
        counts = _severity_counts([{"severity": i.severity} for i in issues])
        health = _crawl_health(db, cid)
        address_by_id = {u.id: u.address for u in urls}
        ranked = sorted(
            issues,
            key=lambda i: (
                -_SEV_ORDER.get(i.severity, 0),
                -len(i.affected_url_ids or []),
                i.check_id,
            ),
        )[:5]
        top: list[dict[str, Any]] = []
        for i in ranked:
            affected = [
                address_by_id[x] for x in (i.affected_url_ids or []) if x in address_by_id
            ]
            title = titles.get(i.check_id, i.check_id)
            why = _trim(i.why_it_matters, 220)
            fix = _trim(i.recommended_fix, 220)
            top.append({
                "finding_id": i.id,
                "check_id": i.check_id,
                "title": title,
                "category": _category_for(i.check_id),
                "severity": i.severity,
                "tier": i.tier,
                "affected_pages": len(affected),
                "example_urls": affected[:3],
                "problem": _trim(f"{title}. {why}" if why else title, 260),
                "fix": fix,
            })
        return {
            "crawl_id": cid,
            "target_url": crawl.target_url,
            "pages_crawled": len(urls),
            "health_score": health,
            "issues_total": len(issues),
            "counts_by_severity": counts,
            "top_problems": top,
        }
    finally:
        db.close()


def search_findings(
    crawl_id: int,
    query: str = "",
    severity: str = "",
    domain: str = "",
    limit: int = 20,
    cursor: str = "",
) -> dict[str, Any]:
    cid = int(crawl_id)
    from sentinelseo.web.core import _category_for

    _ensure_db()
    titles = _check_titles()
    limit = max(1, min(int(limit or 20), 100))
    try:
        offset = max(0, int(str(cursor or "0")))
    except ValueError:
        offset = 0
    sev = (severity or "").strip().lower()
    dom = (domain or "").strip().lower()
    tokens = [t for t in (query or "").lower().split() if t]

    db = SessionLocal()
    try:
        if db.query(Crawl).filter(Crawl.id == cid).first() is None:
            raise ValueError(f"Crawl {cid} not found")
        issues = db.query(Issue).filter(Issue.crawl_id == cid).all()
        matched: list[Issue] = []
        for issue in issues:
            if sev and str(issue.severity or "").lower() != sev:
                continue
            if dom:
                if len(dom) == 1:
                    if not issue.check_id.upper().startswith(dom.upper()):
                        continue
                elif _category_for(issue.check_id).lower() != dom:
                    continue
            if tokens:
                blob = " ".join([
                    issue.check_id,
                    titles.get(issue.check_id, ""),
                    issue.why_it_matters or "",
                    issue.recommended_fix or "",
                    json.dumps(issue.evidence or {}, ensure_ascii=False, default=str),
                ]).lower()
                if not all(t in blob for t in tokens):
                    continue
            matched.append(issue)
        matched.sort(
            key=lambda i: (
                -_SEV_ORDER.get(i.severity, 0),
                -len(i.affected_url_ids or []),
                i.check_id,
            )
        )
        page = matched[offset: offset + limit]
        next_cursor = str(offset + limit) if offset + limit < len(matched) else ""
        return {
            "crawl_id": cid,
            "total": len(matched),
            "returned": len(page),
            "findings": [_issue_out(i, titles) for i in page],
            "next_cursor": next_cursor,
        }
    finally:
        db.close()


def explain_finding(finding_id: int) -> dict[str, Any]:
    fid = int(finding_id)
    from sentinelseo.checks.registry import get_all_checks
    from sentinelseo.checks.site_level.registry import get_site_level_checks

    _ensure_db()
    _check_titles()
    db = SessionLocal()
    try:
        issue = db.query(Issue).filter(Issue.id == fid).first()
        if issue is None:
            raise ValueError(f"Finding {fid} not found")
        page_spec = get_all_checks().get(issue.check_id)
        site_spec = get_site_level_checks().get(issue.check_id) if page_spec is None else None
        spec_obj: Any = None
        if page_spec is not None:
            spec_obj = page_spec[0]
        elif site_spec is not None:
            spec_obj = site_spec[0]
        ids = list(issue.affected_url_ids or [])
        rows = (
            db.query(URL).filter(URL.id.in_(ids)).all() if ids else []
        )
        pages = [u.address for u in rows]
        return {
            "finding_id": issue.id,
            "crawl_id": issue.crawl_id,
            "check_id": issue.check_id,
            "title": spec_obj.title if spec_obj else issue.check_id,
            "domain": spec_obj.domain if spec_obj else "",
            "description": _trim(spec_obj.description, 400) if spec_obj else "",
            "severity": issue.severity,
            "tier": issue.tier,
            "status": issue.status,
            "auto_fixable": issue.tier != "FLAG",
            "why_it_matters": _trim(issue.why_it_matters or (spec_obj.why_it_matters if spec_obj else ""), 500),
            "recommended_fix": _trim(issue.recommended_fix, 500),
            "affected_count": len(ids),
            "affected_pages": pages[:25],
            "evidence": _compact(issue.evidence or {}),
        }
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Structure questions
# --------------------------------------------------------------------------- #
def get_link_graph(crawl_id: int, url: str = "", limit: int = 30) -> dict[str, Any]:
    cid = int(crawl_id)
    _ensure_db()
    limit = max(1, min(int(limit or 30), 100))
    db = SessionLocal()
    try:
        crawl = db.query(Crawl).filter(Crawl.id == cid).first()
        if crawl is None:
            raise ValueError(f"Crawl {cid} not found")
        rows = db.query(URL).filter(URL.crawl_id == cid).all()
        if url:
            target = normalize_url(url) if "://" not in url and url.startswith("http") else url.strip()
            row = next((r for r in rows if r.address == target), None)
            if row is None:
                raise ValueError(f"URL not in crawl {cid}: {url}")
            outgoing = list(row.internal_links or [])
            incoming = [
                r.address for r in rows
                if target in (r.internal_links or [])
            ]
            return {
                "crawl_id": cid, "url": target, "status": row.status,
                "depth": row.depth, "title": row.title,
                "inlink_count": len(incoming), "outlink_count": len(outgoing),
                "incoming": incoming[:limit], "outgoing": outgoing[:limit],
            }
        edges = sum(len(r.internal_links or []) for r in rows)
        orphans = [r.address for r in rows if r.status == 200 and not r.inlink_count]
        top = sorted(rows, key=lambda r: -(r.inlink_count or 0))[:limit]
        depth_counts: dict[str, int] = {}
        for r in rows:
            key = str(r.depth if r.depth is not None else "?")
            depth_counts[key] = depth_counts.get(key, 0) + 1
        return {
            "crawl_id": cid,
            "pages": len(rows),
            "internal_edges": edges,
            "orphan_count": len(orphans),
            "depth_distribution": depth_counts,
            "top_linked": [
                {"url": r.address, "inlinks": r.inlink_count or 0, "depth": r.depth}
                for r in top
            ],
        }
    finally:
        db.close()


def get_orphans(crawl_id: int, limit: int = 50) -> dict[str, Any]:
    cid = int(crawl_id)
    _ensure_db()
    limit = max(1, min(int(limit or 50), 200))
    db = SessionLocal()
    try:
        if db.query(Crawl).filter(Crawl.id == cid).first() is None:
            raise ValueError(f"Crawl {cid} not found")
        rows = (
            db.query(URL)
            .filter(URL.crawl_id == cid, URL.status == 200)
            .order_by(URL.inlink_count.asc())
            .all()
        )
        orphans = [r for r in rows if not r.inlink_count]
        return {
            "crawl_id": cid,
            "total": len(orphans),
            "returned": min(len(orphans), limit),
            "orphans": [
                {"url": r.address, "title": r.title, "depth": r.depth}
                for r in orphans[:limit]
            ],
        }
    finally:
        db.close()


def get_duplicates(crawl_id: int, limit: int = 50) -> dict[str, Any]:
    cid = int(crawl_id)
    _ensure_db()
    limit = max(1, min(int(limit or 50), 100))
    db = SessionLocal()
    try:
        if db.query(Crawl).filter(Crawl.id == cid).first() is None:
            raise ValueError(f"Crawl {cid} not found")
        rows = (
            db.query(URL)
            .filter(URL.crawl_id == cid, URL.status == 200)
            .all()
        )
        exact: dict[str, list[str]] = {}
        near: dict[str, list[str]] = {}
        for r in rows:
            if r.content_hash:
                exact.setdefault(r.content_hash, []).append(r.address)
            if r.near_dup_cluster:
                near.setdefault(r.near_dup_cluster, []).append(r.address)
        groups: list[dict[str, Any]] = []
        for h, urls in exact.items():
            if len(urls) > 1:
                groups.append({"kind": "exact", "cluster": h, "count": len(urls), "urls": urls[:10]})
        for c, urls in near.items():
            if len(urls) > 1:
                groups.append({"kind": "near", "cluster": c, "count": len(urls), "urls": urls[:10]})
        groups.sort(key=lambda g: (-int(g["count"]), str(g["kind"])))
        return {
            "crawl_id": cid,
            "group_count": len(groups),
            "groups": groups[:limit],
        }
    finally:
        db.close()


def get_redirect_chains(crawl_id: int, limit: int = 50) -> dict[str, Any]:
    cid = int(crawl_id)
    _ensure_db()
    limit = max(1, min(int(limit or 50), 200))
    db = SessionLocal()
    try:
        if db.query(Crawl).filter(Crawl.id == cid).first() is None:
            raise ValueError(f"Crawl {cid} not found")
        rows = db.query(URL).filter(URL.crawl_id == cid).all()
        chains: list[dict[str, Any]] = []
        for r in rows:
            chain = list(r.redirect_chain or [])
            if chain or (r.status and 300 <= int(r.status) < 400):
                hops = max(0, len(chain) - 1)
                chains.append({
                    "url": r.address, "status": r.status, "hops": hops,
                    "final_url": chain[-1] if chain else r.address,
                    "chain": chain[:12],
                })
        chains.sort(key=lambda c: (-int(c["hops"]), str(c["url"])))
        return {
            "crawl_id": cid,
            "total": len(chains),
            "chains": chains[:limit],
        }
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# AI, comparison and reports
# --------------------------------------------------------------------------- #
def ai_fix_plan(crawl_id: int, language: str = "en") -> dict[str, Any]:
    from sentinelseo.ai.features import fix_plan_for_crawl

    _ensure_db()
    return fix_plan_for_crawl(int(crawl_id))


def compare_crawls(crawl_id_a: int, crawl_id_b: int) -> dict[str, Any]:
    _ensure_db()
    return _diff_crawls(int(crawl_id_a), int(crawl_id_b))


def export_report(crawl_id: int, fmt: str = "html", language: str = "en") -> dict[str, Any]:
    """Reports are written in English. The ``language`` argument is kept for
    backwards compatibility and ignored."""
    cid = int(crawl_id)
    kind = (fmt or "html").strip().lower()
    if kind not in ("html", "pdf"):
        raise ValueError("format must be 'html' or 'pdf'")
    lang = "en"
    _ensure_db()
    out_dir = Path(
        os.environ.get("SCRAWLY_MCP_EXPORT_DIR") or tempfile.gettempdir()
    ) / "scrawly_reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    generator = ReportGenerator()
    if kind == "pdf":
        path = out_dir / f"scrawly_report_{cid}_{lang}.pdf"
        generator.generate_pdf(cid, str(path))
        return {
            "status": "generated", "format": "pdf", "language": lang,
            "path": str(path), "bytes": path.stat().st_size,
        }
    html = generator.generate_html(cid)
    path = out_dir / f"scrawly_report_{cid}_{lang}.html"
    path.write_text(html, encoding="utf-8")
    return {
        "status": "generated", "format": "html", "language": lang,
        "path": str(path), "bytes": len(html.encode("utf-8")),
    }
