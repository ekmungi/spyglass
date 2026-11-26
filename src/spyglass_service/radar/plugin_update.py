"""Saving a connector's set-up form: check every field first, then store, all or nothing.

Secret fields go to the operating system's key store and nowhere else. The other fields are saved
the way the Settings page saves them (the settings overlay file, and the running settings object).
A secret that is empty or absent is left as it is; a secret sent as `null` is removed. A secret
that the environment sets is refused, because the environment would win over anything saved here.
"""

import re
from typing import Any

from spyglass_service.config import Settings, save_overlay
from spyglass_service.radar.assist.secrets_store import SecretStoreError
from spyglass_service.radar.connector_defs import FieldDef, PluginDef
from spyglass_service.radar.connector_secrets import (
    connector_secret,
    remove_connector_secret,
    restore_connector_secret,
    store_connector_secret,
    sync_connector_secrets,
)

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_ADDRESS = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CHANNEL = re.compile(r"^[A-Za-z0-9_-]+$")
# A key is printable ASCII with no white space: that is what every service issues, and anything
# else in a pasted value (a space, a line break, an invisible character) would only break the login.
_KEY = re.compile(r"^[!-~]+$")
# Secrets that the provider displays in groups; their white space is removed before the check.
_SPACED_SECRETS = frozenset({"gmail_app_password"})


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
    if not text and field.name.endswith("_label"):
        # An optional field saved empty goes back to its default, so the reader can clear it.
        return str(Settings.model_fields[field.name].default)
    return text


def validate(settings: object, plugin: PluginDef, fields: Any) -> tuple[dict, dict, list]:
    """Check a request body's fields.

    Returns:
        (secrets to store, other settings to save, secrets to remove). A secret that is empty is
        skipped; one sent as null is removed.

    Raises:
        FieldError: Any field is unknown, wrongly typed, malformed or set outside Spyglass.
    """
    if not isinstance(fields, dict):
        raise FieldError("Send the fields as an object of names and values.")
    known = {f.name: f for f in plugin.fields}
    secrets: dict[str, str] = {}
    plain: dict[str, str] = {}
    removals: list[str] = []
    for name, value in fields.items():
        field = known.get(name)
        if field is None:
            raise FieldError(f"{name} is not a setting of the {plugin.name.lower()}.")
        if field.secret:
            _check_secret(settings, field, value, secrets, removals)
        else:
            plain[name] = _check_plain(field, _check_text(field, value))
    return secrets, plain, removals


def _check_secret(settings: object, field: FieldDef, value: Any, secrets: dict,
                  removals: list) -> None:
    """Sort one secret field into "store", "remove" or "leave alone", or raise `FieldError`."""
    if value is not None and not isinstance(value, str):
        raise FieldError(f"The {field.label.lower()} must be text.")
    text = (value or "").strip()
    if field.name in _SPACED_SECRETS:
        # Google shows this one in groups separated by spaces; the spaces are not part of it.
        text = "".join(text.split())
    if value is not None and not text:
        return  # empty: left unchanged
    if connector_secret(settings, field.name)[1] == "env":
        raise FieldError(f"The {field.label.lower()} is set outside Spyglass, in the "
                         "environment, so it cannot be changed here.")
    if value is None:
        removals.append(field.name)
        return
    if len(text) > field.max_length:
        raise FieldError(f"The {field.label.lower()} is too long.")
    if not _KEY.match(text):
        raise FieldError(f"The {field.label.lower()} must have no spaces, line breaks or special "
                         "characters. Copy it again exactly as the service shows it.")
    secrets[field.name] = text


def apply(settings: object, secrets: dict, plain: dict, removals: list | tuple = ()) -> None:
    """Store checked values: keys in the key store first, then the other settings.

    Raises:
        SecretStoreError: Something could not be saved; every change made so far is undone.
    """
    done: list[tuple[str, str | None]] = []
    try:
        for name in removals:
            done.append((name, remove_connector_secret(settings, name)))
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
