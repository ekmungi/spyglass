"""The page agents' addresses under /api/radar/agents: the agents, their conversations, files and proposals.

The shapes and the stream follow the written contract the interface is built against. An answer
streams as Server-Sent Events in the same framing as the assistant's (delta, step, proposal, error,
done). Every address, the ones that only read included, answers the Spyglass page alone: a request a
browser started from any other page is refused, also one from a page on another port of this
computer, because such a page could otherwise write through a proposal and read the conversations.
A JSON body that is not declared as JSON is refused as well.
"""

import asyncio
import json
import threading
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException

from spyglass_service.radar import attachments
from spyglass_service.radar.agents.conversations import (
    AgentThreadNotFound,
    agent_thread,
    attachment_details,
    open_thread,
    thread_view,
)
from spyglass_service.radar.agents.definitions import AGENTS, get_agent
from spyglass_service.radar.agents.loop import run_agent_turn
from spyglass_service.radar.agents.proposals import (
    ProposalChoiceError,
    ProposalNotFound,
    apply_proposal,
)
from spyglass_service.radar.api.assist import _END, _frame, _pump
from spyglass_service.radar.api.importer import _read_form, _TooLarge, same_origin_only
from spyglass_service.radar.setup_state import require_assistant_engine
from spyglass_service.request_guards import require_json

router = APIRouter(prefix="/agents")

GUARDS = [Depends(same_origin_only), Depends(require_json)]
READ_GUARDS = [Depends(same_origin_only)]
NO_THREAD = "There is no such conversation."
# The longest index a changed value may be keyed by (a proposal holds at most 60 items), and the
# most text the changed values and own rows of one choice may hold together: room for the longest
# text about the reader and twenty rows, with a wide margin.
MAX_INDEX_DIGITS = 4
MAX_CHOICE_CHARS = 60_000
# The multipart body may carry a little more than the file itself (the part's headers).
_FORM_OVERHEAD = 64 * 1024


class ThreadOpen(BaseModel):
    """Body of POST /agents/{name}/thread."""

    model_config = ConfigDict(extra="forbid")

    new: bool = False


class AgentMessageIn(BaseModel):
    """Body of POST /agents/threads/{id}/messages."""

    model_config = ConfigDict(extra="forbid")

    content: str = Field(default="", max_length=20_000)
    attachment_ids: list[int] = Field(default_factory=list, max_length=10)
    open_proposal: "OpenChoiceIn | None" = None


class AddedRowIn(BaseModel):
    """One row the reader filled in: the group it belongs to and the values typed into it."""

    model_config = ConfigDict(extra="forbid")

    group: int = Field(ge=0, le=100)
    values: dict[str, Any] = Field(default_factory=dict, max_length=8)


class ApplyIn(BaseModel):
    """Body of POST /agents/proposals/{id}/apply.

    `selected` are the chosen item indexes. `edits` holds the reader's changes of an item's fields,
    by the item's index (a JSON object's keys are text, so the index is written as text). `added`
    holds the rows the reader filled in.
    """

    model_config = ConfigDict(extra="forbid")

    selected: list[int] = Field(default_factory=list, max_length=100)
    edits: dict[str, dict[str, Any]] = Field(default_factory=dict, max_length=100)
    added: list[AddedRowIn] = Field(default_factory=list, max_length=20)


class OpenChoiceIn(ApplyIn):
    """How the conversation's open proposal stands in the reader's window when a message is sent:
    the proposal's id and the choice as an apply would send it. Nothing of it is written."""

    id: int = Field(ge=1)


AgentMessageIn.model_rebuild()


def _edits_by_index(edits: dict[str, dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """The changes keyed by item index; an index that is not a whole number answers 422."""
    if not all(key.isascii() and key.isdecimal() and len(key) <= MAX_INDEX_DIGITS for key in edits):
        raise HTTPException(status_code=422, detail="That change is not part of this proposal.")
    return {int(key): value for key, value in edits.items()}


def _refuse_too_large(body: "ApplyIn") -> None:
    """Answer 413 for a choice whose changed values and own rows are larger than any real one."""
    size = len(json.dumps({"edits": body.edits, "added": [row.model_dump() for row in body.added]},
                          default=str))
    if size > MAX_CHOICE_CHARS:
        raise HTTPException(status_code=413, detail="That choice is too large to apply.")


def _open_choice(sent: OpenChoiceIn | None) -> dict | None:
    """The reader's standing choice in the form the agents read, or None when none was sent.

    Answers 413 for one that is too large and 422 for a change whose index is not a whole number.
    """
    if sent is None:
        return None
    _refuse_too_large(sent)
    return {"id": sent.id, "selected": sent.selected, "edits": _edits_by_index(sent.edits),
            "added": [row.model_dump() for row in sent.added]}


def _db(request: Request):
    """The application's database engine."""
    return request.app.state.engine


def _data_dir(request: Request) -> Path:
    """The service's data folder."""
    return Path(request.app.state.settings.data_dir)


def _require_thread(request: Request, thread_id: int) -> None:
    """Raise 404 unless the conversation exists and belongs to a page agent."""
    with Session(_db(request)) as session:
        if agent_thread(session, thread_id) is None:
            raise HTTPException(status_code=404, detail=NO_THREAD)


@router.get("", dependencies=READ_GUARDS)
def list_agents() -> list[dict]:
    """The page agents with the names of the actions each may run."""
    return [{"name": a.name, "page": a.page, "title": a.title, "actions": sorted(a.actions)}
            for a in AGENTS.values()]


@router.post("/{name}/thread", dependencies=GUARDS)
def post_thread(name: str, request: Request, body: ThreadOpen | None = None) -> dict:
    """The one conversation of an agent, or a new empty one (which replaces it) with `new`."""
    if get_agent(name) is None:
        raise HTTPException(status_code=404, detail="There is no assistant for that page.")
    return open_thread(_db(request), _data_dir(request), name, new=bool(body and body.new))


@router.get("/threads/{thread_id}", dependencies=READ_GUARDS)
def get_thread(thread_id: int, request: Request) -> dict:
    """A conversation with all its messages."""
    view = thread_view(_db(request), thread_id)
    if view is None:
        raise HTTPException(status_code=404, detail=NO_THREAD)
    return view


@router.post("/threads/{thread_id}/attachments", dependencies=READ_GUARDS)
async def post_attachment(thread_id: int, request: Request) -> dict:
    """Store one file (form part `file`) for a conversation; a refused file answers 413 or 422."""
    _require_thread(request, thread_id)
    too_large = f"The file is larger than {attachments.MAX_BYTES // (1024 * 1024)} MB."
    try:
        form = await _read_form(request, attachments.MAX_BYTES + _FORM_OVERHEAD, files=1)
    except _TooLarge as exc:
        raise HTTPException(status_code=413, detail=too_large) from exc
    except MultiPartException as exc:
        raise HTTPException(status_code=422, detail="The file could not be read.") from exc
    upload = form.get("file")
    if not isinstance(upload, UploadFile):
        await form.close()
        raise HTTPException(status_code=422, detail="Choose a file to attach.")
    data = await upload.read()
    name = upload.filename or ""
    await form.close()
    if len(data) > attachments.MAX_BYTES:
        raise HTTPException(status_code=413, detail=too_large)
    try:
        return await run_in_threadpool(attachments.save_attachment, _data_dir(request), thread_id,
                                       name, data)
    except attachments.AttachmentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/threads/{thread_id}/messages", dependencies=GUARDS)
async def post_message(thread_id: int, body: AgentMessageIn, request: Request) -> StreamingResponse:
    """Send a message to an agent; the answer streams back as Server-Sent Events."""
    content = body.content.strip()
    if not content and not body.attachment_ids:
        raise HTTPException(status_code=422, detail="Write a message.")
    _require_thread(request, thread_id)
    open_choice = _open_choice(body.open_proposal)
    db, settings, state = _db(request), request.app.state.settings, request.app.state
    try:
        attachment_details(_data_dir(request), thread_id, body.attachment_ids)
    except attachments.AttachmentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if getattr(state, "agent_engine", None) is None:
        # Listing the engines can probe local servers, so it must not run on the event loop.
        await run_in_threadpool(require_assistant_engine, db, settings)
    try:
        events = run_agent_turn(db, settings, state, thread_id, content, body.attachment_ids,
                                open_choice=open_choice)
    except AgentThreadNotFound as exc:
        raise HTTPException(status_code=404, detail=NO_THREAD) from exc
    except attachments.AttachmentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    loop = asyncio.get_running_loop()
    out: asyncio.Queue = asyncio.Queue()
    stop = threading.Event()
    threading.Thread(target=_pump, args=(events, loop, out, stop), daemon=True).start()

    async def body_stream() -> AsyncIterator[str]:
        """Yield frames until the answer ends; a disconnect stops the agent."""
        try:
            while True:
                event = await out.get()
                if event is _END:
                    return
                yield _frame(event)
                if event.get("type") in ("done", "error"):
                    return
        finally:
            stop.set()

    return StreamingResponse(body_stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/proposals/{proposal_id}/apply", dependencies=GUARDS)
def post_apply(proposal_id: int, body: ApplyIn, request: Request) -> dict:
    """Write the chosen items of a proposal, once; a second call returns the first result."""
    _refuse_too_large(body)
    try:
        return apply_proposal(_db(request), request.app.state.settings, request.app.state,
                              proposal_id, body.selected, edits=_edits_by_index(body.edits),
                              added=[row.model_dump() for row in body.added])
    except ProposalNotFound as exc:
        raise HTTPException(status_code=404, detail="There is no such proposal.") from exc
    except ProposalChoiceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
