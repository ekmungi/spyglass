"""The Settings page's actions: read the settings, change one checked field group, read the optional parts.

`settings_set` accepts only the fields the page saves today (the model of `PATCH /api/settings`),
grouped as the page groups them. It never accepts a secret, and it leaves out what is done by hand:
addresses, commands, the vault folder and every path, the filing settings, the connector fields and
switching a privacy protection off. An engine can only be chosen when it is configured now, so an
action never opens a new destination for the reader's data. Each refusal is a plain sentence.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from spyglass_service import capabilities
from spyglass_service.api_settings import SettingsPatch
from spyglass_service.config import save_overlay
from spyglass_service.radar import llm_chain
from spyglass_service.radar.actions.log import looks_secret, set_input_filter, short
from spyglass_service.radar.assist import registry as engine_registry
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
# The Slack channel decides whose messages count as the reader's own links, and the mail address is
# what Spyglass scrubs from outgoing text, so neither may be changed by an agent or an outside program.
REASON_IDENTITY = "it decides whose messages are yours or what is scrubbed from outgoing text"
# The longest value any text field accepts through an action.
MAX_VALUE_CHARS = 200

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
    "gmail_address": REASON_IDENTITY, "gmail_newsletter_label": REASON_IDENTITY,
    "gmail_capture_label": REASON_IDENTITY, "slack_capture_channel": REASON_IDENTITY,
    "inbox_channel": REASON_IDENTITY,
}


class _Input(BaseModel):
    """Base of every input: unknown fields are an error."""

    model_config = ConfigDict(extra="forbid")


class NoInput(_Input):
    """An action that takes nothing."""


class ReadInput(_Input):
    """Which group to read; none means every group."""

    group: Literal["brief", "judging", "assistant", "reading", "privacy"] | None = None


class SetInput(_Input):
    """One group and the values to set in it."""

    group: Literal["brief", "judging", "assistant", "reading", "privacy"]
    values: dict[str, Any] = Field(min_length=1)


def _fields_of(group: str | None) -> tuple[str, ...]:
    """The fields of a group (or of every group)."""
    if group:
        return GROUPS[group]
    return tuple(f for fields in GROUPS.values() for f in fields)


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
            raise ActionError(f"The field {short(field)} does not belong to {where}. "
                              f"This takes: {', '.join(allowed)}.")
    for field, value in values.items():
        if value is None:
            raise ActionError(f"Give a value for {field}.")
        if isinstance(value, str) and len(value) > MAX_VALUE_CHARS:
            raise ActionError(f"The value for {field} can be at most {MAX_VALUE_CHARS} characters.")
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


def _need_setup(why: str | None) -> ActionError:
    """The plain sentence for an engine that is not configured, naming where to set it up."""
    return ActionError(f"{why or 'That engine is not set up.'} Set it up in Settings, under AI engines, "
                       "and then ask again.")


def _check_engines(ctx: ActionContext, updates: dict) -> None:
    """Allow an engine only when it is configured now, so no action opens a new destination."""
    names: list[str] = []
    if updates.get("radar_llm_provider"):
        names.append(updates["radar_llm_provider"])
    if updates.get("radar_llm_fallback"):
        names += [n.strip() for n in updates["radar_llm_fallback"].split(",") if n.strip()]
    for name in names:
        if name not in llm_chain.PROVIDERS:
            raise ActionError(f"{short(name)} is not an engine of the daily judging. "
                              f"Choose from: {', '.join(llm_chain.PROVIDERS)}.")
        ready, why = llm_chain.provider_ready(ctx.settings, name)
        if not ready:
            raise _need_setup(why)
    wanted = updates.get("assist_default_engine")
    if wanted:
        with ctx.session() as session:
            rows = engine_registry.list_engines(ctx.settings, session)
        if not any(row["id"] == wanted and row["available"] for row in rows):
            raise _need_setup(f"The assistant engine {short(wanted)} is not set up or not switched on.")


def _set(ctx: ActionContext, args: SetInput) -> dict:
    """Change fields of one group. A privacy protection is only switched on; an engine only if configured."""
    updates = _validated(args.values, GROUPS[args.group], f"the group {args.group}")
    for field, value in updates.items():
        if field in PROTECTED_VALUE and value != PROTECTED_VALUE[field]:
            raise ActionRefused(PRIVACY_OFF_SENTENCE)
    _check_engines(ctx, updates)
    return _apply(ctx, updates)


def _kept_inputs(args: dict) -> dict:
    """What the record of writes keeps of a settings_set request: only field names on the allow-list."""
    values = args.get("values")
    group = args.get("group")
    allowed = GROUPS.get(group, ()) if isinstance(group, str) else ()
    kept: dict = {"group": group if group in GROUPS else None}
    if isinstance(values, dict):
        inside = {k: v for k, v in values.items() if k in allowed}
        other = len(values) - len(inside)
        if other:
            inside["unknown"] = f"{other} unknown field{'s' if other != 1 else ''}"
        kept["values"] = inside
    return kept


set_input_filter("settings_set", _kept_inputs)


def _plugin_state(ctx: ActionContext, args: NoInput) -> dict:
    """Which optional parts are installed (PDF reading, the local AI model) and how to add the rest."""
    return capabilities.report()


register(Action("settings_read", PAGE, "Read the settings the assistant may change, by group.",
                ReadInput, False, _read))
register(Action("settings_set", PAGE,
                "Change settings of one group (brief, judging, assistant, reading or privacy). Never a "
                "key, address, command or path, a privacy protection can only be switched on, and an "
                "engine can only be chosen when it is already set up.",
                SetInput, True, _set))
register(Action("settings_plugin_state", PAGE,
                "Read which optional parts are installed and how to add the missing ones.",
                NoInput, False, _plugin_state))
