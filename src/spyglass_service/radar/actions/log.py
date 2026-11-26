"""The record of writes: one row for each change an action made or tried to make.

Inputs are stored with every secret-looking key removed, so the record never holds a key, a
token or a password even if a caller passed one by mistake.
"""

import json
import logging
import re
from collections.abc import Callable
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session

from spyglass_service.radar.models import ActionLog

logger = logging.getLogger(__name__)

# Words that make a key name secret-looking. The bare name "key" counts too: a value under it is
# removed even when it is only a profile section's key, because the record must never hold a secret.
_SECRET_WORDS = frozenset({"key", "token", "secret", "password", "passwd", "credential", "credentials",
                           "cookie", "bearer", "authorization", "apikey", "passphrase"})
# The stored inputs are cut here so one very long request cannot bloat the table.
_MAX_INPUT_CHARS = 4000
# A single text value is cut at this length, and nesting deeper than this is written as text.
_MAX_VALUE_CHARS = 1000
_MAX_DEPTH = 8
# A key of a dict inside a stored value is cut here: callers choose such names, and a long one is noise.
_MAX_KEY_CHARS = 40
# For an action whose inputs hold names a caller chooses: a function that keeps only what is safe to store.
INPUT_FILTERS: dict[str, Callable[[dict], dict]] = {}


def set_input_filter(action: str, keep: Callable[[dict], dict]) -> None:
    """Make the record of `action` store `keep(inputs)` instead of the inputs themselves."""
    INPUT_FILTERS[action] = keep


def short(text: object, limit: int = 40) -> str:
    """`text` cut to `limit` characters (with an ellipsis), for echoing a name a caller chose."""
    value = str(text)
    return value if len(value) <= limit else value[:limit] + "..."


def jsonable(value: Any, depth: int = 0) -> Any:
    """A copy of `value` that JSON can always write: odd values become text, deep nesting is cut."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value[:_MAX_VALUE_CHARS]
    if depth >= _MAX_DEPTH:
        return short(repr(value), 80)
    if isinstance(value, dict):
        return {str(k): jsonable(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [jsonable(v, depth + 1) for v in value]
    return short(repr(value), 200)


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


def _cut_keys(value: Any) -> Any:
    """A copy of JSON-safe `value` with every dict key cut to `_MAX_KEY_CHARS` characters."""
    if isinstance(value, dict):
        return {k[:_MAX_KEY_CHARS]: _cut_keys(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_cut_keys(v) for v in value]
    return value


def inputs_text(action: str, args: Any) -> str:
    """The JSON text stored for a write's inputs: filtered for the action, written safely, secrets removed."""
    data = args if isinstance(args, dict) else {}
    keep = INPUT_FILTERS.get(action)
    if keep is not None:
        data = keep(data)
    # Secrets are removed by the whole key before any key is cut: cutting first could hide the
    # secret word at the end of a long name.
    text = json.dumps(_cut_keys(redact(jsonable(data))), ensure_ascii=False, separators=(",", ":"))
    return text if len(text) <= _MAX_INPUT_CHARS else json.dumps({"truncated": True})


def record_write(engine: Engine, *, actor: str, action: str, args: Any, outcome: str) -> None:
    """Add one row to the record of writes; a failure to record is logged and never raised."""
    try:
        text = inputs_text(action, args)
        with Session(engine) as session:
            session.add(ActionLog(actor=short(actor, 80), action=action, inputs=text, outcome=outcome[:500]))
            session.commit()
    except Exception:  # noqa: BLE001 -- the record must never break the action's answer
        logger.exception("Could not record the write %s", action)
