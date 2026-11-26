"""What a proposal's chips say: written by Spyglass from the stored action and its inputs.

The reader must see what pressing a chip really does, so an item's label is never the model's. It is
a short verb phrase and the thing acted on, for example "Add the feed example.org/rss.xml", "Watch
Umicore", "Remove the feed Example News" (a name is looked up by its id). A removal's label always
starts with "Remove"; lowering the retention is one, and its label says which stored text is deleted. Every input with a value that the label does not show is listed in the
item's detail (`item_detail`): a search, other names, a note, a section, a feed's name, an
address. The model's own words are never shown on an item.

What an item does is never cut. A chip changes one thing: a settings change with several values is
split into one item per value. An item whose full label is longer than `MAX_LABEL` is not shown at
all (the proposal check drops it). Texts are only put on one line, without control characters.
"""

import json
import re

from spyglass_service import feed_registry
from spyglass_service.radar.actions.registry import ActionContext, get_action
from spyglass_service.radar.agents.addresses import addresses_in, shown_address
from spyglass_service.radar.agents.naming import feed_by_id, removes, section_label, watch_label
from spyglass_service.radar.agents.protocol import ProposalItem

MAX_LABEL = 200
# The longest detail a chip shows: room for the whole text about the reader (2,000 characters)
# with its label; an item whose detail would be longer is dropped, never cut.
MAX_TEXT = 2200
MAX_GROUP_LABEL = 80
MAX_INTRO = 300
_CONTROLS = re.compile(r"[\x00-\x1f\x7f-\x9f\N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR}]+")


def plain(text: object) -> str:
    """`text` on one line, without control characters; nothing is cut."""
    return " ".join(_CONTROLS.sub(" ", str(text if text is not None else "")).split())


def one_line(text: object, limit: int) -> str:
    """`text` on one line, without control characters, cut to `limit` characters (never a label)."""
    return plain(text)[:limit]


def _feed(ctx: ActionContext | None, feed_id: object) -> str:
    """The name of a feed by its id, or its number when it cannot be looked up."""
    feed = feed_by_id(ctx, feed_id) if ctx is not None else None
    return plain(feed.name) if feed is not None else f"number {plain(feed_id)}"


def _watched(ctx: ActionContext | None, args: dict) -> str:
    """The name of a watched name or the label of a subject, by its id."""
    target = args.get("target", "name")
    found = watch_label(ctx, target, args.get("id")) if ctx is not None else None
    if found:
        return plain(found)
    return f"the {'subject' if target == 'subject' else 'name'} number {plain(args.get('id'))}"


def _section(ctx: ActionContext | None, key: object) -> str:
    """The label of a profile section by its key, or the key itself."""
    found = section_label(ctx, key) if ctx is not None else None
    return plain(found or key)


def _builtin(kind: object) -> str:
    """The shown name of a built-in source."""
    return plain(dict(feed_registry.BUILTIN_SOURCES).get(str(kind), kind))


def _value(value: object) -> str:
    """A setting's value as the reader reads it."""
    return value if isinstance(value, str) else json.dumps(value)


def _settings(ctx: ActionContext | None, args: dict) -> str:
    """The one setting a change sets (a change with several values was split before).

    A lower retention says what it deletes: the stored text of untouched stories past that age.
    """
    values = args.get("values") if isinstance(args.get("values"), dict) else {}
    if removes(ctx, "settings_set", args):
        now = getattr(ctx.settings, "radar_retention_days", None) if ctx is not None else None
        kept = "" if now is None else (" (kept for good now)" if not now else f" (kept {now} days now)")
        return (f"Remove the stored text of untouched stories older than "
                f"{plain(values.get('radar_retention_days'))} days{kept}")
    pairs = ", ".join(f"{plain(k)} to {plain(_value(v))}" for k, v in values.items())
    return f"Change the {plain(args.get('group'))} setting {pairs}"


def _sources_label(ctx: ActionContext | None, action: str, args: dict, where: str) -> str | None:
    """The label of a Sources or Watch item, or None for another action."""
    labels = {
        "sources_add_feed": lambda: f"Add the feed {where}",
        "sources_send_link": lambda: f"Send the link {where} to From you",
        "sources_add_builtin": lambda: f"Add the built-in source {_builtin(args.get('kind'))}",
        "sources_remove_builtin": lambda: f"Remove the built-in source {_builtin(args.get('kind'))}",
        "sources_set_feed_enabled": lambda: (
            f"Switch {'on' if args.get('enabled') else 'off'} the feed {_feed(ctx, args.get('id'))}"),
        "sources_rename_feed": lambda: (
            f"Rename the feed {_feed(ctx, args.get('id'))} to {plain(args.get('name'))}"),
        "sources_remove_feed": lambda: f"Remove the feed {_feed(ctx, args.get('id'))}",
        "watch_add_name": lambda: f"Watch {plain(args.get('name'))}",
        "watch_follow_subject": lambda: f"Follow the subject {plain(args.get('label'))}",
        "watch_set_paused": lambda: (
            f"{'Pause' if args.get('paused') else 'Resume'} {_watched(ctx, args)}"),
        "watch_move": lambda: f"Move {_watched(ctx, args)} to {plain(args.get('to'))}",
        "watch_remove": lambda: f"Remove {_watched(ctx, {**args, 'target': 'name'})} from the watch list",
        "watch_unfollow_subject": lambda: (
            f"Remove the subject {_watched(ctx, {**args, 'target': 'subject'})}"),
        "watch_propose_names": lambda: f"Look for names to suggest about {plain(args.get('topic'))}",
    }
    make = labels.get(action)
    return make() if make else None


def _profile_label(ctx: ActionContext | None, action: str, args: dict) -> str | None:
    """The label of a Profile or Settings item, or None for another action."""
    labels = {
        "profile_set_statement": lambda: "Write the text about you",
        "profile_add_section": lambda: f"Add the section {plain(args.get('label'))}",
        "profile_update_section": lambda: f"Change the section {_section(ctx, args.get('key'))}",
        "profile_remove_section": lambda: f"Remove the section {_section(ctx, args.get('key'))}",
        "profile_add_topic": lambda: f"Add the topic {plain(args.get('name'))}",
        "profile_move_topic": lambda: (
            f"Move the topic {plain(args.get('name'))} to {_section(ctx, args.get('section'))}"),
        "profile_remove_topic": lambda: f"Remove the topic {plain(args.get('name'))}",
        "profile_add_avoid": lambda: f"Leave out {plain(args.get('text'))}",
        "profile_remove_avoid": lambda: f"Remove the line to leave out {plain(args.get('text'))}",
        "settings_set": lambda: _settings(ctx, args),
    }
    make = labels.get(action)
    return make() if make else None


def _fallback(ctx: ActionContext | None, action: str, args: dict) -> str:
    """The label of an action this table does not know: its summary and every input it is given."""
    try:
        summary = get_action(action).summary.split(". ")[0].rstrip(".")
    except KeyError:
        summary = "Run an action that does not exist"
    about = "; ".join(f"{WORDS.get(k, plain(k))}: {_shown_value(ctx, k, v)}" for k, v in args.items()
                      if v not in (None, "", [], {}))
    return f"{summary}: {about}" if about else summary


def item_label(ctx: ActionContext | None, action: str, args: dict) -> str:
    """The whole label Spyglass writes for an item; a removal's starts with "Remove". Never cut."""
    where = shown_address(addresses_in(args), limit=None, full=True)
    label = (_sources_label(ctx, action, args, where) or _profile_label(ctx, action, args)
             or _fallback(ctx, action, args))
    if removes(ctx, action, args) and not label.startswith("Remove"):
        label = f"Remove: {label}"
    return plain(label)


# The inputs each action's label already shows in full; every other input with a value goes into
# the detail, so a chip shows all that choosing it runs. An action not listed shows all its inputs
# in its label (see `_fallback`).
IN_LABEL: dict[str, frozenset[str]] = {
    "sources_add_feed": frozenset({"url"}), "sources_send_link": frozenset({"url"}),
    "sources_add_builtin": frozenset({"kind"}), "sources_remove_builtin": frozenset({"kind"}),
    "sources_set_feed_enabled": frozenset({"id", "enabled"}),
    "sources_rename_feed": frozenset({"id", "name"}), "sources_remove_feed": frozenset({"id"}),
    "watch_add_name": frozenset({"name"}), "watch_follow_subject": frozenset({"label"}),
    "watch_set_paused": frozenset({"target", "id", "paused"}),
    "watch_move": frozenset({"target", "id", "to"}), "watch_remove": frozenset({"id"}),
    "watch_unfollow_subject": frozenset({"id"}), "watch_propose_names": frozenset({"topic"}),
    "profile_set_statement": frozenset(), "profile_add_section": frozenset({"label"}),
    "profile_update_section": frozenset({"key"}), "profile_remove_section": frozenset({"key"}),
    "profile_add_topic": frozenset({"name"}), "profile_move_topic": frozenset({"name", "section"}),
    "profile_remove_topic": frozenset({"name"}), "profile_add_avoid": frozenset({"text"}),
    "profile_remove_avoid": frozenset({"text"}), "settings_set": frozenset({"group", "values"}),
}
# How an input is named in a chip's detail.
WORDS = {"query": "search", "aliases": "other names", "note": "note", "section": "section",
         "kind": "kind", "category": "group", "website": "website", "description": "description",
         "statement": "text", "name": "name", "label": "label", "url": "address", "deep": "deep search"}


def _shown_value(ctx: ActionContext | None, key: str, value: object) -> str:
    """One input's value as a chip shows it: whole, on one line."""
    if key in ("url", "website") and isinstance(value, str):
        return shown_address([value], limit=None, full=True) or plain(value)
    if key == "section":
        return _section(ctx, value)
    if isinstance(value, list):
        return ", ".join(plain(v) for v in value)
    if isinstance(value, bool):
        return "yes" if value else "no"
    return plain(_value(value))


def item_detail(ctx: ActionContext | None, action: str, args: dict) -> str | None:
    """Every input with a value that the label does not show, in the order the action declares them."""
    if action not in IN_LABEL:
        return None
    try:
        order = list(get_action(action).input_model.model_fields)
    except KeyError:
        order = []
    keys = [k for k in order if k in args] + [k for k in args if k not in order]
    parts = [f"{WORDS.get(k, plain(k))}: {_shown_value(ctx, k, args[k])}" for k in keys
             if k not in IN_LABEL[action] and args[k] not in (None, "", [], {})]
    return "; ".join(parts) or None


def split_item(item: ProposalItem) -> list[ProposalItem]:
    """The item as chips that each change one thing: a settings change, one per value."""
    values = item.args.get("values") if item.action == "settings_set" else None
    if not isinstance(values, dict) or len(values) < 2:
        return [item]
    return [ProposalItem(label=item.label, action=item.action, selected=item.selected,
                         detail=item.detail, args={**item.args, "values": {key: value}})
            for key, value in values.items()]
