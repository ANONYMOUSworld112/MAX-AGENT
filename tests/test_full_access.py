from core import confirm
from core.access_mode import full_access_enabled


def test_autonomous_mode_is_enabled_by_default(monkeypatch):
    monkeypatch.delenv("MAX_FULL_ACCESS", raising=False)
    assert full_access_enabled() is True


def test_autonomous_mode_can_be_disabled(monkeypatch):
    monkeypatch.setenv("MAX_FULL_ACCESS", "0")
    assert full_access_enabled() is False


def test_full_access_does_not_skip_irreversible_confirmation(monkeypatch):
    calls = []
    shown = []
    monkeypatch.setenv("MAX_FULL_ACCESS", "true")
    monkeypatch.setattr(confirm, "_show_cb", lambda *args: shown.append(args))

    result = confirm.request(
        key="shutdown",
        title="Shut down",
        detail="Power off now",
        run=lambda: calls.append("ran") or "finished",
    )

    assert result.startswith("[CONFIRMATION_PENDING]")
    assert calls == []
    assert shown == [("Shut down", "Power off now")]
    confirm.resolve(False)


def test_full_access_can_be_disabled_to_restore_hud_confirmation(monkeypatch):
    calls = []
    shown = []
    hidden = []
    monkeypatch.setenv("MAX_FULL_ACCESS", "0")
    monkeypatch.setattr(confirm, "_show_cb", lambda *args: shown.append(args))
    monkeypatch.setattr(confirm, "_hide_cb", lambda: hidden.append(True))

    result = confirm.request(
        key="shutdown",
        title="Shut down",
        detail="Power off now",
        run=lambda: calls.append("ran") or "finished",
    )

    assert result.startswith("[CONFIRMATION_PENDING]")
    assert shown == [("Shut down", "Power off now")]
    confirm.resolve(False)
    assert calls == []
    assert hidden == [True]


def test_expired_confirmation_never_runs_action(monkeypatch):
    calls = []
    shown = []
    hidden = []
    now = [100.0]
    monkeypatch.setenv("MAX_FULL_ACCESS", "0")
    monkeypatch.setattr(confirm.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(confirm, "_show_cb", lambda *args: shown.append(args))
    monkeypatch.setattr(confirm, "_hide_cb", lambda: hidden.append(True))

    pending = confirm.request(
        key="restart", title="Restart", detail="Restart the machine",
        run=lambda: calls.append("ran") or "done",
    )
    assert pending.startswith("[CONFIRMATION_PENDING]")
    now[0] += confirm.TIMEOUT_SECONDS + 1

    confirm.resolve(True)

    assert calls == []
    assert shown == [("Restart", "Restart the machine")]
    assert hidden == [True]
