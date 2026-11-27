"""The Settings page's actions: read the settings, change one checked field group, read the optional parts.

`settings_set` accepts only the fields the page saves today (the model of `PATCH /api/settings`),
grouped as the page groups them. It never accepts a secret, and it leaves out what is done by hand:
addresses, commands, the vault folder and every path, the filing settings, the connector fields and
switching a privacy protection off. Which engine judges and which answers in the assistant are
chosen by hand. A model name must be a plain name (letters, digits, dot, dash, underscore and one
slash, no colon), the assistant's model one the engine in use lists, and a judging model one its
engine lists (by hand only when that engine lists none), so an action never opens a new destination
for the reader's data (a suffix such as ":online" would switch on a web search). Lowering the
retention deletes stored text sooner; `lowers_retention` tells the page agents so. Each refusal is
a plain sentence.
"""

import re
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from spyglass_service import capabilities
from spyglass_service.api_settings import SettingsPatch
from spyglass_service.config import save_overlay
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
# The plain types a settings field can take, in the order a field's type is named by, and the words
# a refusal uses for each.
_PLAIN_TYPES = (bool, int, float)
_TYPE_WORDS = {bool: "true or false", int: "a whole number", float: "a number", str: "a text"}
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
# Which engine judges the stories and which one answers in the assistant decides which service the
# reader's profile, stories and questions go to, so only the reader chooses it, by hand.
REASON_DESTINATION = "it decides where the reader's data is sent"
# The longest value any text field accepts through an action.
MAX_VALUE_CHARS = 200
# The fields that name a model, and the form a model name through an action must have.
MODEL_FIELDS = frozenset({"relevance_model", "radar_triage_model", "radar_digest_model",
                          "radar_writer_model", "radar_claude_triage_model",
                          "radar_claude_digest_model", "radar_claude_writer_model",
                          "radar_antigravity_model", "assist_default_model", "chat_model"})
PLAIN_MODEL = re.compile(r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)?")
MODEL_SENTENCE = ("That model name is not accepted here. Choose a model that the engine in use lists in "
                  "Settings, AI engines.")
# The judging models and the engine each belongs to; a model must be one that engine lists, and
# without a list it is set by hand only. (The relevance model is a fixed choice of the page.)
JUDGING_ENGINE = {"radar_triage_model": "openrouter", "radar_digest_model": "openrouter",
                  "radar_writer_model": "openrouter", "radar_claude_triage_model": "claude_code",
                  "radar_claude_digest_model": "claude_code",
                  "radar_claude_writer_model": "claude_code", "radar_antigravity_model": "antigravity"}
JUDGING_BY_HAND_SENTENCE = ("That judging model is set by hand in Settings, AI engines, because its "
                            "engine lists no models the assistant can choose from.")

# The fields the assistant may change, in the groups the Settings page keeps them in.
GROUPS: dict[str, tuple[str, ...]] = {
    "brief": ("radar_brief_time", "radar_timezone", "radar_collect_hours", "relevance_threshold"),
    "judging": ("relevance_model", "radar_triage_model", "radar_digest_model", "radar_writer_model",
                "radar_claude_triage_model", "radar_claude_digest_model", "radar_claude_writer_model",
                "radar_antigravity_model"),
    "assistant": ("assist_default_model", "chat_model"),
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
    "agy_command": REASON_COMMAND, "codex_command": REASON_COMMAND,
    "job_timeout_minutes": REASON_FILING, "job_model_prepare": REASON_FILING,
    "job_model_file": REASON_FILING, "radar_filing_mode": REASON_FILING,
    "radar_filing_quiet_minutes": REASON_FILING, "radar_filing_daily_time": REASON_FILING,
    "radar_filing_model": REASON_FILING, "radar_fda_enabled": REASON_RETIRED,
    "radar_fda_product_codes": REASON_RETIRED, "radar_fda_keywords": REASON_RETIRED,
    "gmail_address": REASON_IDENTITY, "gmail_newsletter_label": REASON_IDENTITY,
    "gmail_capture_label": REASON_IDENTITY, "slack_capture_channel": REASON_IDENTITY,
    "inbox_channel": REASON_IDENTITY,
    "radar_llm_provider": REASON_DESTINATION, "radar_llm_fallback": REASON_DESTINATION,
    "assist_default_engine": REASON_DESTINATION,
    # Whether an outside program may make Spyglass open, and store, any web address.
    "outside_programs_may_open_addresses": REASON_DESTINATION,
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


def _wrong_type(field: str, value: Any) -> str | None:
    """What `field` takes when `value` has another type, or None when the type fits.

    The page's model converts between types (a switch becomes the number 1, a text becomes a number),
    and the checks the page agents run on a value read it before that conversion. A value of the
    wrong type is refused here, so the value that was checked is the value that is stored.
    """
    info = SettingsPatch.model_fields.get(field)
    if info is None:
        return None
    kinds = {k for k in (get_args(info.annotation) or (info.annotation,)) if k is not type(None)}
    if isinstance(value, bool):
        return None if bool in kinds else _TYPE_WORDS.get(next(iter(kinds & set(_TYPE_WORDS)), str))
    if isinstance(value, int):
        return None if kinds & {int, float} else _TYPE_WORDS.get(bool if bool in kinds else str)
    if isinstance(value, float):
        return None if float in kinds else _TYPE_WORDS.get(int if int in kinds else str)
    if isinstance(value, str) and kinds and kinds <= set(_PLAIN_TYPES):
        return _TYPE_WORDS[next(k for k in _PLAIN_TYPES if k in kinds)]
    return None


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
        wanted = _wrong_type(field, value)
        if wanted:
            raise ActionError(f"The value for {field} must be {wanted}.")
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


def _engine_models(ctx: ActionContext) -> set[str]:
    """The models the assistant's engine in use lists, as the Settings page shows them (may be empty)."""
    with ctx.session() as session:
        rows = engine_registry.list_engines(ctx.settings, session)
    row = next((r for r in rows if r.get("is_default")), None)
    return {str(m.get("id")) for m in (row or {}).get("models") or [] if m.get("id")}


def listed_models(ctx: ActionContext, engine_id: str) -> set[str]:
    """The models one engine lists, as the Settings page shows them (empty when it lists none)."""
    with ctx.session() as session:
        rows = engine_registry.list_engines(ctx.settings, session)
    row = next((r for r in rows if r.get("id") == engine_id), None)
    return {str(m.get("id")) for m in (row or {}).get("models") or [] if m.get("id")}


def _check_plain(updates: dict) -> None:
    """Refuse a model name that is not plain (letters, digits, dot, dash, underscore, one slash)."""
    for field, value in updates.items():
        if field in MODEL_FIELDS and value != "" and not PLAIN_MODEL.fullmatch(str(value)):
            raise ActionRefused(MODEL_SENTENCE)


def _check_models(ctx: ActionContext, updates: dict) -> None:
    """Refuse a model name that is not plain, an assistant model the engine in use does not list, and
    a judging model its engine does not list (by hand only when the engine lists none)."""
    _check_plain(updates)
    if "assist_default_model" in updates:
        listed = _engine_models(ctx)
        if listed and updates["assist_default_model"] not in listed:
            raise ActionRefused(MODEL_SENTENCE)
    for field, value in updates.items():
        if field in JUDGING_ENGINE and value != "":
            listed = listed_models(ctx, JUDGING_ENGINE[field])
            if not listed:
                raise ActionRefused(JUDGING_BY_HAND_SENTENCE)
            if value not in listed:
                raise ActionRefused(MODEL_SENTENCE)


def _as_days(value: Any) -> int | None:
    """A number of days as a model that converts types would store it, or None when it is no number.

    A switch, a number with a fraction and a text of digits are read as the number they would become,
    so a lower retention counts as a removal whatever type carries it.
    """
    if isinstance(value, int | float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(float(value.strip()))
        except ValueError:
            return None
    return None


def lowers_retention(settings: Any, values: dict) -> bool:
    """Whether a change makes Spyglass delete stored text sooner (a removal for the page agents).

    The retention keeps the stored text of untouched stories for that many days; 0 keeps it for good.
    A new positive value deletes sooner when it is below the current one or the current one is 0.
    Without settings to compare with, any positive value counts.
    """
    new = _as_days(values.get("radar_retention_days"))
    if new is None or new <= 0:
        return False
    if settings is None:
        return True
    current = int(getattr(settings, "radar_retention_days", 0) or 0)
    return current <= 0 or new < current


def _set(ctx: ActionContext, args: SetInput) -> dict:
    """Change fields of one group. A privacy protection is only switched on; engines are chosen by hand."""
    _check_plain({k: v for k, v in args.values.items() if k != "assist_default_model"})
    updates = _validated(args.values, GROUPS[args.group], f"the group {args.group}")
    for field, value in updates.items():
        if field in PROTECTED_VALUE and value != PROTECTED_VALUE[field]:
            raise ActionRefused(PRIVACY_OFF_SENTENCE)
    _check_models(ctx, updates)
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
                "key, address, command, path or engine; a privacy protection can only be switched on; a "
                "model must be one the engine in use offers.",
                SetInput, True, _set))
register(Action("settings_plugin_state", PAGE,
                "Read which optional parts are installed and how to add the missing ones.",
                NoInput, False, _plugin_state))
