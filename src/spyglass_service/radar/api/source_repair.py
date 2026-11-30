"""Repair endpoints of the Following page: Try fixes, a new address, and following a page instead.

Mounted under /api/radar/following like the page's other endpoints, with the same plain-sentence
answers: 404 when the source does not exist, 422 with one sentence when a change is refused (and
then nothing is stored).
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field
from sqlmodel import Session, func, select

from spyglass_service.feed_registry import BUILTIN_SOURCES
from spyglass_service.models import Feed, Item
from spyglass_service.radar import source_address, source_fixes
from spyglass_service.radar.api.following import _Body, _PlainRoute, _refusals
from spyglass_service.radar.converted_sources import builtin_story_total
from spyglass_service.radar.following import source_view

router = APIRouter(prefix="/following", route_class=_PlainRoute)


class AddressBody(_Body):
    """A new address for a source, as the reader typed it."""

    address: str = Field(min_length=1, max_length=2048)

# What every endpoint here answers for a source number that names no source.
NO_SOURCE = "That source does not exist."


def _source(session: Session, source_id: int) -> Feed:
    """The source's row, or a 404 with a plain sentence."""
    feed = session.get(Feed, source_id)
    if feed is None:
        raise HTTPException(status_code=404, detail=NO_SOURCE)
    return feed


def _offer(offer: source_fixes.FixOffer | None) -> dict | None:
    """A fix's offer as the page receives it."""
    if offer is None:
        return None
    return {"kind": offer.kind, "address": offer.address, "items": offer.items,
            "newest_at": offer.newest_at.isoformat() if offer.newest_at else None, "in_place": offer.in_place}


@router.post("/sources/{source_id}/fixes")
def try_source_fixes(request: Request, source_id: int) -> dict:
    """Run the fixes that fit why a source fails, within one minute; nothing is saved but a working
    retry's test outcome. Answers {"fixed", "tried", "offer", "reason_code", "message", "source"}."""
    with Session(request.app.state.engine) as session:
        feed = _source(session, source_id)
        result = source_fixes.try_fixes(session, feed)
        return {"fixed": result.fixed, "tried": list(result.tried), "offer": _offer(result.offer),
                "reason_code": result.reason_code, "message": result.message,
                "source": source_view(session, source_id)}


@router.get("/sources/{source_id}/stories-total")
def source_stories_total(request: Request, source_id: int) -> dict:
    """Every story a source has brought, over all time: a built-in's by its reader, any other's by
    its address. Counted once, when the page shows the warning before a built-in's address change."""
    with Session(request.app.state.engine) as session:
        feed = _source(session, source_id)
        if feed.kind in BUILTIN_SOURCES:
            return {"count": builtin_story_total(session, feed)}
        count = session.exec(select(func.count(Item.id)).where(Item.feed_url == feed.feed_url)).one()
        return {"count": int(count)}


@router.put("/sources/{source_id}/address")
def change_source_address(request: Request, source_id: int, body: AddressBody) -> dict:
    """Read a new address and save it when it reads as the same type of source; answers the changed
    Source. A refusal (unchanged, already followed, the other type, unreadable, not allowed) answers
    422 with one sentence and stores nothing."""
    reader_path = request.app.state.settings.data_dir / "reader.db"
    with Session(request.app.state.engine) as session, _refusals():
        source_address.change_address(session, source_id, body.address, reader_path=reader_path)
        return source_view(session, source_id)  # type: ignore[return-value]


@router.post("/sources/{source_id}/follow-as-page")
def follow_source_as_page(request: Request, source_id: int, body: AddressBody) -> dict:
    """Follow a failing feed's page as a new page source with the same name, kind and areas, and
    switch the feed off, or turn the feed itself into the page source when the page is at its own address;
    answers {"source": the page source, "old": the feed's Source (the same row after a change in place)}."""
    reader_path = request.app.state.settings.data_dir / "reader.db"
    with Session(request.app.state.engine) as session, _refusals():
        page = source_address.follow_as_page(session, source_id, body.address, reader_path=reader_path)
        return {"source": source_view(session, page.id), "old": source_view(session, source_id)}  # type: ignore[arg-type]
