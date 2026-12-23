from types import SimpleNamespace

from actions import computer_control


def test_interrupt_releases_common_held_inputs(monkeypatch):
    calls = []
    fake_gui = SimpleNamespace(
        keyUp=lambda key: calls.append(("key", key)),
        mouseUp=lambda button: calls.append(("mouse", button)),
    )
    monkeypatch.setattr(computer_control, "_PYAUTOGUI", True)
    monkeypatch.setattr(computer_control, "pyautogui", fake_gui)

    computer_control.release_held_input()

    assert ("key", "ctrl") in calls
    assert ("key", "shift") in calls
    assert ("mouse", "left") in calls
    assert ("mouse", "right") in calls
