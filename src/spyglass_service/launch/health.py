"""Asking the Spyglass port who answers there, and telling a running Spyglass to stop."""

from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

NOT_SPYGLASS = "not-spyglass"
# The pause between two questions while waiting for the port to answer or to fall silent.
POLL_S = 0.25


@dataclass(frozen=True)
class Health:
    """What a running Spyglass reports about itself on /api/health."""

    version: str
    started_by: str | None  # "plugin", "developer", or "desktop" for 0.83.1 and older


HealthResult = Health | Literal["not-spyglass"] | None


def _opener() -> urllib.request.OpenerDirector:
    """An opener with an empty proxy map: a system proxy must never sit between us and this
    computer."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def probe_health(port: int, timeout: float = 1.0) -> HealthResult:
    """Ask whatever listens on 127.0.0.1:`port` who it is.

    Returns a Health for a JSON answer that names a version and None when nothing accepts the
    connection. Anything that accepted it but is not a healthy Spyglass (another program, a
    dropped connection, no answer within `timeout`) is "not-spyglass", so the caller never starts
    a second service on a busy port.
    """
    try:
        with _opener().open(f"http://127.0.0.1:{port}/api/health", timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        exc.close()
        return NOT_SPYGLASS  # it answered HTTP, but with an error status
    except urllib.error.URLError as exc:
        # urllib wraps only errors from making the connection. A refusal or a connect timeout
        # means nothing accepted; a reset or a malformed reply means something did.
        broken = (ConnectionResetError, ConnectionAbortedError, http.client.HTTPException)
        return NOT_SPYGLASS if isinstance(exc.reason, broken) else None
    except ConnectionRefusedError:
        return None
    except (http.client.HTTPException, ConnectionError, TimeoutError):
        # Raised after the connection was made: garbage, a drop mid-reply, or silence.
        return NOT_SPYGLASS
    except OSError:
        return None
    try:
        body = json.loads(raw)
    except ValueError:
        return NOT_SPYGLASS
    version = body.get("version") if isinstance(body, dict) else None
    if not isinstance(version, str):
        return NOT_SPYGLASS
    started_by = body.get("started_by")
    return Health(version, started_by if isinstance(started_by, str) else None)


def wait_until(check: Callable[[], bool], seconds: float) -> bool:
    """Repeat `check` until it is true (True) or `seconds` have passed (False)."""
    until = time.monotonic() + seconds
    while not check():
        if time.monotonic() >= until:
            return False
        time.sleep(POLL_S)
    return True


def ask_to_stop(port: int, timeout: float = 5.0) -> None:
    """Ask the Spyglass on `port` to end its work and stop; OSError when it cannot be asked."""
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/shutdown", data=b"{}",
                                     headers={"Content-Type": "application/json"}, method="POST")
    with _opener().open(request, timeout=timeout) as response:
        response.read()
