"""The gate lets one reading browser run at a time, with a pause between two of them.

No browser and no real waiting: the clock and the pause are injected, and the few tests that
use threads hold the gate for fractions of a second.
"""

import threading
import time

import pytest

from spyglass_service.browser_gate import (
    GATE_STOPPED,
    POLL_S,
    START_GAP_S,
    BrowserGate,
    GateStopped,
)


class _Clock:
    """A clock that stands still until a test moves it."""

    def __init__(self, now: float = 100.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def _recording_gate(clock: _Clock, *, closed_during_pause: bool = False):
    """A gate with the default gap whose pauses are recorded instead of waited."""
    pauses: list[float] = []

    def pause(seconds: float) -> bool:
        pauses.append(seconds)
        return closed_during_pause

    return BrowserGate(clock=clock, pause=pause), pauses


def _run_all(threads: list[threading.Thread]) -> None:
    """Start the threads and wait for each to end."""
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
        assert not thread.is_alive()


def test_holders_never_overlap():
    gate = BrowserGate(gap_s=0.0)
    inside = 0
    most = 0
    entered = 0
    count = threading.Lock()

    def page() -> None:
        nonlocal inside, most, entered
        with gate.hold():
            with count:
                inside += 1
                entered += 1
                most = max(most, inside)
            time.sleep(0.01)
            with count:
                inside -= 1

    _run_all([threading.Thread(target=page) for _ in range(8)])
    assert entered == 8
    assert most == 1


def test_the_first_holder_does_not_pause():
    gate, pauses = _recording_gate(_Clock())
    with gate.hold():
        pass
    assert pauses == []


def test_the_next_holder_pauses_for_the_rest_of_the_gap():
    clock = _Clock(100.0)
    gate, pauses = _recording_gate(clock)
    with gate.hold():
        pass  # leaves at 100.0
    clock.now = 103.0
    with gate.hold():
        pass  # leaves at 103.0
    assert pauses == [2.0]
    clock.now = 109.0  # more than the gap after the last leave
    with gate.hold():
        pass
    assert pauses == [2.0]


def test_the_gap_is_five_seconds():
    clock = _Clock(100.0)
    gate, pauses = _recording_gate(clock)
    with gate.hold():
        pass
    with gate.hold():
        pass
    assert START_GAP_S == 5.0
    assert pauses == [5.0]


def test_the_pause_is_never_negative_or_longer_than_the_gap():
    clock = _Clock(100.0)
    gate, pauses = _recording_gate(clock)
    with gate.hold():
        pass
    clock.now = 50.0  # the clock went back
    with gate.hold():
        pass
    assert len(pauses) == 1
    assert 0 < pauses[0] <= START_GAP_S


def test_an_error_inside_frees_the_gate():
    clock = _Clock(100.0)
    gate, pauses = _recording_gate(clock)
    with pytest.raises(RuntimeError, match="the browser could not start"), gate.hold():
        clock.now = 101.0
        raise RuntimeError("the browser could not start")
    clock.now = 102.0
    with gate.hold():
        pass
    # The pause counts from the moment the failed holder left (101.0).
    assert pauses == [4.0]


def test_waiting_pages_give_up_when_the_gate_closes():
    gate = BrowserGate(gap_s=0.0)
    holding = threading.Event()
    release = threading.Event()
    outcomes: list[str] = []

    def holder() -> None:
        with gate.hold():
            holding.set()
            release.wait(timeout=10)
        outcomes.append("holder finished")

    def waiter() -> None:
        try:
            with gate.hold():
                outcomes.append("waiter got in")
        except GateStopped as stopped:
            outcomes.append(str(stopped))

    first = threading.Thread(target=holder)
    first.start()
    assert holding.wait(timeout=5)
    waiters = [threading.Thread(target=waiter) for _ in range(3)]
    for thread in waiters:
        thread.start()
    time.sleep(2 * POLL_S)  # all three are waiting now
    gate.close()
    for thread in waiters:
        thread.join(timeout=1.0)
        assert not thread.is_alive()
    assert outcomes == [GATE_STOPPED] * 3
    release.set()
    first.join(timeout=5)
    assert outcomes[-1] == "holder finished"


def test_a_closed_gate_refuses_and_a_reopened_gate_admits():
    gate = BrowserGate(gap_s=0.0)
    gate.close()
    with pytest.raises(GateStopped, match=GATE_STOPPED), gate.hold():
        pytest.fail("a closed gate let a page in")
    gate.reopen()
    with gate.hold():
        pass


def test_closing_during_the_pause_gives_up():
    clock = _Clock(100.0)
    gate, pauses = _recording_gate(clock, closed_during_pause=True)
    with gate.hold():
        pass
    with pytest.raises(GateStopped), gate.hold():
        pytest.fail("the page got in although the gate closed during its pause")
    assert pauses == [5.0]
    # The gate itself is free again: a gate without the closing pause admits at once.
    gate._pause = lambda seconds: False  # noqa: SLF001 -- swap the injected pause
    with gate.hold():
        pass


def test_a_page_waits_as_long_as_it_takes():
    gate = BrowserGate(gap_s=0.0)
    holding = threading.Event()
    got_in: list[bool] = []

    def slow_page() -> None:
        with gate.hold():
            holding.set()
            time.sleep(6 * POLL_S)

    def next_page() -> None:
        with gate.hold():
            got_in.append(True)

    slow = threading.Thread(target=slow_page)
    slow.start()
    assert holding.wait(timeout=5)
    waiting = threading.Thread(target=next_page)
    waiting.start()
    _ = [thread.join(timeout=10) for thread in (slow, waiting)]
    assert got_in == [True]


def test_a_gate_closed_at_the_moment_of_the_turn_refuses_and_stays_free():
    gate = BrowserGate(gap_s=0.0)
    turn = gate._turn  # noqa: SLF001 -- the lock is wrapped to close the gate as it is taken

    class _ClosesAsItIsTaken:
        """The real lock, but the gate is closed in the instant the lock is taken."""

        def acquire(self, timeout: float = -1) -> bool:
            got = turn.acquire(timeout=timeout)
            gate.close()
            return got

        def release(self) -> None:
            turn.release()

    gate._turn = _ClosesAsItIsTaken()  # noqa: SLF001
    with pytest.raises(GateStopped), gate.hold():
        pytest.fail("the page got in although the gate closed as its turn came")
    assert not turn.locked()
