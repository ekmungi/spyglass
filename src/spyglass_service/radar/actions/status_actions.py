"""The status action: what is set up, how the last collection went, and which sources are failing and why."""

from pydantic import BaseModel, ConfigDict
from sqlmodel import Session, select

from spyglass_service.models import Feed, RunLog
from spyglass_service.radar.actions.registry import Action, ActionContext, register
from spyglass_service.radar.collector_labels import COLLECTOR_LABELS, LEGACY_LABELS
from spyglass_service.radar.setup_state import setup_state

PAGE = "status"
# A run's status that means the source worked, was not due or has not finished.
_NOT_FAILING = {"ok", "skipped", "running"}
# How many of the newest run rows are read to find each source's latest run.
_RUN_ROWS = 600


class NoInput(BaseModel):
    """An action that takes nothing: a field given anyway is an error."""

    model_config = ConfigDict(extra="forbid")


def _label(key: str) -> str:
    """The reader's name for a collector, or its key when it has none."""
    return COLLECTOR_LABELS.get(key) or LEGACY_LABELS.get(key) or key


def _latest_runs(session: Session) -> dict[str, RunLog]:
    """The newest run of each collector (radar:* sources and the engine's own feed and Raindrop runs)."""
    rows = session.exec(select(RunLog).order_by(RunLog.id.desc()).limit(_RUN_ROWS)).all()  # type: ignore[attr-defined]
    latest: dict[str, RunLog] = {}
    for row in rows:
        key = row.source.removeprefix("radar:") if row.source.startswith("radar:") else row.source
        if row.source.startswith("radar:") or key in LEGACY_LABELS:
            latest.setdefault(key, row)
    return latest


def _when(run: RunLog) -> str:
    """When a run finished (or started), as ISO text."""
    return (run.finished_at or run.started_at).isoformat()


def _status(ctx: ActionContext, args: NoInput) -> dict:
    """The set-up state, the last collection and each failing source with its reason."""
    state = setup_state(ctx.engine, ctx.settings)
    with Session(ctx.engine) as session:
        runs = _latest_runs(session)
        broken_feeds = session.exec(select(Feed).where(Feed.enabled == True,  # noqa: E712 -- SQL
                                                       Feed.last_fetch_status == "error")
                                    .order_by(Feed.name)).all()
    collectors = [{"key": key, "name": _label(key), "status": run.status, "detail": run.detail,
                   "at": _when(run)} for key, run in sorted(runs.items())]
    failing = [{"kind": "collector", "name": c["name"], "reason": c["detail"] or "It failed without a reason."}
               for c in collectors if c["status"] not in _NOT_FAILING]
    failing += [{"kind": "feed", "name": f.name, "reason": f.last_error or "It failed without a reason."}
                for f in broken_feeds]
    last = max((_when(run) for run in runs.values()), default=None)
    return {"setup": state,
            "last_collection": {"at": last, "collectors": collectors} if collectors else None,
            "failing": failing}


register(Action("status_read", PAGE,
                "Read whether Spyglass is set up, when it last collected, and which sources fail and why.",
                NoInput, False, _status))
