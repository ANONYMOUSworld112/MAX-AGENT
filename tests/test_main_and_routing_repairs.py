"""Regression tests for main.py runtime wiring, tool discovery, fail-closed routing, and cancellation."""
from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
import pytest

import main
from core.computer.router import ComputerProviderRouter, browser_provider
from core.freefall_runtime import FreefallControlClient, FreefallGatewayAdapter
from core.gateway import ExecutionGateway
from core.live_gateway import LiveGatewayAdapter
from core.max_infra.state_db import StateDB
from core.policy import _RISK_TABLE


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


def test_maxlive_wires_ui_callbacks_and_clears_interrupt() -> None:
    ui = _StubUI()
    bot = main.MaxLive(ui)
    try:
        assert ui.wake_get_state == bot._wake_state
        assert ui.on_wake_toggle == bot._ui_wake_toggle
        assert ui.on_wake_manual == bot._ui_wake_manual
        assert ui.on_wake_install == bot._ui_wake_install
        assert ui.on_text_command == bot._on_text_command
        assert ui.on_mic_toggle == bot._on_mic_toggle
        assert ui.on_remote_clicked == bot._make_remote_key
        assert ui.on_interrupt == bot.interrupt
        assert ui.on_voice_change == bot._on_voice_change
        assert ui.on_audio_device_change == bot._on_audio_device_change

        bot._interrupted = True
        ui.on_text_command("check status")
        assert bot._interrupted is False
        assert bot._pending_text_commands[-1] == "check status"
    finally:
        bot.shutdown_cleanup()


def test_maxlive_runtime_tool_registry_complete_and_unique() -> None:
    ui = _StubUI()
    bot = main.MaxLive(ui)
    try:
        all_declarations = (
            main.TOOL_DECLARATIONS
            + bot._action_registry.get_tool_declarations()
            + bot._plugin_registry.get_tool_declarations()
            + bot._freefall_adapter.declarations()
        )
        names = [decl["name"] for decl in all_declarations]
        assert len(names) == len(set(names)), "Duplicate tool declarations found"
        assert len(names) >= 35

        for decl in all_declarations:
            params = decl.get("parameters") or {}
            assert params.get("type") == "OBJECT", f"{decl['name']} missing OBJECT parameters"
            name = decl["name"]
            assert name in _RISK_TABLE, f"{name} missing from core.policy._RISK_TABLE"
            assert bot._live_gateway.has(name) or bot._freefall_adapter.has(name), (
                f"{name} is declared for Gemini but missing from execution gateway"
            )
    finally:
        bot.shutdown_cleanup()


def test_unknown_tool_fails_closed_through_live_gateway_and_execute_tool(tmp_path: Path) -> None:
    ui = _StubUI()
    bot = main.MaxLive(ui)
    bot._task_state_db = StateDB(tmp_path / "state.db")
    try:
        gw_result = bot._live_gateway.execute("nonexistent_tool_xyz", {})
        assert gw_result.startswith("FAILED:")

        fn_resp = asyncio.run(
            bot._execute_tool(SimpleNamespace(id="call-unknown", name="nonexistent_tool_xyz", args={}))
        )
        assert fn_resp.response["result"] == "Unknown tool: nonexistent_tool_xyz"
    finally:
        bot.shutdown_cleanup()


def test_execute_tool_cancelled_marks_task_cancelled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ui = _StubUI()
    bot = main.MaxLive(ui)
    db = StateDB(tmp_path / "state.db")
    bot._task_state_db = db
    try:
        def _cancel_sync(*_args, **_kwargs):
            raise asyncio.CancelledError()

        monkeypatch.setattr(bot._live_gateway, "execute", _cancel_sync)
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(
                bot._execute_tool(SimpleNamespace(id="call-cancel", name="system_status", args={}))
            )

        task_row = db.get_task("call-cancel")
        assert task_row is not None
        assert task_row["status"] == "CANCELLED"
    finally:
        bot.shutdown_cleanup()


def test_browser_provider_routes_active_playwright_vs_native(monkeypatch: pytest.MonkeyPatch) -> None:
    from actions import browser_control
    from core import firecrawl_client

    monkeypatch.setattr(browser_control._registry, "has", lambda _b=None: False)
    assert browser_provider("browser_control", {"action": "go_to"}) == "native_browser"
    assert browser_provider("browser_control", {"action": "new_tab"}) == "native_browser"
    assert browser_provider("browser_control", {"action": "search"}) == "native_browser"

    monkeypatch.setattr(browser_control._registry, "has", lambda _b=None: True)
    assert browser_provider("browser_control", {"action": "go_to"}) == "playwright"
    assert browser_provider("browser_control", {"action": "new_tab"}) == "playwright"
    assert browser_provider("browser_control", {"action": "search"}) == "playwright"

    monkeypatch.setattr(firecrawl_client.FirecrawlClient, "configured", property(lambda _self: False))
    assert browser_provider("browser_control", {"action": "click"}) == "playwright"

    monkeypatch.setattr(firecrawl_client.FirecrawlClient, "configured", property(lambda _self: True))
    assert browser_provider("browser_control", {"action": "smart_click"}) == "firecrawl"


def test_freefall_set_mode_verifies_observed_state() -> None:
    class _FakeClient:
        timeout = 5.0

        def __init__(self) -> None:
            self.mode = "dry-run"
            self.calls: list[str] = []

        def call(self, operation: str, **arguments):
            self.calls.append(operation)
            if operation == "set_mode":
                self.mode = arguments["mode"]
                return {"mode": self.mode}
            if operation == "observe":
                return {"mode": self.mode}
            return {}

    client = _FakeClient()
    gw = ExecutionGateway(full_access=True)
    router = ComputerProviderRouter()
    approved = []

    def _confirm(name: str, _detail: str, run):
        approved.append(name)
        run()
        return "[CONFIRMATION_PENDING]"

    ff = FreefallGatewayAdapter(client, gw, confirm_request=_confirm, computer_router=router)
    try:
        res = ff.execute("freefall_set_mode", {"mode": "guide"})
        assert res.startswith("[CONFIRMATION_PENDING]")
        assert approved == ["freefall_set_mode"]
        assert client.calls == ["set_mode", "observe"]
    finally:
        gw.shutdown()


def test_pcm_level_works_even_when_lazy_np_is_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "np", None)
    assert main._pcm_level([]) == 0.0
    level = main._pcm_level([0, 3000, -3000, 3000])
    assert 0.0 < level <= 1.0


def test_screen_gateway_handler_resets_vision_busy_on_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from actions import screen_processor

    ui = _StubUI()
    bot = main.MaxLive(ui)
    try:
        def _boom():
            raise RuntimeError("no webcam")

        monkeypatch.setattr(screen_processor, "_capture_camera", _boom)
        with pytest.raises(RuntimeError, match="no webcam"):
            bot._screen_gateway_handler("screen_process", {"angle": "camera", "text": "look"})
        assert bot._vision_busy is False
    finally:
        bot.shutdown_cleanup()


def test_on_text_command_queues_safely_when_loop_closed() -> None:
    ui = _StubUI()
    bot = main.MaxLive(ui)
    loop = asyncio.new_event_loop()
    loop.close()
    bot._loop = loop
    bot.session = object()
    try:
        bot._on_text_command("queued safely")
        assert bot._pending_text_commands[-1] == "queued safely"
    finally:
        bot.shutdown_cleanup()


def test_spawn_bg_task_and_shutdown_cleanup_cancels_pending() -> None:
    ui = _StubUI()
    bot = main.MaxLive(ui)

    async def _run_and_cleanup() -> bool:
        bot._loop = asyncio.get_running_loop()
        task = bot._spawn_bg_task(asyncio.sleep(60))
        assert task in bot._bg_tasks
        bot.shutdown_cleanup()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        return task.cancelled()

    try:
        assert asyncio.run(_run_and_cleanup()) is True
    finally:
        bot.shutdown_cleanup()
