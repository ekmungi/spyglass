"""Fixtures for the page-agent tests: a database, settings in a temporary folder and a scripted engine."""

import json
from pathlib import Path

import pytest
from sqlmodel import Session, select

from spyglass_service.db import create_db_engine, init_db
from spyglass_service.radar.agents.conversations import open_thread
from spyglass_service.radar.agents.loop import run_agent_turn
from spyglass_service.radar.agents.standin import StandInEngine
from spyglass_service.radar.models import ActionLog

from ..test_assist_support import clean_assist_env, make_settings  # noqa: F401 -- autouse fixture


@pytest.fixture
def db(tmp_path: Path):
    """An empty database with every table, disposed afterwards."""
    engine = create_db_engine(tmp_path / "agents.db")
    init_db(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def settings(tmp_path: Path):
    """Settings that keep their data in the temporary folder."""
    return make_settings(tmp_path)


def block(payload) -> str:
    """One marked block holding `payload` as JSON."""
    return f"```spyglass-action\n{json.dumps(payload)}\n```"


def calls(*pairs) -> str:
    """A block asking for actions given as (name, args) pairs."""
    return block({"actions": [{"name": n, "args": a} for n, a in pairs]})


def proposal(items: list[dict], *, intro: str = "Pick what you want.", button: str = "Apply",
             label: str = "Changes") -> str:
    """A block offering one group of items."""
    return block({"proposal": {"intro": intro, "button": button,
                               "groups": [{"label": label, "items": items}]}})


def new_thread(db, settings, agent: str = "profile") -> int:
    """The id of a fresh conversation of `agent`."""
    return open_thread(db, Path(settings.data_dir), agent, new=True)["id"]


def run_turn(db, settings, thread_id: int, content: str, replies: list[str], *,
             attachment_ids: list[int] | None = None, chunk: int = 0):
    """Run one turn with the stand-in; return (events without pings, the stand-in)."""
    engine = StandInEngine(replies, chunk=chunk)
    events = [e for e in run_agent_turn(db, settings, None, thread_id, content,
                                        attachment_ids or [], engine=engine)
              if e["type"] != "ping"]
    return events, engine


def raise_to(db, thread_id: int, level: int) -> None:
    """Put a conversation at `level`, as if an earlier turn had brought outside text in."""
    from spyglass_service.radar.agents.conversations import conversation_token, raise_level

    raise_level(db, thread_id, level, conversation_token(db, thread_id))


def kinds(events: list[dict]) -> list[str]:
    """The type of each event."""
    return [e["type"] for e in events]


def words(events: list[dict]) -> str:
    """The text the deltas carried."""
    return "".join(e["text"] for e in events if e["type"] == "delta")


def write_log(db) -> list[ActionLog]:
    """Every row of the record of writes."""
    with Session(db) as session:
        return list(session.exec(select(ActionLog).order_by(ActionLog.id)))
