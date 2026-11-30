"""Tests for a service whose port answers before its start-up steps have run.

Each test holds the damage check back with an event, asks the service while it waits, lets the
check go on, and then asks again.
"""

import json
import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from spyglass_service import __version__
from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.desktop.datadir import VERSION_FILE, ready_version
from spyglass_service.startup_state import STILL_STARTING, Phase
from spyglass_service.startup_timing import LOGGER_NAME

# How long a test waits for the background steps before it fails.
WAIT_S = 20.0


def make_settings(tmp_path: Path) -> Settings:
    """Settings pointing all writable paths into the test's temp directory."""
    return Settings(_env_file=None, data_dir=tmp_path / "data")


def _wait_until(condition: Callable[[], bool]) -> None:
    """Poll `condition` until it holds; fail the test after WAIT_S."""
    deadline = time.monotonic() + WAIT_S
    while not condition():
        assert time.monotonic() < deadline, "the background start did not get there in time"
        time.sleep(0.02)


@pytest.fixture
def held_check(monkeypatch: pytest.MonkeyPatch):
    """Hold the damage check until the test sets the returned event; the check then runs for real."""
    from spyglass_service import app as app_module

    release = threading.Event()
    entered = threading.Event()
    real_check = app_module.check_db_integrity

    def held(engine) -> bool:
        entered.set()
        assert release.wait(WAIT_S), "the test never released the damage check"
        return real_check(engine)

    monkeypatch.setattr(app_module, "check_db_integrity", held)
    release.entered = entered  # type: ignore[attr-defined]
    yield release
    release.set()  # never leave a worker thread waiting after the test


def _completed_start(settings: Settings) -> None:
    """Run one whole start on the folder, so the next start of this version is a normal one."""
    with TestClient(create_app(settings, skip_startup_embed=True)):
        pass
    assert ready_version(settings.data_dir) == __version__


def _background_app(settings: Settings):
    return create_app(settings, skip_startup_embed=True, background_startup=True)


# --- a first start -------------------------------------------------------------------------------

def test_a_first_start_answers_before_the_damage_check_has_run(tmp_path, held_check) -> None:
    settings = make_settings(tmp_path)
    with TestClient(_background_app(settings)) as client:
        _wait_until(held_check.entered.is_set)
        health = client.get("/api/health").json()
        assert health["status"] == "starting"
        assert health["phase"] == "starting"
        assert health["db"] == "unchecked"
        assert health["version"] == __version__
        assert health["step"] == "checking the database"
        assert isinstance(health["elapsed"], float)

        page = client.get("/")
        assert page.status_code == 200
        assert "Spyglass is starting" in page.text
        # The page's security rules still go on this answer.
        assert "script-src 'self'" in page.headers["content-security-policy"]

        refused = client.get("/api/cards")
        assert refused.status_code == 503
        assert refused.json()["detail"] == STILL_STARTING

        held_check.set()
        _wait_until(lambda: "phase" not in client.get("/api/health").json())
        assert client.get("/api/health").json() == {
            "status": "ok", "version": __version__, "db": "ok", "started_by": "developer"}
        assert client.get("/api/cards").status_code == 200
        assert "Spyglass is starting" not in client.get("/").text
    assert ready_version(settings.data_dir) == __version__


def test_a_folder_marked_ready_without_its_database_is_a_first_start(tmp_path, held_check) -> None:
    """A note left behind by a deleted database must not let pages read a database that is not there."""
    settings = make_settings(tmp_path)
    settings.data_dir.mkdir(parents=True)
    (settings.data_dir / VERSION_FILE).write_text(
        json.dumps({"written_by": __version__, "ready_with": __version__}), encoding="utf-8")
    with TestClient(_background_app(settings)) as client:
        _wait_until(held_check.entered.is_set)
        assert client.get("/api/health").json()["phase"] == "starting"
        held_check.set()
        _wait_until(lambda: "phase" not in client.get("/api/health").json())


def test_a_start_of_another_version_is_a_first_start(tmp_path, held_check) -> None:
    settings = make_settings(tmp_path)
    held_check.set()
    _completed_start(settings)
    held_check.clear()
    held_check.entered.clear()
    marker = settings.data_dir / VERSION_FILE
    marker.write_text(json.dumps({"written_by": "0.0.1", "ready_with": "0.0.1"}), encoding="utf-8")
    with TestClient(_background_app(settings)) as client:
        _wait_until(held_check.entered.is_set)
        assert client.get("/api/health").json()["phase"] == "starting"
        held_check.set()
        _wait_until(lambda: "phase" not in client.get("/api/health").json())
    assert ready_version(settings.data_dir) == __version__


# --- a normal start ------------------------------------------------------------------------------

def test_a_normal_start_reads_during_the_check_and_refuses_every_write(tmp_path, held_check) -> None:
    settings = make_settings(tmp_path)
    held_check.set()
    _completed_start(settings)
    held_check.clear()
    held_check.entered.clear()

    app = _background_app(settings)
    with TestClient(app) as client:
        _wait_until(held_check.entered.is_set)
        health = client.get("/api/health").json()
        assert health["status"] == "ok"
        assert health["phase"] == "checking"
        assert health["db"] == "unchecked"

        # Pages and reads answer.
        assert client.get("/api/cards").status_code == 200
        assert "Spyglass is starting" not in client.get("/").text

        # A request that changes something is refused at the door.
        refused = client.post("/api/cards")
        assert refused.status_code == 503
        assert refused.json()["detail"] == STILL_STARTING

        # And the database itself refuses a write on any connection.
        with Session(app.state.engine) as session:
            with pytest.raises(OperationalError, match="readonly database"):
                session.exec(text("DELETE FROM runlog"))

        held_check.set()
        _wait_until(lambda: "phase" not in client.get("/api/health").json())
        assert client.post("/api/cards").status_code == 405  # no longer refused by the start
        with Session(app.state.engine) as session:
            session.exec(text("DELETE FROM runlog"))
            session.commit()


def test_a_read_address_that_writes_gets_the_plain_notice_during_the_check(
        tmp_path, held_check) -> None:
    settings = make_settings(tmp_path)
    held_check.set()
    _completed_start(settings)
    held_check.clear()
    held_check.entered.clear()

    app = _background_app(settings)

    @app.get("/api/test-read-that-writes")
    def read_that_writes() -> dict:
        with Session(app.state.engine) as session:
            session.exec(text("DELETE FROM runlog"))
            session.commit()
        return {"wrote": True}

    with TestClient(app) as client:
        _wait_until(held_check.entered.is_set)
        refused = client.get("/api/test-read-that-writes")
        assert refused.status_code == 503
        assert refused.json()["detail"] == STILL_STARTING
        held_check.set()
        _wait_until(lambda: "phase" not in client.get("/api/health").json())
        assert client.get("/api/test-read-that-writes").json() == {"wrote": True}


def test_no_background_work_starts_before_the_check_has_passed(
        tmp_path, held_check, monkeypatch) -> None:
    from spyglass_service import app as app_module

    settings = make_settings(tmp_path)
    held_check.set()
    _completed_start(settings)
    held_check.clear()
    held_check.entered.clear()

    started: list[str] = []
    real_reset = app_module.reset_interrupted
    monkeypatch.setattr(app_module, "reset_interrupted",
                        lambda engine: (started.append("workers"), real_reset(engine))[1])
    real_backup = app_module.backup_db
    monkeypatch.setattr(app_module, "backup_db",
                        lambda *a, **k: (started.append("backup"), real_backup(*a, **k))[1])

    with TestClient(_background_app(settings)) as client:
        _wait_until(held_check.entered.is_set)
        time.sleep(0.2)
        assert started == []
        held_check.set()
        _wait_until(lambda: "phase" not in client.get("/api/health").json())
        _wait_until(lambda: "workers" in started)


def test_a_damaged_database_on_a_normal_start_gives_the_damaged_mode(tmp_path, monkeypatch) -> None:
    from spyglass_service import app as app_module

    settings = make_settings(tmp_path)
    _completed_start(settings)
    for leftover in settings.db_path.parent.glob(settings.db_path.name + "-*"):
        leftover.unlink()
    settings.db_path.write_bytes(b"this is not a sqlite database " * 10)

    started: list[str] = []
    monkeypatch.setattr(app_module, "reset_interrupted", lambda engine: started.append("workers"))

    app = _background_app(settings)
    with TestClient(app) as client:
        _wait_until(lambda: app.state.startup.phase is Phase.DAMAGED)
        body = client.get("/api/health").json()
        assert body["status"] == "degraded"
        assert body["db"] == "unhealthy"
        assert "phase" not in body
        # The damaged mode is the one the service always had: a refresh is refused with 409.
        assert client.post("/api/refresh").status_code == 409
    assert started == []


# --- failures and stops ----------------------------------------------------------------------------

def test_a_step_that_fails_in_the_background_is_shown_and_not_raised(
        tmp_path, monkeypatch, caplog) -> None:
    from spyglass_service import app as app_module

    def broken(engine) -> None:
        raise RuntimeError("the table set-up broke")

    monkeypatch.setattr(app_module, "init_db", broken)
    app = _background_app(make_settings(tmp_path))
    with caplog.at_level(logging.ERROR):
        with TestClient(app) as client:
            _wait_until(lambda: app.state.startup.phase is Phase.FAILED)
            health = client.get("/api/health").json()
            assert health["status"] == "failed"
            assert "Spyglass could not start" in client.get("/").text
            assert client.get("/api/cards").status_code == 503
    assert any("could not finish starting" in r.getMessage() for r in caplog.records)
    assert ready_version(make_settings(tmp_path).data_dir) is None


def test_a_stop_during_the_start_starts_no_background_work(tmp_path, held_check, monkeypatch) -> None:
    from spyglass_service import app as app_module

    monkeypatch.setattr(app_module, "STARTUP_STOP_WAIT_S", 0.2)
    started: list[str] = []
    monkeypatch.setattr(app_module, "reset_interrupted", lambda engine: started.append("workers"))
    app = _background_app(make_settings(tmp_path))
    with TestClient(app):
        _wait_until(held_check.entered.is_set)
    # The service has stopped while its check was still held. Let the check go on now.
    held_check.set()
    time.sleep(0.5)
    assert started == []


# --- the timing lines ------------------------------------------------------------------------------

def test_every_step_writes_its_timing_line(tmp_path, caplog) -> None:
    with caplog.at_level(logging.INFO, logger=LOGGER_NAME):
        app = create_app(make_settings(tmp_path), skip_startup_embed=True)
        with TestClient(app):
            pass
    lines = [r.getMessage() for r in caplog.records if r.name == LOGGER_NAME]
    for step in ("checking the database", "setting up the tables", "writing a safety copy",
                 "repairing feed addresses", "preparing the cards", "starting the background work"):
        assert any(line.startswith(f"start-up: {step} took ") for line in lines), step
    assert any(line.startswith("start-up: the service can answer after ") for line in lines)
    assert any(line.startswith("start-up: first start ready after ") for line in lines)
    assert [name for name, _ in app.state.startup_timer.steps][:2] == [
        "checking the database", "setting up the tables"]


# --- the real service --------------------------------------------------------------------------------

def test_the_real_service_is_built_with_the_background_start(tmp_path, held_check) -> None:
    from spyglass_service.__main__ import build_server

    server = build_server(make_settings(tmp_path),
                          extra_app_kwargs={"skip_startup_embed": True})
    with TestClient(server.config.app) as client:
        _wait_until(held_check.entered.is_set)
        assert client.get("/api/health").json()["phase"] == "starting"
        held_check.set()
        _wait_until(lambda: "phase" not in client.get("/api/health").json())


def test_a_caller_can_still_ask_for_the_steps_before_the_port(tmp_path) -> None:
    from spyglass_service.__main__ import build_server

    server = build_server(make_settings(tmp_path),
                          extra_app_kwargs={"skip_startup_embed": True,
                                            "background_startup": False})
    with TestClient(server.config.app) as client:
        assert "phase" not in client.get("/api/health").json()
