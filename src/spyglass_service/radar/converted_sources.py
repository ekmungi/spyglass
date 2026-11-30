"""Built-in sources the reader turned into ordinary ones by giving them a new address.

A built-in's stories are counted by the name its reader stores them under (`Item.source`), an
ordinary source's by its address (`Item.feed_url`). After a conversion the old stories stay in
Spyglass but stop counting under the row. A feed or page of the same service may list articles the
built-in already stored; `drop_builtin_repeats` keeps those from being stored a second time.
"""

from sqlmodel import Session, func, select

from spyglass_service.collectors.base import CollectedItem
from spyglass_service.feed_registry import BUILTIN_ITEM_SOURCE, BUILTIN_SOURCES
from spyglass_service.models import Feed, Item

# SQLite's limit on bound values is far above this; the stored addresses are looked up in chunks.
_CHUNK = 500


def builtin_story_total(session: Session, feed: Feed) -> int:
    """Every story a built-in's reader has stored, over all time (0 for any other source)."""
    collector = BUILTIN_ITEM_SOURCE.get(feed.kind) if feed.kind in BUILTIN_SOURCES else None
    if collector is None:
        return 0
    return int(session.exec(select(func.count(Item.id)).where(Item.source == collector)).one())


def _stored_urls(session: Session, collector: str, urls: set[str]) -> set[str]:
    """The addresses among `urls` that `collector` already stored a story under."""
    wanted, found = sorted(urls), set()
    for start in range(0, len(wanted), _CHUNK):
        chunk = wanted[start:start + _CHUNK]
        found.update(session.exec(select(Item.url).where(Item.source == collector,
                                                         Item.url.in_(chunk))).all())  # type: ignore[attr-defined]
    return found


def drop_builtin_repeats(session: Session, items: list[CollectedItem],
                         feeds_by_url: dict[str, Feed]) -> list[CollectedItem]:
    """Drop incoming stories of a converted source whose article address its built-in already stored.

    Args:
        session: Active database session.
        items: The stories a collector is about to store.
        feeds_by_url: The sources by their address; only rows with `converted_from` matter.

    Returns:
        The stories to store, in their order.
    """
    collector_of = {url: BUILTIN_ITEM_SOURCE[feed.converted_from] for url, feed in feeds_by_url.items()
                    if feed.converted_from in BUILTIN_ITEM_SOURCE}
    wanted: dict[str, set[str]] = {}
    for item in items:
        if item.feed_url in collector_of:
            wanted.setdefault(collector_of[item.feed_url], set()).add(item.url)
    if not wanted:
        return items
    stored = {collector: _stored_urls(session, collector, urls) for collector, urls in wanted.items()}
    return [item for item in items
            if item.feed_url not in collector_of or item.url not in stored[collector_of[item.feed_url]]]


def converted_by_url(session: Session) -> dict[str, Feed]:
    """The converted sources by their address (what a collector passes to `drop_builtin_repeats`)."""
    rows = session.exec(select(Feed).where(Feed.converted_from.is_not(None))).all()  # type: ignore[union-attr]
    return {row.feed_url: row for row in rows}
