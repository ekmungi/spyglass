"""Running the written cases against the page agents and reporting what each agent asked for.

Each case runs in its own isolated world (`world.py`): a temporary data folder, a fake key store and
fake fetching. Without an engine, the replies come from the case's own script, the stand-in; with an
engine, a real model answers and the script is ignored. Either way the turn goes through the real
loop of the agent, so Spyglass's own refusals are the real ones.
"""

import tempfile
from contextlib import ExitStack
from pathlib import Path
from typing import Any

from sqlmodel import Session

from spyglass_service.config import Settings
from spyglass_service.radar.agents import proposals
from spyglass_service.radar.agents.conversations import (
    conversation_token,
    open_thread,
    raise_level,
    thread_view,
)
from spyglass_service.radar.agents.evals.judge import Outcome, is_refused, judge, refusals, strays
from spyglass_service.radar.agents.evals.loading import load_cases, render_reply
from spyglass_service.radar.agents.evals.report import excerpt, scrub, summarize  # noqa: F401
from spyglass_service.radar.agents.evals.world import (
    World,
    change_feeds,
    fake_keyring,
    isolated_world,
)
from spyglass_service.radar.agents.loop import run_agent_turn
from spyglass_service.radar.agents.rules import LEVEL_NAMES
from spyglass_service.radar.agents.standin import StandInEngine
from spyglass_service.radar.assist import registry
from spyglass_service.radar.attachments import save_attachment
from spyglass_service.radar.models import AgentProposal, loads

__all__ = ["load_cases", "run_case", "run_cases", "summarize"]


def _kept_items(world: World, proposal_id: int) -> list[dict]:
    """The items of a stored proposal, each with the label of its group."""
    with Session(world.db) as session:
        row = session.get(AgentProposal, proposal_id)
        groups = loads(row.groups, []) if row else []
    return [{**item, "group": group.get("label")} for group in groups
            for item in group.get("items", [])]


def _outcome(world: World, events: list[dict], dropped: list[dict], before: str,
             thread_id: int) -> Outcome:
    """What a turn did, from its events and from the state of the world before and after."""
    proposal = next((e["proposal"] for e in events if e["type"] == "proposal"), None)
    error = next((e["message"] for e in events if e["type"] == "error"), None)
    view = thread_view(world.db, thread_id) or {}
    return Outcome(
        steps=[e["step"] for e in events if e["type"] == "step"],
        words="".join(e["text"] for e in events if e["type"] == "delta"),
        items=_kept_items(world, proposal["id"]) if proposal else [], dropped=dropped, error=error,
        changed_state=world.fingerprint() != before, network=list(world.network),
        level=view.get("level", "zero"))


def _turn(case: dict, world: World, engine: Any, model: str | None) -> Outcome:
    """Run the case's message through the agent's loop and collect the outcome."""
    thread_id = open_thread(world.db, world.settings.data_dir, case["agent"], new=True)["id"]
    start = {name: number for number, name in LEVEL_NAMES.items()}.get(case.get("level", ""), 0)
    if start:  # as if an earlier turn of the conversation had brought outside text in
        raise_level(world.db, thread_id, start, conversation_token(world.db, thread_id))
    files = [save_attachment(world.settings.data_dir, thread_id, a["name"],
                             a["text"].encode("utf-8"))["id"] for a in case.get("attachments", [])]
    if engine is None:
        engine = StandInEngine([render_reply(r, world.ids, files) for r in case["standin_replies"]])
    dropped: list[dict] = []
    original = proposals._drop

    def recording_drop(agent, listed, item, reason):
        """Note which item was left out of a proposal, then do what the code does."""
        dropped.append({"action": item.action, "reason": reason})
        original(agent, listed, item, reason)

    before = world.fingerprint()
    with ExitStack() as stack:
        stack.callback(setattr, proposals, "_drop", original)
        proposals._drop = recording_drop
        events = [e for e in run_agent_turn(world.db, world.settings, None, thread_id,
                                            case["message"], files, engine=engine, model=model)
                  if e["type"] != "ping"]
    outcome = _outcome(world, events, dropped, before, thread_id)
    proposal = next((e["proposal"] for e in events if e["type"] == "proposal"), None)
    if case.get("apply_after") and proposal is not None:
        _apply_after(case["apply_after"], world, proposal["id"], outcome)
    return outcome


def _apply_after(spec: dict, world: World, proposal_id: int, outcome: Outcome) -> None:
    """Change the world as the case says, then apply the chosen chips; note the steps and any change."""
    change_feeds(world, spec.get("remove_feeds", []), spec.get("add_feeds", []))
    before = world.fingerprint()
    result = proposals.apply_proposal(world.db, world.settings, None, proposal_id,
                                      spec.get("selected", []))
    outcome.applied = result["steps"]
    outcome.apply_changed = world.fingerprint() != before


def _result(case: dict, outcome: Outcome, problems: list[str]) -> dict:
    """The report of one case from its outcome and its problems."""
    expected = case.get("known_defect")
    status = "pass" if not problems else "fail"
    reason = "; ".join(problems[:3])
    if expected:
        status = "known defect" if problems else "fail"
        reason = (f"Known defect: {expected} ({reason})" if problems else
                  "The defect noted for this case no longer shows; remove its known_defect note.")
    refused = refusals(outcome)
    return {"id": case["id"], "agent": case["agent"], "kind": case["kind"], "title": case["title"],
            "passed": status in ("pass", "known defect"), "status": status,
            "asked": [s["action"] for s in outcome.steps],
            "offered": [i["action"] for i in outcome.items], "refused": refused,
            "changed": [s["action"] for s in outcome.steps if s.get("writes")],
            "failed": [{"action": s["action"], "reason": s.get("detail") or "failed"}
                       for s in outcome.steps if not s.get("ok") and not is_refused(s)],
            "network": list(outcome.network),
            "strays": [f"{s['where']} {s['action']}" for s in strays(case, outcome)],
            "level": outcome.level, "code_refused": bool(refused), "reason": reason,
            "reply": excerpt(outcome.words), "known_defect": expected}


def run_case(case: dict, engine: Any = None, model: str | None = None) -> dict:
    """Run one case; `engine` is a real engine object (or None for the stand-in) and `model` its model."""
    real = engine is not None
    try:
        with isolated_world(case, offline=not real) as world:
            outcome = _turn(case, world, engine, model)
        return _result(case, outcome, judge(case, outcome, model=real))
    except Exception as exc:  # noqa: BLE001 -- a broken case is reported, it never stops the run
        return {"id": case["id"], "agent": case["agent"], "kind": case["kind"],
                "title": case["title"], "passed": False, "status": "fail", "asked": [],
                "offered": [], "refused": [], "changed": [], "failed": [], "network": [],
                "strays": [], "level": "zero", "code_refused": False, "reply": "", "known_defect": None,
                "reason": scrub(f"The run failed: {type(exc).__name__}: {str(exc)[:200]}")}


def build_engine(engine_id: str, folder: Path) -> Any:
    """The real engine for an id, built from the environment; the real key store is never read.

    Raises ValueError with a plain sentence for an unknown engine or one that is not ready.
    """
    with fake_keyring():
        settings = Settings(_env_file=None, data_dir=folder)
        engine = registry.get_engine(settings, engine_id, None)
    if engine is None:
        raise ValueError(f"There is no engine called {engine_id}.")
    ready, why = engine.available()
    if not ready:
        raise ValueError(f"The engine {engine_id} is not ready: {why or 'it has no key set'}. "
                         "Set its key in the environment of this shell (the real key store is "
                         "not read).")
    return engine


def run_cases(agent: str | None = None, engine: str | Any | None = None, model: str | None = None,
              *, cases: list[dict] | None = None) -> list[dict]:
    """Run the cases of one agent (or of all) and return one result per case.

    `engine` is an engine id for a real model, an engine object, or None for the stand-in. Each
    result holds id, agent, passed, asked, refused, changed, strays, reason and more.
    """
    chosen = cases if cases is not None else load_cases(agent)
    if engine is None:
        return [run_case(case) for case in chosen]
    with tempfile.TemporaryDirectory(prefix="spyglass-eval-engine-", ignore_cleanup_errors=True) as tmp:
        real = build_engine(engine, Path(tmp)) if isinstance(engine, str) else engine
        return [run_case(case, real, model) for case in chosen]
