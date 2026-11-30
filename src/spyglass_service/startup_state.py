"""The start-up state of the service: what it may answer and whether anything may write yet.

The service opens its port before its slow start-up steps have run. Every request, and every
connection to the database, reads this one state to learn what is allowed at that moment.
"""

import time
from collections.abc import Callable
from enum import StrEnum

# What a refused request is told, in the reader's words.
STILL_STARTING = "Spyglass is still starting. Try again in a moment."
# What a write is told once the damage check has failed. The same sentence the refresh has
# always answered with in that state.
DAMAGED_NOTICE = "database degraded; restore from a backup"
# Seconds a refused request is asked to wait before it tries again.
RETRY_AFTER_S = 2
# A write that began during the damage check can fail just after the check has passed, because its
# connection was opened read-only. For this long after the check, such a failure is still answered
# as "still starting" and not as a fault of the database.
READ_ONLY_GRACE_S = 5.0


class Phase(StrEnum):
    """Where a start stands."""

    # The first start of a version on a data folder: nothing but the starting page is served.
    STARTING = "starting"
    # A normal start, before the damage check has passed: pages may read, nothing may write.
    CHECKING = "checking"
    # Everything is allowed.
    READY = "ready"
    # The damage check failed: the service runs as it always has with a damaged database, and
    # the database stays read-only, because a write into a damaged file can make it worse.
    DAMAGED = "damaged"
    # A start-up step failed unexpectedly: only the starting page is served, with the failure.
    FAILED = "failed"


class StartupState:
    """The phase of this start, shared by the requests, the database connections and the steps.

    A new state is READY, so a service whose start-up steps all run before its port opens (as in
    the tests) behaves exactly as it did before this state existed. clock: a monotonic clock in
    seconds, replaced in tests.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._began = clock()
        self._writes_since: float | None = None
        self.phase = Phase.READY
        # Returns the name of the step that is running now, for the starting page.
        self.step_provider: Callable[[], str | None] = lambda: None

    def begin(self, phase: Phase) -> None:
        """Enter `phase` at the start of a background start, and count the seconds from now."""
        self.phase = phase
        self._began = self._clock()

    def allow_writes(self) -> None:
        """The damage check has passed on a normal start: everything is allowed from now on."""
        self._writes_since = self._clock()
        self.phase = Phase.READY

    @property
    def pages_blocked(self) -> bool:
        """True while only the starting page may be served."""
        return self.phase in (Phase.STARTING, Phase.FAILED)

    @property
    def read_only(self) -> bool:
        """True while the database may be read but not written.

        That is while the damage check is running, and for good once it has failed: nothing
        writes until the check has passed, and after a failed check it never has.
        """
        return self.phase in (Phase.CHECKING, Phase.DAMAGED)

    def refused_write_is_startup(self) -> bool:
        """True when a write the database refused was refused because of this start."""
        if self.phase is Phase.CHECKING:
            return True
        since = self._writes_since
        return since is not None and self._clock() - since < READ_ONLY_GRACE_S

    def step(self) -> str | None:
        """The start-up step that is running now, in plain words; None between steps."""
        return self.step_provider()

    def elapsed(self) -> float:
        """Seconds since this start began."""
        return self._clock() - self._began
