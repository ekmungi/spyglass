"""The in-memory part of a reset: everything the running service holds about the data it just lost.

A reset needs no restart, so each holder of data in memory is emptied here: the search index, what the
page had selected, the scheduler's memory of being set up, the small caches, and (for "Reset
everything") the running settings, the paused AI providers and the engine probes. Each holder is a
plain function call, so a test can check them one by one.
"""

import logging

from spyglass_service.config import OVERLAY_KEYS, Settings
from spyglass_service.radar import llm_chain, media_proxy
from spyglass_service.radar.assist import passages
from spyglass_service.radar.assist.engines.openai_compat import clear_probe_cache
from spyglass_service.radar.connector_secrets import sync_connector_secrets

logger = logging.getLogger(__name__)


def _forget_data(app_state) -> None:
    """Empty what the service remembers about stories, whatever the scope."""
    held = getattr(app_state, "service_state", None)
    if held is not None:
        if held.index is not None:
            held.index.clear()
        held.selection = []
        held.selection_updated_at = None
        held.open_card_id = None
    scheduler = getattr(app_state, "radar_scheduler", None)
    if scheduler is not None:
        scheduler.forget_after_reset()
    # Each of these is a cache of something read from a story or a feed.
    from spyglass_service import feed_discovery

    passages._VECTORS.clear()
    feed_discovery._CACHE.clear()
    media_proxy.clear_memo()


def _restore_settings(settings: Settings, baseline: dict) -> None:
    """Put every setting the reader may edit back to what the environment and the defaults gave it."""
    for key in OVERLAY_KEYS:
        if key in baseline:
            setattr(settings, key, baseline[key])
    # The video-transcript command is looked up once and kept; look it up again from the restored value.
    from spyglass_service.documents import set_yt_transcribe_cmd
    from spyglass_service.yt_discovery import discover_yt_transcribe

    set_yt_transcribe_cmd(settings.yt_transcribe_cmd or discover_yt_transcribe(settings.vault_path))
    # A connector key that was copied from the key store into the settings goes with its entry.
    sync_connector_secrets(settings)


def forget_in_memory(app_state, scope: str) -> None:
    """Empty the running service's memory of the data and, for "everything", of the settings and engines."""
    _forget_data(app_state)
    if scope != "everything":
        return
    _restore_settings(app_state.settings, getattr(app_state, "settings_baseline", {}))
    llm_chain.COOLDOWNS.reset()
    clear_probe_cache()
    scheduler = getattr(app_state, "radar_scheduler", None)
    if scheduler is not None:
        try:
            scheduler.refresh_capture_sources()  # the Slack and mail keys are gone: stop using them
        except Exception:  # noqa: BLE001 -- the reset is done; a timer or a restart ends the old connection
            logger.exception("the capture jobs could not be refreshed after a reset")
