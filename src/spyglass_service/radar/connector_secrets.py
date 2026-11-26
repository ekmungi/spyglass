"""The secrets of the Slack, mail and Raindrop connectors: environment first, key store second.

A reader can paste these keys into Settings instead of editing a file. They are kept in the
operating system's key store under `connector:<setting name>`, filed under the service name from
`Settings.keyring_service`. A value set in the environment always wins and cannot be changed from
the interface.

Every existing reader of the settings (the collectors, the set-up check, the outgoing-request
check and the list of values scrubbed from logs and prompts) keeps reading `settings.slack_bot_token`
and so on. To make that work, `sync_connector_secrets` copies a key store value into the settings
object when the settings load and again right after a save, and remembers which names it filled so
`connector_secret` can report the source honestly. No function here logs or returns a key except
the lookup functions, whose callers must not log it either.
"""

import logging

from spyglass_service.radar.assist import secrets_store
from spyglass_service.radar.assist.secrets_store import SecretStoreError

logger = logging.getLogger(__name__)

# The settings that hold a connector secret.
SECRET_SETTINGS = ("slack_bot_token", "slack_app_token", "gmail_app_password", "raindrop_token")
# Key store entries for connectors start with this, so they never clash with an engine id.
ENTRY_PREFIX = "connector:"


def entry_name(name: str) -> str:
    """The key store entry for a connector secret setting."""
    return f"{ENTRY_PREFIX}{name}"


def _service(settings: object) -> str:
    """The service name the settings file their keys under."""
    return str(getattr(settings, "keyring_service", None) or secrets_store.SERVICE)


def _filled(settings: object) -> frozenset[str]:
    """The names this module copied from the key store into the settings object."""
    return getattr(settings, "_from_keyring", None) or frozenset()


def connector_secret(settings: object, name: str) -> tuple[str | None, str | None]:
    """The value of a connector secret and where it comes from.

    Args:
        settings: The settings object (or any object with the same attributes).
        name: One of `SECRET_SETTINGS`.

    Returns:
        (value, "env") when the environment sets it, (value, "keyring") when it is in the key
        store, and (None, None) when it is set nowhere. The environment wins over the key store.
        When the key store cannot be read, a value already copied from it is still reported.
    """
    if name not in SECRET_SETTINGS:
        raise ValueError(f"{name} is not a connector secret")
    value = getattr(settings, name, None)
    if value and name not in _filled(settings):
        return str(value), "env"
    stored, readable = secrets_store.read_secret(entry_name(name), _service(settings))
    if stored:
        return stored, "keyring"
    if not readable and value:
        return str(value), "keyring"  # the key store is unreadable now: keep what was loaded
    return None, None


def sync_connector_secrets(settings: object) -> None:
    """Make the settings object hold the key store's connector secrets, unless the environment sets them.

    Safe to call again at any time: a value copied earlier is replaced by the current key store
    entry, or cleared when the entry is gone. A value from the environment is never touched. When
    the key store cannot be read, the values already loaded stay, and one line is logged (never a
    value). All new values are worked out first and then assigned together, so a reader never sees
    a secret as empty in between.
    """
    filled = set(_filled(settings))
    new: dict[str, str | None] = {}
    unreadable = False
    for name in SECRET_SETTINGS:
        current = getattr(settings, name, None)
        if current and name not in filled:
            continue  # set in the environment: it wins
        stored, readable = secrets_store.read_secret(entry_name(name), _service(settings))
        if not readable:
            unreadable = True
            continue  # keep whatever is loaded
        new[name] = stored
    if unreadable:
        logger.warning("The key store could not be read; connector keys already loaded were kept.")
    now_filled = {n for n in filled if n not in new}
    now_filled |= {n for n, v in new.items() if v}
    settings._from_keyring = frozenset(filled | now_filled)  # type: ignore[attr-defined]
    for name, value in new.items():
        if getattr(settings, name, None) != value:
            setattr(settings, name, value)
    settings._from_keyring = frozenset(now_filled)  # type: ignore[attr-defined]


def store_connector_secret(settings: object, name: str, value: str) -> str | None:
    """Save a secret in the key store; returns the previous value (None when there was none).

    Raises:
        SecretStoreError: The key store is not available; nothing was changed.
    """
    previous = secrets_store.get_secret(entry_name(name), _service(settings))
    secrets_store.set_secret(entry_name(name), value, _service(settings))
    return previous


def restore_connector_secret(settings: object, name: str, previous: str | None) -> None:
    """Put a secret back as it was before `store_connector_secret` (used to undo a failed save)."""
    try:
        if previous is None:
            secrets_store.delete_secret(entry_name(name), _service(settings))
        else:
            secrets_store.set_secret(entry_name(name), previous, _service(settings))
    except SecretStoreError:
        logger.warning("The key store could not be restored for %s.", name)


def remove_connector_secret(settings: object, name: str) -> str | None:
    """Delete a secret from the key store; returns the previous value (None when there was none).

    Raises:
        SecretStoreError: The key store is not available; nothing was changed.
    """
    previous = secrets_store.get_secret(entry_name(name), _service(settings))
    secrets_store.delete_secret(entry_name(name), _service(settings))
    return previous
