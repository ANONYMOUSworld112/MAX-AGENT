import threading
import time

import pytest

from core.computer.router import ComputerProviderRouter, browser_provider
from core.contracts import ActionRequest, RiskLevel
from core.gateway import ExecutionGateway
from core.live_gateway import LiveGatewayAdapter


def test_router_selects_bound_provider_and_preserves_structured_evidence():
    router = ComputerProviderRouter()
    router.bind("file_search", "native_files", resource="filesystem")

    result = router.execute(
        "file_search", {"query": "report"},
        lambda _action, _arguments: {"verified": True, "matches": 2},
    )

    assert result == {"verified": True, "matches": 2, "provider": "native_files"}
    assert router.provider_for("file_search") == "native_files"


def test_router_rejects_unbound_or_unsupported_capabilities():
    router = ComputerProviderRouter()
    router.bind("desktop_click", "freefall", supports=lambda _action, args: args.get("mode") == "drive")

    with pytest.raises(LookupError):
        router.provider_for("unknown")
    with pytest.raises(LookupError):
        router.execute("desktop_click", {"mode": "guide"}, lambda *_: {"verified": True})


def test_shared_resource_lock_serializes_desktop_providers():
    router = ComputerProviderRouter()
    router.bind("one", "provider_a", "desktop")
    router.bind("two", "provider_b", "desktop")
    first_entered = threading.Event()
    release_first = threading.Event()
    second_entered = threading.Event()

    def first_handler(_action, _arguments):
        first_entered.set()
        assert release_first.wait(1)
        return {"verified": True}

    first = threading.Thread(target=lambda: router.execute("one", {}, first_handler))
    second = threading.Thread(target=lambda: router.execute(
        "two", {}, lambda *_: (second_entered.set() or {"verified": True}),
    ))
    first.start()
    assert first_entered.wait(1)
    second.start()
    time.sleep(0.03)
    assert not second_entered.is_set()
    release_first.set()
    first.join(1)
    second.join(1)
    assert second_entered.is_set()


def test_browser_provider_selection_is_deterministic(monkeypatch):
    class FirecrawlEnabled:
        configured = True

    monkeypatch.setattr("core.firecrawl_client.FirecrawlClient", FirecrawlEnabled)

    assert browser_provider("browser_control", {"action": "open"}) == "native_browser"
    assert browser_provider("browser_control", {"action": "click"}) == "firecrawl"
    assert browser_provider("browser_control", {"action": "get_text"}) == "playwright"


def test_live_gateway_routes_computer_capability_and_keeps_provider_evidence():
    gateway = ExecutionGateway()
    router = ComputerProviderRouter()
    adapter = LiveGatewayAdapter(gateway, computer_router=router)
    adapter.register_handler(
        "computer_control", lambda _action, _args: {"verified": True, "result": "typed"},
        RiskLevel.LOW, provider="legacy_pyautogui",
    )
    request = ActionRequest(action="computer_control", parameters={"action": "type"},
                            risk_level=RiskLevel.LOW)

    result = gateway.execute(request)

    assert result.output["provider"] == "legacy_pyautogui"
    assert result.verification_outcome.value == "SUCCESS"
    gateway.shutdown()
