"""Following endpoints: the page's read model, a source's areas and kind, and the areas and their details.

All of them answer a plain sentence as `detail` when a change is refused (422), or 404 when the
area or source does not exist; a refused change stores nothing. The changes are the small functions
of `areas` and `source_ties`, which the assistants' actions call too.
"""

from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session

from spyglass_service.radar import areas as area_changes
from spyglass_service.radar import source_ties
from spyglass_service.radar.following import area_view, following_view, source_view
from spyglass_service.radar.following_errors import AreaNotFound, FollowingError, SourceNotFound

router = APIRouter(prefix="/following")


class _Body(BaseModel):
    """Base of every body: an unknown field is an error, so a misspelt one is noticed."""

    model_config = ConfigDict(extra="forbid")


class SourceBody(_Body):
    """Changes to a source: its areas, or general, and/or its kind (null clears the kind)."""

    areas: list[str] | None = Field(default=None, max_length=50)
    general: bool | None = None
    kind: str | None = Field(default=None, max_length=40)


class NewAreaBody(_Body):
    """A new area: a name, what the reader wants to know about it, and optionally a key."""

    label: str = Field(max_length=2000)
    description: str = Field(default="", max_length=5000)
    key: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_-]{0,31}$")


class AreaBody(_Body):
    """Changes to an area: any of its name, its description and its 0-based position."""

    label: str | None = Field(default=None, max_length=2000)
    description: str | None = Field(default=None, max_length=5000)
    position: int | None = Field(default=None, ge=0, le=1000)


class DetailsBody(_Body):
    """The whole list of an area's details."""

    details: list[str] = Field(max_length=500)


@contextmanager
def _refusals():
    """Turn the Following functions' refusals into HTTP answers: 404 for a missing thing, else 422."""
    try:
        yield
    except (AreaNotFound, SourceNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FollowingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _session(request: Request) -> Session:
    """A session on the app's database."""
    return Session(request.app.state.engine)


def _area_answer(request: Request, session: Session, key: str) -> dict:
    """The Area of `key` as the page shows it."""
    area = area_view(session, request.app.state.settings, key)
    if area is None:  # cannot happen right after a change; never answer with a half-made body
        raise HTTPException(status_code=404, detail=f"There is no area with the key {key}.")
    return area


@router.get("")
def read_following(request: Request) -> dict:
    """Everything the Following page shows: areas with their sources, general, not yet assigned."""
    with _session(request) as session:
        return following_view(session, request.app.state.settings)


@router.patch("/sources/{source_id}")
def change_source(request: Request, source_id: int, body: SourceBody) -> dict:
    """Change a source's areas (or make it general) and/or its kind; answers the changed Source."""
    with _session(request) as session, _refusals():
        source_ties.update_source(session, source_id, areas=body.areas, general=body.general,
                                  kind=body.kind, kind_given="kind" in body.model_fields_set)
        return source_view(session, source_id)  # type: ignore[return-value]


@router.post("/areas")
def add_area(request: Request, body: NewAreaBody) -> dict:
    """Add an area; answers it as the page shows it."""
    with _session(request) as session, _refusals():
        section = area_changes.add_area(session, body.label, body.description, body.key)
        return _area_answer(request, session, section["key"])


@router.patch("/areas/{key}")
def change_area(request: Request, key: str, body: AreaBody) -> dict:
    """Rename, describe and/or move an area; answers it as the page shows it."""
    with _session(request) as session, _refusals():
        area_changes.update_area(session, key, label=body.label, description=body.description,
                                 position=body.position)
        return _area_answer(request, session, key)


@router.delete("/areas/{key}")
def remove_area(request: Request, key: str) -> dict:
    """Remove an area with its details and its key from every source.

    Answers {"removed": key, "details_removed": n, "sources_affected": m}.
    """
    with _session(request) as session, _refusals():
        return {"removed": key, **area_changes.remove_area(session, key)}


@router.put("/areas/{key}/details")
def replace_details(request: Request, key: str, body: DetailsBody) -> dict:
    """Replace the whole list of an area's details; answers the area as the page shows it."""
    with _session(request) as session, _refusals():
        area_changes.set_details(session, key, body.details)
        return _area_answer(request, session, key)
