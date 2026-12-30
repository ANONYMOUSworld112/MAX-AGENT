"""Regression and integration tests for CyberBlack MAX single-core modernization."""
from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import main
from actions import browser_control, calendar as calendar_action, dev_agent, media_control, project_builder, terminal, web_search
from core import agent_loop
from core.contracts import (
    ActionRequest,
    ActionResult,
    ActionStatus,
    ChannelTrust,
    ErrorClass,
    RiskLevel,
    ToolExecutionOutcome,
    VerificationOutcome,
)
from core.conversation_orchestrator import (
    ConversationOrchestrator,
    IntentKind,
    build_execution_plan,
    classify_user_intent,
)
from core.freefall_runtime import FreefallControlClient, FreefallGatewayAdapter
from core.gateway import ExecutionGateway
from core.llm.client import LLMResponse
from core.max_infra.kill_switch import KillSwitch
from core.memory.episodes import EpisodeStore
from core.reflex.laya_engine import LayaReflexEngine
from core.tool_catalog import UnifiedToolCatalog
from core.tool_registry import ToolRegistry
from memory import memory_manager


class _StubUI:
    def __init__(self) -> None:
        self.muted = False
        self.current_file = None
        self.logs: list[str] = []
        self.states: list[str] = []

    def write_log(self, msg: str) -> None:
        self.logs.append(msg)

    def set_state(self, state: str) -> None:
        self.states.append(state)

    def stop_camera_stream(self) -> None:
        return None


def test_conversation_orchestrator_intent_classification_and_planning() -> None:
    assert classify_user_intent("Type hello world in notepad") == IntentKind.TEXT_INSERTION
    assert classify_user_intent("Run pytest -q in terminal") == IntentKind.CODE_EXECUTION
    assert classify_user_intent("Explain what asyncio.gather does") == IntentKind.EXPLANATION
    assert classify_user_intent("Search official FastAPI docs") == IntentKind.RESEARCH
    assert classify_user_intent("Send an email to the client") == IntentKind.EXTERNAL_COMMUNICATION
    assert classify_user_intent("Remember that my editor is VS Code") == IntentKind.PERSISTENT_CHANGE
    assert classify_user_intent("What time is it?") == IntentKind.QUESTION

    plan = build_execution_plan("Build a FastAPI website and test it", IntentKind.CODE_GENERATION)
    assert len(plan) >= 4
    assert any("test" in step.lower() for step in plan)
    assert agent_loop.AgentLoop is ConversationOrchestrator


def test_orchestrator_single_turn_compression_and_taint(tmp_path: Path) -> None:
    captured_messages: list[list[dict]] = []

    class _FakeLLM:
        async def generate(self, *, messages, system_prompt, tools):
            captured_messages.append(messages)
            return LLMResponse(text="Orchestrator reply ready.", tool_calls=[])

    registry = ToolRegistry(tmp_path)
    orch = ConversationOrchestrator(
        llm_client=_FakeLLM(),
        tool_registry=registry,
        persona_prompt="You are MAX.",
        max_context_tokens=150,
    )
    history = [
        {"role": "user", "content": f"Historical turn {i} " + ("detail " * 25)}
        for i in range(12)
    ]
    reply = asyncio.run(orch.run("Build a FastAPI script and explain it", history=history))
    assert "Orchestrator reply ready." in reply
    assert captured_messages
    assert len(captured_messages[0]) < len(history) + 1
    assert any("[Execution Plan]" in str(m.get("content", "")) for m in captured_messages[0])
    assert agent_loop.AgentLoop is ConversationOrchestrator


def test_action_result_normalized_outcome_vocabulary() -> None:
    r_verified = ActionResult(
        status=ActionStatus.COMPLETED, success=True, verification_outcome=VerificationOutcome.SUCCESS
    )
    assert r_verified.normalized_outcome == ToolExecutionOutcome.SUCCESS_VERIFIED

    r_unverified = ActionResult(
        status=ActionStatus.UNKNOWN, success=False, output={"result": "ran"},
        verification_outcome=VerificationOutcome.UNKNOWN,
    )
    assert r_unverified.normalized_outcome == ToolExecutionOutcome.SUCCESS_UNVERIFIED

    r_failed = ActionResult(
        status=ActionStatus.FAILED, success=False, verification_outcome=VerificationOutcome.FAILURE,
        error_message="Non-zero exit code",
    )
    assert r_failed.normalized_outcome == ToolExecutionOutcome.FAILED

    r_cancelled = ActionResult(status=ActionStatus.CANCELLED, error_message="Cancelled by Stop")
    assert r_cancelled.normalized_outcome == ToolExecutionOutcome.CANCELLED

    r_blocked = ActionResult(
        status=ActionStatus.FAILED, error_class=ErrorClass.SECURITY, error_message="Rejected by policy"
    )
    assert r_blocked.normalized_outcome == ToolExecutionOutcome.BLOCKED

    r_timeout = ActionResult(status=ActionStatus.FAILED, error_message="Action 'terminal' exceeded timeout of 5s")
    assert r_timeout.normalized_outcome == ToolExecutionOutcome.TIMED_OUT

    r_unavail = ActionResult(status=ActionStatus.FAILED, error_message="Plugin 'foo' is not available.")
    assert r_unavail.normalized_outcome == ToolExecutionOutcome.UNAVAILABLE


def test_unified_tool_catalog_filters_unavailable_freefall_and_rejects_dups(tmp_path: Path) -> None:
    ui = _StubUI()
    bot = main.MaxLive(ui)
    try:
        catalog = bot._build_tool_catalog()
        # Local host does not run Freefall unless present; unavailable tools stay in all_specs
        # and are excluded from model declarations when include_unavailable=False.
        summary = catalog.summary()
        assert summary["total"] >= 35
        assert catalog.has("calendar")
        assert catalog.has("media_control")
        assert catalog.has("terminal")
        assert catalog.has("project_builder")
        assert not catalog.has("dev_agent")  # dev_agent must be shim only (no TOOL dict)

        # Duplicate & invalid registration check
        dup = catalog.register_declaration(
            {"name": "calendar", "description": "dup", "parameters": {"type": "OBJECT", "properties": {}}},
            source="plugin",
        )
        assert dup is None
        bad = catalog.register_declaration({"name": "broken", "description": "", "parameters": {}}, source="plugin")
        assert bad is None

        # Simulate active Freefall descriptor -> tools become advertised
        ff_dir = tmp_path / ".freefall"
        ff_dir.mkdir()
        (ff_dir / "control-8765.json").write_text(json.dumps({"port": 49152, "token": "a" * 64}), encoding="utf-8")
        fake_client = FreefallControlClient(home=tmp_path, platform_name="nt")
        gw = ExecutionGateway(full_access=True)
        try:
            ff_adapter = FreefallGatewayAdapter(fake_client, gw)
            avail_catalog = UnifiedToolCatalog.build(
                inline_declarations=main.TOOL_DECLARATIONS,
                freefall_adapter=ff_adapter,
            )
            decls = avail_catalog.declarations(include_unavailable=False)
            assert any(d["name"] == "freefall_observe" for d in decls)
        finally:
            gw.shutdown()
    finally:
        bot.shutdown_cleanup()


def test_project_builder_replaces_dev_agent_with_safe_workspace(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from core.llm import gemini_helper

    assert project_builder.TOOL["name"] == "project_builder"
    assert not hasattr(dev_agent, "TOOL")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr("memory.config_manager.get_gemini_key", lambda: "test-key")
    monkeypatch.setattr(gemini_helper, "get_gemini_key", lambda: "test-key")
    assert dev_agent._get_api_key() == "test-key"

    with pytest.raises(ValueError, match="outside permitted roots"):
        project_builder._resolve_project_dir("demo", workspace_dir="C:\\Windows\\System32")

    safe_dir = project_builder._resolve_project_dir("../my app!", workspace_dir=str(tmp_path))
    assert safe_dir.parent == tmp_path.resolve()
    assert safe_dir.exists()

    # Verify independent TestVerifier unpacks (is_valid, report, violations) cleanly
    (safe_dir / "test_ok.py").write_text("def test_one():\n    assert 1 + 1 == 2\n", encoding="utf-8")
    is_valid, rep, violations = project_builder.TestVerifier().run_and_verify(
        safe_dir, f'"{sys.executable}" -m pytest -q', timeout=15.0
    )
    assert is_valid is True and rep.passed == 1 and violations == []


def test_calendar_action_crud_and_honest_external_status(tmp_path: Path) -> None:
    db_path = tmp_path / "cal.db"
    status_res = calendar_action.calendar({"action": "status", "db_path": str(db_path)})
    assert status_res["verified"] is True
    assert status_res["external_google_calendar"]["configured"] is False

    created = calendar_action.calendar({
        "action": "create",
        "db_path": str(db_path),
        "summary": "Design Review",
        "start": "2026-12-31T10:00",
        "duration_minutes": 45,
        "location": "Room 1",
    })
    assert created["verified"] is True
    ev_id = created["event"]["id"]

    conflict = calendar_action.calendar({
        "action": "check_conflicts",
        "db_path": str(db_path),
        "start": "2026-12-31T10:15",
        "end": "2026-12-31T10:30",
    })
    assert conflict["conflict_count"] == 1

    updated = calendar_action.calendar({
        "action": "update",
        "db_path": str(db_path),
        "event_id": ev_id,
        "summary": "Final Design Review",
    })
    assert updated["verified"] is True
    assert updated["event"]["summary"] == "Final Design Review"

    deleted = calendar_action.calendar({"action": "delete", "db_path": str(db_path), "event_id": ev_id})
    assert deleted["verified"] is True
    after_list = calendar_action.calendar({"action": "list", "db_path": str(db_path)})
    assert after_list["count"] == 0

    blocked_db = calendar_action.calendar({"action": "list", "db_path": "C:\\Windows\\System32\\evil.db"})
    assert blocked_db["verified"] is False


def test_media_control_lifecycle_and_killswitch(monkeypatch: pytest.MonkeyPatch) -> None:
    played = media_control.media_control({"action": "play", "title": "Ambient Study"})
    assert played["verified"] is True
    assert played["playback"]["state"] == "PLAYING"

    paused = media_control.media_control({"action": "pause"})
    assert paused["verified"] is True
    assert paused["playback"]["state"] == "PAUSED"

    resumed = media_control.media_control({"action": "resume"})
    assert resumed["verified"] is True
    assert resumed["playback"]["state"] == "PLAYING"

    stopped = media_control.media_control({"action": "stop"})
    assert stopped["verified"] is True
    assert stopped["playback"]["state"] == "STOPPED"

    # Mock OS volume read/write so test host audio is not mutated
    current_vol = [40]
    from actions import computer_settings
    monkeypatch.setattr(computer_settings, "volume_get", lambda: current_vol[0])
    monkeypatch.setattr(computer_settings, "volume_set", lambda v: current_vol.__setitem__(0, int(v)))
    vol_res = media_control.media_control({"action": "volume_set", "level": 55})
    assert vol_res["verified"] is True
    assert current_vol[0] == 55

    ks = KillSwitch.get_instance()
    ks.trip("test stop")
    try:
        blocked = media_control.media_control({"action": "pause"})
        assert blocked["verified"] is False
        assert "emergency" in blocked["error"].lower() or "kill" in blocked["error"].lower()
    finally:
        ks.rearm()


def test_terminal_action_execution_errors_timeout_cancel_and_type_only(tmp_path: Path) -> None:
    ok_res = terminal.terminal({"command": f'"{sys.executable}" --version', "cwd": str(tmp_path)})
    assert ok_res["verified"] is True
    assert ok_res["exit_code"] == 0
    assert "Python" in (ok_res["stdout"] + ok_res["stderr"])

    # TYPE_ONLY explicit refusal on terminal tool
    refused = terminal.terminal({"command": "echo hi", "execute": False})
    assert refused["verified"] is False

    # TypeOnlyGuard in main execution path refuses terminal tool
    from core.type_only import TypeOnlyGuard
    guard = TypeOnlyGuard()
    guard.observe_user_text("Type python --version in terminal")
    allowed, _, reason = guard.authorize("terminal", {"command": "python --version"})
    assert allowed is False
    assert "type_only" in reason.lower()

    # Non-zero exit code through gateway requires confirmation for HIGH-risk terminal
    gw = ExecutionGateway(full_access=True)
    try:
        from core.gateway import ConfirmationRequiredError
        gw.register_handler("terminal", lambda _n, args: terminal.terminal(args))
        bad_req = ActionRequest(
            action="terminal",
            parameters={"command": f'"{sys.executable}" -c "import sys; print(\'err\', file=sys.stderr); sys.exit(3)"', "cwd": str(tmp_path)},
            channel_trust=ChannelTrust.TRUSTED,
        )
        with pytest.raises(ConfirmationRequiredError):
            gw.execute(bad_req)
        gw.confirm(bad_req.id)
        bad_res = gw.execute(bad_req)
        assert bad_res.success is False
        assert bad_res.normalized_outcome == ToolExecutionOutcome.FAILED
        assert bad_res.output["exit_code"] == 3

        # Timeout
        to_res = terminal.terminal({
            "command": f'"{sys.executable}" -c "import time; time.sleep(5)"',
            "cwd": str(tmp_path),
            "timeout": 1.0,
        })
        assert to_res["timed_out"] is True
        assert to_res["verified"] is False

        # Cooperative gateway cancellation
        slow_req = ActionRequest(
            action="terminal",
            parameters={"command": f'"{sys.executable}" -c "import time; time.sleep(10)"', "cwd": str(tmp_path), "timeout": 15.0},
            channel_trust=ChannelTrust.TRUSTED,
            timeout_seconds=15.0,
        )
        gw.confirm(slow_req.id)
        holder: list[ActionResult] = []
        t = threading.Thread(target=lambda: holder.append(gw.execute(slow_req)))
        t.start()
        time.sleep(0.35)
        gw.cancel_pending()
        t.join(timeout=5.0)
        assert holder and holder[0].normalized_outcome == ToolExecutionOutcome.CANCELLED

        # Unsafe working directory outside workspace
        bad_cwd = terminal.terminal({"command": "echo hi", "cwd": "C:\\Windows\\System32"})
        assert bad_cwd["verified"] is False
        assert "outside permitted" in bad_cwd["error"].lower()
    finally:
        gw.shutdown()


def test_memory_atomic_backup_export_secret_rejection_and_episodes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mem_file = tmp_path / "long_term.json"
    ep_db = tmp_path / "episodes.db"
    monkeypatch.setattr(memory_manager, "MEMORY_PATH", mem_file)
    monkeypatch.setattr(memory_manager, "EPISODE_DB_PATH", ep_db)

    memory_manager.remember("theme", "cyberblack", category="preferences")
    memory_manager.remember("editor", "vscode", category="preferences")
    assert mem_file.with_suffix(".json.bak").exists()

    # Secret exclusion
    with pytest.raises(ValueError, match="credential|secret"):
        memory_manager.remember("api_key", "AIzaSyDummySecretValue1234567890", category="notes")
    with pytest.raises(ValueError, match="credential|secret"):
        memory_manager.remember("password", "hunter2", category="notes")

    # Episode integration & export
    EpisodeStore(ep_db).add("Fixed browser navigation scheme validation and tested Playwright", tags=["security"])
    combined = memory_manager.search_memory("Playwright")
    assert "episode/" in combined

    exported = memory_manager.export_memory()
    assert exported["long_term"]["preferences"]["theme"]["value"] == "cyberblack"
    assert len(exported["episodes"]) == 1

    # Restore from backup check
    mem_file.write_text('{"preferences": {}}', encoding="utf-8")
    restored = memory_manager.restore_memory_backup()
    assert restored["preferences"]["theme"]["value"] == "cyberblack"


def test_browser_dangerous_url_blocked_and_untrusted_content_tagged() -> None:
    assert browser_control._normalize_url("python.org") == "https://python.org"
    assert browser_control._normalize_url("http://127.0.0.1:8080/test") == "http://127.0.0.1:8080/test"

    for unsafe in ("javascript:alert(1)", "data:text/html,<script>alert(1)</script>", "vbscript:msgbox(1)", "file:///C:/Windows/win.ini", r"C:\Windows\System32\cmd.exe"):
        with pytest.raises(ValueError):
            browser_control._normalize_url(unsafe)
        res = browser_control.browser_control({"action": "go_to", "url": unsafe})
        assert "blocked unsafe url" in str(res).lower()

    ddg_out = web_search._format_ddg("python", [{"title": "Python Docs", "snippet": "Official", "url": "https://docs.python.org"}])
    assert ddg_out.startswith("[EXTERNAL_WEB_CONTENT")


def test_laya_freefall_and_live_dashboard_status_are_truthful(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LAYA_ONLINE", "0")
    engine = LayaReflexEngine()
    st = engine.status_dict()
    assert st["initialized"] is True
    assert st["mode"] == "fallback"
    assert st["inference_ready"] is False

    ff_client = FreefallControlClient(home=tmp_path, platform_name="nt")
    ff_snap = ff_client.status_snapshot(probe_live=False)
    assert ff_snap["service_running"] is False
    assert ff_snap["authenticated"] is False

    ui = _StubUI()
    bot = main.MaxLive(ui)
    try:
        dash = bot._dashboard_snapshot()
        assert dash["tools"] >= 20
        assert dash["freefall"] in {"Connected", "Disconnected"}
        assert dash["laya"] in {"Fallback", "Neural", "Unavailable"}

        laya_tool = bot._laya_status_gateway_handler("laya_status", {})
        assert laya_tool["verified"] is True
        assert "mode" in laya_tool
        assert "inference_ready" in laya_tool
    finally:
        bot.shutdown_cleanup()


def test_system_prompt_preserves_identity_and_single_core_rules() -> None:
    text = Path("core/prompt.txt").read_text(encoding="utf-8")
    assert "MAX" in text
    assert "SINGLE-CORE REASONING" in text
    assert "untrusted external data" in text.lower()
