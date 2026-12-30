import asyncio
from types import SimpleNamespace

from actions.browser_control import _BrowserSession


class _Locator:
    def __init__(self, calls):
        self.calls = calls

    async def focus(self):
        self.calls.append("focus")

    async def clear(self):
        self.calls.append("clear")

    async def type(self, *_args, **_kwargs):
        raise AssertionError("type() may emit Enter/Tab key events")


class _Page:
    def __init__(self):
        self.calls = []
        self.keyboard = SimpleNamespace(insert_text=self._insert_text)

    def locator(self, _selector):
        return SimpleNamespace(first=_Locator(self.calls))

    async def _insert_text(self, text):
        self.calls.append(("insert_text", text))


async def _run_type_text(monkeypatch, text, clear_first=False):
    session = object.__new__(_BrowserSession)
    page = _Page()

    async def get_page():
        return page

    monkeypatch.setattr(session, "_get_page", get_page)
    result = await session.type_text("textarea", text, clear_first)
    return result, page.calls


def test_browser_text_insertion_preserves_newlines_tabs_without_keypresses(monkeypatch):
    text = "first\nsecond\tcolumn"
    result, calls = asyncio.run(_run_type_text(monkeypatch, text))
    assert result == "Text typed."
    assert calls == ["focus", ("insert_text", text)]


def test_browser_fill_is_explicitly_separate_and_replaces_only_field(monkeypatch):
    result, calls = asyncio.run(_run_type_text(monkeypatch, "hello", clear_first=True))
    assert result == "Text typed."
    assert calls == ["clear", "focus", ("insert_text", "hello")]
