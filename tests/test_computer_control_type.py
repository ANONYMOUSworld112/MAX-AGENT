from types import SimpleNamespace

import pytest

from actions import computer_control


@pytest.mark.parametrize("text", ["line one\nline two", "column one\tcolumn two", "line one\r\nline two"])
def test_type_inserts_control_characters_without_enter_or_tab(monkeypatch, text):
    calls = []
    clipboard = []
    fake_gui = SimpleNamespace(
        PAUSE=0.05,
        hotkey=lambda *keys: calls.append(("hotkey", keys)),
        press=lambda key: calls.append(("press", key)),
        typewrite=lambda value, interval: calls.append(("typewrite", value)),
    )
    fake_clip = SimpleNamespace(copy=lambda value: clipboard.append(value))
    monkeypatch.setattr(computer_control, "_PYAUTOGUI", True)
    monkeypatch.setattr(computer_control, "pyautogui", fake_gui)
    monkeypatch.setattr(computer_control, "_PYPERCLIP", True)
    monkeypatch.setattr(computer_control, "pyperclip", fake_clip)
    monkeypatch.setattr(computer_control, "_get_os", lambda: "windows")

    result = computer_control._type(text)

    assert clipboard == [text]
    assert calls == [("hotkey", ("ctrl", "v"))]
    assert "press" not in [name for name, *_ in calls]
    assert result.startswith("Typed:")
    assert fake_gui.PAUSE == 0.05


def test_type_refuses_multiline_when_literal_insertion_unavailable(monkeypatch):
    fake_gui = SimpleNamespace(PAUSE=0.05, press=lambda _key: pytest.fail("must not press Enter"))
    monkeypatch.setattr(computer_control, "_PYAUTOGUI", True)
    monkeypatch.setattr(computer_control, "pyautogui", fake_gui)
    monkeypatch.setattr(computer_control, "_PYPERCLIP", False)

    with pytest.raises(RuntimeError, match="not typed"):
        computer_control._type("one\ntwo")


def test_non_windows_unicode_uses_literal_text_insertion(monkeypatch):
    calls = []
    fake_gui = SimpleNamespace(PAUSE=0.05, hotkey=lambda *keys: calls.append(keys))
    clipboard = []
    monkeypatch.setattr(computer_control, "_PYAUTOGUI", True)
    monkeypatch.setattr(computer_control, "pyautogui", fake_gui)
    monkeypatch.setattr(computer_control, "_PYPERCLIP", True)
    monkeypatch.setattr(computer_control, "pyperclip", SimpleNamespace(copy=clipboard.append))
    monkeypatch.setattr(computer_control.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(computer_control, "_get_os", lambda: "mac")

    computer_control._type("héllo 🌱")

    assert clipboard == ["héllo 🌱"]
    assert calls == [("command", "v")]


def test_explicit_enter_remains_a_separate_keypress(monkeypatch):
    calls = []
    monkeypatch.setattr(computer_control, "_press", lambda key: calls.append(key) or "Pressed")
    result = computer_control.computer_control({"action": "press", "key": "enter"})
    assert result == "Pressed"
    assert calls == ["enter"]
