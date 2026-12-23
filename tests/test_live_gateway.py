import pytest

from core.gateway import ExecutionGateway
from core.live_gateway import LiveGatewayAdapter, _result_payload


class FakeActions:
    def __init__(self):
        self.calls = []

    def names(self):
        return {"send_message"}

    def run(self, name, arguments, context):
        self.calls.append((name, arguments, context))
        return "message sent"


class FakePlugins:
    _plugins = {"printer"}

    def run(self, name, arguments, *, player=None, session_memory=None):
        return "plugin result"


def test_result_payload_preserves_structured_verification_evidence():
    result = {"verified": True, "status": "completed", "evidence": {"exists": True}}

    assert _result_payload(result) == result


def test_action_side_effect_waits_for_one_time_hud_approval():
    actions = FakeActions()
    pending = []

    def confirm(name, detail, run):
        pending.append((name, detail, run))
        return "[CONFIRMATION_PENDING]"

    gateway = ExecutionGateway(full_access=False)
    adapter = LiveGatewayAdapter(gateway, confirm_request=confirm)
    adapter.register_action_registry(actions, lambda: {"marker": "ui-context"})

    outcome = adapter.execute("send_message", {"message": "hello"}, task_id="task-1")

    assert outcome.startswith("[CONFIRMATION_PENDING]")
    assert actions.calls == []
    with pytest.raises(RuntimeError, match="postcondition could not be verified"):
        pending[0][2]()
    assert actions.calls == [("send_message", {"message": "hello"}, {"marker": "ui-context"})]
    gateway.shutdown()


def test_plugin_calls_are_routed_through_gateway_and_require_approval():
    pending = []
    gateway = ExecutionGateway(full_access=False)
    adapter = LiveGatewayAdapter(
        gateway,
        confirm_request=lambda name, detail, run: pending.append(run) or "[CONFIRMATION_PENDING]",
    )
    adapter.register_plugin_registry(FakePlugins(), lambda: {"player": "ui"})

    result = adapter.execute("printer", {"operation": "print"})

    assert result.startswith("[CONFIRMATION_PENDING]")
    assert len(pending) == 1
    with pytest.raises(RuntimeError, match="postcondition could not be verified"):
        pending[0]()
    gateway.shutdown()
