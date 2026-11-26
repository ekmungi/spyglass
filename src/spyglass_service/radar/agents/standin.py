"""A stand-in engine: scripted replies in order, and a record of what it was sent.

Tests and the evaluation runner use it in place of a real AI engine. It follows the engine contract
of `radar/assist/engines/base.py`: `stream` yields delta events and ends with one done or error.
"""

from collections.abc import Iterator

from spyglass_service.radar.assist.engines.base import StreamEvent

# What the stand-in says when it has been asked more often than it has replies.
NO_MORE_REPLIES = "The stand-in engine has no more replies."


class StandInEngine:
    """An engine that answers each request with the next scripted reply.

    `replies` are the texts, in order. `chunk` splits each reply into pieces of that many characters,
    so streaming is exercised (0 sends it whole). `calls` records each request's system text,
    messages and model.
    """

    id = "stand-in"
    label = "Stand-in"
    kind = "api"

    def __init__(self, replies: list[str], *, chunk: int = 0) -> None:
        """Keep the replies and start with no calls recorded."""
        self.replies = list(replies)
        self.chunk = chunk
        self.calls: list[dict] = []

    def models(self) -> list[dict]:
        """One model, named after the stand-in."""
        return [{"id": "stand-in", "label": "Stand-in"}]

    def available(self) -> tuple[bool, str | None]:
        """Always usable."""
        return True, None

    def stream(self, *, system: str, messages: list[dict], model: str,
               session: str | None = None) -> Iterator[StreamEvent]:
        """Record the request, then send the next reply, or an error when none is left."""
        self.calls.append({"system": system, "messages": [dict(m) for m in messages],
                           "model": model})
        if len(self.calls) > len(self.replies):
            yield StreamEvent.error(NO_MORE_REPLIES)
            return
        reply = self.replies[len(self.calls) - 1]
        size = self.chunk if self.chunk > 0 else max(len(reply), 1)
        for start in range(0, len(reply), size):
            yield StreamEvent.delta(reply[start:start + size])
        yield StreamEvent.done()
