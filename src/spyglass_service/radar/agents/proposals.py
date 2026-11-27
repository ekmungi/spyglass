"""Proposals: checked when they arrive, stored with their calls, shown as labels, applied once.

Each item of a proposal carries the action and the inputs that choosing it runs. When a proposal
arrives, an item is dropped (and the drop logged) when its action is not on the agent's list, is not
a write of the agent's own pages, or its inputs fail the action's input model, or its address is not
a public web address; once the conversation has seen outside text (for the Profile agent always),
also when its address is not exactly one the reader wrote or one Spyglass returned.

Spyglass writes each item's label and detail from the action and its inputs (`chips`): every input
with a value is shown, whole; the model's own words are never shown on an item, and an item too long
to show is dropped. An item that points at a feed, a watched name, a subject or a section by its
number or key keeps what it pointed at; applying it is refused when the number now points at
something else. Applying needs the conversation the proposal was made in, with the same token. A
removal (lowering the retention counts as one) is never pre-selected and sits in a group of its own
labelled "Remove". The interface only ever receives labels and indexes.
"""

import dataclasses
import logging
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine as DbEngine
from sqlmodel import Session

from spyglass_service.radar.actions.log import short
from spyglass_service.radar.actions.registry import ActionContext, get_action, run_action
from spyglass_service.radar.actions.registry import ActionResult, strict_inputs
from spyglass_service.radar.agents import feed_checks
from spyglass_service.radar.agents.addresses import (
    address_key,
    address_problem,
    addresses_in,
    has_userinfo,
)
from spyglass_service.radar.agents.chips import (
    MAX_GROUP_LABEL,
    MAX_INTRO,
    MAX_LABEL,
    MAX_TEXT,
    item_detail,
    item_label,
    one_line,
    split_item,
)
from spyglass_service.radar.agents.definitions import Agent, actor_for, get_agent
from spyglass_service.radar.agents.labels import step_for
from spyglass_service.radar.agents.naming import (
    STORED_NAME_LABELS,
    TARGETED,
    removes,
    target_identity,
)
from spyglass_service.radar.agents.protocol import MAX_ITEMS, Proposal, ProposalItem
from spyglass_service.radar.models import AgentProposal, AssistThread, dumps, loads, utcnow

logger = logging.getLogger(__name__)

NOTHING_SELECTED = "Nothing was selected, so nothing was changed."
TARGET_CHANGED = ("What this item pointed at has changed since it was offered, so nothing was done. "
                  "Ask again for a new proposal.")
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
    "userinfo": "the address must not hold a user name or password",
    "bad_address": "the address is not a public web address, or is too long",
    "not_given": ("after outside text was seen, only an address the reader wrote or one Spyglass "
                  "returned can be offered"),
    "too_long": "it is too long to show",
    "no_target": "it points at nothing that exists",
    "failed_check": "Spyglass tested that address in this conversation and it did not work as a feed",
    "too_many": f"a proposal shows at most {MAX_ITEMS} items",
}


@dataclass(frozen=True)
class CheckedProposal:
    """A proposal after the check: the kept groups as stored JSON-able data, and the drops."""

    intro: str
    button: str
    groups: list[dict]
    dropped: list[str]
    # Whether Spyglass took something from outside to write a kept chip (a stored source's name, a
    # feed's checks); the loop then raises the conversation's level before the reply ends.
    outside: bool = False

    @property
    def item_count(self) -> int:
        """How many items were kept."""
        return sum(len(g["items"]) for g in self.groups)


def _strict_args(action, args: dict) -> dict | None:
    """The inputs as the action reads them, or None when they need converting or are unknown.

    The one strict check of `registry.strict_inputs`, which the loop also applies to a direct call,
    so the chip, which is written from these values, and the call, which runs them, read the same.
    """
    return strict_inputs(action, args)


def _drop_reason(agent: Agent, item: ProposalItem, allowed: frozenset[str] | None) -> str | None:
    """Why `item` may not be offered by `agent`, or None when it may (its inputs already strict).

    `allowed` are the addresses an item may hold (in `address_key` spelling); None allows any public one.
    """
    try:
        action = get_action(item.action)
    except KeyError:
        return "unknown"
    if item.action not in agent.actions:
        return "not_allowed"
    if not action.writes or action.page not in agent.write_pages:
        return "not_write"
    if _strict_args(action, item.args) is None:
        return "bad_inputs"
    addresses = addresses_in(item.args)
    if any(has_userinfo(a) for a in addresses):
        return "userinfo"
    if any(address_problem(a) for a in addresses):
        return "bad_address"
    if allowed is not None and not all(address_key(a) in allowed for a in addresses):
        return "not_given"
    return None


def _shown_item(item: ProposalItem, label: str, detail: str | None, target: str | None,
                removal: bool, extra: dict | None = None) -> dict:
    """A kept item as stored: Spyglass's label and detail, the choice, the call and its target.

    `extra` holds what Spyglass adds to a feed chip: its kind tag and the checks that passed.
    """
    stored = {"label": label, "detail": detail,
              "selected": bool(item.selected) and not removal,
              "action": item.action, "args": dict(item.args), **(extra or {})}
    if item.action in TARGETED:
        stored["target"] = target
    return stored


def _text_and_target(ctx: ActionContext | None, item: ProposalItem
                     ) -> tuple[str, str | None, str | None, str | None]:
    """(label, detail, target, drop reason) of an item that passed the checks of its action."""
    label = item_label(ctx, item.action, item.args)
    detail = item_detail(ctx, item.action, item.args)
    if len(label) > MAX_LABEL or len(detail or "") > MAX_TEXT:
        return label, detail, None, "too_long"
    if item.action not in TARGETED:
        return label, detail, None, None
    target = target_identity(ctx, item.action, item.args) if ctx is not None else None
    return label, detail, target, None if target else "no_target"


def _with_strict_args(item: ProposalItem) -> ProposalItem:
    """The item with its inputs as the action reads them, when they pass the strict check."""
    try:
        clean = _strict_args(get_action(item.action), item.args)
    except KeyError:
        return item
    return dataclasses.replace(item, args=clean) if clean is not None else item


def _drop(agent: Agent, dropped: list[str], item: ProposalItem, reason: str) -> None:
    """Count a dropped item and log it by action name and reason only."""
    dropped.append(reason)
    logger.warning("Dropped an item of a proposal of the %s agent: %s (%s)",
                   agent.name, short(item.action), reason)


def _with_checks(item: ProposalItem, detail: str | None, checks: dict[str, dict] | None,
                 now: datetime | None) -> tuple[ProposalItem, str | None, dict, str | None]:
    """A feed chip with the checks of Spyglass's own tests in the conversation; others unchanged."""
    if item.action != feed_checks.CHECKED:
        return item, detail, {}, None
    item, detail, extra, reason = feed_checks.annotate(item, detail, checks or {},
                                                       now or datetime.now(UTC))
    if not reason and len(detail or "") > MAX_TEXT:
        reason = "too_long"
    return item, detail, extra, reason


def check_proposal(agent: Agent, proposal: Proposal, allowed: frozenset[str] | None = None,
                   ctx: ActionContext | None = None, checks: dict[str, dict] | None = None,
                   now: datetime | None = None) -> CheckedProposal:
    """Keep the items `agent` may offer; `allowed` (the addresses an item may hold) is given once
    the address rule applies.

    A settings change with several values becomes one item per value. An item whose label or detail,
    written by Spyglass, would be longer than the limit is dropped, never shortened. `ctx` lets the
    labels name a feed or a watched name by its id and records what an id points at (an item that
    points at nothing is dropped). `checks` are Spyglass's own feed tests of the conversation: a
    feed chip shows the checks that passed, a feed whose test failed is dropped, and one never
    tested is not chosen in advance (`feed_checks`). Feed chips of one group are ordered by kind.
    Groups left without items are removed, and removals are gathered at the end in a group of their
    own.
    """
    groups: list[dict] = []
    removals: list[dict] = []
    dropped: list[str] = []
    count = 0
    outside = False
    for group in proposal.groups:
        kept = []
        for item in (part for whole in group.items for part in split_item(whole)):
            item = _with_strict_args(item)
            reason = _drop_reason(agent, item, allowed)
            label = detail = target = None
            extra: dict = {}
            if not reason:
                label, detail, target, reason = _text_and_target(ctx, item)
            if not reason:
                item, detail, extra, reason = _with_checks(item, detail, checks, now)
            if not reason and count >= MAX_ITEMS:
                reason = "too_many"
            if reason:
                _drop(agent, dropped, item, reason)
                continue
            count += 1
            outside = outside or _took_from_outside(item, extra)
            removal = removes(ctx, item.action, item.args)
            (removals if removal else kept).append(
                _shown_item(item, label, detail, target, removal, extra))
        if kept:
            groups.append({"label": one_line(group.label, MAX_GROUP_LABEL),
                           "items": feed_checks.order_by_kind(kept)})
    if removals:
        groups.append({"label": "Remove", "items": removals})
    return CheckedProposal(one_line(proposal.intro, MAX_INTRO),
                           one_line(proposal.button, MAX_GROUP_LABEL), groups, dropped, outside)


def _took_from_outside(item: ProposalItem, extra: dict) -> bool:
    """Whether Spyglass wrote this chip from something outside: a stored name, or a feed's checks."""
    checks = extra.get("checks")
    return item.action in STORED_NAME_LABELS or bool(checks and checks != [feed_checks.UNTESTED])


def drop_summary(dropped: list[str]) -> str:
    """The reasons for dropped items with their counts, for the model."""
    counts: dict[str, int] = {}
    for reason in dropped:
        counts[reason] = counts.get(reason, 0) + 1
    return "; ".join(f"{n} because {DROP_REASONS.get(r, r)}" for r, n in counts.items())


def new_row(thread_id: int, agent: Agent, checked: CheckedProposal) -> AgentProposal:
    """An unsaved row for a checked proposal; storing the answer gives it its id, message and token."""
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
            shown = {"index": index, "label": item.get("label", ""),
                     "detail": item.get("detail"), "selected": bool(item.get("selected"))}
            # A feed chip also carries its kind tag and its checks, both written by Spyglass.
            shown.update({k: item[k] for k in ("tag", "checks") if k in item})
            items.append(shown)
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


def _target_moved(ctx: ActionContext, item: dict) -> bool:
    """Whether a targeted item's number or key now points at something else than when it was offered."""
    if item.get("action") not in TARGETED:
        return False
    now = target_identity(ctx, item["action"], item.get("args") or {})
    return now is None or now != item.get("target")


def apply_proposal(db: DbEngine, settings: Any, app_state: Any, proposal_id: int,
                   selected: list[int], *, actor: str | None = None) -> dict:
    """Run exactly the stored calls of the chosen items, once, in order; return the result.

    Each call goes through `run_action` with the agent's own list as `allowed` and an actor that
    names the agent. The result is `{"applied": True, "steps": [...], "message": ...}`. A second
    apply, also one at the same moment, changes nothing and returns the first result. Raises
    ProposalNotFound for an unknown proposal, or one whose conversation was replaced, and
    ProposalChoiceError for an index outside it (before anything runs). An item whose number now
    points at something else than when it was offered is not run; its step says why.
    """
    with _lock_for(proposal_id):
        with Session(db) as session:
            row = session.get(AgentProposal, proposal_id)
            if row is None:
                raise ProposalNotFound(proposal_id)
            if row.applied:
                return _applied_result(row)
            agent = get_agent(row.agent)
            thread = session.get(AssistThread, row.thread_id)
            if agent is None or thread is None or thread.agent_token != row.thread_token:
                raise ProposalNotFound(proposal_id)
            items = stored_items(row)
            chosen = _chosen(list(selected), len(items))
            thread_id, groups = row.thread_id, loads(row.groups, [])
        ctx = ActionContext(db, settings, app_state, thread_id=thread_id)
        steps = []
        for index in chosen:
            item = items[index]
            if _target_moved(ctx, item):
                result = ActionResult(False, None, TARGET_CHANGED)
            else:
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
