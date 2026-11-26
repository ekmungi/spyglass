"""Ids of the agents' conversations and proposals that are never given out twice.

SQLite gives a new row the highest id in use plus one, so the id of a deleted last row comes back.
A stale reference (a turn still running, a chip still on screen) could then reach the newcomer. The
conversation table is older than the agents and cannot be rebuilt with AUTOINCREMENT in place, so
the agents hand out their own ids: one more than both the highest id ever handed out (kept in a
document) and the highest id in the table. Hold `LOCK` from `next_id` until the row is committed.
"""

import threading

from sqlalchemy import func
from sqlmodel import Session, select

from spyglass_service.radar.models import AgentProposal, AssistThread, RadarDoc, dumps, loads, utcnow

# Serialises id handing-out and the insert that uses it, within this one process.
LOCK = threading.Lock()
# The document that remembers the last id handed out, for each table.
_KEYS = {AssistThread: "agents:last_conversation_id", AgentProposal: "agents:last_proposal_id"}


def next_id(session: Session, table: type) -> int:
    """The next id for `table` (AssistThread or AgentProposal), remembered in the caller's session."""
    key = _KEYS[table]
    doc = session.get(RadarDoc, key)
    last = loads(doc.body, 0) if doc is not None else 0
    highest = session.exec(select(func.max(table.id))).one() or 0
    new = max(int(last or 0), int(highest)) + 1
    if doc is None:
        session.add(RadarDoc(key=key, body=dumps(new)))
    else:
        doc.body, doc.updated_at = dumps(new), utcnow()
        session.add(doc)
    return new
