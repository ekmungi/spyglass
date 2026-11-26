"""The conversations of the page agents: found by the agent's name, stored like every assistant thread.

A page agent's conversation is an `AssistThread` whose `agent` names the agent; its messages are
`AssistMessage` rows, with the attachments and steps in `AgentMessageDetail` and a proposal in
`AgentProposal`. Each agent has one conversation; starting a new one deletes the old one with its
attached files. The shapes returned here are the ones the interface is built against, with one
more field, "level": how much outside text the conversation has taken in.

Each conversation carries a random token. A turn remembers the token it started under, and storing
its answer (with its steps and proposal) or raising the level does nothing once the conversation
was replaced, so a stale turn can never write into a new conversation. Ids are never reused.
"""

import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import Engine as DbEngine
from sqlmodel import Session, delete, select, update

from spyglass_service.radar.agents import ids
from spyglass_service.radar.agents.proposals import proposal_view
from spyglass_service.radar.agents.rules import LEVEL_NAMES
from spyglass_service.radar.attachments import AttachmentError, delete_thread_attachments
# The lookup of one conversation's file is private to attachments.py; it is the one place that
# knows how files are recorded, so it is reused here rather than copied.
from spyglass_service.radar.attachments import _find as _find_attachment
from spyglass_service.radar.models import (
    AgentMessageDetail,
    AgentProposal,
    AssistMessage,
    AssistThread,
    dumps,
    loads,
    utcnow,
)


class AgentThreadNotFound(LookupError):
    """No conversation of a page agent has that id."""


@dataclass(frozen=True)
class StoredMessage:
    """One message of a conversation with what an agent's message holds besides its words."""

    message: AssistMessage
    attachments: list[dict]
    steps: list[dict]
    proposal: AgentProposal | None


def _iso(value) -> str:
    """ISO text for a timestamp ("" when there is none)."""
    return value.isoformat() if value else ""


def agent_thread(session: Session, thread_id: int) -> AssistThread | None:
    """The conversation with that id when it belongs to a page agent, otherwise None."""
    thread = session.get(AssistThread, thread_id)
    return thread if thread is not None and thread.agent else None


def stored_messages(session: Session, thread_id: int) -> list[StoredMessage]:
    """Every message of a conversation in order, with its attachments, steps and proposal."""
    rows = session.exec(select(AssistMessage).where(AssistMessage.thread_id == thread_id)
                        .order_by(AssistMessage.id)).all()
    ids = [m.id for m in rows]
    details = {d.message_id: d for d in session.exec(
        select(AgentMessageDetail).where(AgentMessageDetail.message_id.in_(ids))).all()} if ids else {}
    proposals = {p.message_id: p for p in session.exec(
        select(AgentProposal).where(AgentProposal.thread_id == thread_id)).all()}
    out = []
    for message in rows:
        detail = details.get(message.id)
        out.append(StoredMessage(message, loads(detail.attachments, []) if detail else [],
                                 loads(detail.steps, []) if detail else [],
                                 proposals.get(message.id)))
    return out


def message_view(stored: StoredMessage) -> dict:
    """A message in the shape the interface receives."""
    m = stored.message
    return {"id": m.id, "role": m.role, "content": m.content, "attachments": stored.attachments,
            "steps": stored.steps,
            "proposal": proposal_view(stored.proposal) if stored.proposal is not None else None,
            "error": m.error, "created_at": _iso(m.created_at)}


def thread_view(db: DbEngine, thread_id: int) -> dict | None:
    """A page agent's conversation with all its messages, or None when there is no such conversation."""
    with Session(db) as session:
        thread = agent_thread(session, thread_id)
        if thread is None:
            return None
        messages = [message_view(s) for s in stored_messages(session, thread_id)]
        return {"id": thread.id, "agent": thread.agent, "messages": messages,
                "level": LEVEL_NAMES.get(thread.agent_level or 0, "zero")}


def stored_level(db: DbEngine, thread_id: int) -> int:
    """The highest level of outside text the conversation has taken in (0 when there is none)."""
    with Session(db) as session:
        thread = session.get(AssistThread, thread_id)
        return int(thread.agent_level or 0) if thread is not None else 0


def conversation_token(db: DbEngine, thread_id: int) -> str | None:
    """The token of a page agent's conversation, or None when there is no such conversation."""
    with Session(db) as session:
        thread = agent_thread(session, thread_id)
        return thread.agent_token if thread is not None else None


def raise_level(db: DbEngine, thread_id: int, level: int, token: str | None) -> None:
    """Keep the higher of the stored level and `level`, only while the conversation has `token`."""
    with Session(db) as session:
        session.exec(update(AssistThread).where(AssistThread.id == thread_id,
                                                AssistThread.agent_token == token,
                                                AssistThread.agent_level < level)
                     .values(agent_level=level))
        session.commit()


# The most returned addresses a conversation keeps; the oldest go first.
MAX_RETURNED = 300


def stored_addresses(db: DbEngine, thread_id: int) -> frozenset[str]:
    """The web addresses Spyglass itself returned in the conversation (empty when there are none)."""
    with Session(db) as session:
        thread = session.get(AssistThread, thread_id)
        found = loads(thread.agent_addresses, []) if thread is not None else []
    return frozenset(a for a in found if isinstance(a, str)) if isinstance(found, list) else frozenset()


def add_addresses(db: DbEngine, thread_id: int, addresses: list[str], token: str | None) -> None:
    """Keep more returned addresses on the conversation, only while it has `token`."""
    if not addresses:
        return
    with ids.LOCK, Session(db) as session:
        thread = session.get(AssistThread, thread_id)
        if thread is None or thread.agent_token != token:
            return
        found = loads(thread.agent_addresses, [])
        kept = [a for a in found if isinstance(a, str)] if isinstance(found, list) else []
        kept = list(dict.fromkeys([*kept, *addresses]))[-MAX_RETURNED:]
        thread.agent_addresses = dumps(kept)
        session.add(thread)
        session.commit()


def delete_thread(db: DbEngine, data_dir: Path, thread_id: int) -> None:
    """Delete a conversation, its messages, steps, proposals and attached files."""
    with Session(db) as session:
        ids = list(session.exec(select(AssistMessage.id).where(AssistMessage.thread_id == thread_id)))
        session.exec(delete(AgentProposal).where(AgentProposal.thread_id == thread_id))
        if ids:
            session.exec(delete(AgentMessageDetail).where(AgentMessageDetail.message_id.in_(ids)))
        session.exec(delete(AssistMessage).where(AssistMessage.thread_id == thread_id))
        session.exec(delete(AssistThread).where(AssistThread.id == thread_id))
        session.commit()
    delete_thread_attachments(data_dir, thread_id)


def open_thread(db: DbEngine, data_dir: Path, agent: str, *, new: bool = False) -> dict:
    """The one conversation of `agent`, or a new empty one when there is none or `new` is true.

    A new conversation replaces the old one: the old one is deleted with its attached files.
    """
    with Session(db) as session:
        existing = list(session.exec(
            select(AssistThread).where(AssistThread.agent == agent)
            .order_by(AssistThread.updated_at.desc(), AssistThread.id.desc())))
        latest = existing[0].id if existing else None
    if latest is not None and not new:
        return thread_view(db, latest) or {"id": latest, "agent": agent, "messages": [],
                                           "level": LEVEL_NAMES[0]}
    for thread in existing:
        delete_thread(db, data_dir, thread.id)
    with ids.LOCK, Session(db) as session:
        thread_id = ids.next_id(session, AssistThread)
        session.add(AssistThread(id=thread_id, agent=agent, title=f"{agent} assistant",
                                 agent_token=secrets.token_hex(16)))
        session.commit()
    # A number once used by another kind of conversation could hold files; they are not this one's.
    delete_thread_attachments(data_dir, thread_id)
    return {"id": thread_id, "agent": agent, "messages": [], "level": LEVEL_NAMES[0]}


def attachment_details(data_dir: Path, thread_id: int, ids: list[int]) -> list[dict]:
    """{"id", "filename", "size"} of each attachment, in order; each must belong to this conversation.

    Raises AttachmentError with a plain sentence for an id this conversation does not have.
    """
    out = []
    for attachment_id in dict.fromkeys(ids):
        try:
            _folder, record = _find_attachment(data_dir, attachment_id, thread_id)
        except AttachmentError as exc:
            raise AttachmentError("That file is not attached to this conversation.") from exc
        out.append({"id": attachment_id, "filename": str(record.get("filename") or "attachment"),
                    "size": int(record.get("size") or 0)})
    return out


def store_user_message(db: DbEngine, thread_id: int, content: str, attachments: list[dict],
                       engine_id: str | None, model: str | None, token: str | None) -> int | None:
    """Store the reader's message with its attachments; None when the conversation was replaced."""
    with Session(db) as session:
        thread = session.get(AssistThread, thread_id)
        if thread is None or thread.agent_token != token:
            return None
        message = AssistMessage(thread_id=thread_id, role="user", content=content)
        session.add(message)
        thread.engine, thread.model, thread.updated_at = engine_id, model, utcnow()
        session.add(thread)
        session.flush()
        session.add(AgentMessageDetail(message_id=message.id, attachments=dumps(attachments)))
        session.commit()
        return message.id


def store_answer(db: DbEngine, thread_id: int, *, text: str, steps: list[dict], error: str | None,
                 engine_id: str | None, model: str | None, token: str | None, level: int = 0,
                 proposal: AgentProposal | None = None) -> tuple[int | None, dict | None]:
    """Store the agent's answer with its steps and proposal and raise the stored level to `level`.

    Returns (message id, proposal view), or (None, None) and stores nothing when the conversation
    no longer has the turn's `token` (it was replaced while the answer was being written).
    """
    with ids.LOCK, Session(db) as session:
        thread = session.get(AssistThread, thread_id)
        if thread is None or thread.agent_token != token:
            return None, None
        message = AssistMessage(thread_id=thread_id, role="assistant", content=text, error=error,
                                engine=engine_id, model=model)
        session.add(message)
        thread.updated_at = utcnow()
        thread.agent_level = max(int(thread.agent_level or 0), level)
        session.add(thread)
        session.flush()
        session.add(AgentMessageDetail(message_id=message.id, steps=dumps(steps)))
        view = None
        if proposal is not None:
            proposal.id = ids.next_id(session, AgentProposal)
            proposal.message_id, proposal.thread_token = message.id, token
            session.add(proposal)
            session.flush()
            view = proposal_view(proposal)
        session.commit()
        return message.id, view


def user_texts(stored: list[StoredMessage]) -> list[str]:
    """The words of the reader's messages."""
    return [s.message.content for s in stored if s.message.role == "user"]


def settings_data_dir(settings: Any) -> Path:
    """The data folder of the settings object."""
    return Path(settings.data_dir)
