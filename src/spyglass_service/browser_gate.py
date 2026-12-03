"""One reading browser at a time, with a pause between two of them.

The reading browser is a whole hidden browser of many processes. A collection cycle reads
several stories at once, and without this gate each of them could start its own browser in
the same second. Network filters on the computer handle such bursts of short-lived browsers
badly, so every start passes through the one gate here: it waits for its turn, and then until
a few seconds have passed since the previous browser closed.
"""

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

# Seconds between the close of one reading browser and the start of the next. Long enough for
# the closed browser's processes and connections to be gone, short enough that a cycle with
# ten such pages loses less than a minute.
START_GAP_S = 5.0
# How often a waiting page looks whether the gate was closed. It bounds how long a page keeps
# the service from stopping.
POLL_S = 0.25
# The reason a page gets when the service stops before its turn; shown as the step's failure.
GATE_STOPPED = "the reading browser was stopped before this page's turn"


class GateStopped(RuntimeError):
    """The gate was closed before or while a page waited for the reading browser."""


class BrowserGate:
    """Lets one holder in at a time and spaces the holders `gap_s` seconds apart.

    `clock` gives seconds that only move forward (a monotonic clock, so a change of the
    computer's time cannot stretch the pause). `pause(seconds)` waits up to that long and
    returns True when the gate was closed meanwhile; by default it waits on the gate's own
    closed signal, so closing the gate ends a pause at once.
    """

    def __init__(self, gap_s: float = START_GAP_S, *,
                 clock: Callable[[], float] = time.monotonic,
                 pause: Callable[[float], bool] | None = None) -> None:
        self._gap_s = gap_s
        self._clock = clock
        self._closed = threading.Event()
        self._pause = pause or self._closed.wait
        self._turn = threading.Lock()
        # When the last holder left; None until one has. Read and written only by the holder
        # of `_turn`.
        self._last_leave: float | None = None

    @contextmanager
    def hold(self) -> Iterator[None]:
        """Wait for the turn and for the gap, then hold the gate for the `with` block.

        Raises `GateStopped` when the gate is closed before the block is entered. A holder
        that is already inside is never interrupted. The gate is freed when the block ends,
        also through an error, and that moment starts the gap for the next holder.
        """
        self._take_turn()
        try:
            self._wait_out_the_gap()
        except BaseException:
            self._turn.release()
            raise
        try:
            yield
        finally:
            self._last_leave = self._clock()
            self._turn.release()

    def close(self) -> None:
        """Refuse every page that waits or arrives from now on (the service is stopping)."""
        self._closed.set()

    def reopen(self) -> None:
        """Admit pages again after a `close` (the service was started again)."""
        self._closed.clear()

    def _take_turn(self) -> None:
        """Take the lock, looking every `POLL_S` seconds whether the gate was closed."""
        while True:
            if self._closed.is_set():
                raise GateStopped(GATE_STOPPED)
            if self._turn.acquire(timeout=POLL_S):
                if self._closed.is_set():
                    self._turn.release()
                    raise GateStopped(GATE_STOPPED)
                return

    def _wait_out_the_gap(self) -> None:
        """Pause until `gap_s` seconds have passed since the last holder left."""
        if self._last_leave is None:
            return
        elapsed = self._clock() - self._last_leave
        # A clock that went back gives a negative time; never pause longer than the gap.
        remaining = min(self._gap_s, self._gap_s - elapsed)
        if remaining > 0 and self._pause(remaining):
            raise GateStopped(GATE_STOPPED)


# The one gate of the service. Callers read `browser_gate.GATE` when they need it, so a test
# can put its own gate in its place.
GATE = BrowserGate()
