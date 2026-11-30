"""What a source is for and who speaks in it: its areas (or general) and its kind.

Both live on the `Feed` row (`areas`, `source_kind`), which covers feeds and the two built-in
entries alike. The tie changes nothing in the judging: every story is judged against all areas.
It is used for the Following page, for counts and for proposals.

Stored `areas`: a JSON list of area keys; `["*"]` is general; an empty list or null is not yet
assigned, except that a built-in entry with null counts as general (an entry that lost its last
area is stored as an empty list, so it never becomes general by accident).

Every function raises `FollowingError` (a plain sentence) and writes nothing when it refuses.
"""

import json
from datetime import UTC, datetime

from sqlmodel import Session, select

from spyglass_service.models import Feed
from spyglass_service.radar.following_errors import (  # noqa: F401 -- re-exported for callers
    AreaNotFound,
    FollowingError,
    SourceNotFound,
)
from spyglass_service.radar.models import RadarDoc
from spyglass_service.radar.profile import PROFILE_WRITE_LOCK, load_profile, section_keys
from spyglass_service.radar.profile_defaults import PROFILE_KEY

GENERAL = "*"
# Who is speaking, with the word the page shows for each.
KIND_LABELS = {"authorities": "Authorities", "organisations": "Organisations",
               "research": "Research", "news": "News", "voices": "Voices"}
SOURCE_KINDS = tuple(KIND_LABELS)
# The most areas one source can be tied to (the profile holds at most 20 areas).
MAX_AREA_KEYS = 20
# The longest search Hacker News's entry runs besides its front page, in characters.
MAX_SEARCH_WORDS = 200


def read_areas(raw: str | None, *, builtin: bool) -> tuple[list[str], bool]:
    """Read a stored `areas` value as (area keys, general).

    Null means general for a built-in entry and not yet assigned for a feed; an empty list or
    unreadable text means not yet assigned for both.
    """
    if raw is None:
        return [], builtin
    try:
        value = json.loads(raw) if raw.strip() else []
    except ValueError:
        return [], False
    keys = [k for k in value if isinstance(k, str)] if isinstance(value, list) else []
    if GENERAL in keys:
        return [], True
    return keys, False


def _known_keys(session: Session) -> list[str]:
    """The keys of the areas that exist now (the stored profile row is read again, not taken from the session)."""
    row = session.get(RadarDoc, PROFILE_KEY)
    if row is not None:
        session.refresh(row)
    return section_keys(load_profile(session))


def validate_assignment(session: Session, *, areas: list[str] | None,
                        general: bool | None) -> str | None:
    """The `areas` text to store for a request, or None when it asks for no change.

    `general=True` gives `["*"]`; `areas` gives the list (repeats dropped, order kept, every key
    an existing area); `general=False` alone gives an empty list (not yet assigned).

    Raises:
        FollowingError: When both are given, or a key is not an area.
    """
    if areas is not None and general:
        raise FollowingError("Give either a list of areas or general, not both.")
    if general:
        return json.dumps([GENERAL])
    if areas is None:
        return json.dumps([]) if general is False else None
    if len(areas) > MAX_AREA_KEYS:
        raise FollowingError(f"A source can be tied to at most {MAX_AREA_KEYS} areas.")
    known = _known_keys(session)
    for key in areas:
        if key not in known:
            shown = ", ".join(known) or "none yet"
            raise FollowingError(f"There is no area with the key {str(key)[:40]}. The areas are: {shown}.")
    return json.dumps(list(dict.fromkeys(areas)), separators=(",", ":"))


def validate_kind(kind: str | None) -> str | None:
    """`kind` when it is one of the five kinds or None; otherwise a refusal with the five words."""
    if kind is not None and kind not in SOURCE_KINDS:
        raise FollowingError(f"A kind is one of: {', '.join(SOURCE_KINDS)}.")
    return kind


def _source(session: Session, feed_id: int) -> Feed:
    """The source with this id, or SourceNotFound."""
    feed = session.get(Feed, feed_id)
    if feed is None:
        raise SourceNotFound("That source does not exist.")
    return feed


def set_source_areas(session: Session, feed_id: int, *, areas: list[str] | None = None,
                     general: bool | None = None) -> Feed:
    """Tie a source to areas, make it general, or (with `general=False` or an empty list) unassign it.

    Commits and returns the changed row. With neither argument nothing changes.
    """
    with PROFILE_WRITE_LOCK:  # the keys are checked against the profile and written before it can change
        stored = validate_assignment(session, areas=areas, general=general)
        feed = _source(session, feed_id)
        if stored is not None:
            feed.areas = stored
            feed.updated_at = datetime.now(UTC)
            session.add(feed)
            session.commit()
            session.refresh(feed)
        return feed


def set_source_kind(session: Session, feed_id: int, kind: str | None) -> Feed:
    """Set who speaks in a source (one of the five kinds) or clear it with None; commits."""
    validate_kind(kind)
    feed = _source(session, feed_id)
    feed.source_kind = kind
    feed.updated_at = datetime.now(UTC)
    session.add(feed)
    session.commit()
    session.refresh(feed)
    return feed


def _checked_search_words(feed: Feed, words: str | None) -> str | None:
    """Hacker News's search words, trimmed; a refusal for any other source or for words too long."""
    if words is None:
        return None
    if feed.kind != "hacker_news":
        raise FollowingError("Only Hacker News has search words.")
    trimmed = " ".join(words.split())
    if len(trimmed) > MAX_SEARCH_WORDS:
        raise FollowingError(f"Search words are at most {MAX_SEARCH_WORDS} characters.")
    return trimmed


def update_source(session: Session, feed_id: int, *, areas: list[str] | None = None,
                  general: bool | None = None, kind: str | None = None, kind_given: bool = False,
                  search_words: str | None = None) -> Feed:
    """Change a source's areas, kind and/or search words in one commit; everything is checked before
    anything is written.

    `kind_given` says whether `kind` was part of the request (None then clears the kind). Search
    words belong to Hacker News only: they are its setting, so changing them keeps it a built-in.

    Raises:
        FollowingError: When nothing is asked for, or a key, kind or search words are wrong (nothing
            is changed).
        SourceNotFound: When there is no such source.
    """
    if areas is None and general is None and not kind_given and search_words is None:
        raise FollowingError("Give at least one of areas, general, kind or search words.")
    with PROFILE_WRITE_LOCK:  # the keys are checked against the profile and written before it can change
        stored = validate_assignment(session, areas=areas, general=general)
        if kind_given:
            validate_kind(kind)
        feed = _source(session, feed_id)
        words = _checked_search_words(feed, search_words)
        if stored is not None:
            feed.areas = stored
        if kind_given:
            feed.source_kind = kind
        if words is not None:
            feed.search_text = words
        feed.updated_at = datetime.now(UTC)
        session.add(feed)
        session.commit()
        session.refresh(feed)
        return feed


def assign_after_fetch(session: Session, feed_id: int, *, areas: list[str] | None = None,
                       general: bool | None = None, kind: str | None = None) -> Feed:
    """Give a feed that was just added (or was already there) what the caller asked for, as of now.

    The request was checked before the feed was fetched; an area may have been removed during the
    fetch, so the keys are checked again under the profile lock and a key that no longer exists is
    dropped instead of refusing a feed that is already stored (a feed left with no key is not yet
    assigned). Commits and returns the stored row.
    """
    validate_kind(kind)
    with PROFILE_WRITE_LOCK:
        known = _known_keys(session)
        feed = _source(session, feed_id)
        if general:
            feed.areas = json.dumps([GENERAL])
        elif areas is not None:
            feed.areas = json.dumps([k for k in dict.fromkeys(areas) if k in known], separators=(",", ":"))
        elif general is False:
            feed.areas = json.dumps([])
        if kind is not None:
            feed.source_kind = kind
        feed.updated_at = datetime.now(UTC)
        session.add(feed)
        session.commit()
        session.refresh(feed)
        return feed


def count_sources_tied_to(session: Session, key: str) -> int:
    """How many sources are tied to the area `key` (general sources are not)."""
    return sum(1 for feed in session.exec(select(Feed).where(Feed.areas.isnot(None))).all()  # type: ignore[union-attr]
               if key in read_areas(feed.areas, builtin=False)[0])
