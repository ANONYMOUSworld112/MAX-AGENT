from core import confirm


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
