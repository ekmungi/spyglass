"""Saving a connector's set-up form: check every field first, then store, all or nothing.

Secret fields go to the operating system's key store and nowhere else. The other fields are saved
the way the Settings page saves them (the settings overlay file, and the running settings object).
A secret that is empty or absent is left as it is. A secret that the environment sets is refused,
because the environment would win over anything saved here.
"""

import re
from typing import Any

from spyglass_service.config import save_overlay
from spyglass_service.radar.assist.secrets_store import SecretStoreError
from spyglass_service.radar.connector_defs import FieldDef, PluginDef
from spyglass_service.radar.connector_secrets import (
    connector_secret,
    restore_connector_secret,
    store_connector_secret,
    sync_connector_secrets,
)

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_ADDRESS = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CHANNEL = re.compile(r"^[A-Za-z0-9_-]+$")


class FieldError(ValueError):
    """A field was refused; the message is one plain sentence for the reader."""


def _check_text(field: FieldDef, value: Any) -> str:
    """The trimmed text of a field's value, or raise `FieldError` when it is not plain text."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise FieldError(f"The {field.label.lower()} must be text.")
    text = value.strip()
    if _CONTROL.search(text):
        raise FieldError(f"The {field.label.lower()} must be on one line.")
    if len(text) > field.max_length:
        raise FieldError(f"The {field.label.lower()} is too long.")
    return text


def _check_plain(field: FieldDef, text: str) -> str:
    """Rules for a field that is not a secret."""
    if field.name == "gmail_address" and text and not _ADDRESS.match(text):
        raise FieldError("Enter the Gmail address as name@example.com.")
    if field.name == "slack_capture_channel" and text and not _CHANNEL.match(text):
        raise FieldError("The channel ID has letters and digits only, for example C0123456789.")
    if field.name.endswith("_label") and not text:
        raise FieldError(f"The {field.label.lower()} cannot be empty.")
    return text


def validate(settings: object, plugin: PluginDef, fields: Any) -> tuple[dict, dict]:
    """Check a request body's fields; returns (secrets to store, other settings to save).

    Raises:
        FieldError: Any field is unknown, wrongly typed, malformed or set outside Spyglass.
    """
    if not isinstance(fields, dict):
        raise FieldError("Send the fields as an object of names and values.")
    known = {f.name: f for f in plugin.fields}
    secrets: dict[str, str] = {}
    plain: dict[str, str] = {}
    for name, value in fields.items():
        field = known.get(name)
        if field is None:
            raise FieldError(f"{name} is not a setting of the {plugin.name.lower()}.")
        text = _check_text(field, value)
        if field.secret:
            if not text:
                continue  # empty or absent: left unchanged
            if connector_secret(settings, name)[1] == "env":
                raise FieldError(f"The {field.label.lower()} is set outside Spyglass, in the "
                                 "environment, so it cannot be changed here.")
            secrets[name] = text
        else:
            plain[name] = _check_plain(field, text)
    return secrets, plain


def apply(settings: object, secrets: dict, plain: dict) -> None:
    """Store checked values: keys in the key store first, then the other settings.

    Raises:
        SecretStoreError: Something could not be saved; every change made so far is undone.
    """
    done: list[tuple[str, str | None]] = []
    try:
        for name, value in secrets.items():
            done.append((name, store_connector_secret(settings, name, value)))
        if plain:
            try:
                save_overlay(settings, plain)  # type: ignore[arg-type]
            except OSError as exc:
                raise SecretStoreError(
                    "The settings file could not be written, so nothing was saved.") from exc
    except SecretStoreError:
        for name, previous in reversed(done):
            restore_connector_secret(settings, name, previous)
        raise
    for name, value in plain.items():
        setattr(settings, name, value)
    sync_connector_secrets(settings)
