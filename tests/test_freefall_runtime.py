import json
import threading
from pathlib import Path

import pytest

from core.freefall_runtime import FreefallControlClient, FreefallGatewayAdapter
from core.gateway import ExecutionGateway


class FakeSocket:
    def __init__(self, reply):
        self.reply = reply
        self.sent = b""
        self.address = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def settimeout(self, _timeout):
        pass

    def connect(self, address):
        self.address = address

    def sendall(self, data):
        self.sent = data

    def recv(self, _size):
        value, self.reply = self.reply, b""
        return value


def test_windows_control_call_uses_owner_token_and_loopback(monkeypatch, tmp_path: Path):
    token = "a" * 64
    endpoint = tmp_path / ".freefall"
    endpoint.mkdir()
    (endpoint / "control-8765.json").write_text(json.dumps({"port": 45678, "token": token}))
    fake = FakeSocket(b'{"value":{"state":"idle"}}\n')
    monkeypatch.setattr("core.freefall_runtime.socket.socket", lambda *_args: fake)

    result = FreefallControlClient(home=tmp_path, platform_name="nt").call("tasks")

    assert result == {"state": "idle"}
    assert fake.address == ("127.0.0.1", 45678)
    assert json.loads(fake.sent) == {"op": "tasks", "token": token}


def test_posix_control_call_reads_and_sends_unix_socket_token(monkeypatch, tmp_path: Path):
    token = "c" * 64
    endpoint = tmp_path / ".freefall"
    endpoint.mkdir()
    (endpoint / "control-8765.token").write_text(token)
    fake = FakeSocket(b'{"value":{"state":"idle"}}\n')
    monkeypatch.setattr("core.freefall_runtime.socket.AF_UNIX", 1, raising=False)
    monkeypatch.setattr("core.freefall_runtime.socket.socket", lambda *_args: fake)

    result = FreefallControlClient(home=tmp_path, platform_name="posix").call("tasks")

    assert result == {"state": "idle"}
    assert fake.address == str(endpoint / "control-8765.sock")
    assert json.loads(fake.sent) == {"op": "tasks", "token": token}


def test_posix_control_call_fails_closed_without_token(tmp_path: Path):
    (tmp_path / ".freefall").mkdir()
    client = FreefallControlClient(home=tmp_path, platform_name="posix")

    with pytest.raises(ConnectionError, match="control token is missing"):
        client.call("tasks")


def test_freefall_stop_uses_independent_control_connection(monkeypatch, tmp_path: Path):
    token = "b" * 64
    endpoint = tmp_path / ".freefall"
    endpoint.mkdir()
    (endpoint / "control-8765.json").write_text(json.dumps({"port": 45678, "token": token}))
    task_started = threading.Event()
    release_task = threading.Event()
    sockets = []

    class ConcurrentSocket(FakeSocket):
        def sendall(self, data):
            super().sendall(data)
            operation = json.loads(data)["op"]
            self.operation = operation
            if operation == "run_task":
                task_started.set()

        def recv(self, _size):
            if self.operation == "run_task":
                release_task.wait(2)
                return b'{"value":{"task_id":1}}\n'
            return b'{"value":{"stopped":true}}\n'

    def make_socket(*_args):
        sock = ConcurrentSocket(b"")
        sockets.append(sock)
        return sock

    monkeypatch.setattr("core.freefall_runtime.socket.socket", make_socket)
    client = FreefallControlClient(home=tmp_path, platform_name="nt", timeout=2)
    task_result = []
    task_thread = threading.Thread(
        target=lambda: task_result.append(client.call("run_task", text="wait")),
    )
    task_thread.start()
    assert task_started.wait(1)

    stop_result = client.call("stop", timeout=1)
    assert stop_result == {"stopped": True}
    assert len(sockets) == 2
    release_task.set()
    task_thread.join(1)
    assert task_result == [{"task_id": 1}]


def test_missing_freefall_endpoint_fails_closed(tmp_path: Path):
    client = FreefallControlClient(home=tmp_path, platform_name="nt")

    with pytest.raises(ConnectionError, match="Freefall is not running"):
        client.call("tasks")


@pytest.mark.parametrize(
    "endpoint_value",
    [
        {"port": 0, "token": "a" * 64},
        {"port": 45678, "token": "short"},
        {"port": True, "token": "a" * 64},
    ],
)
def test_invalid_owner_endpoint_is_rejected(tmp_path: Path, endpoint_value):
    endpoint = tmp_path / ".freefall"
    endpoint.mkdir()
    (endpoint / "control-8765.json").write_text(json.dumps(endpoint_value))
    client = FreefallControlClient(home=tmp_path, platform_name="nt")

    with pytest.raises(ValueError):
        client.call("tasks")


@pytest.mark.parametrize(
    ("reply", "error_type", "message"),
    [
        (b"not-json\n", ConnectionError, "invalid control response"),
        (b"[]\n", ConnectionError, "invalid control response"),
        (b'{"error":"unauthorized"}\n', PermissionError, "owner proof"),
        (b'{"error":"busy"}\n', RuntimeError, "busy"),
    ],
)
def test_control_response_errors_are_reported(tmp_path: Path, monkeypatch, reply, error_type, message):
    endpoint = tmp_path / ".freefall"
    endpoint.mkdir()
    (endpoint / "control-8765.json").write_text(
        json.dumps({"port": 45678, "token": "a" * 64})
    )
    fake = FakeSocket(reply)
    monkeypatch.setattr("core.freefall_runtime.socket.socket", lambda *_args: fake)
    client = FreefallControlClient(home=tmp_path, platform_name="nt")

    with pytest.raises(error_type, match=message):
        client.call("tasks")


def test_direct_freefall_capabilities_route_through_gateway():
    class FakeClient:
        calls = []
        timeout = 5.0

        def call(self, operation, **arguments):
            self.calls.append((operation, arguments))
            return {"tasks": []}

    client = FakeClient()
    gateway = ExecutionGateway(full_access=False)
    adapter = FreefallGatewayAdapter(client, gateway)
    declarations = adapter.declarations()

    assert len(declarations) == 9
    assert {tool["name"] for tool in declarations} == {
        "freefall_observe", "freefall_run_task", "freefall_task_status", "freefall_tasks",
        "freefall_act", "freefall_point", "freefall_decide", "freefall_stop", "freefall_set_mode",
    }
    result = adapter.execute("freefall_tasks", {})
    assert result.startswith("UNKNOWN:")
    assert client.calls == [("tasks", {})]
    gateway.shutdown()


def test_freefall_advertises_only_verified_safe_modes_and_rejects_others():
    class FakeClient:
        timeout = 5.0

        def call(self, operation, **arguments):
            return {"verified": True, "operation": operation, **arguments}

    gateway = ExecutionGateway(full_access=False)
    adapter = FreefallGatewayAdapter(FakeClient(), gateway)
    declarations = {item["name"]: item for item in adapter.declarations()}
    modes = declarations["freefall_set_mode"]["parameters"]["properties"]["mode"]["enum"]

    assert modes == ["dry-run", "guide"]
    with pytest.raises(ValueError, match="not exposed by MAX's verified capability profile"):
        adapter._call("freefall_set_mode", {"mode": "drive"})
    gateway.shutdown()


def test_freefall_observe_jpeg_is_not_serialized_as_plain_tool_text():
    class FakeClient:
        timeout = 5.0

        def call(self, operation, **arguments):
            return {"jpeg": "encoded-private-frame", "seq": 12, "label": "Ready"}

    gateway = ExecutionGateway(full_access=True)
    adapter = FreefallGatewayAdapter(FakeClient(), gateway)

    output = adapter.execute("freefall_observe", {})

    assert "encoded-private-frame" not in output
    assert '"jpeg_omitted": true' in output
    assert '"seq": 12' in output
    gateway.shutdown()


def test_point_uses_freefalls_validated_act_command():
    class FakeClient:
        calls = []

        def call(self, operation, **arguments):
            self.calls.append((operation, arguments))
            return {"commands": ["queued"]}

    client = FakeClient()
    gateway = ExecutionGateway(full_access=False)
    adapter = FreefallGatewayAdapter(client, gateway)

    result = adapter._call("freefall_point", {"instruction": 'Click the "Save" button'})

    assert result == {"commands": ["queued"]}
    assert client.calls == [("act", {"lines": ['point "Click the \\"Save\\" button"']})]
    gateway.shutdown()
