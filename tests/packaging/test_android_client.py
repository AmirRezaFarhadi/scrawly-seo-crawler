"""WS11 Android client: configuration, workflow and alert delivery."""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx
import yaml

from sentinelseo.server.alerts import AlertError, send_telegram

ROOT = Path(__file__).resolve().parents[2]


def test_mobile_client_is_a_server_client() -> None:
    config = json.loads((ROOT / "mobile" / "capacitor.config.json").read_text(encoding="utf-8"))
    assert config["appId"].startswith("io.github.")
    assert config["webDir"] == "www"
    package = json.loads((ROOT / "mobile" / "package.json").read_text(encoding="utf-8"))
    assert "@capacitor/android" in package["devDependencies"]
    index = (ROOT / "mobile" / "index.html").read_text(encoding="utf-8")
    for marker in ("server-url", "btn-login", "btn-audit", "health-score", "issue-list", "btn-alert"):
        assert marker in index
    script = (ROOT / "mobile" / "src" / "main.js").read_text(encoding="utf-8")
    for endpoint in (
        "/api/server/login", "/api/server/crawl", "/api/server/jobs/",
        "/api/dashboard/", "/api/issues/", "/api/alerts/telegram",
    ):
        assert endpoint in script
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "cannot run on a phone" in readme
    assert not list(ROOT.glob("**/*.jks")), "keystores must never be committed"


def test_android_workflow_signs_from_secrets_without_publishing() -> None:
    workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "android.yml").read_text(encoding="utf-8"))
    steps = workflow["jobs"]["apk"]["steps"]
    commands = " ".join(str(s.get("run", "")) for s in steps)
    assert "npx cap add android" in commands
    assert "assembleRelease" in commands
    env_blob = " ".join(str(s.get("env", "")) for s in steps)
    assert "SCRAWLY_ANDROID_KEYSTORE_B64" in env_blob
    assert "SCRAWLY_KEYSTORE_B64" in commands
    assert "sign_android.js" in commands
    assert "upload-artifact" in " ".join(str(s.get("uses", "")) for s in steps)
    assert "play_store" not in commands.lower()
    assert "gradlew" in commands


@respx.mock
def test_telegram_alert_delivery(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCRAWLY_PROXY_URL", raising=False)
    route = respx.post("https://api.telegram.org/botTOKEN/sendMessage").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 7}})
    )
    result = send_telegram("TOKEN", "12345", "Audit complete: 2 issues")
    assert result["result"]["message_id"] == 7
    payload = json.loads(route.calls[0].request.content)
    assert payload["chat_id"] == "12345" and "Audit complete" in payload["text"]

    with pytest.raises(AlertError, match="required"):
        send_telegram("", "1", "")


@respx.mock
def test_telegram_auth_error_is_distinct_from_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCRAWLY_PROXY_URL", raising=False)
    respx.post("https://api.telegram.org/botBAD/sendMessage").mock(
        return_value=httpx.Response(401, json={"ok": False})
    )
    with pytest.raises(AlertError, match="401"):
        send_telegram("BAD", "1", "hello")
