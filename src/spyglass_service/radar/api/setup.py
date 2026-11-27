"""Set-up API: what Spyglass still needs before it starts collecting and judging."""

from fastapi import APIRouter, Request

from spyglass_service.radar.setup_state import setup_state

router = APIRouter()


@router.get("/setup")
def get_setup(request: Request) -> dict:
    """Which steps (an AI engine, an introduction, an area of interest, a source) are done, and what is missing.

    Answers `assistant_engine`, `judging_engine`, `introduced`, `areas`, `profile` (true when both of
    the two before it hold), `sources`, `ready` and `missing` (a list of "engine", "introduction",
    "areas" and "sources", in that order).
    """
    return setup_state(request.app.state.engine, request.app.state.settings)
