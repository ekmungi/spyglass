"""The light-or-dark choice that this computer's apps share: GET and PUT /api/radar/look.

The choice lives in .appearance/choice.json in the user's folder, and every app with the shared look
reads it. The page asks for it at its start and whenever its window comes to the front.
"""

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from spyglass_service.look import shared_look
from spyglass_service.radar.api.importer import same_origin_only
from spyglass_service.request_guards import require_json

logger = logging.getLogger(__name__)
router = APIRouter()


class LookBody(BaseModel):
    """JSON body of PUT /look: "split" is a light page with a dark side panel, "auto" follows the computer."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["auto", "light", "split", "dark"]


@router.get("/look")
def get_look() -> dict:
    """The shared choice as {"mode"}; null when nobody chose one, and the page keeps its own."""
    return {"mode": shared_look.read_mode()}


@router.put("/look", dependencies=[Depends(same_origin_only), Depends(require_json)])
def put_look(body: LookBody) -> dict:
    """Save the choice for every app with the shared look. 500 when the file cannot be written."""
    try:
        shared_look.save_mode(body.mode)
    except OSError:
        logger.warning("the shared look could not be saved", exc_info=True)
        raise HTTPException(status_code=500, detail="The choice could not be saved for the other apps. "
                                                    "Spyglass keeps it for itself.") from None
    return {"mode": body.mode}
