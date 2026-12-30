import threading
import time

import pytest

from core.contracts import ActionRequest, ActionStatus, ChannelTrust, RiskLevel, VerificationOutcome
from core.events import AuditWriter
from core.gateway import (
    ConfirmationRequiredError,
    ExecutionGateway,
    PolicyRejectionError,
    action_cancelled,
)


def test_gateway_audit_redacts_sensitive_parameters():
    audit = AuditWriter()
    gateway = ExecutionGateway(audit=audit)
    gateway.register_handler("save_memory", lambda _name, _params: {"verified": True})
    request = ActionRequest(
        action="save_memory",
        parameters={"api_key": "test-secret-value", "note": "safe text"},
        risk_level=RiskLevel.LOW,
        channel_trust=ChannelTrust.TRUSTED,
    )

    gateway.execute(request)

    serialized = str([event.payload for event in audit._chain])
    assert "test-secret-value" not in serialized
    assert "safe text" not in serialized
    assert "[REDACTED_SECRET]" in serialized
    gateway.shutdown()


def test_gateway_does_not_claim_success_without_postcondition_evidence():
    gateway = ExecutionGateway()
    gateway.register_handler("web_search", lambda _name, _params: {"result": "completed"})
    request = ActionRequest(
        action="web_search",
        risk_level=RiskLevel.LOW,
        channel_trust=ChannelTrust.TRUSTED,
    )

    result = gateway.execute(request)

    assert result.success is False
    assert result.verification_outcome is VerificationOutcome.UNKNOWN
    assert result.error_message == "Execution returned, but its postcondition could not be verified."
    gateway.shutdown()


@pytest.mark.parametrize("risk", [RiskLevel.HIGH, RiskLevel.CRITICAL])
def test_full_access_keeps_high_and_critical_actions_behind_confirmation(risk):
    gateway = ExecutionGateway(full_access=True)
    gateway.register_action_risk("test_action", risk)
    gateway.register_handler("test_action", lambda _name, _params: {"verified": True})
    request = ActionRequest(
        action="test_action",
        risk_level=risk,
        channel_trust=ChannelTrust.SEMI_TRUSTED,
    )

    with pytest.raises(ConfirmationRequiredError):
        gateway.execute(request)
    gateway.shutdown()


def test_full_access_executes_routine_actions_without_confirmation():
    gateway = ExecutionGateway(full_access=True)
    gateway.register_action_risk("test_action", RiskLevel.MEDIUM)
    gateway.register_handler("test_action", lambda _name, _params: {"verified": True})
    request = ActionRequest(
        action="test_action", risk_level=RiskLevel.MEDIUM,
        channel_trust=ChannelTrust.SEMI_TRUSTED,
    )

    assert gateway.execute(request).success is True
    gateway.shutdown()


def test_default_autonomous_policy_executes_routine_browser_and_desktop_actions(monkeypatch):
    monkeypatch.delenv("MAX_FULL_ACCESS", raising=False)
    gateway = ExecutionGateway()
    for action in ("browser_control", "computer_control", "freefall_run_task", "freefall_point"):
        gateway.register_action_risk(action, RiskLevel.MEDIUM)
        gateway.register_handler(action, lambda _name, _params: {"verified": True})
        request = ActionRequest(action=action, parameters={"action": "click"},
                                risk_level=RiskLevel.MEDIUM, channel_trust=ChannelTrust.SEMI_TRUSTED)
        assert gateway.execute(request).success is True
    gateway.shutdown()


def test_full_access_keeps_package_install_behind_confirmation():
    gateway = ExecutionGateway(full_access=True)
    gateway.register_handler("pip_install", lambda _name, _params: {"verified": True})
    request = ActionRequest(action="pip_install", risk_level=RiskLevel.MEDIUM,
                           channel_trust=ChannelTrust.SEMI_TRUSTED)

    with pytest.raises(ConfirmationRequiredError):
        gateway.execute(request)
    gateway.shutdown()


@pytest.mark.parametrize(
    "action",
    ["send_message", "send_email", "delete_file", "move_file", "pip_install"],
)
def test_full_access_does_not_approve_external_or_destructive_actions(action):
    gateway = ExecutionGateway(full_access=True)
    gateway.register_handler(action, lambda _name, _params: {"verified": True})
    request = ActionRequest(action=action, risk_level=RiskLevel.LOW,
                           channel_trust=ChannelTrust.SEMI_TRUSTED)

    with pytest.raises(ConfirmationRequiredError):
        gateway.execute(request)
    gateway.shutdown()


def test_full_access_still_rejects_prohibited_actions():
    gateway = ExecutionGateway(full_access=True)
    gateway.register_action_risk("test_action", RiskLevel.PROHIBITED)
    gateway.register_handler("test_action", lambda _name, _params: {"verified": True})
    request = ActionRequest(
        action="test_action",
        risk_level=RiskLevel.PROHIBITED,
        channel_trust=ChannelTrust.SEMI_TRUSTED,
    )

    with pytest.raises(PolicyRejectionError):
        gateway.execute(request)

    gateway.shutdown()


def test_cancelled_running_action_cannot_report_completed():
    entered = threading.Event()
    release = threading.Event()
    gateway = ExecutionGateway(max_workers=1)
    gateway.register_action_risk("slow_action", RiskLevel.LOW)

    def slow_handler(_name, _params):
        entered.set()
        release.wait(2)
        return {"verified": True}

    gateway.register_handler("slow_action", slow_handler)
    results = []
    action = ActionRequest(action="slow_action", risk_level=RiskLevel.LOW,
                           channel_trust=ChannelTrust.TRUSTED)
    worker = threading.Thread(target=lambda: results.append(gateway.execute(action)))
    worker.start()
    assert entered.wait(1)

    queued_result = []
    queued = ActionRequest(action="queued_action", risk_level=RiskLevel.LOW,
                           channel_trust=ChannelTrust.TRUSTED)
    gateway.register_handler("queued_action", lambda _name, _params: {"verified": True})
    gateway.register_action_risk("queued_action", RiskLevel.LOW)
    queued_worker = threading.Thread(target=lambda: queued_result.append(gateway.execute(queued)))
    queued_worker.start()
    deadline = time.monotonic() + 1
    while time.monotonic() < deadline:
        with gateway._lock:
            if len(gateway._pending_futures) == 2:
                break
        time.sleep(0.005)
    with gateway._lock:
        assert len(gateway._pending_futures) == 2
    gateway.cancel_pending()
    release.set()
    worker.join(2)
    queued_worker.join(2)

    assert results and results[0].status is ActionStatus.CANCELLED
    assert results[0].success is False
    assert queued_result and queued_result[0].status is ActionStatus.CANCELLED
    gateway.shutdown()


def test_emergency_stop_blocks_new_gateway_actions(monkeypatch):
    monkeypatch.setattr("core.kill_switch.is_armed", lambda: False)
    gateway = ExecutionGateway(full_access=True)
    gateway.register_action_risk("test_action", RiskLevel.LOW)
    gateway.register_handler("test_action", lambda _name, _params: {"verified": True})
    request = ActionRequest(action="test_action", risk_level=RiskLevel.LOW,
                           channel_trust=ChannelTrust.TRUSTED)

    with pytest.raises(PolicyRejectionError, match="Emergency stop is engaged"):
        gateway.execute(request)
    gateway.shutdown()


def test_gateway_cancellation_token_reaches_running_handler():
    entered = threading.Event()
    gateway = ExecutionGateway(max_workers=1)
    gateway.register_action_risk("cooperative_action", RiskLevel.LOW)

    def cooperative_handler(_name, _params):
        entered.set()
        while not action_cancelled():
            time.sleep(0.005)
        return {"verified": True}

    gateway.register_handler("cooperative_action", cooperative_handler)
    results = []
    request = ActionRequest(action="cooperative_action", risk_level=RiskLevel.LOW,
                            channel_trust=ChannelTrust.TRUSTED)
    worker = threading.Thread(target=lambda: results.append(gateway.execute(request)))
    worker.start()

    assert entered.wait(1)
    gateway.cancel_pending()
    worker.join(1)

    assert not worker.is_alive()
    assert results and results[0].status is ActionStatus.CANCELLED
    gateway.shutdown()
