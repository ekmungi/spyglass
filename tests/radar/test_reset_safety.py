"""The two resets of Settings, "Danger zone": every way a reset must refuse or fail without deleting anything.

The confirm word, the guards against other web sites, a running collection, a failing backup, a key store
that cannot be read, and a failure halfway through the database part. After each, nothing may be gone.
"""

import json
import threading
import time

import pytest

from spyglass_service.backup import BackupSkipped
from spyglass_service.radar.scheduler import FULL_CYCLE, RadarScheduler

from .reset_support import doc_keys, present_files, reset, seed_everything, table_counts
from . import reset_support as support

# The fixtures live in the support module; naming them here makes them this module's.
rig = support.rig
no_keys_in_the_environment = support.no_keys_in_the_environment

URL = "/api/radar/reset"


def snapshot(rig) -> tuple:
    """Everything a reset could change: rows, documents, files, backups and the saved settings."""
    backups = sorted(p.name for p in (rig.data / "backups").glob("*")) if (rig.data / "backups").exists() else []
    return (table_counts(rig.engine), doc_keys(rig.engine), present_files(rig.data), backups,
            rig.settings.radar_brief_time)


def assert_untouched(rig, before: tuple, *, backups_too: bool = False) -> None:
    """The snapshot is the same as before (the backups may differ when one was made first)."""
    after = snapshot(rig)
    assert after[:3] == before[:3] and after[4] == before[4]
    if not backups_too:
        assert after[3] == before[3]


# ---- the confirm word ------------------------------------------------------------------------------


@pytest.mark.parametrize("body", [
    {"scope": "data"},
    {"scope": "data", "confirm": ""},
    {"scope": "data", "confirm": "yes"},
    {"scope": "data", "confirm": "Data"},
    {"scope": "data", "confirm": " data"},
    {"scope": "data", "confirm": "everything"},
    {"scope": "everything", "confirm": "data"},
    {"scope": "everything", "confirm": True},
    {"scope": "nothing", "confirm": "nothing"},
    {"confirm": "data"},
    {},
])
def test_a_wrong_or_missing_confirm_word_answers_422_and_deletes_nothing(rig, body) -> None:
    seed_everything(rig)
    before = snapshot(rig)
    answer = rig.client.post(URL, json=body)
    assert answer.status_code == 422, answer.text
    assert snapshot(rig) == before  # not even a backup was made


def test_the_page_never_gets_a_stack_trace_for_a_wrong_word(rig) -> None:
    answer = rig.client.post(URL, json={"scope": "data", "confirm": "no"})
    assert answer.status_code == 422
    assert "Traceback" not in answer.text


# ---- the guards ------------------------------------------------------------------------------------


@pytest.mark.parametrize("headers", [
    {"Sec-Fetch-Site": "cross-site", "Origin": "https://news.example.com"},
    {"Sec-Fetch-Site": "cross-site"},
    {"Sec-Fetch-Site": "same-site"},
    {"Origin": "https://news.example.com"},
    {"Origin": "null"},
    {"Origin": "http://localhost.evil.example"},
])
def test_a_request_that_a_page_on_another_site_started_is_refused_with_403(rig, headers) -> None:
    seed_everything(rig)
    before = snapshot(rig)
    answer = rig.client.post(URL, json={"scope": "data", "confirm": "data"}, headers=headers)
    assert answer.status_code == 403, answer.text
    assert snapshot(rig) == before


@pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded", "multipart/form-data"])
def test_a_body_that_is_not_declared_as_json_is_refused_with_415(rig, content_type) -> None:
    seed_everything(rig)
    before = snapshot(rig)
    answer = rig.client.post(URL, content=json.dumps({"scope": "data", "confirm": "data"}),
                             headers={"Content-Type": content_type})
    assert answer.status_code == 415, answer.text
    assert snapshot(rig) == before


@pytest.mark.parametrize("headers", [{}, {"Sec-Fetch-Site": "same-origin"}, {"Sec-Fetch-Site": "none"},
                                     {"Origin": "http://localhost:7777"}])
def test_the_page_itself_and_a_script_without_headers_are_let_through(rig, headers) -> None:
    assert rig.client.post(URL, json={"scope": "data", "confirm": "data"}, headers=headers).status_code == 200


@pytest.mark.parametrize("method", ["get", "put", "delete", "patch"])
def test_the_address_answers_nothing_but_a_post(rig, method) -> None:
    assert getattr(rig.client, method)(URL).status_code == 405


# ---- a running collection --------------------------------------------------------------------------


def running_scheduler(rig):
    """A scheduler whose cycle is held open by its first stage; returns (scheduler, release event)."""
    started, release = threading.Event(), threading.Event()

    def slow():
        """Hold the cycle until the test lets it go."""
        started.set()
        release.wait(10)

    stages = {name: (lambda: None) for name in FULL_CYCLE}
    stages["legacy"] = slow
    scheduler = RadarScheduler(rig.engine, rig.settings, lambda: object(), stages=stages)
    rig.client.app.state.radar_scheduler = scheduler
    assert scheduler.start_cycle_in_background("manual")
    assert started.wait(5)
    return scheduler, release


def test_a_running_collection_refuses_the_reset_with_a_sentence_and_deletes_nothing(rig) -> None:
    seed_everything(rig)
    before = snapshot(rig)
    scheduler, release = running_scheduler(rig)
    try:
        for scope in ("data", "everything"):
            answer = reset(rig, scope)
            assert answer.status_code == 409, answer.text
            detail = answer.json()["detail"]
            assert "collect" in detail and detail.endswith(".") and "Nothing was deleted" in detail
        assert snapshot(rig) == before
    finally:
        release.set()
        deadline = time.time() + 5
        while scheduler.running and time.time() < deadline:
            time.sleep(0.02)
    assert reset(rig, "data").status_code == 200


def test_the_reset_holds_the_cycle_lock_while_it_works_and_lets_go_afterwards(rig) -> None:
    scheduler = RadarScheduler(rig.engine, rig.settings, lambda: object(),
                               stages={name: (lambda: None) for name in FULL_CYCLE})
    rig.client.app.state.radar_scheduler = scheduler
    assert reset(rig, "data").status_code == 200
    assert not scheduler.running
    assert scheduler.start_cycle_in_background("manual")


def test_a_second_reset_at_the_same_time_is_refused(rig) -> None:
    from spyglass_service.radar.data_reset import run

    assert run.RESET_LOCK.acquire(blocking=False)
    try:
        answer = reset(rig, "data")
    finally:
        run.RESET_LOCK.release()
    assert answer.status_code == 409 and "already" in answer.json()["detail"]


# ---- a failing backup, key store or database -------------------------------------------------------


@pytest.mark.parametrize("scope", ["data", "everything"])
def test_a_failing_backup_deletes_nothing_and_says_why(rig, monkeypatch, scope) -> None:
    seed_everything(rig)
    before = snapshot(rig)

    def boom(*args, **kwargs):
        raise OSError("the disk is not writable")

    monkeypatch.setattr("spyglass_service.radar.data_reset.run.backup_db", boom)
    answer = reset(rig, scope)
    assert answer.status_code == 500, answer.text
    detail = answer.json()["detail"]
    assert "Nothing was deleted" in detail and "backup" in detail
    assert "Traceback" not in answer.text
    assert snapshot(rig) == before


def test_a_backup_that_is_skipped_for_lack_of_room_deletes_nothing_and_says_so(rig, monkeypatch) -> None:
    seed_everything(rig)
    before = snapshot(rig)

    def skipped(*args, **kwargs):
        raise BackupSkipped("Backup skipped: the disk has 3 MB free and a backup needs about 40 MB.")

    monkeypatch.setattr("spyglass_service.radar.data_reset.run.backup_db", skipped)
    answer = reset(rig, "data")
    assert answer.status_code == 500
    assert "3 MB free" in answer.json()["detail"] and "Nothing was deleted" in answer.json()["detail"]
    assert snapshot(rig) == before


def test_a_backup_that_cannot_be_opened_deletes_nothing(rig, monkeypatch) -> None:
    seed_everything(rig)
    before = snapshot(rig)

    def broken(db_path, **kwargs):
        target = kwargs["backups_dir"] / "before-reset-20260101-000000.db"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"this is not a database file at all, only text")
        return target

    monkeypatch.setattr("spyglass_service.radar.data_reset.run.backup_db", broken)
    answer = reset(rig, "everything")
    assert answer.status_code == 500 and "Nothing was deleted" in answer.json()["detail"]
    assert snapshot(rig) == before


def test_a_key_store_that_cannot_be_read_stops_reset_everything_before_anything_is_deleted(rig, monkeypatch) -> None:
    seed_everything(rig)
    before = snapshot(rig)
    monkeypatch.setattr("spyglass_service.radar.assist.secrets_store.read_secret", lambda *a, **k: (None, False))
    answer = reset(rig, "everything")
    assert answer.status_code == 409
    assert "key store" in answer.json()["detail"] and "Nothing was deleted" in answer.json()["detail"]
    assert snapshot(rig) == before  # no backup was made either


def test_reset_my_data_does_not_need_the_key_store(rig, monkeypatch) -> None:
    seed_everything(rig)
    monkeypatch.setattr("spyglass_service.radar.assist.secrets_store.read_secret", lambda *a, **k: (None, False))
    assert reset(rig, "data").status_code == 200


@pytest.mark.parametrize("scope", ["data", "everything"])
def test_a_failure_halfway_through_the_database_undoes_all_of_it(rig, monkeypatch, scope) -> None:
    seed_everything(rig)
    before = snapshot(rig)
    from spyglass_service.radar.data_reset import database

    # The last table does not exist, so every delete before it has already run when this one fails.
    monkeypatch.setattr(database, "DATA_TABLES", (*database.DATA_TABLES, "there_is_no_such_table"))
    answer = reset(rig, scope)
    assert answer.status_code == 500, answer.text
    assert "Nothing was deleted" in answer.json()["detail"]
    assert_untouched(rig, before, backups_too=True)  # the backup made first stays
    assert (rig.data / "settings.json").exists()


def test_a_file_that_cannot_be_removed_is_reported_and_the_rest_is_done(rig, monkeypatch) -> None:
    seed_everything(rig)
    real = __import__("shutil").rmtree

    def locked(path, *args, **kwargs):
        if str(path).endswith("img_cache"):
            raise OSError("in use by another program")
        return real(path, *args, **kwargs)

    monkeypatch.setattr("spyglass_service.radar.data_reset.files.shutil.rmtree", locked)
    body = reset(rig, "data").json()
    assert body["done"] is True
    assert any("img_cache" in problem or "pictures" in problem for problem in body["problems"])
    assert table_counts(rig.engine)["item"] == 0
    assert (rig.data / "img_cache").exists()
