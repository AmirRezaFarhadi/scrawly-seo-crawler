"""Scrawly MCP server (WS5).

Read-only by default: every tool that only inspects data can be called freely.
Write tools (`apply_fix`, `create_redirect`, `revert`) require ``confirm=True``
and a WordPress host listed in ``SCRAWLY_MCP_ALLOWED_HOSTS``. Results are kept
small and paginated so they fit a model's context window.

Transport: stdio by default; set ``SCRAWLY_MCP_TRANSPORT=http`` (or
``streamable-http``) to serve streamable HTTP. Remote HTTP requires a bearer
token in ``SCRAWLY_MCP_TOKEN`` unless bound to loopback.
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from fastmcp import FastMCP

from sentinelseo.db.models import URL, Client, Crawl, Fix, Issue
from sentinelseo.db.session import SessionLocal
from sentinelseo.enrichment.psi_lighthouse import PSILighthouseEnricher
from sentinelseo.mcp import engine
from sentinelseo.wp.client import WPClient
from sentinelseo.wp.fixes import WPFixer

mcp = FastMCP(
    "Scrawly",
    instructions=(
        "Scrawly is a technical SEO crawler and auditor. Start with start_crawl(url) "
        "for a site audit (returns a crawl_id; poll crawl_status), or audit_url(url), "
        "audit_html(html, url), audit_directory(path, base_url) and audit_wordpress(site_url) "
        "for quick single-source audits. Then use get_site_summary, search_findings, "
        "explain_finding, get_link_graph, get_orphans, get_duplicates, get_redirect_chains, "
        "ai_fix_plan, compare_crawls and export_report. Read tools are safe to call; write "
        "tools (apply_fix, create_redirect, revert) need confirm=True and a host listed in "
        "SCRAWLY_MCP_ALLOWED_HOSTS."
    ),
)


def _get_fixer() -> WPFixer:
    """Instantiate the WordPress fixer using environment variables.

    Write tools are default-deny: SCRAWLY_MCP_ALLOWED_HOSTS must list the target
    host (comma-separated), otherwise the call is refused before any network I/O.
    """
    wp_url = os.environ.get("SCRAWLY_WP_URL", "http://localhost:8080")
    wp_user = os.environ.get("SCRAWLY_WP_USER")
    wp_pass = os.environ.get("SCRAWLY_WP_APP_PASS")

    allowed = [
        h.strip().lower()
        for h in (os.environ.get("SCRAWLY_MCP_ALLOWED_HOSTS") or "").split(",")
        if h.strip()
    ]
    if not allowed:
        raise ValueError(
            "Write tools are disabled: set SCRAWLY_MCP_ALLOWED_HOSTS to the "
            "WordPress host(s) you allow writes to (comma-separated)."
        )
    host = (urlparse(wp_url).hostname or "").lower()
    if host not in allowed:
        raise ValueError(
            f"WordPress host '{host}' is not in SCRAWLY_MCP_ALLOWED_HOSTS; "
            "write tools are blocked for this target."
        )

    if not wp_user or not wp_pass:
        raise ValueError(
            "WordPress credentials not configured. "
            "Set SCRAWLY_WP_USER and SCRAWLY_WP_APP_PASS."
        )

    client = WPClient(wp_url, wp_user, wp_pass)
    client.detect_seo_plugins()
    return WPFixer(client)


# --------------------------------------------------------------------------- #
# Crawl lifecycle
# --------------------------------------------------------------------------- #
@mcp.tool()
def start_crawl(
    url: str, max_pages: int = 50, render_js: bool = False, profile: str = ""
) -> Dict[str, Any]:
    """Start a full site audit for `url` and return its crawl_id immediately.

    Use this when you need a multi-page audit (health score, site-wide findings,
    link graph). It runs in the background: poll `crawl_status(crawl_id)` until
    phase is "complete", then call `get_site_summary(crawl_id)`.
    `max_pages` caps crawled pages (1-2000). `render_js` enables headless-browser
    rendering for JavaScript sites (slower). `profile` is an optional saved config
    profile name or tech preset (e.g. "wordpress", "shopify", "nextjs").
    Returns {crawl_id, status, url, max_pages, via}.
    """
    return engine.start_crawl(url, max_pages=max_pages, render_js=render_js, profile=profile)


@mcp.tool()
def crawl_status(crawl_id: int) -> Dict[str, Any]:
    """Check progress of a crawl started with `start_crawl`.

    Returns {crawl_id, status, progress (0-100), phase, pages_crawled, issues,
    target_url, ...}. Call repeatedly (e.g. every few seconds) until status is
    "Complete" (or phase is "failed"/"cancelled").
    """
    return engine.crawl_status(crawl_id)


@mcp.tool()
def cancel_crawl(crawl_id: int) -> Dict[str, Any]:
    """Ask a running crawl to stop cooperatively.

    The crawler drains its queue and skips remaining pipeline stages; rows
    already persisted are kept. Returns {crawl_id, status: "cancelling"} when a
    live task was signalled, or status "not_running" if nothing is running.
    """
    return engine.cancel_crawl(crawl_id)


# --------------------------------------------------------------------------- #
# Existing read-only tools
# --------------------------------------------------------------------------- #
@mcp.tool()
def list_crawls(limit: int = 20) -> List[Dict[str, Any]]:
    """List the most recent audits (newest first) with their crawl ids.

    Use this to discover crawl_ids before calling `get_site_summary`,
    `search_findings` or the structure tools. Returns a list of
    {crawl_id, site, target_url, started_at, pages}.
    """
    db = SessionLocal()
    try:
        crawls = db.query(Crawl).order_by(Crawl.id.desc()).limit(max(1, min(limit, 200))).all()
        names = {c.id: c.name for c in db.query(Client).all()}
        return [
            {"crawl_id": c.id, "site": names.get(c.client_id, ""), "target_url": c.target_url,
             "started_at": c.started_at.isoformat() if c.started_at else None,
             "pages": c.url_count}
            for c in crawls
        ]
    finally:
        db.close()


@mcp.tool()
def get_issues(
    crawl_id: int, severity: Optional[str] = None, tier: Optional[str] = None
) -> List[Dict[str, Any]]:
    """List findings for a crawl, optionally filtered by severity and/or tier.

    Prefer `search_findings` for keyword/domain filtering and pagination; this
    convenience tool returns the compact list {id, check_id, severity, tier,
    affected_count}. `severity` is one of Critical/High/Medium/Low/Info.
    """
    db = SessionLocal()
    try:
        query = db.query(Issue).filter(Issue.crawl_id == crawl_id)
        if severity:
            query = query.filter(Issue.severity == severity)
        if tier:
            query = query.filter(Issue.tier == tier)
        issues = query.all()
        return [
            {"id": i.id, "check_id": i.check_id, "severity": i.severity, "tier": i.tier,
             "affected_count": len(i.affected_url_ids or [])}
            for i in issues
        ]
    finally:
        db.close()


@mcp.tool()
def get_page_detail(url_id: int) -> Dict[str, Any]:
    """Fetch stored crawl data for one crawled page by its numeric URL row id.

    Use after `search_findings` or the dashboard to inspect a specific page.
    Returns {id, address, status, title, meta_desc, canonical, depth, inlinks}.
    """
    db = SessionLocal()
    try:
        url = db.query(URL).filter(URL.id == url_id).first()
        if not url:
            return {"error": "URL not found"}
        return {
            "id": url.id,
            "address": url.address,
            "status": url.status,
            "title": url.title,
            "meta_desc": url.meta_desc,
            "canonical": url.canonical,
            "depth": url.depth,
            "inlinks": url.inlink_count,
        }
    finally:
        db.close()


@mcp.tool()
def run_lighthouse(url: str) -> Dict[str, Any]:
    """Run PageSpeed Insights (Lighthouse + CrUX) for a single URL.

    Requires PAGESPEED_API_KEY in the environment; returns the metrics dict or
    {"available": false, ...} when the key is missing or the API fails.
    """
    enricher = PSILighthouseEnricher()
    return enricher.fetch_metrics(url)


@mcp.tool()
def check_ai_access(url: str) -> Dict[str, Any]:
    """Per-crawler allow/block matrix for AI bots (robots.txt + live fetch).

    Shows whether GPTBot, ClaudeBot, PerplexityBot, Google-Extended and similar
    agents may crawl `url`. Returns {url, matrix, blocked_bots}.
    """
    import asyncio

    import httpx

    from sentinelseo.crawl.fetcher import Crawler

    crawler = Crawler(render=False)

    async def _run() -> Dict[str, Any]:
        async with httpx.AsyncClient(follow_redirects=True, verify=False) as c:
            await crawler.probe_ai_access(c, url)
        return crawler.ai_access.matrix if crawler.ai_access else {}

    matrix = asyncio.run(_run())
    blocked = [
        b for b, v in matrix.items()
        if not v.get("robots_allowed") or not v.get("live_ok")
    ]
    return {"url": url, "matrix": matrix, "blocked_bots": blocked}


# --------------------------------------------------------------------------- #
# New input-source and single-page tools (WS4 + WS5)
# --------------------------------------------------------------------------- #
@mcp.tool()
def audit_url(url: str) -> Dict[str, Any]:
    """Fast single-page audit of a live URL (no stored crawl, no JS rendering).

    Fetches the page over HTTP, runs all per-page checks and returns compact
    findings sorted by severity: {mode, url, status, title, finding_count,
    counts_by_severity, findings: [{check_id, title, severity, tier, evidence,
    why_it_matters, recommended_fix}]}. Use for a quick check of one page; use
    `start_crawl` for a whole site.
    """
    return engine.audit_url(url)


@mcp.tool()
def audit_html(html: str, url: str = "https://example.com/") -> Dict[str, Any]:
    """Audit a pasted HTML snippet or generated page without any network call.

    Same result shape as `audit_url`. `url` is the address the HTML would be
    served from (used to resolve relative links, canonicals and images).
    """
    return engine.audit_html_snippet(html, url)


@mcp.tool()
def audit_directory(
    path: str, base_url: str = "", limit: int = 50, verify_external: bool = False
) -> Dict[str, Any]:
    """Audit a folder of built static files completely offline (no network).

    Maps files to URLs, parses `_redirects`/`_headers`/`netlify.toml`/`vercel.json`/
    `.htaccess`, reads local robots.txt and sitemap.xml, and checks internal links
    against the file tree. `base_url` is the production origin the files map to
    (default http://localhost). Set `verify_external=True` to also HEAD external
    links. Returns pages, findings (capped by `limit`), broken_internal_links,
    redirect_hits, robots and sitemap presence.
    """
    return engine.audit_directory_folder(
        path, base_url=base_url, limit=limit, verify_external=verify_external
    )


@mcp.tool()
def audit_wordpress(
    site_url: str,
    username: str = "",
    app_password: str = "",
    include_products: bool = True,
    limit: int = 50,
) -> Dict[str, Any]:
    """Audit a WordPress site through its REST API (/wp-json/) without crawling.

    Reads posts, pages, categories, media and (when WooCommerce is present)
    products, then compares stored SEO meta (Yoast / Rank Math) against the
    rendered page and flags drift. Credentials default to SCRAWLY_WP_USER and
    SCRAWLY_WP_APP_PASS (Application Password); anonymous read works on sites
    that allow it. Returns counts, issues, drift rows and items (capped by `limit`).
    """
    return engine.audit_wordpress_tool(
        site_url, username=username, app_password=app_password,
        include_products=include_products, limit=limit,
    )


# --------------------------------------------------------------------------- #
# Findings & summaries
# --------------------------------------------------------------------------- #
@mcp.tool()
def get_site_summary(crawl_id: int) -> Dict[str, Any]:
    """Health score and top problems for a crawl, written for a model reader.

    Returns {crawl_id, target_url, pages_crawled, health_score (0-100),
    issues_total, counts_by_severity, top_problems: [{finding_id, check_id,
    title, category, severity, affected_pages, example_urls, problem, fix}]}.
    Call this first after a crawl completes to decide what to investigate.
    """
    return engine.get_site_summary(crawl_id)


@mcp.tool()
def search_findings(
    crawl_id: int,
    query: str = "",
    severity: str = "",
    domain: str = "",
    limit: int = 20,
    cursor: str = "",
) -> Dict[str, Any]:
    """Search and filter a crawl's findings with pagination.

    `query` matches check id, title, why/fix text and evidence (all words must
    match). `severity` filters by Critical/High/Medium/Low/Info. `domain` is a
    check-letter prefix (e.g. "D") or category name (e.g. "Links", "Content & Meta").
    `limit` is 1-100. Pass the returned `next_cursor` back as `cursor` to get the
    next page; an empty `next_cursor` means no more results.
    Returns {crawl_id, total, returned, findings, next_cursor}.
    """
    return engine.search_findings(
        crawl_id, query=query, severity=severity, domain=domain,
        limit=limit, cursor=cursor,
    )


@mcp.tool()
def explain_finding(finding_id: int) -> Dict[str, Any]:
    """Explain one finding: what it means, why it matters, how to fix it, where.

    `finding_id` is the numeric id from `search_findings`/`get_site_summary`.
    Returns check_id, title, domain, description, severity, tier, auto_fixable,
    why_it_matters, recommended_fix, affected_count, affected_pages (up to 25)
    and compact evidence.
    """
    return engine.explain_finding(finding_id)


# --------------------------------------------------------------------------- #
# Structure questions
# --------------------------------------------------------------------------- #
@mcp.tool()
def get_link_graph(crawl_id: int, url: str = "", limit: int = 30) -> Dict[str, Any]:
    """Internal link graph for a crawl: site overview or one URL's neighbourhood.

    With `url`: returns {url, status, depth, title, inlink_count, outlink_count,
    incoming, outgoing}. Without `url`: returns pages, internal_edges,
    orphan_count, depth_distribution and top_linked pages.
    """
    return engine.get_link_graph(crawl_id, url=url, limit=limit)


@mcp.tool()
def get_orphans(crawl_id: int, limit: int = 50) -> Dict[str, Any]:
    """List indexable (200) pages with no internal links pointing to them.

    Orphan pages waste crawl budget and often signal weak internal linking.
    Returns {crawl_id, total, returned, orphans: [{url, title, depth}]}.
    """
    return engine.get_orphans(crawl_id, limit=limit)


@mcp.tool()
def get_duplicates(crawl_id: int, limit: int = 50) -> Dict[str, Any]:
    """Find duplicate and near-duplicate page clusters in a crawl.

    Groups 200 pages by exact content hash and by near-duplicate MinHash cluster.
    Returns {crawl_id, group_count, groups: [{kind: "exact"|"near", cluster,
    count, urls}]}.
    """
    return engine.get_duplicates(crawl_id, limit=limit)


@mcp.tool()
def get_redirect_chains(crawl_id: int, limit: int = 50) -> Dict[str, Any]:
    """List redirects found during a crawl, with hop counts and final targets.

    Use to spot redirect chains and loops (more than one hop is a problem).
    Returns {crawl_id, total, chains: [{url, status, hops, final_url, chain}]}.
    """
    return engine.get_redirect_chains(crawl_id, limit=limit)


# --------------------------------------------------------------------------- #
# AI, comparison, reports
# --------------------------------------------------------------------------- #
@mcp.tool()
def ai_fix_plan(crawl_id: int, language: str = "en") -> Dict[str, Any]:
    """Ranked, prioritized fix plan for a crawl generated through the AI router.

    Requires a configured AI provider (AI settings / router config). Answers are
    written in English. Returns the router's structured plan (priorities,
    actions, expected impact) or {"error": ...} with a hint when AI is not
    configured or the budget is exhausted.
    """
    from sentinelseo.ai.router import BudgetExceeded, RouterError

    try:
        return engine.ai_fix_plan(crawl_id, language=language)
    except BudgetExceeded as exc:
        return {"error": f"AI budget exceeded: {exc}",
                "hint": "Raise the monthly budget in AI settings."}
    except RouterError as exc:
        return {"error": f"AI router error: {exc}",
                "hint": "Configure a provider key in AI settings."}


@mcp.tool()
def compare_crawls(crawl_id_a: int, crawl_id_b: int) -> Dict[str, Any]:
    """Compare two crawls of the same site: resolved, new and persisting findings.

    `crawl_id_a` is the older/baseline crawl, `crawl_id_b` the newer one.
    Returns {resolved, new, persisting, counts}. Use after a fix round to prove
    regressions or improvements.
    """
    return engine.compare_crawls(crawl_id_a, crawl_id_b)


@mcp.tool()
def diff_crawls(crawl_id_a: int, crawl_id_b: int) -> Dict[str, Any]:
    """Alias of `compare_crawls` (kept for existing clients)."""
    return engine.compare_crawls(crawl_id_a, crawl_id_b)


@mcp.tool()
def export_report(crawl_id: int, format: str = "html", language: str = "en") -> Dict[str, Any]:
    """Write a full HTML or PDF audit report to disk and return its path.

    `format` is "html" or "pdf"; the report is written in English (`language`
    is accepted for backwards compatibility and ignored). Returns {status,
    format, language, path, bytes}. Share the path with the user; the file is in
    the system temp folder under scrawly_reports (override with
    SCRAWLY_MCP_EXPORT_DIR).
    """
    return engine.export_report(crawl_id, fmt=format, language=language)


@mcp.tool()
def generate_report(crawl_id: int, format: str = "html", language: str = "en") -> Dict[str, Any]:
    """Alias of `export_report` (kept for existing clients)."""
    return engine.export_report(crawl_id, fmt=format, language=language)


# --------------------------------------------------------------------------- #
# Write tools (confirm=True + allowlist)
# --------------------------------------------------------------------------- #
@mcp.tool()
def propose_fix(issue_id: int) -> Dict[str, Any]:
    """Describe the recommended fix for a finding and the pages it affects.

    Read-only: nothing is written. Use `explain_finding` for the same data keyed
    by finding id, or `apply_fix` (with confirm=True) to perform a safe WordPress
    fix. Returns issue_id, check_id, severity, tier, auto_fixable, why_it_matters,
    recommended_fix and affected_urls.
    """
    db = SessionLocal()
    try:
        issue = db.query(Issue).filter(Issue.id == issue_id).first()
        if not issue:
            raise ValueError("Issue not found")
        ids = list(issue.affected_url_ids or [])
        urls = [u.address for u in db.query(URL).filter(URL.id.in_(ids)).limit(50).all()] if ids else []
        return {
            "issue_id": issue_id,
            "check_id": issue.check_id,
            "severity": issue.severity,
            "tier": issue.tier,
            "auto_fixable": issue.tier != "FLAG",
            "why_it_matters": issue.why_it_matters,
            "recommended_fix": issue.recommended_fix,
            "affected_urls": urls,
        }
    finally:
        db.close()


@mcp.tool()
def apply_fix(
    issue_id: int,
    confirm: bool = False,
    fix_type: str = "meta",
    args: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Apply a safe auto-fix to the live WordPress site (WRITE).

    Requires confirm=True AND the WordPress host in SCRAWLY_MCP_ALLOWED_HOSTS.
    FLAG-tier findings are always refused. A rollback record is stored before
    any write; undo with `revert(fix_id)`. Returns {status, fix_id,
    rollback_token}.
    """
    if not args:
        args = {}

    db = SessionLocal()
    issue = db.query(Issue).filter(Issue.id == issue_id).first()

    if not issue:
        db.close()
        raise ValueError("Issue not found")

    # INVARIANT: enforce FLAG tier gate. No override exists.
    if issue.tier == "FLAG":
        db.close()
        raise ValueError("Cannot auto-fix FLAG tier issue.")

    # Require explicit confirmation
    if not confirm:
        db.close()
        raise ValueError("confirm=True is required to apply fixes.")

    fixer = _get_fixer()
    args = {**args, "tier": issue.tier}  # let the fixer re-check the tier gate

    # I2 — capture before-state (read-only) and persist the rollback record to
    # the `fix` table BEFORE performing any write. If snapshotting fails, nothing
    # is written and no Fix row is created.
    try:
        before = fixer.snapshot(fix_type, args)
    except Exception:
        db.close()
        raise

    new_fix = Fix(
        issue_id=issue.id,
        check_id=issue.check_id,
        tier=issue.tier,
        before_state=before,
        after_state={},
        applied_by="mcp",
    )
    db.add(new_fix)
    db.commit()  # rollback record durable before the mutation
    db.refresh(new_fix)
    fix_id = new_fix.id

    # Perform the write. If it fails, the Fix row (with before-state) survives so
    # the change can still be reverted / inspected.
    try:
        token = fixer.commit_write(before)
    except Exception as e:
        issue.status = "failed"
        db.commit()
        db.close()
        raise Exception(
            f"Write failed; rollback record preserved (fix_id={fix_id})."
        ) from e

    new_fix.before_state = token  # finalized token carries action/ids for revert
    new_fix.after_state = args
    issue.status = "fixed"
    db.commit()
    db.close()

    return {"status": "success", "fix_id": fix_id, "rollback_token": token}


@mcp.tool()
def create_redirect(
    issue_id: int, source_url: str, target_url: str, confirm: bool = False
) -> Dict[str, Any]:
    """Create a 301 redirect on the live WordPress site (WRITE).

    Requires confirm=True and an allowlisted host. Goes through apply_fix, so the
    tier gate applies and a rollback record is stored before anything is written
    (undo with `revert(fix_id)`).
    """
    result: Dict[str, Any] = apply_fix(
        issue_id, confirm=confirm, fix_type="redirect",
        args={"source_url": source_url, "target_url": target_url})
    return result


@mcp.tool()
def revert(fix_id: int) -> Dict[str, Any]:
    """Revert a previously applied fix using its stored before-state (WRITE).

    Requires the same allowlisted host as `apply_fix`. Returns
    {status, reverted}.
    """
    db = SessionLocal()
    fix_record = db.query(Fix).filter(Fix.id == fix_id).first()

    if not fix_record:
        db.close()
        raise ValueError("Fix record not found")

    if fix_record.reverted:
        db.close()
        return {"status": "already_reverted"}

    fixer = _get_fixer()

    # We infer fix type from args or check_id for MVP, assume meta for now
    fix_type = "meta"
    if "redirect_id" in fix_record.before_state:
        fix_type = "redirect"

    success = fixer.revert_fix(fix_type, fix_record.before_state)

    if success:
        fix_record.reverted = True

        # update issue status back to open
        issue = db.query(Issue).filter(Issue.id == fix_record.issue_id).first()
        if issue:
            issue.status = "open"

        db.commit()

    db.close()
    return {"status": "success", "reverted": success}


# --------------------------------------------------------------------------- #
# MCP resources and prompts
# --------------------------------------------------------------------------- #
@mcp.resource("scrawly://crawl/{crawl_id}/summary", mime_type="application/json")
def crawl_summary_resource(crawl_id: int) -> str:
    """A crawl's summary document: health score, severity counts, top problems."""
    return json.dumps(engine.get_site_summary(int(crawl_id)), ensure_ascii=False, indent=2)


@mcp.resource("scrawly://crawl/{crawl_id}/findings", mime_type="text/markdown")
def crawl_findings_resource(crawl_id: int) -> str:
    """A crawl's findings as a compact Markdown list grouped by severity."""
    data = engine.search_findings(int(crawl_id), limit=100)
    lines = [
        f"# Findings for crawl {int(crawl_id)}",
        "",
        f"Total matching: {data['total']}",
        "",
    ]
    for f in data["findings"]:
        lines.append(
            f"- **[{f['severity']}] {f['check_id']} — {f['title']}** "
            f"({f['affected_count']} page(s), tier {f['tier']}): {f['recommended_fix']}"
        )
    return "\n".join(lines)


@mcp.prompt()
def audit_briefing(url: str, focus: str = "technical SEO") -> str:
    """Prompt template: run a full audit of a URL and report back a briefing."""
    return (
        f"Audit {url} with a focus on {focus}.\n\n"
        "Steps:\n"
        "1. Call start_crawl(url) with a sensible max_pages (e.g. 50).\n"
        "2. Poll crawl_status(crawl_id) until it completes.\n"
        "3. Call get_site_summary(crawl_id) and explain the health score and the top "
        "five problems in plain language, with affected page counts.\n"
        "4. Use search_findings for Critical and High findings; call explain_finding "
        "for the three most impactful ones and include the recommended fix.\n"
        "5. If useful, check get_orphans, get_duplicates and get_redirect_chains.\n"
        "6. Finish with a prioritized action list (quick wins first) and offer to "
        "export a report with export_report.\n"
        "Do not call any write tool unless I explicitly ask."
    )


@mcp.prompt()
def regression_briefing(crawl_id_a: int, crawl_id_b: int) -> str:
    """Prompt template: compare two crawls and summarize regressions/improvements."""
    return (
        f"Compare crawl {crawl_id_a} (baseline) with crawl {crawl_id_b} (new).\n"
        "Call compare_crawls(crawl_id_a, crawl_id_b), then summarize: new findings "
        "that must be fixed before release (Critical/High first), findings that were "
        "resolved, and what persists. Keep it concise and actionable."
    )


# --------------------------------------------------------------------------- #
# Entrypoint
# --------------------------------------------------------------------------- #
def _http_auth() -> Any:
    """Bearer-token auth for streamable HTTP; None when bound to loopback only."""
    token = (os.environ.get("SCRAWLY_MCP_TOKEN") or "").strip()
    if not token:
        return None
    from fastmcp.server.auth.providers.jwt import StaticTokenVerifier

    return StaticTokenVerifier(
        tokens={token: {"client_id": "scrawly-mcp", "scopes": ["scrawly"]}},
        required_scopes=["scrawly"],
    )


def main() -> None:
    transport = (os.environ.get("SCRAWLY_MCP_TRANSPORT") or "stdio").strip().lower()
    if transport in ("http", "streamable-http", "streamable_http"):
        host = os.environ.get("SCRAWLY_MCP_HOST", "127.0.0.1").strip()
        port = int(os.environ.get("SCRAWLY_MCP_PORT", "8765"))
        auth = _http_auth()
        if auth is None and host not in ("127.0.0.1", "localhost", "::1"):
            raise SystemExit(
                "Refusing to expose streamable HTTP on a non-loopback host without "
                "SCRAWLY_MCP_TOKEN."
            )
        if auth is not None:
            mcp.auth = auth
        mcp.run(transport="streamable-http", host=host, port=port)
        return
    mcp.run()


if __name__ == "__main__":
    main()
