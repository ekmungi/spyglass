"""Plug-ins HTTP API: the list with each state, saving a connector's form, and the "Test" call.

Paths are relative to /api/radar. A key sent to PUT goes to the operating system's key store only;
no response, log line or file ever contains one. A secret field sent as null is removed. Both addresses that change or try something
refuse a request that a page on another site started, and the body must be JSON.
"""

import logging
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from spyglass_service.radar import plugin_check, plugin_update
from spyglass_service.radar.api.same_site import refuse_cross_site
from spyglass_service.radar.assist.secrets_store import SecretStoreError
from spyglass_service.radar.connector_defs import BY_ID
from spyglass_service.radar.plugins import list_plugins, plugin_row
from spyglass_service.request_guards import require_json

logger = logging.getLogger(__name__)
router = APIRouter()

# The connectors whose saved keys the scheduler's capture jobs and live connection depend on.
_CAPTURE_PLUGINS = ("slack", "mail")


def _unknown(plugin_id: str) -> HTTPException:
    """The 404 for an id that is not a plug-in."""
    return HTTPException(status_code=404, detail="There is no such plug-in.")


def _refresh_capture(request: Request, plugin_id: str) -> None:
    """Tell the scheduler a capture key changed, so it is used without restarting Spyglass."""
    scheduler = getattr(request.app.state, "radar_scheduler", None)
    if plugin_id in _CAPTURE_PLUGINS and scheduler is not None:
        try:
            scheduler.refresh_capture_sources()
        except Exception:  # noqa: BLE001 -- the key is saved; a timer will still pick it up
            logger.exception("the capture jobs could not be refreshed after a save")


@router.get("/plugins", dependencies=[Depends(refuse_cross_site)])
def get_plugins(request: Request) -> list[dict]:
    """Every plug-in with its state, what it needs and (for a connector) its form."""
    return list_plugins(request.app.state.engine, request.app.state.settings)


@router.put("/plugins/{plugin_id}", dependencies=[Depends(refuse_cross_site), Depends(require_json)])
def put_plugin(plugin_id: str, request: Request, body: Any = Body(default=None)) -> dict:
    """Save a connector's fields; answers the updated row. Nothing is stored if any field is bad."""
    plugin = BY_ID.get(plugin_id)
    if plugin is None:
        raise _unknown(plugin_id)
    settings = request.app.state.settings
    fields = body.get("fields") if isinstance(body, dict) else None
    if not plugin.fields:
        raise HTTPException(status_code=422,
                            detail=f"The {plugin.name.lower()} has nothing to set up.")
    try:
        secrets, plain, removals = plugin_update.validate(settings, plugin, fields)
        plugin_update.apply(settings, secrets, plain, removals)
    except plugin_update.FieldError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SecretStoreError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    _refresh_capture(request, plugin_id)
    return plugin_row(request.app.state.engine, settings, plugin_id)  # type: ignore[return-value]


@router.post("/plugins/{plugin_id}/test", dependencies=[Depends(refuse_cross_site)])
async def test_plugin(plugin_id: str, request: Request) -> dict:
    """Try the plug-in once, within a time limit; answers {"ok", "message"}."""
    if plugin_id not in BY_ID:
        raise _unknown(plugin_id)
    try:
        return await run_in_threadpool(
            plugin_check.run_test, request.app.state.engine, request.app.state.settings,
            plugin_id)
    except plugin_check.CheckBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
