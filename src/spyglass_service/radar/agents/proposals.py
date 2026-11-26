"""Proposals: checked when they arrive, stored with their calls, shown as labels, applied once.

Each item of a proposal carries the action and the inputs that choosing it runs. When a proposal
arrives, an item is dropped (and the drop logged) when its action is not on the agent's list, is not
a write of the agent's own pages, or its inputs fail the action's input model. An item that holds an
address gets a detail written by Spyglass (the address's host and path), never the model's, and is
dropped when the address is not a public web address; after the turn read material, it is also
dropped when the reader did not name its host. The interface only ever receives labels and indexes.
"""

import logging
import threading
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError
from sqlalchemy import Engine as DbEngine
from sqlmodel import Session

from spyglass_service.radar.actions.log import short
from spyglass_service.radar.actions.registry import ActionContext, get_action, run_action
from spyglass_service.radar.agents.addresses import (
    address_problem,
    addresses_in,
    host_allowed,
    shown_address,
)
from spyglass_service.radar.agents.definitions import Agent, actor_for, get_agent
from spyglass_service.radar.agents.labels import step_for
from spyglass_service.radar.agents.protocol import Proposal, ProposalItem
from spyglass_service.radar.models import AgentProposal, dumps, loads, utcnow

logger = logging.getLogger(__name__)

NOTHING_SELECTED = "Nothing was selected, so nothing was changed."
# One lock per proposal: two applies of the same proposal run one after the other, so the second
# finds the first one's result; applies of different proposals do not wait for each other.
_LOCKS: dict[int, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


class ProposalNotFound(LookupError):
    """No proposal has that id (or its agent no longer exists)."""


class ProposalChoiceError(ValueError):
    """The chosen indexes do not belong to the proposal; the message is a plain sentence."""

# Why an item was dropped, as the model is told.
DROP_REASONS = {
    "unknown": "there is no action with that name",
    "not_allowed": "the action is not one you may offer",
    "not_write": "the action does not change one of your pages",
    "bad_inputs": "the inputs are not valid",
    "bad_address": "the address is not a public web address, holds a user name or password, "
                   "or is too long",
    "unnamed_host": "after reading a page or a file, only addresses the reader gave can be offered",
}


@dataclass(frozen=True)
class CheckedProposal:
    """A proposal after the check: the kept groups as stored JSON-able data, and the drops."""

    intro: str
    button: str
    groups: list[dict]
    dropped: list[str]

    @property
    def item_count(self) -> int:
        """How many items were kept."""
        return sum(len(g["items"]) for g in self.groups)


def _drop_reason(agent: Agent, item: ProposalItem, named: frozenset[str] | None) -> str | None:
    """Why `item` may not be offered by `agent`, or None when it may."""
    try:
        action = get_action(item.action)
    except KeyError:
        return "unknown"
    if item.action not in agent.actions:
        return "not_allowed"
    if not action.writes or action.page not in agent.write_pages:
        return "not_write"
    try:
        action.input_model.model_validate(item.args)
    except ValidationError:
        return "bad_inputs"
    addresses = addresses_in(item.args)
    if any(address_problem(a) for a in addresses):
        return "bad_address"
    if named is not None and not all(host_allowed(a, named) for a in addresses):
        return "unnamed_host"
    return None


def check_proposal(agent: Agent, proposal: Proposal,
                   named_hosts: frozenset[str] | None = None) -> CheckedProposal:
    """Keep the items `agent` may offer; `named_hosts` is given when the turn read material.

    An item whose inputs hold an address shows that address's host and path as its detail.
    Groups left without items are removed. Each drop is logged by action name and reason only.
    """
    groups: list[dict] = []
    dropped: list[str] = []
    for group in proposal.groups:
        kept = []
        for item in group.items:
            reason = _drop_reason(agent, item, named_hosts)
            if reason:
                dropped.append(reason)
                logger.warning("Dropped an item of a proposal of the %s agent: %s (%s)",
                               agent.name, short(item.action), reason)
                continue
            addresses = addresses_in(item.args)
            detail = shown_address(addresses) if addresses else item.detail
            kept.append({"label": item.label, "detail": detail or None,
                         "selected": bool(item.selected), "action": item.action,
                         "args": dict(item.args)})
        if kept:
            groups.append({"label": group.label, "items": kept})
    return CheckedProposal(proposal.intro, proposal.button, groups, dropped)


def drop_summary(dropped: list[str]) -> str:
    """The reasons for dropped items with their counts, for the model."""
    counts: dict[str, int] = {}
    for reason in dropped:
        counts[reason] = counts.get(reason, 0) + 1
    return "; ".join(f"{n} because {DROP_REASONS.get(r, r)}" for r, n in counts.items())


def new_row(thread_id: int, agent: Agent, checked: CheckedProposal) -> AgentProposal:
    """An unsaved row for a checked proposal; the caller links it to its message and saves it."""
    return AgentProposal(thread_id=thread_id, agent=agent.name, intro=checked.intro,
                         button=checked.button, groups=dumps(checked.groups))


def stored_items(row: AgentProposal) -> list[dict]:
    """Every stored item of a proposal in index order, across its groups."""
    return [item for group in loads(row.groups, []) for item in group.get("items", [])]


def proposal_view(row: AgentProposal) -> dict:
    """The proposal as the interface receives it: labels and indexes, never actions or inputs."""
    groups, index = [], 0
    for group in loads(row.groups, []):
        items = []
        for item in group.get("items", []):
            items.append({"index": index, "label": item.get("label", ""),
                          "detail": item.get("detail"), "selected": bool(item.get("selected"))})
            index += 1
        groups.append({"label": group.get("label", ""), "items": items})
    return {"id": row.id, "intro": row.intro, "groups": groups, "button": row.button,
            "applied": bool(row.applied), "applied_steps": loads(row.applied_steps, [])}


def _lock_for(proposal_id: int) -> threading.Lock:
    """The lock of one proposal."""
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(proposal_id, threading.Lock())


def _applied_result(row: AgentProposal) -> dict:
    """The stored result of the first apply."""
    return {"applied": True, "steps": loads(row.applied_steps, []), "message": row.applied_message}


def _chosen(selected: list[int], count: int) -> list[int]:
    """The chosen indexes, once each and in the proposal's order; raises for one that is not in it."""
    if any(not isinstance(i, int) or isinstance(i, bool) or i < 0 or i >= count for i in selected):
        raise ProposalChoiceError("That choice is not part of this proposal.")
    return sorted(set(selected))


def _message(steps: list[dict]) -> str:
    """The sentence that says what an apply did."""
    if not steps:
        return NOTHING_SELECTED
    made = sum(1 for s in steps if s["ok"])
    failed = len(steps) - made
    said = f"Made {made} change{'s' if made != 1 else ''}." if made else "Nothing was changed."
    if failed:
        said += f" {failed} could not be made; the steps say why."
    return said


def _with_choice(groups: list[dict], chosen: set[int]) -> list[dict]:
    """The stored groups with each item's `selected` set to the choice that was applied."""
    out, index = [], 0
    for group in groups:
        items = []
        for item in group.get("items", []):
            items.append({**item, "selected": index in chosen})
            index += 1
        out.append({**group, "items": items})
    return out


def apply_proposal(db: DbEngine, settings: Any, app_state: Any, proposal_id: int,
                   selected: list[int], *, actor: str | None = None) -> dict:
    """Run exactly the stored calls of the chosen items, once, in order; return the result.

    Each call goes through `run_action` with the agent's own list as `allowed` and an actor that
    names the agent. The result is `{"applied": True, "steps": [...], "message": ...}`. A second
    apply, also one at the same moment, changes nothing and returns the first result. Raises
    ProposalNotFound for an unknown proposal and ProposalChoiceError for an index outside it
    (before anything runs).
    """
    with _lock_for(proposal_id):
        with Session(db) as session:
            row = session.get(AgentProposal, proposal_id)
            if row is None:
                raise ProposalNotFound(proposal_id)
            if row.applied:
                return _applied_result(row)
            agent = get_agent(row.agent)
            if agent is None:
                raise ProposalNotFound(proposal_id)
            items = stored_items(row)
            chosen = _chosen(list(selected), len(items))
            thread_id, groups = row.thread_id, loads(row.groups, [])
        ctx = ActionContext(db, settings, app_state, thread_id=thread_id)
        steps = []
        for index in chosen:
            item = items[index]
            result = run_action(ctx, item["action"], item.get("args") or {},
                                actor=actor or actor_for(agent), allowed=agent.actions)
            steps.append(step_for(item["action"], item.get("args"), result))
        message = _message(steps)
        with Session(db) as session:
            row = session.get(AgentProposal, proposal_id)
            if row is not None:
                row.applied, row.applied_at = True, utcnow()
                row.selected = dumps(chosen)
                row.groups = dumps(_with_choice(groups, set(chosen)))
                row.applied_steps, row.applied_message = dumps(steps), message
                session.add(row)
                session.commit()
        return {"applied": True, "steps": steps, "message": message}
