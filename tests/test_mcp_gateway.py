from dataclasses import dataclass

import pytest

from core.gateway import ExecutionGateway
from core.mcp_gateway import MCPGatewayAdapter
from mcp.client import load_server_configs


@dataclass
class FakeTool:
    server: str
    name: str
    description: str
    input_schema: dict
    permission_tier: str


class FakeManager:
    def __init__(self, tools):
        self.tools = tools
        self.calls = []

    def list_tools(self):
        return self.tools

    def call(self, server, tool, arguments):
        self.calls.append((server, tool, arguments))
        return {"content": [{"type": "text", "text": "ok"}]}


def test_checked_in_freefall_server_has_explicit_tools_and_risk_tiers():
    from pathlib import Path

    configs = load_server_configs(Path(__file__).resolve().parents[1] / "config" / "mcp_servers.yaml")
    freefall = configs["freefall"]

    assert freefall.transport == "stdio"
    assert freefall.command == "freefall"
    assert freefall.args == ["mcp"]
    assert freefall.enabled
    assert freefall.tool_tiers == {
        "freefall_observe": "T1",
        "freefall_run_task": "T2",
        "freefall_task_status": "T0",
        "freefall_tasks": "T0",
        "freefall_act": "T2",
        "freefall_point": "T2",
        "freefall_decide": "T1",
        "freefall_stop": "T0",
        "freefall_set_mode": "T2",
    }


def test_mcp_tools_are_namespaced_and_forbidden_tools_are_not_declared():
    manager = FakeManager([
        FakeTool("freefall", "observe", "Observe current screen", {
            "type": "object", "properties": {"mode": {"type": "string"}},
        }, "T0"),
        FakeTool("freefall", "delete", "Delete a file", {"type": "object"}, "T3"),
    ])
    adapter = MCPGatewayAdapter(manager, ExecutionGateway())

    declarations = adapter.refresh()

    assert [item["name"] for item in declarations] == ["mcp_freefall_observe"]
    assert declarations[0]["parameters"] == {
        "type": "OBJECT", "properties": {"mode": {"type": "STRING"}},
    }
    assert adapter.has("mcp_freefall_observe")
    assert adapter.execute("mcp_freefall_delete", {}).startswith("FAILED:")


def test_mcp_mutation_waits_for_ui_approval_and_is_not_verified_by_return_alone():
    manager = FakeManager([
        FakeTool("freefall", "act", "Act on desktop", {"type": "object"}, "T2"),
    ])
    approvals = []

    def confirm(name, detail, run):
        approvals.append((name, detail, run))
        return "[CONFIRMATION_PENDING]"

    gateway = ExecutionGateway()
    adapter = MCPGatewayAdapter(manager, gateway, confirm_request=confirm)
    adapter.refresh()

    pending = adapter.execute("mcp_freefall_act", {"commands": ["click Save"]})

    assert pending.startswith("[CONFIRMATION_PENDING]")
    assert manager.calls == []
    assert len(approvals) == 1
    with pytest.raises(RuntimeError, match="postcondition could not be verified"):
        approvals[0][2]()
    assert manager.calls == [("freefall", "act", {"commands": ["click Save"]})]
    gateway.shutdown()


def test_mcp_mutation_fails_closed_without_approval_ui():
    manager = FakeManager([
        FakeTool("freefall", "act", "Act on desktop", {"type": "object"}, "T2"),
    ])
    gateway = ExecutionGateway()
    adapter = MCPGatewayAdapter(manager, gateway)
    adapter.refresh()

    result = adapter.execute("mcp_freefall_act", {"commands": ["click Save"]})

    assert result.startswith("FAILED:")
    assert manager.calls == []
    gateway.shutdown()
