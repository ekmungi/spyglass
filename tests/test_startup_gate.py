"""Tests for the request rule and the database rule of a service that is still starting."""

from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from spyglass_service.db import create_db_engine
from spyglass_service.startup_gate import (
    FAILED_TEXT,
    SCRIPT_PATH,
    StartupGate,
    guard_writes,
    refused_write_response,
    starting_page,
)
from spyglass_service.startup_state import (
    READ_ONLY_GRACE_S,
    RETRY_AFTER_S,
    STILL_STARTING,
    Phase,
    StartupState,
)


class FakeClock:
    """A clock the test moves by hand."""

    def __init__(self) -> None:
        self.now = 50.0

    def __call__(self) -> float:
        return self.now


def _client(state: StartupState) -> TestClient:
    """A tiny service behind the gate: every address answers "real" with the method it got."""

    async def real(request):
        return PlainTextResponse(f"real {request.method}")

    paths = ["/", "/favicon.svg", "/assets/app.js", "/api/health", "/api/shutdown", "/api/cards",
             "/mcp/", "/some/page", SCRIPT_PATH]
    inner = Starlette(routes=[Route(p, real, methods=["GET", "POST", "DELETE"]) for p in paths])
    return TestClient(StartupGate(inner, state))


# --- the state -------------------------------------------------------------------------------

def test_a_new_state_is_ready_so_nothing_is_held_back() -> None:
    state = StartupState()
    assert state.phase is Phase.READY
    assert not state.pages_blocked
    assert not state.read_only


def test_elapsed_counts_from_begin() -> None:
    clock = FakeClock()
    state = StartupState(clock=clock)
    clock.now += 30
    state.begin(Phase.STARTING)
    clock.now += 4
    assert state.elapsed() == pytest.approx(4)


def test_a_refused_write_counts_as_startup_during_the_check_and_shortly_after() -> None:
    clock = FakeClock()
    state = StartupState(clock=clock)
    assert not state.refused_write_is_startup()
    state.begin(Phase.CHECKING)
    assert state.refused_write_is_startup()
    state.allow_writes()
    assert state.phase is Phase.READY
    clock.now += READ_ONLY_GRACE_S - 0.1
    assert state.refused_write_is_startup()
    clock.now += 0.2
    assert not state.refused_write_is_startup()


# --- the request rule ----------------------------------------------------------------------------

@pytest.mark.parametrize("phase", [Phase.READY, Phase.DAMAGED])
def test_a_ready_or_damaged_service_passes_everything(phase: Phase) -> None:
    state = StartupState()
    state.phase = phase
    client = _client(state)
    assert client.get("/").text == "real GET"
    assert client.post("/api/cards").text == "real POST"
    assert client.get(SCRIPT_PATH).text == "real GET"


def test_a_first_start_serves_the_starting_page_for_every_page_request() -> None:
    state = StartupState()
    state.begin(Phase.STARTING)
    state.step_provider = lambda: "checking the database"
    client = _client(state)
    for path in ("/", "/some/page"):
        reply = client.get(path)
        assert reply.status_code == 200
        assert "Spyglass is starting" in reply.text
        assert "Checking the database" in reply.text
        assert reply.headers["cache-control"] == "no-store"
        assert "<script src=\"/starting.js\">" in reply.text


def test_the_starting_page_has_no_inline_script() -> None:
    """The page's security rules allow scripts from the service's own files only."""
    state = StartupState()
    state.begin(Phase.STARTING)
    page = starting_page(state)
    assert page.count("<script") == 1
    assert "<script src=" in page


def test_a_first_start_serves_its_script_and_the_static_files() -> None:
    state = StartupState()
    state.begin(Phase.STARTING)
    client = _client(state)
    script = client.get(SCRIPT_PATH)
    assert script.headers["content-type"].startswith("text/javascript")
    assert "/api/health" in script.text
    assert client.get("/favicon.svg").text == "real GET"
    assert client.get("/assets/app.js").text == "real GET"


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/api/cards"), ("POST", "/api/cards"), ("GET", "/mcp/"), ("POST", "/mcp/"),
    ("POST", "/"), ("DELETE", "/some/page"),
])
def test_a_first_start_refuses_data_requests_with_the_plain_notice(method: str, path: str) -> None:
    state = StartupState()
    state.begin(Phase.STARTING)
    reply = _client(state).request(method, path)
    assert reply.status_code == 503
    assert reply.json() == {"detail": STILL_STARTING, "status": "starting"}
    assert reply.headers["retry-after"] == str(RETRY_AFTER_S)


@pytest.mark.parametrize("phase", [Phase.STARTING, Phase.CHECKING, Phase.FAILED])
def test_health_and_stop_answer_in_every_phase(phase: Phase) -> None:
    state = StartupState()
    state.begin(phase)
    client = _client(state)
    assert client.get("/api/health").text == "real GET"
    assert client.post("/api/shutdown").text == "real POST"


def test_during_the_check_reads_pass_and_changes_are_refused() -> None:
    state = StartupState()
    state.begin(Phase.CHECKING)
    client = _client(state)
    assert client.get("/").text == "real GET"
    assert client.get("/api/cards").text == "real GET"
    assert client.get("/mcp/").text == "real GET"
    for method in ("POST", "DELETE"):
        reply = client.request(method, "/api/cards")
        assert reply.status_code == 503
        assert reply.json()["detail"] == STILL_STARTING


def test_a_failed_start_says_so_on_the_page() -> None:
    state = StartupState()
    state.begin(Phase.FAILED)
    client = _client(state)
    page = client.get("/")
    assert "Spyglass could not start" in page.text
    assert "service.err.log" in page.text
    assert client.get("/api/cards").status_code == 503
    assert FAILED_TEXT.split(".")[0] in client.get(SCRIPT_PATH).text


def test_the_step_text_is_escaped_on_the_page() -> None:
    state = StartupState()
    state.begin(Phase.STARTING)
    state.step_provider = lambda: "<b>step</b>"
    assert "<b>step</b>" not in starting_page(state)


# --- the database rule -----------------------------------------------------------------------------

def _engine(tmp_path: Path, state: StartupState):
    engine = create_db_engine(tmp_path / "gate.db")
    with Session(engine) as session:
        session.exec(text("CREATE TABLE note (body TEXT)"))
        session.exec(text("INSERT INTO note VALUES ('kept')"))
        session.commit()
    guard_writes(engine, state)
    return engine


def test_during_the_check_a_connection_reads_but_cannot_write(tmp_path: Path) -> None:
    state = StartupState()
    engine = _engine(tmp_path, state)
    state.begin(Phase.CHECKING)
    with Session(engine) as session:
        assert session.exec(text("SELECT body FROM note")).one()[0] == "kept"
        with pytest.raises(OperationalError) as refused:
            session.exec(text("INSERT INTO note VALUES ('too early')"))
    assert refused_write_response(state, refused.value) is not None
    engine.dispose()


def test_after_the_check_the_same_engine_writes_again(tmp_path: Path) -> None:
    state = StartupState()
    engine = _engine(tmp_path, state)
    state.begin(Phase.CHECKING)
    with Session(engine) as session:
        session.exec(text("SELECT 1")).all()
    state.allow_writes()
    with Session(engine) as session:
        session.exec(text("INSERT INTO note VALUES ('now')"))
        session.commit()
        assert session.exec(text("SELECT COUNT(*) FROM note")).one()[0] == 2
    engine.dispose()


def test_a_first_start_leaves_connections_writable_for_its_own_steps(tmp_path: Path) -> None:
    state = StartupState()
    engine = _engine(tmp_path, state)
    state.begin(Phase.STARTING)
    with Session(engine) as session:
        session.exec(text("INSERT INTO note VALUES ('upgrade step')"))
        session.commit()
    engine.dispose()


def test_another_database_failure_is_not_called_a_start_up_refusal(tmp_path: Path) -> None:
    state = StartupState()
    engine = _engine(tmp_path, state)
    with Session(engine) as session:
        with pytest.raises(OperationalError) as failed:
            session.exec(text("SELECT * FROM no_such_table"))
    assert refused_write_response(state, failed.value) is None
    state.begin(Phase.CHECKING)
    assert refused_write_response(state, failed.value) is None
    engine.dispose()


def test_a_read_only_failure_outside_a_start_is_not_hidden(tmp_path: Path) -> None:
    """A database file that is read-only on disk must not be answered with "still starting"."""
    clock = FakeClock()
    state = StartupState(clock=clock)
    engine = _engine(tmp_path, state)
    state.begin(Phase.CHECKING)
    with Session(engine) as session:
        with pytest.raises(OperationalError) as refused:
            session.exec(text("INSERT INTO note VALUES ('x')"))
    state.allow_writes()
    clock.now += READ_ONLY_GRACE_S + 1
    assert refused_write_response(state, refused.value) is None
    engine.dispose()
