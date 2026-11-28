"""The reader's projects: the kept list, the projects folder, its review screen and the AI check.

  GET  /projects          -> the folder, what it holds, the kept projects and what is new
  PUT  /projects          {projects: [{name, description}], clear_folder?} -> the same shape
  POST /projects/read     {folder} -> the review screen for that folder (nothing is stored)
  PUT  /projects/review   {folder, holds, kept: [{name, description}], ignored: [name]} -> as GET
  POST /projects/ask      {folder} -> {"holds", "reason"} from the reader's AI engine, names only

Reading a folder follows fixed rules and uses no AI model (`radar.project_scan`). Only
/projects/ask sends anything to a model, and only for a folder whose signs are unclear.

Every address here reads or writes on the reader's own disk, so each one is refused for a request
that a browser marks as coming from any other origin, a page on another local port included.
"""

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session

from spyglass_service.radar import project_ask, project_review, project_scan, projects, usage
from spyglass_service.radar.api.importer import same_origin_only
from spyglass_service.radar.assist import threads
from spyglass_service.radar.setup_state import setup_state
from spyglass_service.request_guards import require_json

logger = logging.getLogger(__name__)
router = APIRouter()
_GUARDS = [Depends(same_origin_only), Depends(require_json)]


class ProjectEntry(BaseModel):
    """One project and what the reader says it is about."""

    model_config = ConfigDict(extra="ignore")

    # Bounded loosely here; the directory itself enforces the real limits with plain messages.
    name: str = Field(max_length=400)
    description: str = Field(default="", max_length=2000)


class ProjectsBody(BaseModel):
    """The kept projects as the reader edited them on the Profile page."""

    model_config = ConfigDict(extra="forbid")

    projects: list[ProjectEntry] = Field(max_length=500)
    # True forgets the projects folder; the projects stay and count as typed by hand.
    clear_folder: bool = False


class FolderBody(BaseModel):
    """A folder to read."""

    model_config = ConfigDict(extra="forbid")

    folder: str = Field(max_length=projects.FOLDER_MAX)


class ReviewBody(BaseModel):
    """What the reader kept on the review screen."""

    model_config = ConfigDict(extra="forbid")

    folder: str = Field(max_length=projects.FOLDER_MAX)
    holds: Literal["several", "one"]
    kept: list[ProjectEntry] = Field(max_length=500)
    ignored: list[str] = Field(default_factory=list, max_length=500)


def _scan(folder: str) -> project_scan.Scan:
    """Read the folder, or answer 422 with the plain sentence."""
    try:
        return project_scan.scan_folder(folder)
    except project_scan.ScanError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/projects", dependencies=[Depends(same_origin_only)])
def get_projects(request: Request) -> dict:
    """The kept projects with the folder they may come from."""
    with Session(request.app.state.engine) as session:
        return project_review.overview(session)


@router.put("/projects", dependencies=_GUARDS)
def put_projects(body: ProjectsBody, request: Request) -> dict:
    """Replace the kept projects; 422 with a plain sentence for an invalid list."""
    with Session(request.app.state.engine) as session:
        try:
            projects.save_project_directory(session, [e.model_dump() for e in body.projects],
                                            clear_folder=body.clear_folder)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return project_review.overview(session)


@router.post("/projects/read", dependencies=_GUARDS)
def read_folder(body: FolderBody, request: Request) -> dict:
    """The review screen for a folder, with "can_ask" when an AI engine could look at the names."""
    state = request.app.state
    scan = _scan(body.folder)
    with Session(state.engine) as session:
        result = project_review.review(session, scan)
    signs = scan.holds
    can_ask = signs == project_scan.UNCLEAR and bool(setup_state(state.engine, state.settings).get("assistant_engine"))
    return {**result, "signs": signs, "can_ask": can_ask}


@router.put("/projects/review", dependencies=_GUARDS)
def put_review(body: ReviewBody, request: Request) -> dict:
    """Store the review: the folder is read again, so only folders that exist can be kept."""
    scan = _scan(body.folder)
    with Session(request.app.state.engine) as session:
        try:
            kept = project_review.checked_kept(scan, body.holds, [e.model_dump() for e in body.kept])
            projects.store_review(session, folder=scan.folder, holds=body.holds, kept=kept,
                                  ignored=body.ignored, listed=project_review.listed_keys(scan))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return project_review.overview(session)


@router.post("/projects/ask", dependencies=_GUARDS)
def ask_about_folder(body: FolderBody, request: Request) -> dict:
    """Ask the reader's AI engine whether an unclear folder is one project or several.

    409 for a folder whose signs are clear or when no engine can answer, 502 with a plain sentence
    when the engine gave no usable answer. Only names one level inside the folder are sent.
    """
    state = request.app.state
    scan = _scan(body.folder)
    if scan.holds != project_scan.UNCLEAR:
        raise HTTPException(status_code=409, detail="Spyglass can already tell what this folder holds.")
    names = project_scan.names_inside(scan.folder)
    with Session(state.engine) as session:
        engine, engine_id, model, problem = threads.resolve_engine(
            state.settings, session, getattr(state, "assist_transport", None))
    if engine is None:
        raise HTTPException(status_code=409, detail=problem or "No assistant engine is set up yet.")

    def run(system: str, messages: list[dict]):
        """One answer from the reader's engine, through the assistant's privacy step."""
        return threads.agent_stream(engine, state.settings, system=system, messages=messages, model=model)

    try:
        holds, reason, tokens = project_ask.ask(run, names)
    except project_ask.AskError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    usage.record_call(state.engine, purpose="other", provider=engine_id or "", model=model or "", tokens=tokens)
    return {"holds": holds, "reason": reason}
