"""Render audit results as JSON, Markdown, SARIF 2.1.0 and JUnit XML."""
from __future__ import annotations

import json
from typing import Any
from xml.sax.saxutils import escape

_LEVEL = {
    "Critical": "error",
    "High": "error",
    "Medium": "warning",
    "Low": "note",
    "Info": "note",
}


def _version_string() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("sentinelseo")
    except PackageNotFoundError:
        return "1.1.0"


def render_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n"


def render_markdown(payload: dict[str, Any]) -> str:
    health = payload.get("health_score")
    lines = [
        f"# Scrawly audit: {payload.get('target', '')}",
        "",
        f"- Pages crawled: {payload.get('pages', 0)}",
        f"- Findings: {payload.get('issues', len(payload.get('findings') or []))}",
    ]
    if health is not None:
        lines.append(f"- Health score: {health}/100")
    budget = payload.get("budget") or {}
    if budget.get("exceeded"):
        lines.append(f"- **Budget exceeded**: {budget}")
    if payload.get("baseline_used"):
        lines.append(f"- New since baseline: {payload.get('new_count', 0)}")
    lines.append("")

    by_sev: dict[str, list[dict[str, Any]]] = {}
    for f in payload.get("findings") or []:
        by_sev.setdefault(str(f.get("severity") or "Info"), []).append(f)
    for sev in ("Critical", "High", "Medium", "Low", "Info"):
        items = by_sev.get(sev) or []
        if not items:
            continue
        lines.append(f"## {sev} ({len(items)})")
        lines.append("")
        for f in items:
            marker = " **[NEW]**" if f.get("is_new") and payload.get("baseline_used") else ""
            urls = list(f.get("affected_urls") or [])
            where = f" — {len(urls)} page(s)" if urls else " — site-wide"
            lines.append(f"- **{f.get('check_id')} — {f.get('title')}**{marker}{where}")
            if f.get("why_it_matters"):
                lines.append(f"  - Why: {f['why_it_matters']}")
            if f.get("recommended_fix"):
                lines.append(f"  - Fix: {f['recommended_fix']}")
            if urls:
                lines.append(f"  - Example: {urls[0]}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_sarif(payload: dict[str, Any]) -> str:
    rules: list[dict[str, Any]] = []
    seen: set[str] = set()
    results: list[dict[str, Any]] = []
    for f in payload.get("findings") or []:
        check = str(f.get("check_id") or "")
        if check not in seen:
            seen.add(check)
            rules.append({
                "id": check,
                "name": str(f.get("title") or check),
                "shortDescription": {"text": str(f.get("title") or check)},
                "fullDescription": {"text": str(f.get("why_it_matters") or "")[:1000]},
                "help": {"text": str(f.get("recommended_fix") or "")[:1000]},
                "properties": {"tags": ["seo", str(f.get("severity") or "Info")]},
            })
        result: dict[str, Any] = {
            "ruleId": check,
            "level": _LEVEL.get(str(f.get("severity")), "note"),
            "message": {
                "text": (
                    f"{f.get('title') or check}: {f.get('why_it_matters') or ''} "
                    f"Fix: {f.get('recommended_fix') or ''}"
                ).strip()[:2000]
            },
            "properties": {
                "severity": f.get("severity"),
                "tier": f.get("tier"),
                "new": bool(f.get("is_new", True)),
            },
        }
        urls = list(f.get("affected_urls") or [])
        if urls:
            result["locations"] = [
                {"physicalLocation": {"artifactLocation": {"uri": str(u)}}}
                for u in urls[:10]
            ]
        results.append(result)
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {
                "driver": {
                    "name": "Scrawly",
                    "version": _version_string(),
                    "informationUri": "https://github.com/AmirRezaFarhadi/scrawly-seo-crawler",
                    "rules": rules,
                }
            },
            "results": results,
            "properties": {
                "target": payload.get("target", ""),
                "healthScore": payload.get("health_score"),
                "newCount": payload.get("new_count", 0),
            },
        }],
    }
    return json.dumps(sarif, indent=2, ensure_ascii=False) + "\n"


def render_junit(payload: dict[str, Any]) -> str:
    findings = payload.get("findings") or []
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<testsuites name="Scrawly">',
        f'  <testsuite name="Scrawly audit" tests="{len(findings)}" '
        f'failures="{len(findings)}" errors="0" skipped="0">',
    ]
    for f in findings:
        name = escape(f"{f.get('check_id')} — {f.get('title')}")
        message = escape(
            f"[{f.get('severity')}] {f.get('why_it_matters') or ''} "
            f"Fix: {f.get('recommended_fix') or ''}"
        )
        body = escape(
            "Affected pages: "
            + ", ".join(str(u) for u in (f.get("affected_urls") or [])[:10])
        )
        parts.append(
            f'    <testcase name="{name}" classname="Scrawly.{f.get("severity")}">'
            f'<failure message="{message}">{body}</failure></testcase>'
        )
    parts.append("  </testsuite>")
    parts.append("</testsuites>")
    return "\n".join(parts) + "\n"


RENDERERS = {
    "json": render_json,
    "markdown": render_markdown,
    "md": render_markdown,
    "sarif": render_sarif,
    "junit": render_junit,
}


def render(payload: dict[str, Any], fmt: str = "json") -> str:
    try:
        fn = RENDERERS[str(fmt).strip().lower()]
    except KeyError as exc:
        raise ValueError(
            f"Unknown format '{fmt}'. Choose from: {', '.join(sorted(RENDERERS))}."
        ) from exc
    return fn(payload)
