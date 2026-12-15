"""WS5: MCP tools end-to-end against a local fixture site and fixture folder."""
from __future__ import annotations

import asyncio
import functools
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from sentinelseo.db.models import Issue
from sentinelseo.db.session import SessionLocal
from sentinelseo.mcp import engine
from sentinelseo.mcp.server import mcp


@pytest.fixture(autouse=True)
def _local_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """Force the in-process path (never talk to a developer's running engine)."""
    monkeypatch.setattr(engine, "_engine_base", lambda: "")


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


def _serve(directory: Path) -> tuple[ThreadingHTTPServer, str]:
    handler = functools.partial(_QuietHandler, directory=str(directory))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    if isinstance(host, bytes):
        host = host.decode("utf-8")
    return server, f"http://{host}:{port}"


def _write_site(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    body_about = "<p>About us page with identical body text for duplicate detection.</p>"
    (root / "index.html").write_text(
        "<!doctype html><html><head><title>Fixture home</title>"
        '<meta name="description" content="A fixture home page description long enough for checks.">'
        "</head><body><h1>Fixture home</h1>"
        f"{body_about}"
        '<a href="/about.html">About</a> <a href="/dup.html">Dup</a> '
        '<a href="/missing.html">Missing</a></body></html>',
        encoding="utf-8",
    )
    (root / "about.html").write_text(
        "<!doctype html><html><head><title>About fixture</title>"
        '<meta name="description" content="About page description that is long enough to pass the basic length checks.">'
        "</head><body><h1>Shared body</h1>"
        f"{body_about}"
        '<a href="/">Home</a></body></html>',
        encoding="utf-8",
    )
    (root / "dup.html").write_text(
        "<!doctype html><html><head><title>Duplicate fixture</title>"
        '<meta name="description" content="Duplicate page description that is long enough to pass the basic length checks.">'
        "</head><body><h1>Shared body</h1>"
        f"{body_about}"
        '<a href="/">Home</a></body></html>',
        encoding="utf-8",
    )
    (root / "orphan.html").write_text(
        "<!doctype html><html><head><title>Orphan page</title>"
        '<meta name="description" content="Orphan page description that is long enough to pass the basic length checks.">'
        "</head><body><h1>Orphan</h1><p>Only discoverable through the sitemap.</p>"
        '<img src="/pic.png"></body></html>',
        encoding="utf-8",
    )
    (root / "pic.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16)


def _wait_complete(crawl_id: int, timeout: float = 90.0) -> dict[str, Any]:
    deadline = time.time() + timeout
    last: dict[str, Any] = {}
    while time.time() < deadline:
        last = engine.crawl_status(crawl_id)
        if last.get("phase") in ("complete", "failed", "cancelled"):
            return last
        time.sleep(0.2)
    raise AssertionError(f"crawl {crawl_id} did not finish: {last}")


# --- tool / resource registration --------------------------------------------
def test_ws5_tools_are_registered_with_model_descriptions() -> None:
    tools = asyncio.run(mcp.list_tools())
    names = {t.name for t in tools}
    expected = {
        "start_crawl", "crawl_status", "cancel_crawl", "audit_url", "audit_html",
        "audit_directory", "audit_wordpress", "get_site_summary", "search_findings",
        "explain_finding", "get_link_graph", "get_orphans", "get_duplicates",
        "get_redirect_chains", "ai_fix_plan", "compare_crawls", "diff_crawls",
        "export_report", "generate_report", "list_crawls", "get_issues",
        "get_page_detail", "run_lighthouse", "check_ai_access",
        "propose_fix", "apply_fix", "create_redirect", "revert",
    }
    assert expected <= names
    for tool in tools:
        assert tool.description and len(tool.description.strip()) > 40, tool.name


def test_resources_and_prompts_are_registered() -> None:
    templates = asyncio.run(mcp.list_resource_templates())
    uris = {str(t.uri_template) for t in templates}
    assert "scrawly://crawl/{crawl_id}/summary" in uris
    prompts = asyncio.run(mcp.list_prompts())
    pnames = {p.name for p in prompts}
    assert {"audit_briefing", "regression_briefing"} <= pnames
    text = asyncio.run(mcp.render_prompt("audit_briefing", {"url": "https://example.com"}))
    blob = str(text)
    assert "https://example.com" in blob


# --- single page / snippet ----------------------------------------------------
def test_audit_html_finds_obvious_problems() -> None:
    out = engine.audit_html_snippet(
        "<html><head></head><body><h1>Hello</h1><img src='/x.png'></body></html>",
        "https://example.com/",
    )
    ids = {f["check_id"] for f in out["findings"]}
    assert "D01" in ids          # missing title
    assert out["finding_count"] >= 1
    assert out["counts_by_severity"]["High"] >= 1
    assert all(f["title"] for f in out["findings"])


def test_audit_url_against_local_server() -> None:
    import tempfile

    site = Path(tempfile.mkdtemp(prefix="scrawly_ws5_url_"))
    (site / "index.html").write_text(
        "<html><head><title>One page</title>"
        '<meta name="description" content="A page served by the fixture server with a reasonable description.">'
        "</head><body><h1>One</h1><p>Some text here.</p></body></html>",
        encoding="utf-8",
    )
    server, base = _serve(site)
    try:
        out = engine.audit_url(base + "/index.html")
    finally:
        server.shutdown()
        server.server_close()
    assert out["status"] == 200
    assert out["title"] == "One page"
    assert out["url"].endswith("/index.html")


# --- directory mode -----------------------------------------------------------
def test_audit_directory_tool_offline(tmp_path: Path) -> None:
    site = tmp_path / "dist"
    site.mkdir()
    (site / "index.html").write_text(
        '<html><head><title>Static home</title></head><body><h1>Home</h1>'
        '<a href="/missing.html">Broken</a></body></html>',
        encoding="utf-8",
    )
    (site / "robots.txt").write_text("User-agent: *\nAllow: /\n", encoding="utf-8")
    out = engine.audit_directory_folder(str(site), base_url="https://static.example")
    assert out["mode"] == "directory"
    assert out["pages"] >= 1
    assert out["robots"]["present"] is True
    assert out["broken_internal_links"]
    assert out["finding_count"] >= 1


# --- full crawl lifecycle over MCP client (no UI) -----------------------------
def test_mcp_client_crawl_lifecycle(tmp_path: Path) -> None:
    site = tmp_path / "site"
    _write_site(site)
    server, base = _serve(site)
    (site / "sitemap.xml").write_text(
        '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"<url><loc>{base}/orphan.html</loc></url>"
        f"<url><loc>{base}/dup.html</loc></url></urlset>",
        encoding="utf-8",
    )
    try:
        from fastmcp import Client

        async def _run() -> dict[str, Any]:
            async with Client(mcp) as client:
                started = await client.call_tool(
                    "start_crawl",
                    {"url": base + "/", "max_pages": 10, "render_js": False},
                )
                payload = _payload(started)
                assert payload["crawl_id"] > 0
                return payload

        start = asyncio.run(_run())
        status = _wait_complete(start["crawl_id"])
        assert status["phase"] == "complete", status
        assert status["pages_crawled"] >= 3
    finally:
        server.shutdown()
        server.server_close()

    cid = start["crawl_id"]
    summary = engine.get_site_summary(cid)
    assert summary["crawl_id"] == cid
    assert summary["pages_crawled"] >= 3
    assert summary["health_score"] is not None
    assert summary["issues_total"] >= 1
    assert summary["top_problems"] and len(summary["top_problems"]) <= 5
    assert "problem" in summary["top_problems"][0]

    page1 = engine.search_findings(cid, limit=1)
    assert page1["returned"] == 1
    assert page1["total"] >= 1
    if page1["total"] > 1:
        assert page1["next_cursor"]
        page2 = engine.search_findings(cid, limit=1, cursor=page1["next_cursor"])
        assert page2["findings"][0]["finding_id"] != page1["findings"][0]["finding_id"]

    critical = engine.search_findings(cid, severity="High", limit=100)
    assert all(f["severity"] == "High" for f in critical["findings"])

    fid = page1["findings"][0]["finding_id"]
    explained = engine.explain_finding(fid)
    assert explained["finding_id"] == fid
    assert explained["recommended_fix"] is not None
    assert isinstance(explained["affected_pages"], list)

    graph = engine.get_link_graph(cid)
    assert graph["pages"] >= 3
    assert graph["internal_edges"] >= 2
    orphans = engine.get_orphans(cid)
    assert orphans["total"] >= 1
    assert any(o["url"].endswith("/orphan.html") for o in orphans["orphans"])

    dups = engine.get_duplicates(cid)
    assert dups["group_count"] >= 1
    assert any(
        g["kind"] == "exact" and any(u.endswith("/dup.html") for u in g["urls"])
        for g in dups["groups"]
    )

    chains = engine.get_redirect_chains(cid)
    assert "chains" in chains and "total" in chains

    # compare a crawl with itself: everything persists, nothing new/resolved
    diff = engine.compare_crawls(cid, cid)
    assert diff["counts"]["new"] == 0 and diff["counts"]["resolved"] == 0

    report = engine.export_report(cid, fmt="html", language="en")
    path = Path(report["path"])
    assert path.is_file() and path.stat().st_size > 1000
    assert "<html" in path.read_text(encoding="utf-8").lower()


def _payload(result: Any) -> dict[str, Any]:
    """Extract the dict payload from a fastmcp CallToolResult."""
    data = getattr(result, "data", None)
    if isinstance(data, dict):
        return data
    content = getattr(result, "content", None) or []
    for block in content:
        text = getattr(block, "text", None)
        if text:
            import json

            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
    structured = getattr(result, "structured_content", None)
    if isinstance(structured, dict):
        return structured
    raise AssertionError(f"No dict payload in tool result: {result!r}")


def test_cancel_crawl_not_running_and_missing() -> None:
    with pytest.raises(ValueError):
        engine.cancel_crawl(987654321)
    from sentinelseo.web.core import active_tasks, cancel_crawl_task

    active_tasks[424242] = {"status": "Crawling", "progress": 10, "phase": "crawl"}
    try:
        assert cancel_crawl_task(424242) is True
        assert active_tasks[424242]["cancelled"] is True
        assert cancel_crawl_task(424242) is True  # still running until it drains
        assert engine.cancel_crawl(424242)["status"] == "cancelling"
    finally:
        active_tasks.pop(424242, None)


def test_write_tools_default_deny_without_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    from sentinelseo.mcp.server import apply_fix

    monkeypatch.delenv("SCRAWLY_MCP_ALLOWED_HOSTS", raising=False)
    db = SessionLocal()
    issue = Issue(
        crawl_id=999001, check_id="D01", severity="High", tier="AUTO-SAFE",
        affected_url_ids=[], evidence={},
    )
    db.add(issue)
    db.commit()
    db.refresh(issue)
    issue_id = issue.id
    db.close()
    try:
        with pytest.raises(ValueError, match="SCRAWLY_MCP_ALLOWED_HOSTS"):
            apply_fix(issue_id, confirm=True)
    finally:
        db = SessionLocal()
        db.query(Issue).filter(Issue.id == issue_id).delete()
        db.commit()
        db.close()
