"""Start-up timing: one log line per step of a start, so a slow start can be explained.

The plugin's service sets up no logging of its own, so Python drops the information lines of
Spyglass's code and only its warnings reach the log file. This module's logger therefore carries
its own output, which writes to whatever the error output is at that moment: the plugin's service
points the error output at its log file shortly after it starts.
"""

import contextlib
import logging
import sys
import threading
import time
from collections.abc import Callable, Iterator

# The one logger of the timing lines. Tests and a reader of the log find the lines by this name.
LOGGER_NAME = "spyglass_service.startup"
# Every timing line starts with this, so one search of the log lists a whole start.
PREFIX = "start-up:"
# Seconds between 1 January 1601 (where Windows counts from) and 1 January 1970.
_WINDOWS_EPOCH_OFFSET_S = 11_644_473_600
# Windows counts time in units of 100 nanoseconds.
_WINDOWS_TICKS_PER_S = 10_000_000

_attach_guard = threading.Lock()


class _ErrorOutputHandler(logging.Handler):
    """Writes each line to the error output as it is when the line is written.

    The standard handler keeps the stream it saw when it was created, which in the plugin's service
    is the missing console of a windowless program, not the log file opened afterwards.
    """

    def emit(self, record: logging.LogRecord) -> None:
        """Write one formatted line; a missing or broken error output loses the line only."""
        try:
            stream = sys.stderr
            if stream is None:
                return
            stream.write(self.format(record) + "\n")
            stream.flush()
        except Exception:  # noqa: BLE001 -- a timing line must never stop a start
            self.handleError(record)


def timing_logger() -> logging.Logger:
    """Return the logger of the timing lines, with its own output attached exactly once."""
    logger = logging.getLogger(LOGGER_NAME)
    with _attach_guard:
        if not any(isinstance(handler, _ErrorOutputHandler) for handler in logger.handlers):
            handler = _ErrorOutputHandler()
            handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
    return logger


def seconds_since_process_start() -> float | None:
    """Seconds since the operating system created this process; None when that is unknown.

    Only Windows is asked, because the plugin's service runs there. The answer covers the time
    before any line of Spyglass's code ran, which no clock inside the program can see.
    """
    if sys.platform != "win32":
        return None
    try:
        import ctypes  # noqa: PLC0415 -- Windows only
        from ctypes import wintypes  # noqa: PLC0415

        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        kernel32.GetProcessTimes.restype = wintypes.BOOL
        created, ended, kernel, user = (wintypes.FILETIME() for _ in range(4))
        if not kernel32.GetProcessTimes(kernel32.GetCurrentProcess(), ctypes.byref(created),
                                        ctypes.byref(ended), ctypes.byref(kernel),
                                        ctypes.byref(user)):
            return None
        ticks = (created.dwHighDateTime << 32) | created.dwLowDateTime
        created_at = ticks / _WINDOWS_TICKS_PER_S - _WINDOWS_EPOCH_OFFSET_S
        return max(0.0, time.time() - created_at)
    except Exception:  # noqa: BLE001 -- the age is a nicety; a start must not fail on it
        return None


class StartupTimer:
    """Measures the named steps of one start and writes a line for each.

    clock: a monotonic clock in seconds (replaced in tests). The timer's own start is the moment
    it is created; `mark` and `elapsed` count from there.
    """

    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        self._clock = clock
        self._began = clock()
        self._steps: list[tuple[str, float]] = []
        self._current: str | None = None
        self._log = timing_logger()

    @property
    def steps(self) -> tuple[tuple[str, float], ...]:
        """Every finished step with its seconds, in the order they ran."""
        return tuple(self._steps)

    @property
    def current(self) -> str | None:
        """The name of the step that is running now, or None between steps."""
        return self._current

    def elapsed(self) -> float:
        """Seconds since this timer was created."""
        return self._clock() - self._began

    @contextlib.contextmanager
    def step(self, name: str) -> Iterator[None]:
        """Measure the block as the step `name`; a step that raises is recorded as failed."""
        started = self._clock()
        self._current = name
        try:
            yield
        except BaseException:
            seconds = self._clock() - started
            self._steps.append((name, seconds))
            self._log.info("%s %s failed after %.2f s", PREFIX, name, seconds)
            raise
        else:
            self.note(name, self._clock() - started)
        finally:
            self._current = None

    def note(self, name: str, seconds: float) -> None:
        """Record a step that was measured elsewhere (before this timer existed, for instance)."""
        self._steps.append((name, seconds))
        self._log.info("%s %s took %.2f s", PREFIX, name, seconds)

    def mark(self, event: str) -> float:
        """Write how long after the timer's start `event` happened, and return those seconds."""
        seconds = self.elapsed()
        self._log.info("%s %s after %.2f s", PREFIX, event, seconds)
        return seconds
