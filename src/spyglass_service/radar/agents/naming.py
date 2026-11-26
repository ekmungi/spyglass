"""Whether the reader named the thing a direct write acts on, and the other checks of the outside-text rules.

"Named" means written in the reader's own messages of this conversation: the host of an address as a
whole token (`addresses.hosts_named`), or a name whose whole words appear, in order and without
regard to case, as a run of whole words in ONE of the reader's messages. A name shorter than three
characters never counts. An id is looked up first, so the check is made against the name of the
feed, watched name or subject the id points at. A removal never counts as named here: after
outside text it always goes through a proposal.
"""

import re
from typing import Any

from sqlmodel import Session

from spyglass_service.models import Feed
from spyglass_service.radar import tracks
from spyglass_service.radar.actions.registry import ActionContext
from spyglass_service.radar.agents.addresses import addresses_in, host_allowed, host_of
from spyglass_service.radar.agents.definitions import BUILTIN_NAMES
from spyglass_service.radar.agents.protocol import ActionCall
from spyglass_service.radar.models import WatchEntity
from spyglass_service.radar.profile import get_profile

# Actions that delete something; any action whose name holds one of the words below counts too, so a
# new removal is treated as one without being listed.
REMOVALS = frozenset({"sources_remove_feed", "sources_remove_builtin", "watch_remove",
                      "watch_unfollow_subject", "profile_remove_section", "profile_remove_topic",
                      "profile_remove_avoid"})
_REMOVAL_WORDS = ("remove", "delete", "unfollow", "clear", "forget", "purge")
# A word, for comparing names with the reader's messages; and the shortest name that can count.
_WORD = re.compile(r"\w+")
MIN_NAME_CHARS = 3


def is_removal(name: str) -> bool:
    """Whether an action deletes something."""
    return name in REMOVALS or any(word in name for word in _REMOVAL_WORDS)


def words(text: object) -> tuple[str, ...]:
    """The words of a text, in lower case."""
    return tuple(w.casefold() for w in _WORD.findall(str(text or "")))


def said_words(messages: list[str]) -> tuple[tuple[str, ...], ...]:
    """The reader's messages as lists of words, one list per message."""
    return tuple(words(m) for m in messages)


def said_has(said: tuple[tuple[str, ...], ...], text: object) -> bool:
    """Whether the name `text` appears as a run of whole words in one of the reader's messages."""
    if not isinstance(text, str | int) or isinstance(text, bool):
        return False
    raw = str(text).strip()
    name = words(raw)
    if len(raw) < MIN_NAME_CHARS or not name:
        return False
    size = len(name)
    return any(message[i:i + size] == name for message in said
               for i in range(len(message) - size + 1))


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


def _feed_named(ctx: ActionContext, args: dict, said: tuple[tuple[str, ...], ...],
                hosts: frozenset[str]) -> bool:
    """Whether the reader named the feed an id points at, by its name or its site."""
    feed = feed_by_id(ctx, args.get("id"))
    if feed is None:
        return False
    return said_has(said, feed.name) or host_of(feed.feed_url) in hosts


def target_named(ctx: ActionContext, call: ActionCall, said: tuple[tuple[str, ...], ...],
                 hosts: frozenset[str]) -> bool:
    """Whether the reader named what a Sources or Watch write acts on (never true for a removal).

    Every address in the inputs must be on a host the reader named; then the action's own thing:
    the built-in source's name, the feed's name or site, the watched name or subject (looked up by
    id), or the new name or label itself. A write this table does not know is never named.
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
    if name == "sources_set_feed_enabled":
        return _feed_named(ctx, args, said, hosts)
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
    return False


# The free-text inputs that can carry the reader's data out (a name or a query is searched in the
# news; a note goes with a link). After outside text, a direct write needs each of them, when given,
# to be the reader's own words.
FREE_TEXT = ("name", "label", "query", "aliases", "note", "topic")


def free_text_named(call: ActionCall, said: tuple[tuple[str, ...], ...]) -> bool:
    """Whether every free-text input of a call is absent or a run of whole words the reader wrote."""
    for key in FREE_TEXT:
        value = call.args.get(key)
        values = value if isinstance(value, list) else [value]
        for one in values:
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
                      "watch_set_paused", "watch_move", "watch_remove", "watch_unfollow_subject",
                      "profile_update_section", "profile_remove_section"})


def target_identity(ctx: ActionContext, action: str, args: dict) -> str | None:
    """What a targeted action's number or key points at now, as one text; None when it points nowhere."""
    if action in ("sources_set_feed_enabled", "sources_rename_feed", "sources_remove_feed"):
        feed = feed_by_id(ctx, args.get("id"))
        return f"feed {feed.feed_url}" if feed is not None else None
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
    if action in ("profile_update_section", "profile_remove_section"):
        found = section_label(ctx, args.get("key"))
        return f"section {args.get('key')} {found}" if found else None
    return None


def profile_text_named(ctx: ActionContext, call: ActionCall,
                       said: tuple[tuple[str, ...], ...]) -> bool:
    """Whether every text a Profile write stores (or the thing it removes) is in the reader's words.

    The text about the reader that the agent drafts is not, so it goes through a proposal.
    """
    name, args = call.name, call.args
    if name == "profile_set_statement":
        return said_has(said, args.get("statement"))
    if name == "profile_add_section":
        description = args.get("description") or ""
        return said_has(said, args.get("label")) and (not description or said_has(said, description))
    if name == "profile_update_section":
        stored = [v for v in (args.get("label"), args.get("description")) if v]
        return bool(stored) and all(said_has(said, v) for v in stored)
    if name == "profile_remove_section":
        return said_has(said, section_label(ctx, args.get("key")))
    if name in ("profile_add_topic", "profile_move_topic", "profile_remove_topic"):
        return said_has(said, args.get("name"))
    if name in ("profile_add_avoid", "profile_remove_avoid"):
        return said_has(said, args.get("text"))
    return False


def description_has_outside(read: str, result: Any) -> bool:
    """Whether the result of a page read holds any name that came from outside Spyglass.

    The feed list does when it holds a feed; the watch list when it holds a name or a subject. Any
    other read that can return outside text does when its result holds any text at all.
    """
    if not isinstance(result, dict):
        return bool(result)
    if read == "sources_list":
        return bool(result.get("feeds"))
    if read == "watch_list":
        return any(result.get(k) for k in ("names", "suggested", "subjects"))
    return _holds_text(result, 0)


def _holds_text(value: Any, depth: int) -> bool:
    """Whether a value holds a non-empty text anywhere (keys aside)."""
    if depth > 8:
        return True
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, dict):
        return any(_holds_text(v, depth + 1) for v in value.values())
    if isinstance(value, list | tuple):
        return any(_holds_text(v, depth + 1) for v in value)
    return False
