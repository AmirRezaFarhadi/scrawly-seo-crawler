"""Crawls API routes (moved from api.py, WS2)."""
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()  # pick up .env (PSI key, GSC creds, WP fix credentials)
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from sentinelseo.checks import load_all_checks
from sentinelseo.checks.site_level.registry import get_site_level_checks
from sentinelseo.db.models import (
    URL,
    Client,
    ConfigProfile,
    Crawl,
    Issue,
    Resource,
)
from sentinelseo.db.session import (
    SessionLocal,
    set_current_owner,
)
from sentinelseo.web.core import (
    _SEVERITY_ORDER,
    CRAWL_CONFIG_DEFAULTS,
    _category_for,
    _crawl_owner,
    _load_settings,
    _purge_crawl,
    _require_crawl_authz,
    _url_diff,
    _url_template,
    active_tasks,
    api_do_audit,
    cancel_crawl_task,
)

router = APIRouter()


@router.post("/api/crawls/{crawl_id}/cancel")
def cancel_crawl(crawl_id: int) -> dict[str, Any]:
    """Ask a running crawl to stop (cooperative; persisted rows are kept)."""
    if cancel_crawl_task(crawl_id):
        return {"crawl_id": crawl_id, "status": "cancelling"}
    db = SessionLocal()
    try:
        crawl = db.query(Crawl).filter(Crawl.id == crawl_id).first()
        if not crawl:
            raise HTTPException(status_code=404, detail="Crawl not found")
        return {"crawl_id": crawl_id, "status": "not_running"}
    finally:
        db.close()


@router.delete("/api/crawls/{crawl_id}")
def delete_crawl(crawl_id: int) -> dict[str, Any]:
    """Delete one audit and everything it produced.

    Separate from deleting a client: a user usually wants to discard a single
    bad or superseded run (a mis-configured crawl, a duplicate) while keeping
    the site connected and its other audits intact.
    """
    db = SessionLocal()
    try:
        crawl = db.query(Crawl).filter(Crawl.id == crawl_id).first()
        if not crawl:
            raise HTTPException(status_code=404, detail="Crawl not found")
        removed = _purge_crawl(db, crawl_id)
        db.commit()
        return {"deleted": crawl_id, "removed": removed}
    finally:
        db.close()


@router.post("/api/audit/start")
async def start_audit(data: dict[str, Any], background_tasks: BackgroundTasks,
                      request: Request) -> dict[str, Any]:
    # Crawl gate (see web/crawl_gate.py), then scope the crawl's data.
    claims = _require_crawl_authz(request)
    owner = _crawl_owner(claims)
    set_current_owner(owner)
    client_id = data.get("client_id")
    # CRAWL_CONFIG_DEFAULTS is the floor so newer keys always resolve, even for
    # profiles/settings saved before those keys existed.
    settings = {**CRAWL_CONFIG_DEFAULTS, **_load_settings()}
    # A chosen profile is the config base; the saved defaults fill any gaps.
    profile_id = data.get("profile_id")
    if profile_id:
        pdb = SessionLocal()
        prof = pdb.query(ConfigProfile).filter(ConfigProfile.id == profile_id).first()
        pdb.close()
        if prof:
            settings = {**settings, **(prof.data or {})}
    # Per-run request fields override everything.
    # Carry the entire config surface: per-run request field wins, else the
    # resolved profile/settings value, else the default. (Adding a new key to
    # CRAWL_CONFIG_DEFAULTS makes it flow through automatically.)
    config = {k: data.get(k, settings.get(k)) for k in CRAWL_CONFIG_DEFAULTS}
    config["psi_sample"] = data.get("psi_sample", 3)

    db = SessionLocal()
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        db.close()
        raise HTTPException(status_code=404, detail="Client not found")

    # Gate: a client must be connected via *some* method before auditing. Any
    # method qualifies for read-only audit (URL-only works for any tech stack);
    # write/agentic fixes remain gated on the WordPress Connector (see fix flow).
    # The anonymous public window (POST /api/public/audit) has its own path and
    # bypasses this entirely.
    wp_connected = bool(client.wp_connection_key) or bool(
        settings.get("wp_connection_key") or os.environ.get("SCRAWLY_WP_KEY")
    )
    connected = wp_connected or bool(client.connection_method)
    if not connected:
        db.close()
        raise HTTPException(
            status_code=400,
            detail="Connect this site (choose a connection method) before auditing.",
        )

    # Carry the client's detected stack onto the crawl so agent fix prompts can
    # be rendered for the right platform (see _resolve_stack).
    config["stack"] = str((client.detected_stack or {}).get("stack") or "")
    config["subcategory"] = str((client.detected_stack or {}).get("subcategory") or "")

    crawl_record = Crawl(client_id=client.id, target_url=client.base_url, config=config)
    db.add(crawl_record)
    db.commit()
    db.refresh(crawl_record)

    active_tasks[crawl_record.id] = {"status": "Starting...", "progress": 0}
    background_tasks.add_task(api_do_audit, crawl_record.id, client.base_url,
                             crawl_record.config, owner)

    db.close()
    return {"crawl_id": crawl_record.id, "message": "Audit started"}


@router.get("/api/audit/status/{crawl_id}")
def get_audit_status(crawl_id: int) -> dict[str, Any]:
    import time as _time
    status = dict(active_tasks.get(crawl_id, {"status": "Unknown", "progress": 0}))
    # Snapshot mutable telemetry (mutated by the crawl worker on another thread)
    # into private copies so JSON serialization can't race with a live crawl.
    for _k, _v in list(status.items()):
        if isinstance(_v, list):
            status[_k] = list(_v)
        elif isinstance(_v, dict):
            status[_k] = dict(_v)
    started = status.pop("started_at", None)
    if started:
        elapsed = max(0.001, _time.time() - started)
        status["elapsed_s"] = round(elapsed, 1)
        status["pages_per_sec"] = round((status.get("crawled", 0) or 0) / elapsed, 2)
    return status


@router.get("/api/crawls")
def get_crawls(include_public: bool = False) -> list[dict[str, Any]]:
    db = SessionLocal()
    crawls = db.query(Crawl).order_by(Crawl.id.desc()).all()
    clients = {c.id: c for c in db.query(Client).all()}
    res = []
    for c in crawls:
        client = clients.get(c.client_id)
        is_public = bool(client and client.is_public)
        if is_public and not include_public:
            continue  # anonymous public-window audits are hidden from the agency list
        res.append({
            "id": c.id,
            "client_id": c.client_id,
            "client_name": "Public audit" if is_public else (client.name if client else "Unknown"),
            "base_url": c.target_url or (client.base_url if client else ""),
            "target_url": c.target_url or "",
            "public": is_public,
            "started_at": c.started_at,
            "url_count": c.url_count,
        })
    db.close()
    return res


@router.get("/api/dashboard/{crawl_id}")
def get_dashboard(crawl_id: int) -> dict[str, Any]:
    """Compact, chart-ready aggregation for the crawl dashboard.

    One server-side call replaces the client fetching every URL row and
    recomputing tiles/charts. Also serves as the AI assistant's context digest
    (Milestone D). All counts are derived from the persisted URL + Issue rows.
    """
    db = SessionLocal()
    try:
        crawl = db.query(Crawl).filter(Crawl.id == crawl_id).first()
        urls = db.query(URL).filter(URL.crawl_id == crawl_id).all()
        issues = db.query(Issue).filter(Issue.crawl_id == crawl_id).all()

        total = len(urls)
        indexable = sum(1 for u in urls if u.indexable)
        non_indexable = total - indexable

        status_classes = {"2xx": 0, "3xx": 0, "4xx": 0, "5xx": 0, "other": 0}
        depth_counts: dict[int, int] = {}
        segment_counts: dict[str, int] = {}
        reason_counts: dict[str, int] = {}
        broken = 0
        depth_sum = 0
        depth_n = 0
        word_sum = 0
        word_n = 0
        thin_pages = 0
        read_sum = 0.0
        read_n = 0
        lcp_sum = 0.0
        lcp_n = 0
        cls_sum = 0.0
        cls_n = 0
        for u in urls:
            st = u.status or 0
            if 200 <= st < 300:
                status_classes["2xx"] += 1
            elif 300 <= st < 400:
                status_classes["3xx"] += 1
            elif 400 <= st < 500:
                status_classes["4xx"] += 1
                broken += 1
            elif st >= 500:
                status_classes["5xx"] += 1
                broken += 1
            else:
                status_classes["other"] += 1
            if u.depth is not None:
                depth_counts[u.depth] = depth_counts.get(u.depth, 0) + 1
                depth_sum += u.depth
                depth_n += 1
            seg = getattr(u, "segment", None)
            if seg:
                segment_counts[seg] = segment_counts.get(seg, 0) + 1
            # Content stats — only meaningful for indexable HTML pages (2xx).
            if u.indexable and 200 <= st < 300:
                wc = u.word_count or 0
                word_sum += wc
                word_n += 1
                if wc < 200:
                    thin_pages += 1
            if not u.indexable:
                reason = (u.indexability_reason or "Non-indexable").strip() or "Non-indexable"
                reason_counts[reason] = reason_counts.get(reason, 0) + 1
            if u.readability is not None:
                read_sum += u.readability
                read_n += 1
            if u.lcp_s is not None:
                lcp_sum += u.lcp_s
                lcp_n += 1
            if u.cls is not None:
                cls_sum += u.cls
                cls_n += 1

        # Issue rows are already one per check_id per crawl (grouped at persist
        # time), so a straight tally reflects distinct findings.
        severity: dict[str, int] = dict.fromkeys(_SEVERITY_ORDER, 0)
        category_counts: dict[str, int] = {}
        tiers: dict[str, int] = {"AUTO": 0, "REVIEW": 0, "FLAG": 0}
        for i in issues:
            if i.severity in severity:
                severity[i.severity] += 1
            cat = _category_for(i.check_id)
            category_counts[cat] = category_counts.get(cat, 0) + 1
            if i.tier in tiers:
                tiers[i.tier] += 1

        avg_depth = round(depth_sum / depth_n, 1) if depth_n else 0.0
        indexable_ratio = (indexable / total) if total else 0.0

        # Composite health (0-100) — page-coverage model shared with the report.
        from sentinelseo.audit.health import compute_health
        health = compute_health(total, indexable, broken, issues)

        depth_hist = [{"depth": d, "count": depth_counts[d]} for d in sorted(depth_counts)]
        segments = [
            {"name": k, "count": v}
            for k, v in sorted(segment_counts.items(), key=lambda kv: kv[1], reverse=True)
        ]
        categories = [
            {"category": k, "count": v}
            for k, v in sorted(category_counts.items(), key=lambda kv: kv[1], reverse=True)
        ]
        indexability_reasons = [
            {"reason": k, "count": v}
            for k, v in sorted(reason_counts.items(), key=lambda kv: kv[1], reverse=True)
        ]

        return {
            "crawl_id": crawl_id,
            "target_url": (crawl.target_url if crawl else "") or "",
            "started_at": crawl.started_at.isoformat() if crawl and crawl.started_at else None,
            "health_score": health,
            "totals": {
                "urls": total,
                "indexable": indexable,
                "non_indexable": non_indexable,
                "broken": broken,
                "redirects": status_classes["3xx"],
                "avg_depth": avg_depth,
                "issues": len(issues),
            },
            "indexable_pct": round(indexable_ratio * 100),
            "status_classes": status_classes,
            "severity": severity,
            "tiers": tiers,
            "issue_categories": categories,
            "segments": segments,
            "depth_histogram": depth_hist,
            "indexability_reasons": indexability_reasons,
            "content": {
                "avg_words": round(word_sum / word_n) if word_n else 0,
                "thin_pages": thin_pages,
                "avg_readability": round(read_sum / read_n, 1) if read_n else None,
            },
            "cwv": {
                "avg_lcp_s": round(lcp_sum / lcp_n, 2) if lcp_n else None,
                "avg_cls": round(cls_sum / cls_n, 3) if cls_n else None,
                "samples": lcp_n,
            },
        }
    finally:
        db.close()


@router.get("/api/issues/{crawl_id}")
def get_issues(crawl_id: int) -> list[dict[str, Any]]:
    db = SessionLocal()
    issues = db.query(Issue).filter(Issue.crawl_id == crawl_id).all()

    # Checks are autoloaded at boot; call is idempotent (belt and suspenders).
    load_all_checks()
    from sentinelseo.checks.registry import get_all_checks
    all_checks = get_all_checks()
    site_level_checks = get_site_level_checks()

    res: dict[str, dict[str, Any]] = {}
    for issue in issues:
        if issue.check_id not in res:
            spec = None
            if issue.check_id in all_checks:
                spec = all_checks[issue.check_id][0]
            elif issue.check_id in site_level_checks:
                spec = site_level_checks[issue.check_id][0]

            # Prefer the rationale/fix stored with the finding; fall back to spec.
            why = issue.why_it_matters or (spec.why_it_matters if spec else None)
            fix = issue.recommended_fix or (
                getattr(spec, "fix_template", None) if spec else None
            )
            res[issue.check_id] = {
                "id": issue.id,
                "check_id": issue.check_id,
                "title": spec.title if spec else issue.check_id,
                "domain": spec.domain if spec else "Other",
                "category": _category_for(issue.check_id),
                "severity": issue.severity,
                "tier": issue.tier,
                "status": issue.status,
                "affected_url_ids": list(issue.affected_url_ids)
                if issue.affected_url_ids
                else [],
                "why_it_matters": why or "No rationale provided.",
                "recommended_fix": fix or "",
                "evidence": issue.evidence or {},
            }
        elif issue.affected_url_ids:
            merged = set(res[issue.check_id]["affected_url_ids"]) | set(
                issue.affected_url_ids
            )
            res[issue.check_id]["affected_url_ids"] = list(merged)

    db.close()
    return list(res.values())


@router.get("/api/urls/{crawl_id}")
def get_urls(crawl_id: int) -> list[dict[str, Any]]:
    db = SessionLocal()
    urls = db.query(URL).filter(URL.crawl_id == crawl_id).all()
    res = []
    for u in urls:
        res.append({
            "id": u.id,
            "address": u.address,
            "status": u.status,
            "title": u.title,
            "meta_desc": u.meta_desc,
            "canonical": u.canonical,
            "indexable": u.indexable,
            "indexability_reason": u.indexability_reason,
            "pdf_properties": u.pdf_properties or None,
            "segment": u.segment or None,
            "ga4": u.ga4 or None,
            "spelling": u.spelling or None,
            "js_errors": u.js_errors or None,
            "word_count": u.word_count,
            "readability": u.readability,
            "text_to_code": u.text_to_code,
            "forms_count": u.forms_count,
            "microdata_types": u.microdata_types or [],
            "rdfa_types": u.rdfa_types or [],
            "last_modified": u.last_modified,
            "custom_data": u.custom_data or {},
            "prev_url": u.prev_url,
            "next_url": u.next_url,
            "amp_url": u.amp_url,
            "mobile_alternate": u.mobile_alternate,
            "cookies": u.cookies or [],
            "pagerank": u.pagerank,
            "depth": u.depth,
            "lcp_s": u.lcp_s,
            "cls": u.cls,
            "inp_ms": u.inp_ms,
            "gsc_impressions": u.gsc_impressions,
            "gsc_clicks": u.gsc_clicks,
            "redirect_chain": u.redirect_chain or [],
            "render_diff": u.render_diff or [],
            "inlink_count": u.inlink_count,
            "outlink_count": u.outlink_count,
            "meta_robots": u.meta_robots,
            "x_robots": u.x_robots,
            "h1": u.h1,
            "h2": u.h2,
            "images": u.images,
            "jsonld": u.jsonld,
            "internal_links": u.internal_links or [],
        })
    db.close()
    return res


@router.get("/api/screenshot")
async def screenshot(url: str, device: str = "desktop") -> Response:
    """Render a page on demand and return a PNG (desktop or mobile preset)."""
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="A valid http(s) URL is required.")
    if device not in ("desktop", "mobile"):
        device = "desktop"
    timeout_s = float(_load_settings().get("render_timeout_s", 15) or 15)
    try:
        from sentinelseo.crawl.screenshot import capture_screenshot

        png = await capture_screenshot(url, device, timeout_s=timeout_s)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Render failed: {str(e)[:200]}") from e
    return Response(
        content=png, media_type="image/png", headers={"Cache-Control": "no-store"}
    )


@router.get("/api/resources/{crawl_id}")
def get_resources(crawl_id: int) -> dict[str, Any]:
    """CSS / JS / media sub-resources discovered + HEAD-checked during the crawl,
    with per-type + broken (4xx/5xx/0) summaries for the Resources view."""
    db = SessionLocal()
    rows = db.query(Resource).filter(Resource.crawl_id == crawl_id).all()
    db.close()
    items = [{
        "url": r.url, "type": r.type, "status": r.status,
        "content_type": r.content_type, "size": r.size, "ref_count": r.ref_count,
        "broken": (r.status is not None and (r.status == 0 or r.status >= 400)),
    } for r in rows]
    summary: dict[str, Any] = {"total": len(items), "broken": sum(1 for i in items if i["broken"])}
    for t in ("css", "js", "media"):
        tv = [i for i in items if i["type"] == t]
        summary[t] = {"count": len(tv), "broken": sum(1 for i in tv if i["broken"])}
    return {"resources": items, "summary": summary}


@router.get("/api/graph/{crawl_id}")
def get_graph(crawl_id: int) -> dict[str, list[dict[str, Any]]]:
    """Nodes + edges for the site-architecture visualization.

    Edges come from each URL's persisted `internal_links` (only edges whose
    target is another crawled page are kept). Nodes carry status/indexability/
    depth so the UI can colour them.
    """
    db = SessionLocal()
    urls = db.query(URL).filter(URL.crawl_id == crawl_id).all()
    issues = db.query(Issue).filter(Issue.crawl_id == crawl_id).all()
    db.close()

    # Per-URL issue rollup (count + worst severity) so the graph can flag pages.
    sev_rank = {"Info": 1, "Low": 2, "Medium": 3, "High": 4, "Critical": 5}
    id_to_addr = {u.id: u.address for u in urls}
    node_issue: dict[str, dict[str, Any]] = {}
    for iss in issues:
        for uid in (iss.affected_url_ids or []):
            addr = id_to_addr.get(uid)
            if not addr:
                continue
            ni = node_issue.setdefault(addr, {"count": 0, "sev": "", "checks": []})
            ni["count"] += 1
            ni["checks"].append(iss.check_id)
            if sev_rank.get(iss.severity, 0) > sev_rank.get(ni["sev"], 0):
                ni["sev"] = iss.severity

    def _n(u: str) -> str:
        return (u or "").split("#")[0].rstrip("/").lower()

    by_addr = {u.address: u for u in urls}
    nodes = []
    for u in urls:
        st = u.status or 0
        ni = node_issue.get(u.address, {})
        canon = bool(u.canonical and _n(u.canonical) != _n(u.address))
        nodes.append({
            "id": u.address,
            "status": u.status,
            "indexable": bool(u.indexable),
            "depth": u.depth,
            "inlinks": u.inlink_count,
            "outlinks": u.outlink_count,
            "pagerank": u.pagerank,
            "words": u.word_count,
            "title": u.title,
            "segment": u.segment or None,
            "canonicalized": canon,
            "broken": st >= 400,
            "redirect": 300 <= st < 400,
            "orphan": (u.inlink_count or 0) == 0 and (u.depth or 0) != 0,
            "issues": ni.get("count", 0),
            "severity": ni.get("sev", ""),
            "checks": ni.get("checks", [])[:8],
        })

    edges = []
    seen: set[tuple[str, str]] = set()
    for u in urls:
        for target in (u.internal_links or []):
            if target in by_addr and target != u.address:
                key = (u.address, target)
                if key not in seen:
                    seen.add(key)
                    tgt = by_addr[target]
                    edges.append({
                        "source": u.address,
                        "target": target,
                        "broken": (tgt.status or 0) >= 400,
                    })
    return {"nodes": nodes, "edges": edges}


@router.get("/api/export/{crawl_id}")
def export_issues(crawl_id: int, format: str = "csv") -> Response:
    """Developer export (FR-R3): one row per (issue, affected URL) as CSV or JSON."""
    db = SessionLocal()
    issues = db.query(Issue).filter(Issue.crawl_id == crawl_id).all()
    url_map = {
        u.id: u.address
        for u in db.query(URL).filter(URL.crawl_id == crawl_id).all()
    }
    db.close()

    load_all_checks()
    from sentinelseo.checks.registry import get_all_checks
    all_checks = get_all_checks()
    site_checks = get_site_level_checks()

    fields = ["check_id", "title", "domain", "category", "severity", "tier",
              "url", "template", "why_it_matters", "recommended_fix"]
    rows = []
    for i in issues:
        spec = (all_checks.get(i.check_id) or site_checks.get(i.check_id) or (None,))[0]
        addrs = [url_map.get(x, "") for x in (i.affected_url_ids or [])] or [""]
        for addr in addrs:
            rows.append({
                "check_id": i.check_id,
                "title": spec.title if spec else i.check_id,
                "domain": spec.domain if spec else "",
                "category": _category_for(i.check_id),
                "severity": i.severity,
                "tier": i.tier,
                "url": addr,
                "template": _url_template(addr) if addr else "",
                "why_it_matters": i.why_it_matters or "",
                "recommended_fix": i.recommended_fix or "",
            })

    if format == "json":
        return JSONResponse(rows)

    import csv
    import io
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=scrawly_crawl_{crawl_id}.csv"},  # noqa: E501
    )


@router.get("/api/compare")
def compare_crawls(crawl1: int, crawl2: int) -> dict[str, Any]:
    db = SessionLocal()
    issues1 = db.query(Issue).filter(Issue.crawl_id == crawl1).all()
    issues2 = db.query(Issue).filter(Issue.crawl_id == crawl2).all()

    rows1 = db.query(URL).filter(URL.crawl_id == crawl1).all()
    rows2 = db.query(URL).filter(URL.crawl_id == crawl2).all()
    url_map1 = {u.id: u.address for u in rows1}
    url_map2 = {u.id: u.address for u in rows2}
    urls_diff = _url_diff(rows1, rows2)

    db.close()

    def make_issue_map(issues: list[Issue], url_map: dict[int, str]) -> dict[str, Issue]:
        issue_map: dict[str, Issue] = {}
        for issue in issues:
            for url_id in issue.affected_url_ids:
                addr = url_map.get(url_id, "unknown")
                key = f"{issue.check_id}:{addr}"
                issue_map[key] = issue
        return issue_map

    map1 = make_issue_map(issues1, url_map1)
    map2 = make_issue_map(issues2, url_map2)

    resolved = []
    for k in map1:
        if k not in map2:
            resolved.append(k)

    new_issues = []
    for k in map2:
        if k not in map1:
            new_issues.append(k)

    # Regressions = newly-introduced Critical/High issues (the ones worth alerting).
    regressions = [
        {"key": k, "check_id": map2[k].check_id, "severity": map2[k].severity}
        for k in new_issues
        if map2[k].severity in ("Critical", "High")
    ]

    return {
        "resolved": resolved,
        "new": new_issues,
        "regressions": regressions,
        "summary": {
            "resolved": len(resolved),
            "new": len(new_issues),
            "regressions": len(regressions),
            **urls_diff["summary"],
        },
        # URL-level diff (SF Compare mode): what appeared / vanished / changed.
        "urls": urls_diff,
    }
