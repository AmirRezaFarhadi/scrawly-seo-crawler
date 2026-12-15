"""WS7 P1: Search Console depth, migration, schema, links, llms.txt and alerts."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from sentinelseo.seo import (
    gsc_depth,
    link_opportunities,
    llms_txt,
    redirect_map,
    schema_tools,
)
from sentinelseo.seo.alerts import send_slack, send_webhook
from sentinelseo.server.alerts import AlertError
from sentinelseo.web.api import app


def _rows() -> list[dict[str, Any]]:
    return [
        {"query": "seo tool", "page": "https://ex.com/a", "position": 9,
         "clicks": 4, "impressions": 200, "ctr": 0.01},
        {"query": "seo tool", "page": "https://ex.com/b", "position": 11,
         "clicks": 2, "impressions": 100},
        {"query": "crawler", "page": "https://ex.com/c", "position": 2,
         "clicks": 90, "impressions": 300, "ctr": 0.30, "clicks_prev": 150},
    ]


def test_gsc_depth_categories() -> None:
    out = gsc_depth.analyze_gsc(_rows())
    assert out["counts"]["striking_distance"] == 2
    assert any(o["query"] == "seo tool" for o in out["ctr_outliers"])
    assert out["cannibalization"][0]["query"] == "seo tool"
    assert out["clicks_decay"][0]["page"].endswith("/c")


def test_redirect_map_validates_chains_and_canonical() -> None:
    responses = {
        "https://old.example/a": {"status": 301, "location": "/b", "canonical": ""},
        "https://old.example/b": {"status": 200, "location": "",
                                  "canonical": "https://old.example/c"},
        "https://old.example/loop": {"status": 302, "location": "/loop", "canonical": ""},
    }
    out = redirect_map.validate_redirect_map(
        list(responses), fetch=lambda url: responses.get(url, {"status": 404}),
        max_hops=3,
    )
    first = out["results"][0]
    assert first["hops"] == 1 and first["final_url"] == "https://old.example/b"
    assert first["canonical_agrees"] is False and first["ok"] is False
    assert out["results"][2]["hops"] >= 1
    assert out["problem_count"] >= 2


def test_schema_generate_and_validate() -> None:
    node = schema_tools.generate_jsonld("Product", {
        "name": "Chair", "image": "https://ex.com/i.jpg", "sku": "S1",
        "offers": {"price": "10", "priceCurrency": "USD", "availability": "https://schema.org/InStock"},
    })
    assert schema_tools.validate_jsonld("Product", node)["valid"] is True
    node.pop("image")
    result = schema_tools.validate_jsonld("Product", node)
    assert result["valid"] is False and "image" in result["missing"]
    assert schema_tools.generate_jsonld("FAQPage", {"mainEntity": [{"name": "Q?"}]})


def test_link_opportunities_prefer_orphans_and_deep_pages() -> None:
    pages = [
        {"url": "https://ex.com/", "title": "Home", "text": "SEO crawler guides",
         "inlinks": 30, "depth": 0, "outlinks": ["/guide"]},
        {"url": "https://ex.com/guide", "title": "SEO crawler guide", "text": "Detailed crawler guide",
         "inlinks": 0, "depth": 2},
        {"url": "https://ex.com/deep", "title": "Advanced SEO crawler", "text": "More crawler detail",
         "inlinks": 1, "depth": 4},
    ]
    out = link_opportunities.suggest_internal_links(pages)
    assert out["suggestions"]
    assert any(s["to"].endswith("/guide") and s["reason"] == "orphan" for s in out["suggestions"])
    assert any(s["to"].endswith("/deep") and s["reason"] == "deep" for s in out["suggestions"])


def test_llms_txt_preview_check_and_approval(monkeypatch: pytest.MonkeyPatch,
                                             tmp_path: Path) -> None:
    monkeypatch.setenv("SCRAWLY_DATA_DIR", str(tmp_path))
    text = llms_txt.generate_llms_txt(
        "Example", "Docs", ["https://ex.com/a", "https://ex.com/b"],
        [{"url": "https://ex.com/a", "title": "A"}],
    )
    assert text.startswith("# Example") and "https://ex.com/a" in text
    check = llms_txt.check_llms_txt("https://ex.com", text, ["https://ex.com/a", "https://ex.com/c"])
    assert check["valid"] is True and check["missing_from_sitemap_count"] == 1
    bad = llms_txt.check_llms_txt("https://ex.com", "no heading\n- https://other.com/x")
    assert bad["valid"] is False and bad["issues"]

    client = TestClient(app)
    preview = client.post("/api/seo/llms-txt/preview", json={
        "site_name": "Example", "description": "Docs",
        "sitemap_urls": ["https://ex.com/a"], "base_url": "https://ex.com",
    })
    assert preview.status_code == 200 and "preview" in preview.json()
    assert client.post("/api/seo/llms-txt/save", json={"content": text}).status_code == 400
    saved = client.post("/api/seo/llms-txt/save", json={"content": text, "approved": True})
    assert saved.status_code == 200
    assert (tmp_path / "llms.txt").is_file()


@respx.mock
def test_alert_channels(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCRAWLY_PROXY_URL", raising=False)
    respx.post("https://hooks.slack.test/x").mock(return_value=httpx.Response(200, json={"ok": True}))
    assert send_slack("https://hooks.slack.test/x", "hello")["channel"] == "slack"
    respx.post("https://hooks.test/event").mock(return_value=httpx.Response(204))
    assert send_webhook("https://hooks.test/event", "regression", {"n": 1})["status"] == "sent"
    with pytest.raises(AlertError):
        send_slack("file:///tmp/x", "hello")


def test_seo_api_routes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCRAWLY_PROXY_URL", raising=False)
    client = TestClient(app)
    assert client.post("/api/seo/gsc-depth", json={"rows": _rows()}).status_code == 200
    assert client.post("/api/seo/schema/generate", json={
        "kind": "Article", "data": {"headline": "Hi", "author": "A", "datePublished": "2026-01-01",
                                    "mainEntityOfPage": "https://ex.com/a"}
    }).status_code == 200
    assert client.post("/api/seo/schema/generate", json={"kind": "Nope", "data": {}}).status_code == 400
    assert client.post("/api/seo/links/suggest", json={"pages": []}).status_code == 200
    assert client.post("/api/seo/redirects/validate", json={"urls": []}).status_code == 200
