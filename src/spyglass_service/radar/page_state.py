"""What a page source remembers between collections: its pattern and the addresses it has met.

One stored document per page source, named after the source's number. It holds the pattern (how
many parts follow the page's address in an article's address), the seen list (every article
address the source has met, whether or not it became a story), how many collections in a row
found no article, and whether the first collection has run.
"""

from dataclasses import dataclass

from sqlmodel import Session

from spyglass_service.radar.models import RadarDoc, dumps, loads, utcnow

# The stored document of the page source with the number N is named KEY_PREFIX + N.
KEY_PREFIX = "page_source:"
# The seen list keeps this many addresses, the newest last. A listing page shows far fewer, and
# an address that falls off the list is still kept out by the stored stories themselves.
SEEN_LIMIT = 5000


@dataclass(frozen=True)
class PageState:
    """The remembered state of one page source."""

    depth: int
    seen: tuple[str, ...] = ()
    empty_runs: int = 0
    first_done: bool = False


def state_key(feed_id: int) -> str:
    """The name of the stored document of one page source."""
    return f"{KEY_PREFIX}{feed_id}"


def load_state(session: Session, feed_id: int) -> PageState | None:
    """The stored state of a page source, or None when there is none or it cannot be read."""
    row = session.get(RadarDoc, state_key(feed_id))
    doc = loads(row.body, None) if row else None
    if not isinstance(doc, dict):
        return None
    depth, seen, empty = doc.get("depth"), doc.get("seen"), doc.get("empty_runs", 0)
    if not isinstance(depth, int) or isinstance(depth, bool) or depth < 1:
        return None
    if not isinstance(seen, list) or not isinstance(empty, int):
        return None
    return PageState(depth=depth, seen=tuple(s for s in seen if isinstance(s, str)),
                     empty_runs=max(0, empty), first_done=doc.get("first_done") is True)


def save_state(session: Session, feed_id: int, state: PageState) -> None:
    """Store the state of a page source, replacing what was stored, and commit."""
    row = session.get(RadarDoc, state_key(feed_id)) or RadarDoc(key=state_key(feed_id), body="{}")
    row.body = dumps({"depth": state.depth, "seen": list(state.seen[-SEEN_LIMIT:]),
                      "empty_runs": state.empty_runs, "first_done": state.first_done})
    row.updated_at = utcnow()
    session.add(row)
    session.commit()


def delete_state(session: Session, feed_id: int) -> None:
    """Remove the stored state of a page source, if there is one, and commit."""
    row = session.get(RadarDoc, state_key(feed_id))
    if row is not None:
        session.delete(row)
        session.commit()
