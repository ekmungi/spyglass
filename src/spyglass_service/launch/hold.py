"""A lock on one file that the operating system drops when its owner ends, for whatever reason.

It decides which Spyglass runs a data folder, and which session installs the packages. A plain
lock file would outlive a crash or a sign-out; this lock cannot.
"""

from __future__ import annotations

import errno
import os
import sys
from pathlib import Path

# How the two systems say that another process holds the lock.
_BUSY = frozenset({errno.EACCES, errno.EAGAIN, errno.EDEADLK})


class FileHold:
    """A held lock; it lasts until `release` or the end of the process."""

    def __init__(self, fd: int) -> None:
        """Keep the open file `fd`, on which the lock depends."""
        self._fd: int | None = fd

    def release(self) -> None:
        """Give the lock up; safe to repeat. The file itself stays."""
        fd, self._fd = self._fd, None
        if fd is not None:
            # Closing the file drops the lock on every system.
            os.close(fd)


def take_hold(path: Path) -> FileHold | None:
    """Lock the first byte of `path` (created if missing) without waiting.

    Returns the hold, or None when another process has it. Any other failure is raised.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
    try:
        _lock_first_byte(fd)
    except OSError as exc:
        os.close(fd)
        if exc.errno in _BUSY:
            return None
        raise
    return FileHold(fd)


def _lock_first_byte(fd: int) -> None:
    """Lock one byte of the open file; OSError when another process holds it."""
    if sys.platform == "win32":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
