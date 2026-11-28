"""Saved notes: the folder Spyglass writes notes into, and "Save note" on a story.

  GET  /notes/folder       -> {"folder", "found"}
  PUT  /notes/folder       {folder} -> the same shape; an empty folder forgets it
  GET  /items/{id}/note    -> what "Save note" would do: the file's name, a project hint, the last save
  POST /items/{id}/note    {project?} -> {"name", "path", "project"}; writes one new file

The service builds the file's name and path itself; a request cannot name a file or a folder.

Every address here reads or writes on the reader's own disk, so each one is refused for a request
that a browser marks as coming from any other origin, a page on another local port included.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session

from spyglass_service.radar import saved_notes
from spyglass_service.radar.api.importer import same_origin_only
from spyglass_service.request_guards import require_json

logger = logging.getLogger(__name__)
router = APIRouter()
_GUARDS = [Depends(same_origin_only), Depends(require_json)]


class FolderBody(BaseModel):
    """The folder for saved notes; empty forgets it."""

    model_config = ConfigDict(extra="forbid")

    folder: str = Field(default="", max_length=saved_notes.FOLDER_MAX)


class SaveBody(BaseModel):
    """The kept project a note relates to, if any."""

    model_config = ConfigDict(extra="forbid")

    project: str | None = Field(default=None, max_length=400)


def _refuse(exc: saved_notes.NoteError) -> HTTPException:
    """A NoteError as the HTTP answer that carries its plain sentence."""
    return HTTPException(status_code=exc.status, detail=str(exc))


@router.get("/notes/folder", dependencies=[Depends(same_origin_only)])
def get_notes_folder(request: Request) -> dict:
    """The folder for saved notes and whether it exists now."""
    with Session(request.app.state.engine) as session:
        return saved_notes.folder_state(session)


@router.put("/notes/folder", dependencies=_GUARDS)
def put_notes_folder(body: FolderBody, request: Request) -> dict:
    """Choose or forget the folder for saved notes; 422 when it is not an existing folder."""
    with Session(request.app.state.engine) as session:
        try:
            return saved_notes.set_folder(session, body.folder)
        except saved_notes.NoteError as exc:
            raise _refuse(exc) from exc


@router.get("/items/{item_id}/note", dependencies=[Depends(same_origin_only)])
def get_note_preview(item_id: int, request: Request) -> dict:
    """What "Save note" would write for this story; nothing is written."""
    with Session(request.app.state.engine) as session:
        try:
            return saved_notes.preview(session, item_id)
        except saved_notes.NoteError as exc:
            raise _refuse(exc) from exc


@router.post("/items/{item_id}/note", dependencies=_GUARDS)
def post_note(item_id: int, body: SaveBody, request: Request) -> dict:
    """Write one new note file for this story into the folder for saved notes."""
    with Session(request.app.state.engine) as session:
        try:
            return saved_notes.save_note(session, item_id, body.project)
        except saved_notes.NoteError as exc:
            raise _refuse(exc) from exc
