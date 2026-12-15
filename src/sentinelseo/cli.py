"""Scrawly command-line interface for audits and CI.

Exit codes: 0 clean, 2 regressions (new findings at/above --fail-on),
3 budget exceeded, 1 infrastructure error (missing crawl, bad args, network).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Callable, Sequence

from sentinelseo.ci import formats, results


def _finding_from_search(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "check_id": item.get("check_id"),
        "title": item.get("title"),
        "severity": item.get("severity"),
        "tier": item.get("tier"),
        "affected_urls": list((item.get("affected_urls") or [])[:10]),
        "why_it_matters": item.get("why_it_matters"),
        "recommended_fix": item.get("recommended_fix"),
        "evidence": item.get("evidence"),
    }


def _all_findings(crawl_id: int, page_size: int = 100) -> list[dict[str, Any]]:
    from sentinelseo.mcp import engine

    out: list[dict[str, Any]] = []
    cursor = ""
    while True:
        page = engine.search_findings(crawl_id, limit=page_size, cursor=cursor)
        out.extend(_finding_from_search(f) for f in page.get("findings") or [])
        cursor = str(page.get("next_cursor") or "")
        if not cursor:
            break
    return out


def _crawl_payload(crawl_id: int, max_pages: int, budget: int = 0) -> dict[str, Any]:
    from sentinelseo.mcp import engine

    summary = engine.get_site_summary(crawl_id)
    pages = int(summary.get("pages_crawled") or 0)
    findings = _all_findings(crawl_id)
    findings_count = len(findings)
    page_exceeded = max_pages > 0 and pages >= max_pages
    return results.normalize_payload({
        "mode": "crawl",
        "target": summary.get("target_url"),
        "crawl_id": crawl_id,
        "pages": pages,
        "issues": int(summary.get("issues_total") or findings_count),
        "health_score": summary.get("health_score"),
        "findings": findings,
        "budget": {
            "max_pages": max_pages,
            "pages_crawled": pages,
            "page_budget_exceeded": page_exceeded,
            "max_findings": budget,
            "exceeded": page_exceeded or (budget > 0 and findings_count > budget),
        },
    })


def _directory_payload(report: dict[str, Any], budget: int = 0) -> dict[str, Any]:
    findings = report.get("findings") or []
    return results.normalize_payload({
        "mode": "directory",
        "target": report.get("root"),
        "base_url": report.get("base_url"),
        "pages": report.get("pages"),
        "issues": len(findings),
        "findings": findings,
        "budget": {
            "max_pages": 0,
            "pages_crawled": report.get("pages"),
            "max_findings": budget,
            "exceeded": budget > 0 and len(findings) > budget,
        },
    })


def _severity_for_wp(check: str) -> str:
    if check in ("missing_title", "missing_description", "seo_meta_drift", "noindex"):
        return "High"
    return "Medium"


def _wordpress_payload(report: dict[str, Any], budget: int = 0) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    for issue in report.get("issues") or []:
        check = str(issue.get("check") or "")
        findings.append({
            "check_id": f"WP.{check}",
            "title": check.replace("_", " ").capitalize(),
            "severity": _severity_for_wp(check),
            "tier": "FLAG",
            "affected_urls": [issue.get("url")] if issue.get("url") else [],
            "why_it_matters": str(issue.get("detail") or ""),
            "recommended_fix": "Update the SEO meta in WordPress so stored and rendered values agree.",
        })
    total = int(report.get("issue_count") or len(findings))
    return results.normalize_payload({
        "mode": "wordpress",
        "target": report.get("site_url"),
        "pages": sum((report.get("counts") or {}).values()),
        "issues": total,
        "findings": findings,
        "budget": {
            "max_pages": 0,
            "pages_crawled": 0,
            "max_findings": budget,
            "exceeded": budget > 0 and total > budget,
        },
    })


def _diff_payload(a: int, b: int) -> dict[str, Any]:
    from sentinelseo.mcp import engine

    data = engine.compare_crawls(a, b)
    new_items = data.get("new") or []
    findings = [
        {
            "check_id": item.get("check_id"),
            "title": f"New: {item.get('check_id')}",
            "severity": "High" if str(item.get("tier") or "").upper() != "INFO" else "Info",
            "tier": item.get("tier"),
            "affected_urls": [item.get("url")] if item.get("url") else [],
            "why_it_matters": "This finding was not present in the baseline crawl.",
            "recommended_fix": "Inspect the page and fix or accept the new finding.",
        }
        for item in new_items
    ]
    payload = results.normalize_payload({
        "mode": "diff",
        "target": f"crawl {a} → {b}",
        "pages": 0,
        "findings": findings,
        "diff": data,
    })
    payload["diff_counts"] = data.get("counts") or {}
    return payload


def _emit(payload: dict[str, Any], args: argparse.Namespace) -> int:
    baseline: set[str] | None = None
    if getattr(args, "baseline", ""):
        baseline = results.load_baseline(args.baseline)
    results.compare_baseline(payload, baseline)
    if getattr(args, "write_baseline", ""):
        results.write_baseline(args.write_baseline, payload)
    text = formats.render(payload, getattr(args, "format", "json"))
    output = getattr(args, "output", "")
    if output:
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"Wrote {path} ({payload.get('issues', len(payload['findings']))} findings)",
              file=sys.stderr)
    else:
        sys.stdout.write(text)
    return results.decide_exit_code(payload, getattr(args, "fail_on", "high"))


def cmd_crawl(args: argparse.Namespace) -> int:
    from sentinelseo.mcp import engine

    started = engine.start_crawl(
        args.url, max_pages=args.max_pages,
        render_js=args.render_js, profile=args.profile,
    )
    crawl_id = int(started["crawl_id"])
    deadline = time.monotonic() + float(args.timeout)
    status: dict[str, Any] = {}
    while time.monotonic() < deadline:
        status = engine.crawl_status(crawl_id)
        if status.get("phase") in ("complete", "failed", "cancelled"):
            break
        time.sleep(0.4)
    if status.get("phase") != "complete":
        print(f"Crawl {crawl_id} did not complete: {status}", file=sys.stderr)
        return 1
    return _emit(
        _crawl_payload(crawl_id, args.max_pages, args.budget), args
    )


def cmd_audit_dir(args: argparse.Namespace) -> int:
    from sentinelseo.mcp import engine

    try:
        report = engine.audit_directory_folder(
            args.path, base_url=args.base_url,
            verify_external=args.verify_external,
        )
    except (ValueError, NotADirectoryError) as exc:
        print(f"audit-dir error: {exc}", file=sys.stderr)
        return 1
    return _emit(_directory_payload(report, args.budget), args)


def cmd_audit_wp(args: argparse.Namespace) -> int:
    from sentinelseo.mcp import engine

    try:
        report = engine.audit_wordpress_tool(
            args.site_url, username=args.username,
            app_password=args.app_password,
            include_products=not args.no_products,
        )
    except Exception as exc:  # noqa: BLE001 - CLI must surface REST/auth errors
        print(f"audit-wp error: {exc}", file=sys.stderr)
        return 1
    return _emit(_wordpress_payload(report, args.budget), args)


def cmd_report(args: argparse.Namespace) -> int:
    from sentinelseo.mcp import engine

    fmt = args.format.lower()
    if fmt in ("html", "pdf"):
        try:
            out = engine.export_report(args.crawl_id, fmt=fmt, language=args.language)
        except ValueError as exc:
            print(f"report error: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(out, ensure_ascii=False))
        return 0
    try:
        payload = _crawl_payload(args.crawl_id, 0, args.budget)
    except ValueError as exc:
        print(f"report error: {exc}", file=sys.stderr)
        return 1
    return _emit(payload, args)


def cmd_diff(args: argparse.Namespace) -> int:
    try:
        payload = _diff_payload(args.crawl_id_a, args.crawl_id_b)
    except ValueError as exc:
        print(f"diff error: {exc}", file=sys.stderr)
        return 1
    return _emit(payload, args)


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("sentinelseo.web.api:app", host=args.host, port=args.port)
    return 0


def _add_report_flags(parser: argparse.ArgumentParser, default: str = "json") -> None:
    parser.add_argument("--format", default=default,
                        help="Output format: json, markdown/md, sarif, junit (html/pdf for report)")
    parser.add_argument("-o", "--output", default="", help="Write output to a file instead of stdout")
    parser.add_argument("--baseline", default="", help="Baseline JSON: only new findings fail the build")
    parser.add_argument("--write-baseline", default="", help="Save current findings as a baseline JSON")
    parser.add_argument("--fail-on", default="high",
                        choices=["critical", "high", "medium", "low", "info"],
                        help="Lowest severity that fails a build (default: high)")
    parser.add_argument("--budget", type=int, default=0,
                        help="Max findings before exit code 3 (0 = no limit)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scrawly-cli",
        description="Scrawly technical SEO audits from a terminal or CI pipeline.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("crawl", help="Audit a live URL (all pages)")
    p.add_argument("url")
    p.add_argument("--max-pages", type=int, default=50)
    p.add_argument("--render-js", action="store_true")
    p.add_argument("--profile", default="", help="Saved config profile or tech preset")
    p.add_argument("--timeout", type=float, default=300.0)
    _add_report_flags(p)
    p.set_defaults(func=cmd_crawl)

    p = sub.add_parser("audit-dir", help="Audit a built static folder offline")
    p.add_argument("path")
    p.add_argument("--base-url", default="http://localhost")
    p.add_argument("--verify-external", action="store_true")
    _add_report_flags(p)
    p.set_defaults(func=cmd_audit_dir)

    p = sub.add_parser("audit-wp", help="Audit WordPress through its REST API")
    p.add_argument("site_url")
    p.add_argument("--username", default="")
    p.add_argument("--app-password", default="")
    p.add_argument("--no-products", action="store_true")
    _add_report_flags(p)
    p.set_defaults(func=cmd_audit_wp)

    p = sub.add_parser("report", help="Export an existing crawl")
    p.add_argument("crawl_id", type=int)
    p.add_argument("--language", default="en", choices=["en", "fa"])
    _add_report_flags(p, default="html")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("diff", help="Compare two crawls")
    p.add_argument("crawl_id_a", type=int, help="Older crawl (baseline)")
    p.add_argument("crawl_id_b", type=int, help="Newer crawl")
    _add_report_flags(p, default="markdown")
    p.set_defaults(func=cmd_diff)

    p = sub.add_parser("serve", help="Run the local engine HTTP API")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.set_defaults(func=cmd_serve)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler: Callable[[argparse.Namespace], int] = args.func
    try:
        return int(handler(args))
    except KeyboardInterrupt:
        print("Interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
