"""The reset address of Settings, "Danger zone": POST /api/radar/reset.

The most destructive address of the product, so it carries every guard the changing addresses have: it
refuses a browser request that any other site started (not even a sibling address on the same site is
let through), it needs a JSON body that a foreign page cannot send without a refused preflight, and it
wants the confirm word typed by the page itself after the reader's second click. A wrong or missing
word answers 422 before anything is done. It runs in a worker thread, because a reset waits for locks
and copies the database.
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict

from spyglass_service.radar.api.importer import same_origin_only
from spyglass_service.radar.data_reset import ResetFailed, ResetRefused, run_reset
from spyglass_service.request_guards import require_json

router = APIRouter()


class ResetBody(BaseModel):
    """JSON body of POST /reset: what to reset, and the same word again as the reader's confirmation."""

    model_config = ConfigDict(extra="forbid")

    scope: Literal["data", "everything"]
    confirm: str


@router.post("/reset", dependencies=[Depends(same_origin_only), Depends(require_json)])
async def post_reset(body: ResetBody, request: Request) -> dict:
    """Back up the database, then empty it and what belongs to it, as far as `scope` says.

    Answers {"done", "scope", "backup", "kept", "removed", "problems"}. 422 for a confirm word that is
    not exactly the scope (nothing is done, not even a backup); 409 while a collection or another reset
    is running or when the key store cannot be read; 500 when the backup or the database part fails.
    In every error case the message begins or ends with the sentence that nothing was deleted.
    """
    if body.confirm != body.scope:
        raise HTTPException(status_code=422, detail="The confirmation does not match what you asked for. "
                                                    "Nothing was deleted.")
    try:
        return await run_in_threadpool(run_reset, request.app.state, body.scope)
    except ResetRefused as refused:
        raise HTTPException(status_code=409, detail=str(refused)) from None
    except ResetFailed as failed:
        raise HTTPException(status_code=500, detail=str(failed)) from None
