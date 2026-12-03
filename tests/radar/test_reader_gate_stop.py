"""A page the reading browser never got to, because the service stopped, is a passing failure.

A passing (transient) failure is not kept as the story's stored result, so the story is read
again after the next start instead of showing the stop as its failure for an hour.
"""

from spyglass_service.browser_gate import GATE_STOPPED
from spyglass_service.fetch_types import AcquireResult
from spyglass_service.radar.reader.http import _from_acquire


def _failed(error: str, attempts: tuple = ()) -> AcquireResult:
    """A failed result of the fetch ladder with the given reason."""
    return AcquireResult(payload="", kind="html", final_url="https://example.com/a",
                         content_type="", tier="T3", http_status=None, error=error, ok=False,
                         attempts=attempts)


def test_a_page_stopped_at_the_gate_is_a_passing_failure():
    page = _from_acquire(_failed(GATE_STOPPED, (("T1", 403, "HTTP 403"), ("T3", None, GATE_STOPPED))))
    assert not page.ok
    assert page.transient


def test_any_other_browser_failure_stays_a_lasting_failure():
    page = _from_acquire(_failed("empty render", (("T1", 403, "HTTP 403"), ("T3", None, "empty render"))))
    assert not page.ok
    assert not page.transient
