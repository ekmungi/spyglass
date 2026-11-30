"""What a proposal's chips say: written by Spyglass from the stored action and its inputs.

The reader must see what pressing a chip really does, so an item's label is never the model's. It is
a short verb phrase and the thing acted on, for example "Add the feed example.org/rss.xml", "Tie the
source Example News to Battery rules", "Remove the feed Example News" (a name is looked up by its id,
an area's name by its key). A removal's label always starts with "Remove"; lowering the retention is
one, and its label says which stored text is deleted; an area's removal says how many details and
sources go with it. Every input with a value that the label does not show is listed in the item's
detail (`item_detail`): a feed's name, the areas it is for, its kind, a description, an address.
The model's own words are never shown on an item. The checks of a feed chip are added from
Spyglass's own tests (`feed_checks`).

What an item does is never cut. A chip changes one thing: a settings change with several values is
split into one item per value. An item whose full label is longer than `MAX_LABEL` is not shown at
all (the proposal check drops it). Texts are only put on one line, without control characters.
"""

import json
import re
import unicodedata

from spyglass_service import feed_registry
from spyglass_service.radar.actions.registry import ActionContext, get_action
from spyglass_service.radar.agents.addresses import addresses_in, shown_address
from spyglass_service.radar.agents.naming import (
    area_impact,
    feed_by_id,
    removes,
    section_label,
    tie_change,
    watch_label,
)
from spyglass_service.radar.agents.protocol import ProposalItem
from spyglass_service.radar.source_ties import KIND_LABELS

MAX_LABEL = 200
# The longest detail a chip shows: room for the whole text about the reader (2,000 characters)
# with its label; an item whose detail would be longer is dropped, never cut.
MAX_TEXT = 2200
MAX_GROUP_LABEL = 80
MAX_INTRO = 300
_CONTROLS = re.compile(r"[\x00-\x1f\x7f-\x9f\N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR}]+")


def plain(text: object) -> str:
    """`text` on one line, without control or formatting characters; nothing else is cut.

    Formatting characters (Unicode category Cf) include the ones that change the reading
    direction: with one in a feed's name, the rest of a chip would read backwards.
    """
    visible = "".join(char for char in str(text if text is not None else "")
                      if unicodedata.category(char) != "Cf")
    return " ".join(_CONTROLS.sub(" ", visible).split())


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


def _areas(ctx: ActionContext | None, keys: object) -> str:
    """The names of areas by their keys, joined, or "not yet assigned" for none."""
    names = [_section(ctx, k) for k in keys] if isinstance(keys, list) else []
    return ", ".join(names) or "not yet assigned"


def _plural(count: object, word: str) -> str:
    """A count with its noun, for example "1 detail" or "3 details"."""
    return f"{count} {word}{'' if count == 1 else 's'}"


def _remove_area(ctx: ActionContext | None, args: dict) -> str:
    """The label of an area's removal, with what goes with it as of now."""
    impact = area_impact(ctx, args.get("key")) if ctx is not None else None
    label = f"Remove the area {_section(ctx, args.get('key'))}"
    if impact is None:
        return label
    sources = impact["sources"]
    return (f"{label} with its {_plural(impact['details'], 'detail')}; "
            f"{_plural(sources, 'source')} {'loses' if sources == 1 else 'lose'} this area")


def _set_areas(ctx: ActionContext | None, args: dict) -> str:
    """The label of a change of what a source is for; one that takes an area or general away from
    the source starts with "Remove" and says what it loses."""
    feed = _feed(ctx, args.get("id"))
    change = tie_change(ctx, args)
    if change.makes_general:
        if change.dropped:
            return (f"Remove {_areas(ctx, change.dropped)} from the source {feed} and make it general, "
                    "so it serves every area")
        return f"Make the source {feed} general, so it serves every area"
    if change.areas:
        named = _areas(ctx, list(change.areas))
        if change.general:
            return f"Remove the source {feed} from the general outlets and tie it to {named}"
        if change.dropped:
            return f"Remove {_areas(ctx, change.dropped)} from the source {feed}; it stays tied to {named}"
        return f"Tie the source {feed} to {named}"
    if change.general:
        return f"Remove the source {feed} from the general outlets, so it is not yet assigned"
    if change.keys:
        return f"Remove every area from the source {feed}, so it is not yet assigned"
    return f"Mark the source {feed} as not yet assigned"


def _set_kind(ctx: ActionContext | None, args: dict) -> str:
    """The label of a change of who speaks in a source; clearing the kind is a removal."""
    feed = _feed(ctx, args.get("id"))
    kind = args.get("kind")
    if kind in KIND_LABELS:
        return f"Set the kind of the source {feed} to {KIND_LABELS[kind]}"
    return f"Remove the kind of the source {feed}"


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


# What a built-in loses when its address changes, said on the chip's detail line before the press.
BUILTIN_CHANGE_WARNING = ("saving a new address turns this into an ordinary feed or page source: its community "
                          "votes stop, and its stories so far stay in Spyglass but no longer count here. It can "
                          "be added back from Add source")


def _change_address(ctx: ActionContext | None, args: dict, where: str) -> str:
    """The label of an address change; for a built-in it says that the source becomes an ordinary one."""
    label = f"Change the address of the source {_feed(ctx, args.get('id'))} to {where}"
    return label + "; it becomes an ordinary source" if _is_builtin(ctx, args.get("id")) else label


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
        "sources_change_address": lambda: _change_address(ctx, args, where),
        "sources_set_areas": lambda: _set_areas(ctx, args),
        "sources_set_kind": lambda: _set_kind(ctx, args),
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


def _position(value: object) -> str:
    """A 0-based place in a list as the reader counts it (place 1 is the top)."""
    return str(value + 1) if isinstance(value, int) and not isinstance(value, bool) else plain(value)


def _profile_label(ctx: ActionContext | None, action: str, args: dict) -> str | None:
    """The label of an area, Profile or Settings item, or None for another action."""
    def area() -> str:
        """The name of the area the item's key points at."""
        return _section(ctx, args.get("key"))

    labels = {
        "profile_set_statement": lambda: "Write the text about you",
        "profile_add_section": lambda: f"Add the area {plain(args.get('label'))}",
        "profile_update_section": lambda: (
            f"Remove the description of the area {area()}"
            if isinstance(args.get("description"), str) and not args["description"].strip()
            else f"Change the area {area()}"),
        "profile_move_section": lambda: (
            f"Move the area {area()} to place {_position(args.get('position'))}"),
        "profile_remove_section": lambda: _remove_area(ctx, args),
        "profile_add_detail": lambda: f"Add the detail {plain(args.get('name'))} to the area {area()}",
        "profile_remove_detail": lambda: (
            f"Remove the detail {plain(args.get('name'))} from the area {area()}"),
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
    "sources_change_address": frozenset({"id", "address"}),
    "watch_add_name": frozenset({"name"}), "watch_follow_subject": frozenset({"label"}),
    "watch_set_paused": frozenset({"target", "id", "paused"}),
    "watch_move": frozenset({"target", "id", "to"}), "watch_remove": frozenset({"id"}),
    "watch_unfollow_subject": frozenset({"id"}), "watch_propose_names": frozenset({"topic"}),
    "profile_set_statement": frozenset(), "profile_add_section": frozenset({"label"}),
    "profile_update_section": frozenset({"key"}), "profile_remove_section": frozenset({"key"}),
    "profile_move_section": frozenset({"key", "position"}),
    "profile_add_detail": frozenset({"key", "name"}), "profile_remove_detail": frozenset({"key", "name"}),
    "sources_set_areas": frozenset({"id", "areas", "general"}),
    "sources_set_kind": frozenset({"id", "kind"}),
    "profile_add_avoid": frozenset({"text"}),
    "profile_remove_avoid": frozenset({"text"}), "settings_set": frozenset({"group", "values"}),
}
# How an input is named in a chip's detail.
WORDS = {"query": "search", "aliases": "other names", "note": "note", "section": "section",
         "kind": "kind", "category": "group", "website": "website", "description": "description",
         "statement": "text", "name": "name", "label": "label", "url": "address", "deep": "deep search",
         "areas": "for", "general": "for", "details": "details"}


def _shown_value(ctx: ActionContext | None, key: str, value: object) -> str:
    """One input's value as a chip shows it: whole, on one line."""
    if key in ("url", "website") and isinstance(value, str):
        return shown_address([value], limit=None, full=True) or plain(value)
    if key == "section":
        return _section(ctx, value)
    if key == "areas":
        return _areas(ctx, value)
    if key == "general":
        return "every area (general)" if value else "not yet assigned"
    if key == "kind" and value in KIND_LABELS:
        return KIND_LABELS[value]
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
    if action == "sources_change_address" and _is_builtin(ctx, args.get("id")):
        parts.append(BUILTIN_CHANGE_WARNING)
    return "; ".join(parts) or None


def _is_builtin(ctx: ActionContext | None, feed_id: object) -> bool:
    """Whether a source number points at a built-in source now."""
    feed = feed_by_id(ctx, feed_id) if ctx is not None else None
    return feed is not None and feed.kind in feed_registry.BUILTIN_SOURCES


def split_item(item: ProposalItem) -> list[ProposalItem]:
    """The item as chips that each change one thing: a settings change, one per value."""
    values = item.args.get("values") if item.action == "settings_set" else None
    if not isinstance(values, dict) or len(values) < 2:
        return [item]
    return [ProposalItem(label=item.label, action=item.action, selected=item.selected,
                         detail=item.detail, args={**item.args, "values": {key: value}})
            for key, value in values.items()]
