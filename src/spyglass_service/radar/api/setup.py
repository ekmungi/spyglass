"""Set-up API: what Spyglass still needs before it starts collecting and judging."""

from fastapi import APIRouter, Request

from spyglass_service.radar.setup_state import setup_state

router = APIRouter()


@router.get("/setup")
def get_setup(request: Request) -> dict:
    """Which of the three steps (an AI engine, a profile, a source) are done, and what is missing.

    Answers `assistant_engine`, `judging_engine`, `profile`, `sources`, `ready` and `missing`
    (a list of "engine", "profile" and "sources", in that order).
    """
    return setup_state(request.app.state.engine, request.app.state.settings)
