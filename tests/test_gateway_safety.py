import pytest

from core.contracts import ActionRequest, ChannelTrust, RiskLevel, VerificationOutcome
from core.events import AuditWriter
from core.gateway import ConfirmationRequiredError, ExecutionGateway, PolicyRejectionError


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
