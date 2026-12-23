"""What the radar scheduler does for a reset of the data: hold off every cycle, then forget its results.

Kept apart from `scheduler.RadarScheduler` so that file stays readable. `ResetMixin` expects the
scheduler's attributes `_acquire`, `_cycle_lock`, `_file_lock`, `_kick_pending`, `_state_lock`,
`_last_cycle`, `_last_brief`, `_last_check` and `_was_ready`, and the method
`_forget_wanted_brief`.
"""

from collections.abc import Iterator
from contextlib import contextmanager


class ResetMixin:
    """The two calls a reset makes on the scheduler."""

    @contextmanager
    def held_for_reset(self) -> Iterator[bool]:
        """Hold the cycle lock (and its lock file) without waiting, for the length of a reset.

        Yields False, holding nothing, when a cycle, an assessment, a backup or another Spyglass
        process holds the lock. While it is held no cycle starts, so nothing writes to the tables a
        reset is emptying. A request to assess new items or to write a brief that came in meanwhile
        is dropped, because there is nothing left to assess.
        """
        if not self._acquire(0):
            yield False
            return
        try:
            yield True
        finally:
            self._kick_pending.clear()
            self._forget_wanted_brief()
            if self._file_lock is not None:
                self._file_lock.release()
            self._cycle_lock.release()

    def forget_after_reset(self) -> None:
        """Forget the last cycle, brief and check, and that Spyglass was set up.

        After a reset Spyglass is not set up. Remembering "was ready" would make the scheduler miss
        the moment the last step is done again, and the first collection would not start by itself.
        """
        with self._state_lock:
            self._last_cycle = self._last_brief = self._last_check = None
        self._was_ready = False
