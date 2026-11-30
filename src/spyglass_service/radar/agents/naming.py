"""Whether the reader named the thing a direct write acts on, and the other checks of the outside-text rules.

"Named" means written in the reader's own messages of this conversation: the host of an address as a
whole token (`addresses.hosts_named`), or a value that appears WHOLE in ONE of the reader's messages,
punctuation and symbols included, with a word boundary on both sides. Both are compared after the
same normalising (NFKC, lower case, runs of white space as one space). A value with fewer than
three letters or digits never counts. An id is looked up first, so the check is made against the
name of the feed, watched name or subject the id points at. A removal never counts as named here:
after outside text it always goes through a proposal. A number counts when the same number is
written in one of the reader's messages. When a value counts, the reader's own spelling of it is what
is stored (`spelled_args`).
"""

import re
import unicodedata
from dataclasses import dataclass

from sqlmodel import Session

from spyglass_service.feed_registry import BUILTIN_SOURCES
from spyglass_service.models import Feed
from spyglass_service.radar import areas, tracks
from spyglass_service.radar.actions.registry import ActionContext
from spyglass_service.radar.actions.settings_actions import lowers_retention
from spyglass_service.radar.agents.addresses import addresses_in, host_allowed, host_of
from spyglass_service.radar.agents.definitions import BUILTIN_NAMES
from spyglass_service.radar.agents.protocol import ActionCall
from spyglass_service.radar.following_errors import FollowingError
from spyglass_service.radar.models import WatchEntity
from spyglass_service.radar.profile import get_profile
from spyglass_service.radar.source_ties import read_areas

# Actions that delete something; any action whose name holds one of the words below counts too, so a
# new removal is treated as one without being listed.
REMOVALS = frozenset({"sources_remove_feed", "sources_remove_builtin", "watch_remove",
                      "watch_unfollow_subject", "profile_remove_section", "profile_remove_detail",
                      "profile_remove_topic", "profile_remove_avoid"})
_REMOVAL_WORDS = ("remove", "delete", "unfollow", "clear", "forget", "purge")
# The fewest letters and digits a value must hold to count as the reader's words.
MIN_NAME_CHARS = 3


def is_removal(name: str) -> bool:
    """Whether an action deletes something, by its name."""
    return name in REMOVALS or any(word in name for word in _REMOVAL_WORDS)


def stored_tie(ctx: ActionContext, feed_id: object) -> tuple[list[str], bool] | None:
    """(area keys, general) a source has now, or None when there is no such source."""
    feed = feed_by_id(ctx, feed_id)
    if feed is None:
        return None
    return read_areas(feed.areas, builtin=feed.kind in BUILTIN_SOURCES)


@dataclass(frozen=True)
class TieChange:
    """What a change of what a source is for does: the tie it has now and what it loses.

    `known` is False when the source's present tie could not be read (no context, or no such
    source); such a change counts as taking something away, so it fails closed.
    """

    known: bool
    keys: tuple[str, ...]
    general: bool
    makes_general: bool
    areas: tuple[str, ...] | None

    @property
    def dropped(self) -> list[str]:
        """The areas the source loses."""
        if self.makes_general:
            return list(self.keys)
        return [k for k in self.keys if self.areas is None or k not in self.areas]

    @property
    def untying(self) -> bool:
        """Whether the change takes an area or general away from the source (a removal)."""
        if not self.known:
            return True
        if self.makes_general:
            return bool(self.keys)  # the reader's ties to specific areas would be replaced
        return self.general or bool(self.dropped)


def tie_change(ctx: ActionContext | None, args: dict) -> TieChange:
    """What a `sources_set_areas` call does to the source: the one definition the rules, the
    proposals and the chips use."""
    now = stored_tie(ctx, args.get("id")) if ctx is not None else None
    keys, general = now if now is not None else ([], False)
    areas = args.get("areas")
    return TieChange(known=now is not None, keys=tuple(keys), general=general,
                     makes_general=args.get("general") is True,
                     areas=tuple(areas) if isinstance(areas, list) else None)


def untying(ctx: ActionContext | None, args: dict) -> bool:
    """Whether a change of what a source is for takes an area, or general, away from it.

    Adding areas to a source takes nothing away, and neither does making a source general that has
    no area; making a source with areas general replaces them, so it takes them away.
    """
    return tie_change(ctx, args).untying


# The writes that replace a text the reader stored, with the inputs that hold it: setting one of
# them to empty erases the reader's text, so it is a removal.
CLEARABLE: dict[str, tuple[str, ...]] = {"profile_update_section": ("label", "description"),
                                         "profile_set_statement": ("statement",),
                                         "sources_rename_feed": ("name",)}


def clears_text(name: str, args: dict) -> bool:
    """Whether a call sets a text the reader stored to empty."""
    return any(isinstance(args.get(f), str) and not args[f].strip() for f in CLEARABLE.get(name, ()))


def removes(ctx: ActionContext | None, name: str, args: dict) -> bool:
    """Whether a call deletes something: a removal by name; emptying a text the reader stored;
    taking an area or general away from a source, or clearing its kind; or a settings change that
    lowers the retention so that stored text is deleted sooner (without a context, any retention
    counts)."""
    if is_removal(name):
        return True
    if isinstance(args, dict) and clears_text(name, args):
        return True
    if name == "sources_set_areas" and isinstance(args, dict):
        return untying(ctx, args)
    if name == "sources_set_kind" and isinstance(args, dict):
        return args.get("kind") is None
    values = args.get("values") if name == "settings_set" and isinstance(args, dict) else None
    return isinstance(values, dict) and lowers_retention(
        ctx.settings if ctx is not None else None, values)


def normal_text(text: object) -> str:
    """Text in the form values and messages are compared in: NFKC, lower case, single spaces."""
    return " ".join(unicodedata.normalize("NFKC", str(text if text is not None else "")).casefold()
                    .split())


def said_texts(messages: list[str]) -> tuple[str, ...]:
    """The reader's messages in normal form, one text per message."""
    return tuple(normal_text(m) for m in messages)


def _whole_in(value: str, message: str) -> bool:
    """Whether `value` appears in `message` with no letter or digit right before or after it."""
    start = message.find(value)
    while start >= 0:
        end = start + len(value)
        before = message[start - 1] if start else " "
        after = message[end] if end < len(message) else " "
        if not before.isalnum() and not after.isalnum():
            return True
        start = message.find(value, start + 1)
    return False


def said_has(said: tuple[str, ...], text: object) -> bool:
    """Whether the whole value `text` appears in one of the reader's messages (see the module text)."""
    if not isinstance(text, str | int) or isinstance(text, bool):
        return False
    value = normal_text(text)
    if sum(ch.isalnum() for ch in value) < MIN_NAME_CHARS:
        return False
    return any(_whole_in(value, message) for message in said)


_NUMBER = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)?(?![\w])")


def number_said(said: tuple[str, ...], value: object) -> bool:
    """Whether the number `value` is written as a whole number in one of the reader's messages."""
    if not isinstance(value, int | float) or isinstance(value, bool):
        return False
    for message in said:
        for token in _NUMBER.findall(message):
            try:
                if float(token.replace(",", ".")) == float(value):
                    return True
            except ValueError:
                continue
    return False


def settings_named(args: dict, said: tuple[str, ...]) -> bool:
    """Whether every value of a settings change is the reader's own: a number or a text they wrote.

    A switch counts too: an action can only switch a privacy protection on, which carries nothing.
    A list counts when it is not empty and the reader wrote every entry of it.
    """
    values = args.get("values")
    if not isinstance(values, dict) or not values:
        return False
    for value in values.values():
        if isinstance(value, bool):
            continue
        if isinstance(value, list):
            if not value or not all(_entry_said(entry, said) for entry in value):
                return False
        elif isinstance(value, int | float):
            if not number_said(said, value):
                return False
        elif not (isinstance(value, str) and (value == "" or said_has(said, value))):
            return False
    return True


def _entry_said(entry: object, said: tuple[str, ...]) -> bool:
    """Whether one entry of a list value is a number or a text the reader wrote."""
    if isinstance(entry, bool):
        return False
    if isinstance(entry, int | float):
        return number_said(said, entry)
    return isinstance(entry, str) and said_has(said, entry)


def feed_by_id(ctx: ActionContext, feed_id: object) -> Feed | None:
    """The feed with that id, or None."""
    if not isinstance(feed_id, int) or isinstance(feed_id, bool):
        return None
    with Session(ctx.engine) as session:
        return session.get(Feed, feed_id)


def watch_label(ctx: ActionContext, target: object, item_id: object) -> str | None:
    """The name of a watched name, or the label of a followed subject, by its id."""
    if not isinstance(item_id, int) or isinstance(item_id, bool):
        return None
    if target == "subject":
        return next((t.get("label") for t in tracks.list_tracks(ctx.engine) if t.get("id") == item_id),
                    None)
    with Session(ctx.engine) as session:
        entity = session.get(WatchEntity, item_id)
        return entity.name if entity is not None else None


def _feed_named(ctx: ActionContext, args: dict, said: tuple[str, ...],
                hosts: frozenset[str]) -> bool:
    """Whether the reader named the feed an id points at, by its name or its site."""
    feed = feed_by_id(ctx, args.get("id"))
    if feed is None:
        return False
    return said_has(said, feed.name) or host_of(feed.feed_url) in hosts


def _area_named(ctx: ActionContext, args: dict, said: tuple[str, ...]) -> bool:
    """Whether the reader named the area a key points at, by its name or its key."""
    label = section_label(ctx, args.get("key"))
    return label is not None and (said_has(said, label) or said_has(said, args.get("key")))


def target_named(ctx: ActionContext, call: ActionCall, said: tuple[str, ...],
                 hosts: frozenset[str]) -> bool:
    """Whether the reader named what a write of the Following page acts on (never true for a removal).

    Every address in the inputs must be on a host the reader named; then the action's own thing:
    the built-in source's name, the feed's name or site, the area's name or key, the watched name
    or subject (looked up by id), or the new name or label itself. A write this table does not know
    is never named.
    """
    name, args = call.name, call.args
    if is_removal(name):
        return False
    found = addresses_in(args)
    if found and not all(host_allowed(a, hosts) for a in found):
        return False
    if name in ("sources_add_feed", "sources_send_link"):
        return bool(found)
    if name == "sources_add_builtin":
        return any(said_has(said, n) for n in BUILTIN_NAMES.get(str(args.get("kind", "")), ()))
    if name in ("sources_set_feed_enabled", "sources_set_areas", "sources_set_kind"):
        return _feed_named(ctx, args, said, hosts)
    if name == "sources_change_address":
        return False  # always a proposal: the reader confirms a new address on the row
    if name == "profile_add_section":
        return said_has(said, args.get("label"))
    if name in ("profile_update_section", "profile_move_section"):
        return _area_named(ctx, args, said)
    if name == "profile_add_detail":
        return _area_named(ctx, args, said) and said_has(said, args.get("name"))
    if name == "sources_rename_feed":
        return _feed_named(ctx, args, said, hosts) and said_has(said, args.get("name"))
    if name == "watch_add_name":
        return said_has(said, args.get("name"))
    if name == "watch_follow_subject":
        return said_has(said, args.get("label"))
    if name in ("watch_set_paused", "watch_move"):
        return said_has(said, watch_label(ctx, args.get("target", "name"), args.get("id")))
    if name == "watch_propose_names":
        return said_has(said, args.get("topic"))
    if name == "settings_set":
        return settings_named(args, said)
    return False


# The inputs of a write that are not free text: numbers, switches, a choice from a fixed list (an
# area's key in `areas` is checked against the areas that exist), and addresses (which have their
# own rule). Every other text input of a write is free text.
NOT_FREE_TEXT = frozenset({"id", "enabled", "paused", "deep", "target", "kind", "url", "website", "address",
                           "group", "areas", "general", "position"})
# The actions whose `key` points at an area that exists (the action refuses any other), so the key
# is a choice from a fixed list there; adding an area takes a new key, which stays free text.
AREA_KEYED = frozenset({"profile_update_section", "profile_move_section", "profile_remove_section",
                        "profile_add_detail", "profile_remove_detail"})


# The texts each area write stores. They are written directly only when each is the reader's own
# words as a whole value in one message, at every level (the rule the Profile assistant applied to
# sections and topics before they moved to the Following page); anything drafted is a proposal.
AREA_TEXTS: dict[str, tuple[str, ...]] = {"profile_add_section": ("label", "description"),
                                          "profile_update_section": ("label", "description"),
                                          "profile_add_detail": ("name",)}


def area_text_named(call: ActionCall, said: tuple[str, ...]) -> bool:
    """Whether every text an area write stores is the reader's own words (True for other actions)."""
    fields = AREA_TEXTS.get(call.name)
    if fields is None:
        return True
    return all(said_has(said, call.args.get(f)) for f in fields if call.args.get(f))


def free_text_named(call: ActionCall, said: tuple[str, ...]) -> bool:
    """Whether every free-text input of a write is absent or appears whole in a reader's message."""
    for key, value in call.args.items():
        if key in NOT_FREE_TEXT or isinstance(value, bool | int | float | dict):
            continue
        if key == "key" and call.name in AREA_KEYED:
            continue
        for one in (value if isinstance(value, list) else [value]):
            if one is None or (isinstance(one, str) and not one.strip()):
                continue
            if not said_has(said, one):
                return False
    return True


def section_label(ctx: ActionContext, key: object) -> str | None:
    """The label of the profile section with that key."""
    with Session(ctx.engine) as session:
        profile = get_profile(session) or {}
    return next((s.get("label") for s in profile.get("sections") or [] if s.get("key") == key), None)


# The actions whose input points at a stored thing by its number or key, which could later be
# given to something else; a proposal item keeps what it pointed at when it was offered.
TARGETED = frozenset({"sources_set_feed_enabled", "sources_rename_feed", "sources_remove_feed",
                      "sources_set_areas", "sources_set_kind", "sources_change_address",
                      "watch_set_paused", "watch_move", "watch_remove", "watch_unfollow_subject",
                      *AREA_KEYED})
_FEED_TARGETED = ("sources_set_feed_enabled", "sources_rename_feed", "sources_remove_feed",
                  "sources_set_areas", "sources_set_kind", "sources_change_address")
# The chips whose label Spyglass writes from a stored name that can come from outside (a feed's
# title, a watched name): writing one brings outside text into the conversation, so it raises the
# conversation's level as if the model had read the name itself.
STORED_NAME_LABELS = frozenset({*_FEED_TARGETED, "watch_set_paused", "watch_move", "watch_remove",
                                "watch_unfollow_subject"})


def area_impact(ctx: ActionContext, key: object) -> dict | None:
    """What removing an area would take with it now ({"details": n, "sources": m}), or None."""
    if not isinstance(key, str):
        return None
    with Session(ctx.engine) as session:
        try:
            return areas.area_impact(session, key)
        except FollowingError:
            return None


def target_identity(ctx: ActionContext, action: str, args: dict) -> str | None:
    """What a targeted action's number or key points at now, as one text; None when it points nowhere.

    For an area's removal it also holds how many details and tied sources go with it, so applying
    the chip is refused when that changed after the chip said it.
    """
    if action in _FEED_TARGETED:
        feed = feed_by_id(ctx, args.get("id"))
        if feed is None:
            return None
        if action in ("sources_set_areas", "sources_set_kind"):
            # What the source is for and its kind as the chip saw them: a chip that adds an area
            # must not drop one the reader set in the meantime.
            return f"feed {feed.feed_url} areas {feed.areas} kind {feed.source_kind}"
        return f"feed {feed.feed_url}"
    if action in ("watch_set_paused", "watch_move"):
        target = args.get("target", "name")
        found = watch_label(ctx, target, args.get("id"))
        return f"{target} {found}" if found else None
    if action == "watch_remove":
        found = watch_label(ctx, "name", args.get("id"))
        return f"name {found}" if found else None
    if action == "watch_unfollow_subject":
        found = watch_label(ctx, "subject", args.get("id"))
        return f"subject {found}" if found else None
    if action in AREA_KEYED:
        found = section_label(ctx, args.get("key"))
        if not found:
            return None
        identity = f"section {args.get('key')} {found}"
        if action == "profile_remove_section":
            impact = area_impact(ctx, args.get("key")) or {}
            identity += f" with {impact.get('details')} details and {impact.get('sources')} sources"
        return identity
    return None


def profile_text_named(ctx: ActionContext, call: ActionCall, said: tuple[str, ...]) -> bool:
    """Whether every text a Profile write stores (or the thing it removes) is in the reader's words.

    The text about the reader that the agent drafts is not, so it goes through a proposal. The
    Profile agent writes only that text and the lines to leave out; any other write is never named.
    """
    name, args = call.name, call.args
    if name == "profile_set_statement":
        return said_has(said, args.get("statement"))
    if name in ("profile_add_avoid", "profile_remove_avoid"):
        return said_has(said, args.get("text"))
    return False
