"""The reading browser starts one at a time, five seconds apart, through the service's gate.

A fake `patchright.sync_api` module stands in for the real one and counts the browsers that
are alive, so no browser starts in these tests.
"""

import contextlib
import sys
import threading
import time
import types

from spyglass_service import browser_gate, fetch_rungs
from spyglass_service.browser_gate import GATE_STOPPED, BrowserGate


class _FakePage:
    """A page that is already public and clear of any automated check."""

    url = "https://example.com/"

    def goto(self, url: str, timeout: float | None = None) -> None:
        """Pretend to navigate."""

    def content(self) -> str:
        """Rendered HTML of the fake page."""
        return "<html><body>rendered</body></html>"


class _Browsers:
    """Counts the fake browsers that were started and that are alive at the same time."""

    def __init__(self, *, failing_starts: int = 0) -> None:
        self.starts = 0
        self.alive = 0
        self.most_alive = 0
        self._failing_starts = failing_starts
        self._count = threading.Lock()

    def launch(self, **_kwargs):
        """Start one fake browser, or fail as the real library does when it cannot start."""
        with self._count:
            self.starts += 1
            if self.starts <= self._failing_starts:
                raise RuntimeError("the browser could not start")
            self.alive += 1
            self.most_alive = max(self.most_alive, self.alive)
        time.sleep(0.02)  # long enough for another thread to overlap if nothing stops it
        return self

    def close(self) -> None:
        """End this fake browser."""
        with self._count:
            self.alive -= 1


def _install_fake_patchright(monkeypatch, browsers: _Browsers) -> None:
    """Put a fake patchright in place whose every start goes to `browsers`."""

    class _Playwright:
        chromium = browsers

    @contextlib.contextmanager
    def sync_playwright():
        yield _Playwright()

    module = types.ModuleType("patchright.sync_api")
    module.sync_playwright = sync_playwright
    package = types.ModuleType("patchright")
    package.sync_api = module
    monkeypatch.setitem(sys.modules, "patchright", package)
    monkeypatch.setitem(sys.modules, "patchright.sync_api", module)
    # The guarded page, the wait and the start options are tested elsewhere.
    monkeypatch.setattr(fetch_rungs, "open_guarded_page", lambda *a, **k: _FakePage())
    monkeypatch.setattr(fetch_rungs, "finish_render", lambda page, wait: page.content())
    monkeypatch.setattr(fetch_rungs, "chromium_args", lambda url: ["--guard"])


def test_four_pages_at_once_run_one_browser_at_a_time(monkeypatch):
    browsers = _Browsers()
    _install_fake_patchright(monkeypatch, browsers)
    rung = fetch_rungs.make_browser_rung(channel="msedge")
    results = []

    def read(number: int) -> None:
        results.append(rung(f"https://example.com/{number}"))

    threads = [threading.Thread(target=read, args=(n,)) for n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert browsers.starts == 4
    assert browsers.most_alive == 1
    assert [result.ok for result in results] == [True] * 4


def test_a_start_follows_the_previous_close_by_five_seconds(monkeypatch):
    browsers = _Browsers()
    _install_fake_patchright(monkeypatch, browsers)
    pauses: list[float] = []

    def pause(seconds: float) -> bool:
        pauses.append(seconds)
        return False

    # The default gap, a clock that stands still, and pauses that are recorded, not waited.
    monkeypatch.setattr(browser_gate, "GATE", BrowserGate(clock=lambda: 100.0, pause=pause))
    rung = fetch_rungs.make_browser_rung(channel="msedge")
    assert rung("https://example.com/1").ok
    assert rung("https://example.com/2").ok
    assert pauses == [5.0]


def test_a_page_waiting_at_shutdown_is_a_failed_reading_step(monkeypatch):
    browsers = _Browsers()
    _install_fake_patchright(monkeypatch, browsers)
    browser_gate.GATE.close()
    result = fetch_rungs.make_browser_rung(channel="msedge")("https://example.com/")
    assert not result.ok
    assert result.tier == "T3"
    assert result.error == GATE_STOPPED
    assert browsers.starts == 0


def test_a_failed_start_frees_the_gate_for_the_next_page(monkeypatch):
    browsers = _Browsers(failing_starts=1)
    _install_fake_patchright(monkeypatch, browsers)
    rung = fetch_rungs.make_browser_rung(channel="msedge")
    first = rung("https://example.com/1")
    second = rung("https://example.com/2")
    assert not first.ok and first.error == "the browser could not start"
    assert second.ok
    assert browsers.starts == 2


def test_an_injected_renderer_does_not_take_the_gate():
    browser_gate.GATE.close()
    rung = fetch_rungs.make_browser_rung(renderer=lambda url: "<p>x</p>")
    assert rung("https://example.com/").ok
