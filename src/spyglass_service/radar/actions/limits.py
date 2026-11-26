"""A time limit for an action that waits on another site.

A page or feed that never answers must not hold an assistant's turn: the work runs in a helper
thread and the action gives up after its limit with a plain sentence. The helper thread may keep
running to its own end, so it is used only for work that changes nothing (reading a site).
"""

import threading
from collections.abc import Callable
from typing import Any

from spyglass_service.radar.actions.registry import ActionError

TIMEOUT_SENTENCE = "The site did not answer in time."


def run_within(seconds: float, work: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """The result of `work(*args, **kwargs)`, or ActionError when it takes longer than `seconds`.

    An exception raised by `work` is raised again here, in the calling thread.
    """
    outcome: dict[str, Any] = {}

    def target() -> None:
        """Run the work and keep its result or its exception."""
        try:
            outcome["value"] = work(*args, **kwargs)
        except BaseException as exc:  # noqa: BLE001 -- handed to the calling thread below
            outcome["error"] = exc

    thread = threading.Thread(target=target, daemon=True, name="action-limited-work")
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        raise ActionError(TIMEOUT_SENTENCE)
    if "error" in outcome:
        raise outcome["error"]
    return outcome.get("value")
