"""The record of writes: one row for each change an action made or tried to make.

Inputs are stored with every secret-looking key removed, so the record never holds a key, a
token or a password even if a caller passed one by mistake.
"""

import logging
import re
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session

from spyglass_service.radar.models import ActionLog, dumps

logger = logging.getLogger(__name__)

# Words that make a key name secret-looking. The bare name "key" is not one of them, because a
# profile section is addressed by an input called "key" that must stay readable in the record.
_SECRET_WORDS = frozenset({"token", "secret", "password", "passwd", "credential", "credentials",
                           "cookie", "bearer", "authorization", "apikey", "passphrase"})
# The stored inputs are cut here so one very long request cannot bloat the table.
_MAX_INPUT_CHARS = 4000


def looks_secret(name: str) -> bool:
    """True when a key name looks like it holds a secret (a token, a password, an API key...)."""
    spaced = re.sub(r"([a-z])([A-Z])", r"\1_\2", str(name)).lower()
    parts = [p for p in re.split(r"[^a-z0-9]+", spaced) if p]
    if any(p in _SECRET_WORDS for p in parts):
        return True
    return len(parts) > 1 and parts[-1] == "key"


def redact(value: Any) -> Any:
    """A copy of `value` with every secret-looking key removed, at any depth."""
    if isinstance(value, dict):
        return {k: redact(v) for k, v in value.items() if not looks_secret(k)}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    return value


def record_write(engine: Engine, *, actor: str, action: str, args: Any, outcome: str) -> None:
    """Add one row to the record of writes; a failure to record is logged and never raised."""
    text = dumps(redact(args if isinstance(args, dict) else {}))
    if len(text) > _MAX_INPUT_CHARS:
        text = dumps({"truncated": True})
    try:
        with Session(engine) as session:
            session.add(ActionLog(actor=actor, action=action, inputs=text, outcome=outcome[:500]))
            session.commit()
    except Exception:  # noqa: BLE001 -- the record must never break the action's answer
        logger.exception("Could not record the write %s", action)
