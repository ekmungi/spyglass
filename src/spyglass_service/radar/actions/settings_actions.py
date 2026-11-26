"""The Settings page's actions: read the settings, change one checked field group, read the optional parts.

`settings_set` accepts only the fields the page saves today (the model of `PATCH /api/settings`),
grouped as the page groups them. It never accepts a secret, and it leaves out what is done by hand:
addresses, commands, the vault folder and every path, the filing settings, and switching a privacy
protection off. Both are answered with a plain sentence.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from spyglass_service import capabilities
from spyglass_service.api_settings import SettingsPatch
from spyglass_service.config import save_overlay
from spyglass_service.radar.actions.log import looks_secret
from spyglass_service.radar.actions.registry import (
    Action,
    ActionContext,
    ActionError,
    ActionRefused,
    register,
)

PAGE = "settings"
SECRET_SENTENCE = "Type the key into its field in Settings; the assistant never handles keys."
BY_HAND_SENTENCE = "That setting is changed by hand in Settings; the assistant does not change it."
PRIVACY_OFF_SENTENCE = ("Switching a privacy protection off is done by hand in Settings, under "
                        "Privacy and usage; the assistant only switches protections on.")

# Why a setting has no action. The coverage list uses the same words.
REASON_ADDRESS = "the address of an engine or a server"
REASON_COMMAND = "a command that Spyglass runs"
REASON_PATH = "the vault folder or a path"
REASON_FILING = "a filing setting"
REASON_RETIRED = "a setting that no longer does anything"

# The fields the assistant may change, in the groups the Settings page keeps them in.
GROUPS: dict[str, tuple[str, ...]] = {
    "brief": ("radar_brief_time", "radar_timezone", "radar_collect_hours", "relevance_threshold"),
    "judging": ("radar_llm_provider", "radar_llm_fallback", "relevance_model", "radar_triage_model",
                "radar_digest_model", "radar_writer_model", "radar_claude_triage_model",
                "radar_claude_digest_model", "radar_claude_writer_model", "radar_antigravity_model"),
    "assistant": ("assist_default_engine", "assist_default_model", "chat_model"),
    "reading": ("fulltext_refresh_hours", "radar_capture_poll_seconds", "radar_retention_days"),
    "privacy": ("privacy_send_examples", "privacy_proxy_images", "privacy_allow_bot_checks",
                "jina_enabled"),
}
# Connector fields that are not secret: addresses of the reader's own mailbox, labels and channels.
CONNECTOR_FIELDS = ("gmail_address", "gmail_newsletter_label", "gmail_capture_label",
                    "slack_capture_channel", "inbox_channel")
# The value of each privacy switch while its protection is on.
PROTECTED_VALUE = {"privacy_send_examples": False, "privacy_proxy_images": True,
                   "privacy_allow_bot_checks": False, "jina_enabled": False}
# What the page saves that has no action, and why.
BY_HAND: dict[str, str] = {
    "vault_path": REASON_PATH, "feed_note_path": REASON_PATH, "interest_note_path": REASON_PATH,
    "preferences_note_path": REASON_PATH, "detail_notes_subdir": REASON_FILING,
    "port": REASON_ADDRESS, "obsidian_mcp_server": REASON_ADDRESS, "obsidian_probe_url": REASON_ADDRESS,
    "yt_transcribe_cmd": REASON_COMMAND, "claude_command": REASON_COMMAND,
    "job_timeout_minutes": REASON_FILING, "job_model_prepare": REASON_FILING,
    "job_model_file": REASON_FILING, "radar_filing_mode": REASON_FILING,
    "radar_filing_quiet_minutes": REASON_FILING, "radar_filing_daily_time": REASON_FILING,
    "radar_filing_model": REASON_FILING, "radar_fda_enabled": REASON_RETIRED,
    "radar_fda_product_codes": REASON_RETIRED, "radar_fda_keywords": REASON_RETIRED,
}


class _Input(BaseModel):
    """Base of every input: unknown fields are an error."""

    model_config = ConfigDict(extra="forbid")


class NoInput(_Input):
    """An action that takes nothing."""


class ReadInput(_Input):
    """Which group to read; none means every group and the connector fields."""

    group: Literal["brief", "judging", "assistant", "reading", "privacy", "connectors"] | None = None


class SetInput(_Input):
    """One group and the values to set in it."""

    group: Literal["brief", "judging", "assistant", "reading", "privacy"]
    values: dict[str, Any] = Field(min_length=1)


class ConnectorInput(_Input):
    """The values of the non-secret connector fields."""

    values: dict[str, Any] = Field(min_length=1)


def _fields_of(group: str | None) -> tuple[str, ...]:
    """The fields of a group (or of every group and the connector fields)."""
    if group == "connectors":
        return CONNECTOR_FIELDS
    if group:
        return GROUPS[group]
    return tuple(f for fields in GROUPS.values() for f in fields) + CONNECTOR_FIELDS


def _read(ctx: ActionContext, args: ReadInput) -> dict:
    """The current values of the settable fields; secrets and by-hand fields are never listed."""
    return {"values": {f: getattr(ctx.settings, f, None) for f in _fields_of(args.group)},
            "by_hand": sorted(BY_HAND)}


def _validated(values: dict[str, Any], allowed: tuple[str, ...], where: str) -> dict:
    """Check `values` against what `where` allows and against the page's own model; return the updates.

    Raises ActionRefused for a secret or a by-hand field, ActionError for anything else wrong.
    """
    for field in values:
        if looks_secret(field):
            raise ActionRefused(SECRET_SENTENCE)
    for field in values:
        if field in BY_HAND:
            raise ActionRefused(BY_HAND_SENTENCE)
    for field in values:
        if field not in allowed:
            raise ActionError(f"The field {field} does not belong to {where}. "
                              f"This takes: {', '.join(allowed)}.")
    for field, value in values.items():
        if value is None:
            raise ActionError(f"Give a value for {field}.")
    try:
        patch = SettingsPatch.model_validate(values)
    except ValidationError as exc:
        first = exc.errors()[0]
        field = ".".join(str(p) for p in first.get("loc", ())) or "the value"
        message = str(first.get("msg", "is not valid")).removeprefix("Value error, ")
        raise ActionError(f"The value for {field} is not valid: {message}.") from exc
    return patch.model_dump(exclude_none=True)


def _apply(ctx: ActionContext, updates: dict) -> dict:
    """Save `updates` to the settings overlay and apply them to the running settings."""
    save_overlay(ctx.settings, updates)
    for key, value in updates.items():
        setattr(ctx.settings, key, value)
    return {"changed": updates}


def _set(ctx: ActionContext, args: SetInput) -> dict:
    """Change fields of one group. A privacy protection is only ever switched on."""
    updates = _validated(args.values, GROUPS[args.group], f"the group {args.group}")
    for field, value in updates.items():
        if field in PROTECTED_VALUE and value != PROTECTED_VALUE[field]:
            raise ActionRefused(PRIVACY_OFF_SENTENCE)
    return _apply(ctx, updates)


def _set_connector_fields(ctx: ActionContext, args: ConnectorInput) -> dict:
    """Change the non-secret fields of the connectors (mailbox address, labels, channels)."""
    return _apply(ctx, _validated(args.values, CONNECTOR_FIELDS, "the connectors"))


def _plugin_state(ctx: ActionContext, args: NoInput) -> dict:
    """Which optional parts are installed (PDF reading, the local AI model) and how to add the rest."""
    return capabilities.report()


register(Action("settings_read", PAGE, "Read the settings the assistant may change, by group.",
                ReadInput, False, _read))
register(Action("settings_set", PAGE,
                "Change settings of one group (brief, judging, assistant, reading or privacy). Never a "
                "key, address, command or path, and a privacy protection can only be switched on.",
                SetInput, True, _set))
register(Action("settings_plugin_state", PAGE,
                "Read which optional parts are installed and how to add the missing ones.",
                NoInput, False, _plugin_state))
register(Action("settings_set_connector_fields", PAGE,
                "Change the non-secret fields of the connectors: the mailbox address, the mail labels "
                "and the Slack channels. Keys and passwords are typed by the reader in Settings.",
                ConnectorInput, True, _set_connector_fields))
