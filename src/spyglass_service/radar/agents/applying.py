"""Applying a proposal: the chosen items, the reader's changes of their fields and the reader's own rows.

Applying needs the conversation the proposal was made in, with the same token, and happens once: a
second apply, also one at the same moment, changes nothing and returns the first result. Each call
goes through `run_action` with the agent's own list as `allowed`, so the checks of the action itself
decide what is written. A change of a field is read by `edits.merged_args` and a filled-in row by
`edits.added_args`. Every value of the reader's own is checked before anything runs: when one cannot
be taken, nothing is written and the proposal stays open, so the reader corrects it and presses
again. A value of the reader's own can also be refused only while it is written (an address that is
no feed, a name that exists already). Then the rest is written and remembered, the proposal stays
open as well, and the next press runs only what is still to do (`apply_parts`). A proposal closes
when a press ends without such a refusal; the stored proposal then holds everything that was
written, so the conversation shows it.
"""

import threading
from typing import Any

from sqlalchemy import Engine as DbEngine
from sqlmodel import Session, select

from spyglass_service.radar.actions.registry import (
    ActionContext,
    ActionResult,
    input_problem,
    run_action,
)
from spyglass_service.radar.agents import apply_parts as parts
from spyglass_service.radar.agents import edits as edit_rules
from spyglass_service.radar.agents.chips import item_detail, item_label
from spyglass_service.radar.agents.definitions import actor_for, get_agent
from spyglass_service.radar.agents.labels import step_for
from spyglass_service.radar.agents.naming import TARGETED, target_identity
from spyglass_service.radar.models import AgentProposal, AssistThread, dumps, loads, utcnow
from spyglass_service.radar.source_ties import KIND_LABELS

NOTHING_SELECTED = "Nothing was selected, so nothing was changed."
TARGET_CHANGED = ("What this item pointed at has changed since it was offered, so nothing was done. "
                  "Ask again for a new proposal.")
# Only the newest proposal of a conversation can be applied, so that an earlier one and the one
# that took its place are never both written.
REPLACED = "A newer proposal in this conversation replaced this one. Use the newer one."
# Said when a value the reader changed or typed cannot be taken; the steps beside it say which and why.
NOT_WRITTEN = ("Nothing was written, because a value you changed or added cannot be taken. "
               "Correct it and press again.")
# Added to the count of changes when a value of the reader's own was refused while it was written.
CORRECT_IT = "Correct the value the steps name and press again, or switch it off."
# The most rows of the reader's own one apply takes.
MAX_ADDED = 20
# The action a filled-in row of each kind runs.
ADD_ACTIONS = {"area": "profile_add_section", "avoid": "profile_add_avoid", "feed": "sources_add_feed"}
# One lock per proposal: two applies of the same proposal run one after the other, so the second
# finds the first one's result; applies of different proposals do not wait for each other.
_LOCKS: dict[int, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


class ProposalNotFound(LookupError):
    """No proposal has that id (or its agent no longer exists)."""


class ProposalChoiceError(ValueError):
    """The choice does not belong to the proposal; the message is a plain sentence."""


def stored_items(row: AgentProposal) -> list[dict]:
    """Every stored item of a proposal in index order, across its groups."""
    return [item for group in loads(row.groups, []) for item in group.get("items", [])]


def _lock_for(proposal_id: int) -> threading.Lock:
    """The lock of one proposal."""
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(proposal_id, threading.Lock())


def _applied_result(row: AgentProposal) -> dict:
    """The stored result of the first apply."""
    return {"applied": True, "steps": loads(row.applied_steps, []), "message": row.applied_message}


def _in_range(index: object, count: int) -> bool:
    """Whether `index` is a whole number that points into a list of `count` entries."""
    return isinstance(index, int) and not isinstance(index, bool) and 0 <= index < count


def chosen_indexes(selected: list[int], count: int) -> list[int]:
    """The chosen indexes, once each and in the proposal's order; raises for one that is not in it."""
    if any(not _in_range(i, count) for i in selected):
        raise ProposalChoiceError("That choice is not part of this proposal.")
    return sorted(set(selected))


def field_changes(edits: dict | None, count: int) -> dict[int, dict]:
    """The reader's changes by item index; raises for an index that is not in the proposal."""
    edits = edits or {}
    if any(not _in_range(i, count) for i in edits):
        raise ProposalChoiceError("That change is not part of this proposal.")
    return dict(edits)


def own_rows(added: list[dict] | None, groups: list[dict]) -> list[tuple[int, dict, Any]]:
    """The reader's own rows as (group index, the group's template, the values typed).

    Raises ProposalChoiceError for more rows than one apply takes, and for a row whose group is not
    in the proposal or takes no row of the reader's own.
    """
    added = added or []
    if len(added) > MAX_ADDED:
        raise ProposalChoiceError(f"At most {MAX_ADDED} rows of your own can be added at once.")
    out = []
    for row in added:
        group = row.get("group") if isinstance(row, dict) else None
        template = groups[group].get("add") if _in_range(group, len(groups)) else None
        if not isinstance(template, dict) or template.get("kind") not in ADD_ACTIONS:
            raise ProposalChoiceError("That row does not belong to this proposal.")
        out.append((group, template, row.get("values")))
    return out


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


def _target_moved(ctx: ActionContext, item: dict) -> bool:
    """Whether a targeted item's number or key now points at something else than when it was offered."""
    if item.get("action") not in TARGETED:
        return False
    now = target_identity(ctx, item["action"], item.get("args") or {})
    return now is None or now != item.get("target")


def _rewritten(ctx: ActionContext, item: dict, args: dict) -> dict:
    """A stored item with new inputs: its label, detail, fields and kind word written again from them."""
    action = item["action"]
    out = {**item, "args": args, "label": item_label(ctx, action, args),
           "detail": item_detail(ctx, action, args)}
    fields = edit_rules.fields_for(ctx, action, args, item.get("options"))
    if fields:
        out["fields"] = fields
    if "tag" in item or args.get("kind") in KIND_LABELS:
        out = {k: v for k, v in out.items() if k != "tag"}
        if args.get("kind") in KIND_LABELS:
            out["tag"] = KIND_LABELS[args["kind"]]
    return out


def changed_args(item: dict, change: object) -> dict:
    """The inputs of a stored item with the reader's change of its fields; nothing is run.

    Raises EditRefused, with the sentence for the reader, for a value the row did not show as a
    field (a removal shows none) and for a value in a form its field does not have.
    """
    shown = {field.get("key") for field in item.get("fields") or [] if isinstance(field, dict)}
    if not isinstance(change, dict) or set(change) - shown:
        raise edit_rules.EditRefused(edit_rules.NOT_A_FIELD)
    try:
        return edit_rules.merged_args(item["action"], item.get("args") or {}, change)
    except edit_rules.EditRefused:
        raise
    except (TypeError, ValueError) as exc:  # a value of a form no check foresaw: refused, never an error
        raise edit_rules.EditRefused(edit_rules.WRONG_FORM) from exc


def reader_refusals(items: list[dict], chosen: list[int], changes: dict[int, dict],
                    rows: list[tuple[int, dict, Any]]) -> list[dict]:
    """The steps for the reader's own values that cannot be taken; empty when all of them can.

    The change of each chosen item and each filled-in row is read as an apply reads it and then
    checked against the inputs its action takes, without running anything. An apply that finds one
    writes nothing, so the reader is never left with a proposal that is used up and a value that
    was not written.
    """
    steps = []
    for index in chosen:
        if index not in changes:
            continue
        item = items[index]
        args = item.get("args") or {}
        try:
            args = changed_args(item, changes[index])
            problem = input_problem(item["action"], args)
        except edit_rules.EditRefused as exc:
            problem = str(exc)
        if problem:
            steps.append(step_for(item["action"], args, ActionResult(False, None, problem, True)))
    for _group, template, values in rows:
        action, args = ADD_ACTIONS[template["kind"]], None
        try:
            action, args = edit_rules.added_args(template, values)
            problem = input_problem(action, args)
        except edit_rules.EditRefused as exc:
            problem = str(exc)
        except (TypeError, ValueError):  # a value of a form no check foresaw: refused, never an error
            problem = edit_rules.WRONG_FORM
        if problem:
            steps.append(step_for(action, args, ActionResult(False, None, problem, True)))
    return steps


def _run_item(ctx: ActionContext, item: dict, change: dict | None, actor: str,
              allowed: frozenset[str]) -> tuple[dict, dict | None]:
    """Run one chosen item, with the reader's change when there is one.

    Returns (the step, the item as it is stored afterwards or None when it stays as it was).
    """
    action, args = item["action"], item.get("args") or {}
    if _target_moved(ctx, item):
        return step_for(action, args, ActionResult(False, None, TARGET_CHANGED)), None
    if change is None:
        return step_for(action, args, run_action(ctx, action, args, actor=actor, allowed=allowed)), None
    try:
        merged = changed_args(item, change)
    except edit_rules.EditRefused as exc:
        return step_for(action, args, ActionResult(False, None, str(exc))), None
    result = run_action(ctx, action, merged, actor=actor, allowed=allowed)
    return step_for(action, merged, result), _rewritten(ctx, item, merged) if result.ok else None


def _run_row(ctx: ActionContext, template: dict, values: Any, actor: str,
             allowed: frozenset[str]) -> tuple[dict, dict | None]:
    """Run one row the reader filled in. Returns (the step, the new stored item or None when refused)."""
    try:
        action, args = edit_rules.added_args(template, values)
    except edit_rules.EditRefused as exc:
        return step_for(ADD_ACTIONS[template["kind"]], None, ActionResult(False, None, str(exc))), None
    except (TypeError, ValueError):  # a value of a form no check foresaw: refused, never an error
        return step_for(ADD_ACTIONS[template["kind"]], None,
                        ActionResult(False, None, edit_rules.WRONG_FORM)), None
    result = run_action(ctx, action, args, actor=actor, allowed=allowed)
    stored = _rewritten(ctx, {"action": action, "selected": True}, args) if result.ok else None
    return step_for(action, args, result), stored


def was_replaced(session: Session, row: AgentProposal) -> bool:
    """Whether the same conversation holds a proposal made after `row`, which closes `row`."""
    newer = select(AgentProposal.id).where(AgentProposal.thread_id == row.thread_id,
                                           AgentProposal.thread_token == row.thread_token,
                                           AgentProposal.id > row.id)
    return session.exec(newer).first() is not None


def _open_result(steps: list[dict], message: str, done: set[int], added_done: list[int]) -> dict:
    """The answer of a press that leaves the proposal open.

    `done` are the indexes of the items written so far, and `added_done` the places, among the rows
    this press sent, of the rows it wrote; the page locks the first and takes the second away.
    """
    return {"applied": False, "steps": steps, "message": message, "done": sorted(done),
            "added_done": added_done}


def _save(db: DbEngine, proposal_id: int, **values: Any) -> None:
    """Store new values on a proposal's row; a row that is gone is left alone."""
    with Session(db) as session:
        row = session.get(AgentProposal, proposal_id)
        if row is not None:
            for name, value in values.items():
                setattr(row, name, value)
            session.add(row)
            session.commit()


def apply_proposal(db: DbEngine, settings: Any, app_state: Any, proposal_id: int,
                   selected: list[int], *, edits: dict | None = None, added: list[dict] | None = None,
                   actor: str | None = None) -> dict:
    """Run the stored calls of the chosen items and the reader's own rows; return the result.

    `edits` holds the reader's changes of fields by item index; a change for an item that was not
    chosen is ignored. `added` holds rows the reader filled in, each `{"group": n, "values": {...}}`.
    An item an earlier press wrote is never run or changed again.

    A press that closes the proposal answers `{"applied": True, "steps": [...], "message": ...}`
    with every step since the proposal was offered: the chosen items in order, then the reader's
    own rows. A second call then returns that same result. A press that leaves it open answers
    `{"applied": False, ...}` (`_open_result`): either a value of the reader's own cannot be taken,
    and nothing was written, or one was refused while it was written, and the rest was written.

    Raises ProposalNotFound for an unknown proposal, or one whose conversation was replaced, and
    ProposalChoiceError for an index, a change or a row outside it (before anything runs). An item
    whose number now points at something else than when it was offered is not run; its step says why.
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
            if was_replaced(session, row):
                raise ProposalChoiceError(REPLACED)
            items, groups = stored_items(row), loads(row.groups, [])
            done = parts.done_indexes(items)
            chosen = [i for i in chosen_indexes(list(selected), len(items)) if i not in done]
            changes, rows = field_changes(edits, len(items)), own_rows(added, groups)
            thread_id = row.thread_id
        refused = reader_refusals(items, chosen, changes, rows)
        if refused:
            return _open_result(refused, NOT_WRITTEN, done, [])
        ctx = ActionContext(db, settings, app_state, thread_id=thread_id)
        who = actor or actor_for(agent)
        step_of, rewritten, retry = {}, {}, False
        for index in chosen:
            step, stored = _run_item(ctx, items[index], changes.get(index), who, agent.actions)
            step_of[index] = step
            if stored is not None:
                rewritten[index] = stored
            # Only a value the reader changed can be corrected by the reader; an item whose target
            # moved needs a new proposal, whatever the reader typed.
            retry = retry or (not step["ok"] and index in changes and step["detail"] != TARGET_CHANGED)
        ran = [(group, *_run_row(ctx, template, values, who, agent.actions))
               for group, template, values in rows]
        row_steps = [step for _g, step, stored in ran if stored is not None]
        if retry or any(stored is None for _g, _s, stored in ran):
            written = {index: step for index, step in step_of.items() if step["ok"]}
            new_rows = [(group, stored, step) for group, step, stored in ran if stored is not None]
            _save(db, proposal_id, groups=dumps(parts.marked(groups, written, rewritten, new_rows)))
            steps = [*step_of.values(), *row_steps,
                     *(step for _g, step, stored in ran if stored is None)]
            return _open_result(steps, f"{_message(steps)} {CORRECT_IT}", done | set(written),
                                [n for n, (_g, _s, stored) in enumerate(ran) if stored is not None])
        earlier = parts.earlier_rows(groups)
        every = sorted(done | set(chosen))
        steps = [*(step_of[i] if i in step_of else parts.done_step(items[i]) for i in every),
                 *(step for _g, _stored, step in earlier), *row_steps]
        new_groups, applied = parts.stored_after(
            groups, every, rewritten,
            [*((group, stored) for group, stored, _step in earlier),
             *((group, stored) for group, _step, stored in ran)])
        message = _message(steps)
        _save(db, proposal_id, applied=True, applied_at=utcnow(), selected=dumps(applied),
              groups=dumps(new_groups), applied_steps=dumps(steps), applied_message=message)
        return {"applied": True, "steps": steps, "message": message}
