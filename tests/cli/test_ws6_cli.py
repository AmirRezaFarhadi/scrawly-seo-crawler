"""WS6: CLI commands, CI formats, baseline gating and the GitHub Action."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from sentinelseo.ci import formats, results
from sentinelseo.cli import main

ROOT = Path(__file__).resolve().parents[2]


def _payload() -> dict[str, Any]:
    return results.normalize_payload({
        "mode": "directory",
        "target": "https://example.com",
        "pages": 2,
        "issues": 2,
        "health_score": 63,
        "findings": [
            {
                "check_id": "D01", "title": "Missing page title", "severity": "High",
                "tier": "AUTO", "affected_urls": ["https://example.com/a"],
                "why_it_matters": "No primary relevance signal.",
                "recommended_fix": "Add a descriptive title tag.",
            },
            {
                "check_id": "G01", "title": "Broken outbound link", "severity": "Medium",
                "tier": "FLAG", "affected_urls": [],
                "why_it_matters": "Link equity is wasted.",
                "recommended_fix": "Update the link.",
            },
        ],
    })


def test_ci_formats_are_valid_and_share_findings() -> None:
    payload = _payload()
    data = json.loads(formats.render_json(payload))
    assert data["findings"][0]["check_id"] == "D01"

    md = formats.render_markdown(payload)
    assert "# Scrawly audit" in md and "Missing page title" in md

    sarif = json.loads(formats.render_sarif(payload))
    assert sarif["version"] == "2.1.0"
    run = sarif["runs"][0]
    assert len(run["results"]) == 2
    assert run["results"][0]["level"] == "error"
    assert run["tool"]["driver"]["rules"][0]["id"] == "D01"
    assert run["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"].endswith("/a")

    junit = formats.render_junit(payload)
    assert "<?xml" in junit and 'tests="2"' in junit and "D01" in junit

    with pytest.raises(ValueError, match="Unknown format"):
        formats.render(payload, "pdf")


def test_baseline_and_exit_codes(tmp_path: Path) -> None:
    payload = _payload()
    results.compare_baseline(payload, None)
    assert results.decide_exit_code(payload) == 2  # new High finding
    assert results.decide_exit_code(payload, fail_on="critical") == 0

    baseline_path = results.write_baseline(tmp_path / "baseline.json", payload)
    baseline = results.load_baseline(baseline_path)
    again = _payload()
    results.compare_baseline(again, baseline)
    assert again["new_count"] == 0
    assert results.decide_exit_code(again) == 0

    # Introduce a new High finding on another page: regression.
    again["findings"].append({
        "check_id": "D01", "severity": "High", "tier": "AUTO",
        "affected_urls": ["https://example.com/b"], "title": "Missing page title",
        "why_it_matters": "", "recommended_fix": "",
    })
    results.compare_baseline(again, baseline)
    assert again["new_count"] == 1
    assert results.decide_exit_code(again) == 2

    again["budget"]["exceeded"] = True
    assert results.decide_exit_code(again) == 3


def test_audit_dir_cli_gate_and_baseline(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    site = tmp_path / "dist"
    site.mkdir()
    (site / "index.html").write_text(
        "<html><head><title>Good page</title>"
        '<meta name="description" content="A reasonable description for this fixture page.">'
        "</head><body><h1>Good</h1><p>Text.</p></body></html>",
        encoding="utf-8",
    )
    out = tmp_path / "results.json"
    baseline = tmp_path / "baseline.json"

    code = main([
        "audit-dir", str(site), "--base-url", "https://static.example",
        "--format", "json", "--output", str(out),
        "--write-baseline", str(baseline),
    ])
    assert code in (0, 2)
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["mode"] == "directory"
    assert baseline.is_file()
    assert "Wrote" in capsys.readouterr().err

    # Baseline now captured → clean rerun must be 0.
    out2 = tmp_path / "results2.json"
    assert main([
        "audit-dir", str(site), "--base-url", "https://static.example",
        "--format", "json", "--output", str(out2), "--baseline", str(baseline),
    ]) == 0

    # Add a page with a new High finding → the baseline gate fails the build.
    (site / "bad.html").write_text(
        "<html><head></head><body><h1>No title</h1><p>Text here.</p></body></html>",
        encoding="utf-8",
    )
    out3 = tmp_path / "results3.json"
    code3 = main([
        "audit-dir", str(site), "--base-url", "https://static.example",
        "--format", "json", "--output", str(out3), "--baseline", str(baseline),
    ])
    assert code3 == 2
    third = json.loads(out3.read_text(encoding="utf-8"))
    assert any(f["check_id"] == "D01" and f["is_new"] for f in third["findings"])


def test_crawl_cli_uses_engine_and_renders_markdown(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from sentinelseo.mcp import engine

    monkeypatch.setattr(
        engine, "start_crawl",
        lambda url, **kwargs: {"crawl_id": 42, "status": "started"},
    )
    monkeypatch.setattr(
        engine, "crawl_status",
        lambda cid: {"phase": "complete", "status": "Complete", "pages_crawled": 3},
    )
    monkeypatch.setattr(
        engine, "get_site_summary",
        lambda cid: {
            "crawl_id": cid, "target_url": "https://example.com",
            "pages_crawled": 3, "issues_total": 1, "health_score": 71,
            "counts_by_severity": {"High": 1}, "top_problems": [],
        },
    )
    monkeypatch.setattr(
        engine, "search_findings",
        lambda cid, **kwargs: {
            "total": 1, "next_cursor": "",
            "findings": [{
                "check_id": "D01", "title": "Missing title", "severity": "High",
                "tier": "AUTO", "affected_urls": ["https://example.com/"],
                "why_it_matters": "CTR", "recommended_fix": "Add a title",
                "evidence": {},
            }],
        },
    )
    assert main(["crawl", "https://example.com", "--format", "markdown"]) == 2
    out = capsys.readouterr().out
    assert "# Scrawly audit" in out and "Missing title" in out

    assert main(["crawl", "https://example.com", "--format", "json",
                 "--budget", "0"]) == 2


def test_report_diff_and_serve_commands(monkeypatch: pytest.MonkeyPatch,
                                        capsys: pytest.CaptureFixture[str]) -> None:
    from sentinelseo.mcp import engine

    monkeypatch.setattr(
        engine, "export_report",
        lambda cid, fmt="html", language="en": {
            "status": "generated", "format": fmt, "language": language,
            "path": "/tmp/report.html", "bytes": 100,
        },
    )
    assert main(["report", "7", "--format", "html"]) == 0
    assert "report.html" in capsys.readouterr().out

    monkeypatch.setattr(
        engine, "compare_crawls",
        lambda a, b: {
            "resolved": [], "new": [{"check_id": "D01", "url": "https://x.test/", "tier": "AUTO"}],
            "persisting": [], "counts": {"resolved": 0, "new": 1, "persisting": 0},
        },
    )
    monkeypatch.setattr(
        engine, "get_site_summary",
        lambda cid: {"target_url": "https://x.test", "pages_crawled": 1,
                     "issues_total": 0, "health_score": 90, "top_problems": []},
    )
    monkeypatch.setattr(
        engine, "search_findings",
        lambda cid, **kwargs: {"findings": [], "next_cursor": "", "total": 0},
    )
    assert main(["diff", "1", "2", "--format", "json"]) == 2
    diff_payload = json.loads(capsys.readouterr().out)
    assert diff_payload["diff_counts"]["new"] == 1

    import uvicorn

    seen: dict[str, Any] = {}
    monkeypatch.setattr(
        uvicorn, "run",
        lambda app, **kwargs: seen.update(kwargs),
    )
    assert main(["serve", "--port", "9999"]) == 0
    assert seen["port"] == 9999


def test_action_yml_is_a_complete_composite_action() -> None:
    action = yaml.safe_load((ROOT / "action.yml").read_text(encoding="utf-8"))
    assert action["name"] == "Scrawly SEO audit"
    assert action["runs"]["using"] == "composite"
    inputs = action["inputs"]
    assert {"path", "base-url", "baseline", "fail-on", "github-token"} <= inputs.keys()
    steps = action["runs"]["steps"]
    commands = " ".join(str(s.get("run", "")) for s in steps)
    assert "sentinelseo.cli audit-dir" in commands
    assert "baseline" in commands
    assert any("upload-sarif" in str(s.get("uses", "")) for s in steps)
    assert any("createComment" in str(s.get("with", {}).get("script", "")) for s in steps)
    assert "exit-code" in action["outputs"]
