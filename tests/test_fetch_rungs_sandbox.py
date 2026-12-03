"""The reading browser always starts with the browser's own sandbox switched on.

patchright adds `--no-sandbox` to the start options unless the caller passes
`chromium_sandbox=True`. A fake `patchright.sync_api` module stands in for the real one and
records every start, so no browser starts in these tests.
"""

import contextlib
import sys
import types

from spyglass_service import fetch_rungs


class _FakePage:
    """A page that is already public and clear of any automated check."""

    url = "https://example.com/"

    def goto(self, url: str, timeout: float | None = None) -> None:
        """Pretend to navigate."""

    def content(self) -> str:
        """Rendered HTML of the fake page."""
        return "<html><body>rendered</body></html>"


class _FakeBrowser:
    """A browser with nothing to tear down."""

    def close(self) -> None:
        """Nothing to tear down."""


def _install_fake_patchright(monkeypatch, *, start_fails: bool = False) -> list[dict]:
    """Install a fake patchright and return the list that collects each start's arguments.

    With `start_fails`, every start raises, as the real library does when the browser cannot
    come up.
    """
    starts: list[dict] = []

    class _Chromium:
        def launch(self, **kwargs):
            starts.append(kwargs)
            if start_fails:
                raise RuntimeError("the browser could not start")
            return _FakeBrowser()

    class _Playwright:
        chromium = _Chromium()

    @contextlib.contextmanager
    def sync_playwright():
        yield _Playwright()

    module = types.ModuleType("patchright.sync_api")
    module.sync_playwright = sync_playwright
    package = types.ModuleType("patchright")
    package.sync_api = module
    monkeypatch.setitem(sys.modules, "patchright", package)
    monkeypatch.setitem(sys.modules, "patchright.sync_api", module)
    # The guarded page, the wait and the address check are tested elsewhere.
    monkeypatch.setattr(fetch_rungs, "open_guarded_page", lambda *a, **k: _FakePage())
    monkeypatch.setattr(fetch_rungs, "finish_render", lambda page, wait: page.content())
    monkeypatch.setattr(fetch_rungs, "chromium_args", lambda url: ["--guard"])
    return starts


def test_browser_rung_starts_the_browser_with_its_sandbox_on(monkeypatch):
    starts = _install_fake_patchright(monkeypatch)
    result = fetch_rungs.make_browser_rung(channel="msedge")("https://example.com/")
    assert result.ok
    assert [start.get("chromium_sandbox") for start in starts] == [True]


def test_browser_rung_keeps_the_sandbox_on_for_its_own_chromium(monkeypatch):
    starts = _install_fake_patchright(monkeypatch)
    fetch_rungs.make_browser_rung()("https://example.com/")
    assert [start.get("chromium_sandbox") for start in starts] == [True]


def test_browser_rung_never_starts_again_without_the_sandbox_after_a_failed_start(monkeypatch):
    starts = _install_fake_patchright(monkeypatch, start_fails=True)
    result = fetch_rungs.make_browser_rung(channel="msedge")("https://example.com/")
    assert not result.ok
    assert result.error == "the browser could not start"
    # One start only, and that one asked for the sandbox: a failed start is reported, never
    # answered with a second start that leaves the sandbox off.
    assert [start.get("chromium_sandbox") for start in starts] == [True]


def test_browser_rung_hands_the_start_options_to_the_start(monkeypatch):
    starts = _install_fake_patchright(monkeypatch)
    fetch_rungs.make_browser_rung(channel="msedge")("https://example.com/")
    # Exactly what `chromium_args` returns reaches the start, nothing dropped or added.
    assert [start.get("args") for start in starts] == [["--guard"]]
