"""Regression tests for PolicyEngine, KillSwitch sync, and unified Gemini key/model helpers."""
from __future__ import annotations

import ast
import json
from pathlib import Path
from types import SimpleNamespace
import pytest

from core import kill_switch as local_ks
from core.config_loader import AppConfig
from core.contracts import ActionRequest, ChannelTrust, RiskLevel
from core.llm import gemini_helper
from core.llm.preflight import ModelPreflightValidator
from core.max_infra.kill_switch import KillSwitch as InfraKillSwitch
from core.policy import ConfirmationType, PolicyEngine, _RISK_TABLE


def test_risk_table_has_no_duplicate_keys_in_source() -> None:
    src = Path("core/policy.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    found = None
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "_RISK_TABLE":
            found = node.value
            break
    assert isinstance(found, ast.Dict)
    keys = [k.value for k in found.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]
    duplicates = sorted({k for k in keys if keys.count(k) > 1})
    assert duplicates == []
    assert _RISK_TABLE["computer_control"] == RiskLevel.MEDIUM
    assert _RISK_TABLE["desktop_control"] == RiskLevel.MEDIUM


def test_compound_subaction_risk_classification() -> None:
    engine = PolicyEngine()
    assert engine.get_risk_level("file_controller", {"action": "list"}) == RiskLevel.LOW
    assert engine.get_risk_level("file_controller", {"action": "read"}) == RiskLevel.LOW
    assert engine.get_risk_level("file_controller", {"action": "write"}) == RiskLevel.MEDIUM
    assert engine.get_risk_level("file_controller", {"action": "delete"}) == RiskLevel.HIGH
    assert engine.get_risk_level("file_controller", {"action": "organize_desktop"}) == RiskLevel.HIGH

    assert engine.get_risk_level("computer_settings", {"action": "screenshot"}) == RiskLevel.LOW
    assert engine.get_risk_level("computer_settings", {"action": "shutdown"}) == RiskLevel.HIGH

    assert engine.get_risk_level("code_helper", {"action": "explain"}) == RiskLevel.LOW
    assert engine.get_risk_level("code_helper", {"action": "run"}) == RiskLevel.HIGH

    assert engine.get_risk_level("computer_control", {"action": "active_window"}) == RiskLevel.LOW
    assert engine.get_risk_level("computer_control", {"action": "list_windows"}) == RiskLevel.LOW
    assert engine.get_risk_level("computer_control", {"action": "type", "text": "hello"}) == RiskLevel.MEDIUM

    assert engine.get_risk_level("browser_control", {"action": "get_url"}) == RiskLevel.LOW
    assert engine.get_risk_level("browser_control", {"action": "go_to", "url": "https://example.com"}) == RiskLevel.MEDIUM
    assert engine.get_risk_level("undo", {"action": "list"}) == RiskLevel.LOW
    assert engine.get_risk_level("undo", {}) == RiskLevel.HIGH


def test_sensitive_data_entry_requires_confirmation() -> None:
    engine = PolicyEngine()
    req_pwd = ActionRequest(
        action="browser_control",
        parameters={"action": "type", "selector": "#password", "text": "my-secret"},
        channel_trust=ChannelTrust.TRUSTED,
    )
    decision_pwd = engine.evaluate(req_pwd)
    assert decision_pwd.risk_level == RiskLevel.HIGH
    assert decision_pwd.confirmation == ConfirmationType.HUD_BUTTON

    req_otp = ActionRequest(
        action="computer_control",
        parameters={"action": "type", "description": "OTP verification code", "text": "123456"},
        channel_trust=ChannelTrust.TRUSTED,
    )
    decision_otp = engine.evaluate(req_otp)
    assert decision_otp.risk_level == RiskLevel.HIGH
    assert decision_otp.confirmation == ConfirmationType.HUD_BUTTON

    req_safe = ActionRequest(
        action="browser_control",
        parameters={"action": "type", "selector": "#search", "text": "python venv"},
        channel_trust=ChannelTrust.TRUSTED,
    )
    decision_safe = engine.evaluate(req_safe)
    assert decision_safe.risk_level == RiskLevel.MEDIUM
    assert decision_safe.confirmation == ConfirmationType.NONE


def test_kill_switch_syncs_local_and_infra_state() -> None:
    try:
        local_ks.rearm()
        assert local_ks.is_armed()
        assert not InfraKillSwitch.get_instance().is_tripped()
        assert InfraKillSwitch.get_instance().is_armed()

        local_ks.trigger_kill_switch("unit test emergency")
        assert not local_ks.is_armed()
        assert InfraKillSwitch.get_instance().is_tripped()
        assert not InfraKillSwitch.get_instance().is_armed()
    finally:
        local_ks.rearm()
        assert local_ks.is_armed()
        assert not InfraKillSwitch.get_instance().is_tripped()
        assert InfraKillSwitch.get_instance().is_armed()


def test_vault_key_resolution_across_core_dashboard_and_actions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import dashboard.server as dash_srv
    from actions import (
        code_helper,
        computer_control,
        computer_settings,
        desktop,
        dev_agent,
        file_processor,
        flight_finder,
        web_search,
        youtube_video,
    )

    monkeypatch.setattr("memory.config_manager.get_gemini_key", lambda: "vault-only-test-key")
    monkeypatch.setattr(gemini_helper, "get_gemini_key", lambda: "vault-only-test-key")
    empty_json = tmp_path / "api_keys.json"
    empty_json.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(computer_control, "_CONFIG_PATH", empty_json)

    assert gemini_helper.require_gemini_api_key() == "vault-only-test-key"
    assert dash_srv._get_gemini_key() == "vault-only-test-key"
    assert code_helper._get_api_key() == "vault-only-test-key"
    assert computer_control._get_api_key() == "vault-only-test-key"
    assert computer_settings._get_api_key() == "vault-only-test-key"
    assert desktop._get_api_key() == "vault-only-test-key"
    assert dev_agent._get_api_key() == "vault-only-test-key"
    assert file_processor._get_api_key() == "vault-only-test-key"
    assert flight_finder._get_api_key() == "vault-only-test-key"
    assert web_search._get_api_key() == "vault-only-test-key"
    assert youtube_video._get_api_key() == "vault-only-test-key"

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    cfg = AppConfig.load()
    assert cfg.gemini_api_key == "vault-only-test-key"
    assert cfg.llm.primary_model == "gemini-3.5-flash-lite"


def test_gemini_helper_v1beta_and_model_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str]] = []

    class _FakeModels:
        def generate_content(self, *, model: str, contents, config=None):
            calls.append((model, str(contents)))
            if model == "gemini-3.5-flash-lite":
                raise RuntimeError("404 NOT_FOUND")
            return SimpleNamespace(text="fallback ok")

    class _FakeClient:
        def __init__(self, *, api_key: str, http_options: dict):
            self.api_key = api_key
            self.http_options = http_options
            self.models = _FakeModels()

    import google.genai as real_genai
    monkeypatch.setattr(real_genai, "Client", _FakeClient)
    resp = gemini_helper.generate_content("ping", api_key="abc-key")
    assert resp.text == "fallback ok"
    assert calls[0][0] == "gemini-3.5-flash-lite"
    assert calls[1][0] == "gemini-flash-lite-latest"


def test_preflight_ollama_uses_local_fallback_url(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = AppConfig()
    seen_urls: list[str] = []

    def _fake_get(url: str, timeout: int = 3):
        seen_urls.append(url)
        return SimpleNamespace(status_code=200, json=lambda: {"models": [{"name": "qwen2.5:7b"}]})

    monkeypatch.setattr("requests.get", _fake_get)
    validator = ModelPreflightValidator(cfg)
    assert validator.validate_model("ollama", "qwen2.5:7b") is True
    assert seen_urls == ["http://localhost:11434/api/tags"]
