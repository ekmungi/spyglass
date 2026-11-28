"""Which values of a proposal the reader may change before the press, and how a change is read.

Spyglass decides here, per action, which inputs are fields; the model has no say in it, and an
address is never a field. `fields_for` writes the fields of one item for the interface, `merged_args`
reads a change of them back into the action's inputs, and `added_args` reads a row the reader filled
in for a group that takes one (`add_template`). Nothing here runs an action: the inputs that come out
go through `run_action`, which checks them as it checks the same entry made by hand on the page.
"""

import re
from typing import Any

from spyglass_service.radar import areas
from spyglass_service.radar.actions.area_actions import MAX_NEW_DETAILS
from spyglass_service.radar.actions.profile_actions import MAX_STATEMENT
from spyglass_service.radar.actions.registry import ActionContext
from spyglass_service.radar.actions.settings_actions import GROUPS as SETTING_GROUPS
from spyglass_service.radar.actions.settings_actions import PROTECTED_VALUE
from spyglass_service.radar.agents.addresses import (
    MAX_ADDRESS,
    USERINFO,
    address_problem,
    host_of,
    shown_address,
)
from spyglass_service.radar.agents.protocol import holds_hidden
from spyglass_service.radar.profile import get_profile
from spyglass_service.radar.source_ties import GENERAL, KIND_LABELS

# The inputs of each action the reader may change, by the field's key. "for" stands for a source's
# `areas` and `general` together, and "value" for the one value of a setting.
EDIT_KEYS: dict[str, tuple[str, ...]] = {
    "profile_set_statement": ("statement",),
    "profile_add_section": ("label", "description", "details"),
    "profile_update_section": ("label", "description"),
    "sources_add_feed": ("name", "kind", "for"),
    "settings_set": ("value",),
}
# The most details one area row shows, chosen and further ones together. It is the most a new area
# can be given, so every detail that would be written is shown; only further ones are ever left out.
MAX_ROW_DETAILS = MAX_NEW_DETAILS
# The longest line to leave out the empty row takes (the profile's own limit for one line).
MAX_AVOID_LINE = 200
NOT_A_FIELD = "That value cannot be changed here, so this row was not written."
HIDDEN = "A changed value holds an invisible character, so this row was not written."
WRONG_FORM = "A changed value is not in the right form, so this row was not written."
NO_NAME = "Give the row a name first."
NO_ADDRESS = "Give the address of a site or feed first."
NO_SITE_NAMED = "That is not the address of a site: it names no site."
_TEXT_KEYS = frozenset({"statement", "label", "description", "name"})
# A line break or a tab the reader typed into a box. Every text here is stored as one paragraph, so
# a run of them is read as one space; left in, it would count as an invisible character.
_BREAKS = re.compile(r"[\r\n\t]+")


class EditRefused(ValueError):
    """A change or a filled-in row cannot be taken; the message is a plain sentence for the reader."""


def _one_paragraph(values: dict) -> dict:
    """`values` with the line breaks and tabs of each text read as one space; nothing else changes."""
    return {key: _BREAKS.sub(" ", value) if isinstance(value, str) else value
            for key, value in values.items()}


def _line(key: str, label: str, value: object, limit: int) -> dict:
    """A one-line text field."""
    return {"key": key, "label": label, "kind": "line", "value": value if isinstance(value, str) else "",
            "limit": limit}


def _area_options(ctx: ActionContext | None) -> list[dict]:
    """The reader's areas as choices (key and name), in the profile's order."""
    if ctx is None:
        return []
    with ctx.session() as session:
        sections = (get_profile(session) or {}).get("sections") or []
    return [{"value": s["key"], "label": s.get("label") or s["key"]} for s in sections if s.get("key")]


def _same(a: str, b: str) -> bool:
    """Whether two names are the same ignoring case and repeated space."""
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()


def _detail_chips(chosen: object, further: object) -> list[dict]:
    """The details of an area row: the chosen ones on, the further ones off, none twice."""
    chips: list[dict] = []
    for names, on in ((chosen, True), (further, False)):
        for name in names if isinstance(names, list) else []:
            if isinstance(name, str) and name.strip() and not any(_same(name, c["name"]) for c in chips):
                chips.append({"name": " ".join(name.split()), "on": on})
    return chips[:MAX_ROW_DETAILS]


def _area_fields(args: dict, options: dict | None, *, with_details: bool) -> list[dict]:
    """The fields of an area row; a changed area shows only the parts the change gives."""
    fields = []
    if with_details or "label" in args:
        fields.append(_line("label", "Name", args.get("label"), areas.MAX_NAME))
    if with_details or "description" in args:
        fields.append({**_line("description", "What you want to know", args.get("description"),
                               areas.MAX_DESCRIPTION), "kind": "note"})
    if with_details:
        fields.append({"key": "details", "label": "Details", "kind": "chips", "limit": areas.MAX_NAME,
                       "value": _detail_chips(args.get("details"), (options or {}).get("details"))})
    return fields


def _feed_fields(ctx: ActionContext | None, args: dict) -> list[dict]:
    """The fields of a source row: its name, who speaks in it and what it is read for."""
    keys = args.get("areas") if isinstance(args.get("areas"), list) else []
    general = args.get("general") is True or keys == [GENERAL]
    return [
        _line("name", "Name", args.get("name"), 200),
        {"key": "kind", "label": "Kind", "kind": "choice", "value": args.get("kind") or "",
         "options": [{"value": k, "label": word} for k, word in KIND_LABELS.items()]},
        {"key": "for", "label": "Read for", "kind": "areas", "options": _area_options(ctx),
         "value": {"areas": [] if general else [k for k in keys if isinstance(k, str)],
                   "general": general}},
    ]


def _setting_field(ctx: ActionContext | None, args: dict) -> list[dict]:
    """The one value of a setting, with the value it has now; nothing when there is not exactly one.

    Only a setting an assistant may change gets a row. Any other name, a key or a password among
    them, gets none, so its present value is never read, shown or stored with the proposal. A
    privacy switch gets none either: an assistant can only switch its protection on, so there is
    one value to offer and nothing for the reader to change in it.
    """
    values = args.get("values")
    if not isinstance(values, dict) or len(values) != 1:
        return []
    (name, value), = values.items()
    if name not in SETTING_GROUPS.get(str(args.get("group")), ()) or name in PROTECTED_VALUE:
        return []
    kind = "switch" if isinstance(value, bool) else "number" if isinstance(value, int | float) else "line"
    if kind == "line" and not isinstance(value, str):
        return []
    now = getattr(ctx.settings, name, None) if ctx is not None else None
    return [{"key": "value", "label": str(name), "kind": kind, "value": value,
             "was": now if isinstance(now, str | int | float | bool) else None}]


def fields_for(ctx: ActionContext | None, action: str, args: dict, options: dict | None = None) -> list[dict]:
    """The fields of one item, in the order the row shows them; empty for an item that stays a chip."""
    if action == "profile_set_statement":
        return [{"key": "statement", "label": "About you", "kind": "text",
                 "value": args.get("statement") or "", "limit": MAX_STATEMENT}]
    if action == "profile_add_section":
        return _area_fields(args, options, with_details=True)
    if action == "profile_update_section":
        return _area_fields(args, None, with_details=False)
    if action == "sources_add_feed":
        return _feed_fields(ctx, args)
    if action == "settings_set":
        return _setting_field(ctx, args)
    return []


def site_of(action: str, args: dict) -> str | None:
    """The address a source row names under its fields, whole, as a chip's label shows it; or None.

    The address cannot be changed in the row, so the reader must be able to read all of it: its
    host, its port when it is not the usual one, its path and anything after it.
    """
    url = args.get("url") if action == "sources_add_feed" else None
    return (shown_address([url], limit=None, full=True) or None) if isinstance(url, str) else None


def has_caption(action: str) -> bool:
    """Whether a row shows its label above its fields, because the fields alone do not say what it
    changes: a changed area's row holds the new words, not the name of the area they replace."""
    return action == "profile_update_section"


def _names(value: object) -> list[str]:
    """A list of names as the reader left it, or a refusal when it is not a list of texts."""
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise EditRefused(WRONG_FORM)
    return [v for v in value if v.strip()]


def _with_tie(args: dict, value: object) -> dict:
    """`args` with what a source is read for set from the "for" field: general, or its areas."""
    if not isinstance(value, dict) or not isinstance(value.get("general", False), bool):
        raise EditRefused(WRONG_FORM)
    keys = _names(value.get("areas", []))
    out = {k: v for k, v in args.items() if k not in ("areas", "general")}
    if value.get("general"):
        return {**out, "general": True}
    return {**out, "areas": keys} if keys else out


def _with_value(args: dict, value: object) -> dict:
    """`args` of a settings change with its one value replaced."""
    values = args.get("values")
    if (not isinstance(values, dict) or len(values) != 1
            or not isinstance(value, str | int | float | bool)):
        raise EditRefused(WRONG_FORM)
    return {**args, "values": {next(iter(values)): value}}


def merged_args(action: str, args: dict, edit: object) -> dict:
    """The inputs of an item with the reader's change of its fields; `args` itself is not changed.

    Raises EditRefused when the change names a value that is not a field of this action, holds an
    invisible character or is not in the form its field has.
    """
    if not isinstance(edit, dict):
        raise EditRefused(WRONG_FORM)
    allowed = set(EDIT_KEYS.get(action, ()))
    if action == "profile_update_section":  # only the parts the change already gives
        allowed &= set(args)
    if set(edit) - allowed:
        raise EditRefused(NOT_A_FIELD)
    edit = _one_paragraph(edit)
    if holds_hidden(edit):
        raise EditRefused(HIDDEN)
    out = dict(args)
    for key, value in edit.items():
        if key in _TEXT_KEYS:
            if not isinstance(value, str):
                raise EditRefused(WRONG_FORM)
            out[key] = value
        elif key == "details":
            out["details"] = _names(value)
        elif key == "kind":
            if value not in ("", None) and not (isinstance(value, str) and value in KIND_LABELS):
                raise EditRefused(WRONG_FORM)
            out = {k: v for k, v in out.items() if k != "kind"} if value in ("", None) else {**out, "kind": value}
        elif key == "for":
            out = _with_tie(out, value)
        else:
            out = _with_value(out, value)
    return out


def _shared_tie(items: list[dict]) -> dict | None:
    """What every source of a group is read for, as the fixed inputs of the reader's own row.

    All general gives general. Otherwise the areas every source of the group is tied to: a source
    may serve a second area as well, and the group is still the group of the area they share.
    None when the sources share nothing.
    """
    ties = [item.get("args") or {} for item in items]
    if all(tie.get("general") is True for tie in ties):
        return {"general": True}
    shared: list[str] | None = None
    for tie in ties:
        keys = [k for k in tie.get("areas") or [] if isinstance(k, str)] if isinstance(tie.get("areas"), list) else []
        shared = keys if shared is None else [k for k in shared if k in keys]
    return {"areas": shared} if shared else None


def add_template(items: list[dict]) -> dict | None:
    """The row of the reader's own that a group of stored items takes, or None when it takes none.

    A group of new areas takes an area, a group of lines to leave out takes a line, and a group of
    new sources takes a source by its address, read for what the group's sources share.
    """
    actions = {item.get("action") for item in items}
    if actions == {"profile_add_section"}:
        return {"kind": "area"}
    if actions == {"profile_add_avoid"}:
        return {"kind": "avoid"}
    if actions == {"sources_add_feed"}:
        fixed = _shared_tie(items)
        if fixed is not None:
            return {"kind": "feed", "fixed": fixed}
    return None


def add_view(template: dict | None) -> dict | None:
    """The empty row of a group as the interface receives it: its kind, its words and its fields."""
    kind = (template or {}).get("kind")
    if kind == "area":
        return {"kind": kind, "label": "Add an area of your own",
                "fields": [_line("label", "Name", "", areas.MAX_NAME),
                           {**_line("description", "What you want to know", "", areas.MAX_DESCRIPTION),
                            "kind": "note"}]}
    if kind == "avoid":
        return {"kind": kind, "label": "Add a line of your own",
                "fields": [_line("text", "Leave out", "", MAX_AVOID_LINE)]}
    if kind == "feed":
        return {"kind": kind, "label": "Add a source of your own",
                "fields": [_line("url", "Address of a site or feed", "", MAX_ADDRESS),
                           _line("name", "Name", "", 200)]}
    return None


def _text(values: dict, key: str) -> str:
    """One text of a filled-in row ("" when it was left empty); a value that is not text is refused."""
    value = values.get(key, "")
    if not isinstance(value, str):
        raise EditRefused(WRONG_FORM)
    return value.strip()


def added_args(template: dict, values: Any) -> tuple[str, dict]:
    """(action, inputs) of a row the reader filled in for a group with `template`.

    Raises EditRefused for a row without its name or address, for an unknown value, for an
    invisible character, and for an address that is not a public web address.
    """
    view = add_view(template)
    if view is None or not isinstance(values, dict) or set(values) - {f["key"] for f in view["fields"]}:
        raise EditRefused(NOT_A_FIELD)
    values = _one_paragraph(values)
    if holds_hidden(values):
        raise EditRefused(HIDDEN)
    if template["kind"] == "area":
        if not _text(values, "label"):
            raise EditRefused(NO_NAME)
        description = _text(values, "description")
        return "profile_add_section", {"label": _text(values, "label"),
                                       **({"description": description} if description else {})}
    if template["kind"] == "avoid":
        if not _text(values, "text"):
            raise EditRefused(NO_NAME)
        return "profile_add_avoid", {"text": _text(values, "text")}
    url, name = _text(values, "url"), _text(values, "name")
    if not url:
        raise EditRefused(NO_ADDRESS)
    if host_of(url) is None:  # no host, a host without a dot, or a space in it: not an address
        raise EditRefused(NO_SITE_NAMED)
    if "://" not in url:
        url = f"https://{url}"
    problem = address_problem(url)
    if problem:
        raise EditRefused(USERINFO if problem == USERINFO else f"The address was not added: {problem}.")
    return "sources_add_feed", {"url": url, **dict(template.get("fixed") or {}),
                                **({"name": name} if name else {})}
