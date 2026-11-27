"""After a reset the running service must agree with the empty database: the set-up state, the scheduler,
the search index and the caches held in memory. No restart may be needed.
"""

import keyring
import numpy as np
from sqlmodel import Session

from spyglass_service.embeddings import ARCTIC_DIM
from spyglass_service.feed_registry import add_builtin_source
from spyglass_service.radar.scheduler import FULL_CYCLE, RadarScheduler

from .profile_support import store_sample_profile
from .reset_support import SERVICE, reset
from . import reset_support as support

# The fixtures live in the support module; naming them here makes them this module's.
rig = support.rig
no_keys_in_the_environment = support.no_keys_in_the_environment

# This module asks the real set-up question, not the "set up" answer the other tests are given.
REAL_SETUP_STATE = True


def set_up(rig) -> None:
    """Make the app ready for real: a Gemini key in the key store, a profile and one source."""
    keyring.set_password(SERVICE, "gemini", "synthetic-gemini-key")
    store_sample_profile(rig.engine)
    with Session(rig.engine) as session:
        add_builtin_source(session, "hacker_news")


def state(rig) -> dict:
    """What the page reads to decide between Today and "Set up Spyglass"."""
    return rig.client.get("/api/radar/setup").json()


def test_set_up_is_real_before_the_reset(rig) -> None:
    set_up(rig)
    assert state(rig)["ready"] is True


def test_after_reset_my_data_the_engine_step_is_done_and_the_introduction_areas_and_source_are_missing(rig) -> None:
    set_up(rig)
    assert reset(rig, "data").status_code == 200
    after = state(rig)
    assert (after["assistant_engine"], after["judging_engine"]) == (True, True)
    assert (after["profile"], after["sources"], after["ready"]) == (False, False, False)
    assert (after["introduced"], after["areas"]) == (False, False)
    assert after["missing"] == ["introduction", "areas", "sources"]


def test_after_reset_everything_nothing_is_set_up_and_the_engine_is_missing_too(rig) -> None:
    set_up(rig)
    assert reset(rig, "everything").status_code == 200
    after = state(rig)
    assert (after["assistant_engine"], after["judging_engine"]) == (False, False)
    assert (after["profile"], after["sources"], after["ready"]) == (False, False, False)
    assert after["missing"] == ["engine", "introduction", "areas", "sources"]


def test_the_scheduler_forgets_that_it_was_ready_and_its_last_results(rig) -> None:
    scheduler = RadarScheduler(rig.engine, rig.settings, lambda: object(),
                               stages={name: (lambda: None) for name in FULL_CYCLE})
    rig.client.app.state.radar_scheduler = scheduler
    scheduler._was_ready = True
    scheduler._last_cycle, scheduler._last_brief, scheduler._last_check = {"x": 1}, {"x": 1}, {"x": 1}
    assert reset(rig, "data").status_code == 200
    assert scheduler._was_ready is False  # the first collection starts again once the set-up is done
    status = scheduler.status()
    assert (status["last_cycle"], status["last_brief"], status["last_check"]) == (None, None, None)


def test_the_in_memory_search_index_is_emptied(rig) -> None:
    index = rig.client.app.state.service_state.ensure_index()
    index.add(1, np.ones(ARCTIC_DIM, dtype=np.float32).tobytes())
    index.add(2, np.ones(ARCTIC_DIM, dtype=np.float32).tobytes())
    assert index.has(1) and index.similar(1, 5)
    assert reset(rig, "data").status_code == 200
    assert not index.has(1) and not index.has(2)
    assert index.similar(1, 5) == []
    # It still takes new vectors, so the service needs no restart.
    index.add(3, np.ones(ARCTIC_DIM, dtype=np.float32).tobytes())
    assert index.has(3)


def test_what_the_page_had_selected_is_forgotten(rig) -> None:
    held = rig.client.app.state.service_state
    held.set_selection([1, 2, 3])
    held.open_card_id = 2
    assert reset(rig, "data").status_code == 200
    assert held.selection == [] and held.open_card_id is None


def test_the_caches_held_in_memory_are_emptied(rig) -> None:
    from spyglass_service import feed_discovery
    from spyglass_service.radar import media_proxy
    from spyglass_service.radar.assist import passages
    from spyglass_service.radar.assist.engines import openai_compat

    passages._VECTORS[("a", "b")] = object()
    feed_discovery._CACHE[("https://example.com", 1)] = (object(), 0.0)
    media_proxy._memo["https://example.com/a.png"] = True
    openai_compat._probe_cache["http://127.0.0.1:1"] = (0.0, None)
    assert reset(rig, "everything").status_code == 200
    assert not passages._VECTORS and not feed_discovery._CACHE
    assert not media_proxy._memo and not openai_compat._probe_cache


def test_the_providers_paused_after_a_failure_are_forgotten_only_by_reset_everything(rig) -> None:
    from spyglass_service.radar import llm_chain

    llm_chain.COOLDOWNS.mark("gemini", "synthetic failure")
    reset(rig, "data")
    assert llm_chain.COOLDOWNS.until("gemini") is not None
    reset(rig, "everything")
    assert llm_chain.COOLDOWNS.until("gemini") is None


def test_the_running_settings_object_is_the_one_the_rest_of_the_service_holds(rig) -> None:
    held = rig.client.app.state.settings
    held.radar_brief_time = "04:00"
    reset(rig, "everything")
    assert rig.client.app.state.settings is held and held.radar_brief_time == "06:30"


def test_a_connector_key_copied_into_the_settings_is_cleared_with_the_key_store_entry(rig) -> None:
    from spyglass_service.radar.connector_secrets import store_connector_secret, sync_connector_secrets

    store_connector_secret(rig.settings, "slack_bot_token", "synthetic-bot-token")
    sync_connector_secrets(rig.settings)
    assert rig.settings.slack_bot_token == "synthetic-bot-token"
    reset(rig, "data")
    assert rig.settings.slack_bot_token == "synthetic-bot-token"  # kept by this reset
    reset(rig, "everything")
    assert rig.settings.slack_bot_token is None
