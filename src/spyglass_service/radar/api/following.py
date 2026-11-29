"""Following endpoints: the page's read model, a source's areas and kind, and the areas and their details.

All of them answer a plain sentence as `detail` when a change is refused or the body breaks the
contract (422), or 404 when the area or source does not exist; a refused change stores nothing.
The limits (names, descriptions, keys, counts) are checked by the functions, in plain sentences. The changes are the small functions
of `areas` and `source_ties`, which the assistants' actions call too.
"""

from collections.abc import Callable
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict
from sqlmodel import Session

from spyglass_service.feed_registry import BUILTIN_SOURCES
from spyglass_service.models import Feed
from spyglass_service.radar import areas as area_changes
from spyglass_service.radar import page_sources, source_ties
from spyglass_service.radar.actions import feed_actions
from spyglass_service.radar.kind_hints import suggest_kind
from spyglass_service.radar.following import area_view, following_view, source_view
from spyglass_service.radar.following_errors import AreaNotFound, FollowingError, SourceNotFound


def _plain_sentence(exc: RequestValidationError) -> str:
    """One plain sentence for the first thing wrong with a body; the input itself is never repeated."""
    errors = exc.errors()
    first = errors[0] if errors else {}
    name = next((str(p) for p in reversed(first.get("loc", ())) if isinstance(p, str) and p != "body"), "")
    name = name[:40]  # a field name is the caller's own text: never repeat more than a little of it
    kind = first.get("type", "")
    if kind == "json_invalid":
        return "The request body is not valid JSON."
    if kind == "missing":
        return f"The field {name} is required."
    if kind == "extra_forbidden":
        return f"The field {name} is not one this call accepts."
    if name:
        return f"The field {name} does not have the kind of value this call expects."
    return "The request is not valid."


class _PlainRoute(APIRoute):
    """A route whose body-validation failure answers 422 with one plain sentence, not a list."""

    def get_route_handler(self) -> Callable:
        """The route's handler, wrapped so a RequestValidationError becomes a plain 422."""
        handler = super().get_route_handler()

        async def plain(request: Request) -> Response:
            """Call the handler; turn a validation failure into a plain sentence."""
            try:
                return await handler(request)
            except RequestValidationError as exc:
                raise HTTPException(status_code=422, detail=_plain_sentence(exc)) from exc

        return plain


router = APIRouter(prefix="/following", route_class=_PlainRoute)


class _Body(BaseModel):
    """Base of every body: an unknown field is an error, so a misspelt one is noticed."""

    model_config = ConfigDict(extra="forbid")


class SourceBody(_Body):
    """Changes to a source: its areas, or general, and/or its kind (null clears the kind)."""

    areas: list[str] | None = None
    general: bool | None = None
    kind: str | None = None


class NewAreaBody(_Body):
    """A new area: a name, what the reader wants to know about it, and optionally a key."""

    label: str
    description: str = ""
    key: str | None = None


class AreaBody(_Body):
    """Changes to an area: any of its name, its description and its 0-based position."""

    label: str | None = None
    description: str | None = None
    position: int | None = None


class DetailsBody(_Body):
    """The whole list of an area's details."""

    details: list[str]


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


def _built_in_answer(source: dict) -> dict:
    """What is known about a built-in service (it has no check of its own): its newest story and its
    stories of the last 30 days; it does not work when its last run failed, and then says why."""
    failing = source["state"] == "failing"
    return {"works": not failing, "items": source["stories_30d"], "newest_at": source["newest_at"],
            "reason": source["state_detail"] if failing else None}


@router.post("/sources/{source_id}/test")
def test_stored_source(request: Request, source_id: int) -> dict:
    """Read a stored source once and say whether it works; nothing stored changes.

    A feed is read through the guarded feed test the assistants and the add-source form use. A
    built-in service answers from what is known about it. A page source is downloaded once and
    the article links its stored pattern picks are counted. Answers
    {"works", "items", "newest_at", "reason" (one plain sentence when it does not work),
    "suggested_kind" (a guess at the kind, or null)}.
    """
    with _session(request) as session:
        feed = session.get(Feed, source_id)
        if feed is None:
            raise HTTPException(status_code=404, detail="That source does not exist.")
        address, name = feed.feed_url, feed.name
        built_in = feed.kind in BUILTIN_SOURCES
        known = source_view(session, source_id) if built_in else None
        if page_sources.is_page(feed):
            read = page_sources.check_page(session, feed)
            return {"works": read["works"], "items": read["items"], "newest_at": None,
                    "reason": read["reason"], "suggested_kind": suggest_kind(address, read["title"] or name)}
    if known is not None:
        return {**_built_in_answer(known), "suggested_kind": suggest_kind(address, name)}
    try:
        read = feed_actions._test(None, feed_actions.UrlInput(url=address))
    except Exception:  # noqa: BLE001 -- a check never fails the page; an address too long to test lands here too
        read = {"works": False, "items": 0, "newest": None, "title": None,
                "reason": "That address could not be read as a feed."}
    return {"works": bool(read["works"]), "items": int(read.get("items") or 0),
            "newest_at": read.get("newest"), "reason": None if read["works"] else read.get("reason"),
            "suggested_kind": suggest_kind(address, read.get("title") or name)}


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
