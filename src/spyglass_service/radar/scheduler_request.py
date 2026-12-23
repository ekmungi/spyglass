"""A brief the reader asks for on Today: kept while the scheduler is busy, and written once.

Kept apart from `scheduler.RadarScheduler` so that file stays readable. `BriefRequestMixin` expects
the scheduler's attributes `_engine`, `_state_lock`, `_stop_event`, `_last_brief`, `_wanted_days`
(the days asked for) and `_writing_day` (the day the running cycle writes, or None), and the methods
`_now` and `start_cycle_in_background`.
"""

import logging
from datetime import date

from sqlalchemy.exc import SQLAlchemyError

from spyglass_service.radar.scheduler_support import brief_exists

logger = logging.getLogger(__name__)


class BriefRequestMixin:
    """Asking for today's brief, and what Today shows about it meanwhile."""

    def request_brief(self) -> bool:
        """Write today's brief after a collection; returns True when that collection starts now.

        Only one cycle runs at a time. When one is running, the request is kept and served at its
        end, so the stories are not collected twice. The day is fixed now, so a cycle that runs past
        midnight still writes the brief that was asked for.
        """
        day = self._now().date()
        with self._state_lock:
            if day == self._writing_day:
                return False
            self._wanted_days.add(day)
        return self.start_cycle_in_background("brief")

    def brief_coming(self) -> bool:
        """True while a brief is asked for or being made, also one asked for before midnight."""
        with self._state_lock:
            return bool(self._wanted_days or self._writing_day)

    def brief_problem(self, day: date) -> str | None:
        """Why the last try to write the brief of `day` failed, or None."""
        with self._state_lock:
            last = self._last_brief
        if last is None or last["day"] != day.isoformat() or last["result"] != "error":
            return None
        return last.get("reason")

    def _brief_written_since(self, before: dict | None, day: date) -> bool:
        """True when a cycle has written the brief of `day` since `before` was the last brief record.

        A brief from "Compose now" has no such record: it holds only what was judged by then.
        """
        with self._state_lock:
            last = self._last_brief
        return (last is not None and last is not before
                and last["day"] == day.isoformat() and last["result"] == "ok")

    def _take_wanted_day(self) -> date | None:
        """The next day to write at the end of a cycle, or None; its request counts as served.

        A day that has a brief by now is left alone: the reader may be reading it.
        """
        while True:
            with self._state_lock:
                if not self._wanted_days:
                    return None
                day = min(self._wanted_days)
                self._wanted_days.discard(day)
                # Set in the same step, so that Today never sees a moment without the brief coming.
                self._writing_day = day
            try:
                if not brief_exists(self._engine, day):
                    return day
            except SQLAlchemyError:
                # The compose stage meets the same trouble and records it as the reason.
                logger.exception("could not look for the brief of %s; writing it", day)
                return day

    def _serve_waiting_request(self) -> bool:
        """Start a cycle for a request that no cycle has served; True when one starts.

        It came while a backup or an assessment held the lock, or another process the lock file.
        """
        with self._state_lock:
            waiting = bool(self._wanted_days)
        return waiting and not self._stop_event.is_set() and self.start_cycle_in_background("brief")

    def _forget_wanted_brief(self) -> None:
        """Drop the requests (a reset has emptied the data they were about)."""
        with self._state_lock:
            self._wanted_days.clear()
