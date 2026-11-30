"""Repair endpoints of the Following page: Try fixes on a failing source.

Mounted under /api/radar/following like the page's other endpoints, with the same plain-sentence
answers: 404 when the source does not exist, 422 with one sentence when a change is refused.
"""

from fastapi import APIRouter, HTTPException, Request
from sqlmodel import Session

from spyglass_service.models import Feed
from spyglass_service.radar import source_fixes
from spyglass_service.radar.api.following import _PlainRoute
from spyglass_service.radar.following import source_view

router = APIRouter(prefix="/following", route_class=_PlainRoute)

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
            "newest_at": offer.newest_at.isoformat() if offer.newest_at else None}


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
