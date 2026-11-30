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
labelled "Remove". The interface receives labels, indexes and, for the values the reader may change
before the press, fields written by Spyglass (`edits`); it never receives an action or its inputs
as such. Applying is in `applying`; its names are kept here for the callers that import them.
"""

import dataclasses
import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from spyglass_service.radar.actions.log import short
from spyglass_service.radar.actions.registry import ActionContext, get_action, strict_inputs
from spyglass_service.radar.agents import edits, feed_checks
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
from spyglass_service.radar.agents.applying import (  # noqa: F401 -- kept for the callers
    NOTHING_SELECTED,
    TARGET_CHANGED,
    ProposalChoiceError,
    ProposalNotFound,
    apply_proposal,
    stored_items,
)
from spyglass_service.radar.agents.definitions import Agent
from spyglass_service.radar.agents.naming import (
    STORED_NAME_LABELS,
    TARGETED,
    removes,
    target_identity,
)
from spyglass_service.radar.agents.protocol import MAX_ITEMS, Proposal, ProposalItem
from spyglass_service.radar.agents.rules import ADDRESS_RULE_ALWAYS
from spyglass_service.radar.models import AgentProposal, dumps, loads

logger = logging.getLogger(__name__)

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


def _drop_reason(agent: Agent, item: ProposalItem, allowed: frozenset[str] | None,
                 given: frozenset[str] | None = None) -> str | None:
    """Why `item` may not be offered by `agent`, or None when it may (its inputs already strict).

    `allowed` are the addresses an item may hold (in `address_key` spelling); None allows any public one.
    `given` are the addresses the reader wrote or Spyglass returned, which an item of
    `ADDRESS_RULE_ALWAYS` must hold even while `allowed` is None.
    """
    if allowed is None and item.action in ADDRESS_RULE_ALWAYS:
        allowed = given or frozenset()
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
    # The further values a model offers for a field are written once the reader switches them
    # on, so they follow the same address rule as the inputs themselves.
    addresses = [*addresses_in(item.args), *addresses_in(item.options or {})]
    if any(has_userinfo(a) for a in addresses):
        return "userinfo"
    if any(address_problem(a) for a in addresses):
        return "bad_address"
    if allowed is not None and not all(address_key(a) in allowed for a in addresses):
        return "not_given"
    return None


def _shown_item(ctx: ActionContext | None, item: ProposalItem, label: str, detail: str | None,
                target: str | None, removal: bool, extra: dict | None = None) -> dict:
    """A kept item as stored: Spyglass's label and detail, the choice, the call and its target.

    `extra` holds what Spyglass adds to a feed chip: its kind tag and the checks that passed. An
    item with values the reader may change also holds its fields (`edits.fields_for`), the site a
    source's address belongs to, and the further values the model offered for a field.
    """
    stored = {"label": label, "detail": detail,
              "selected": bool(item.selected) and not removal,
              "action": item.action, "args": dict(item.args), **(extra or {})}
    if item.action in TARGETED:
        stored["target"] = target
    if removal:
        return stored
    fields = edits.fields_for(ctx, item.action, item.args, item.options)
    if fields:
        stored["fields"] = fields
    if item.options:
        stored["options"] = dict(item.options)
    site = edits.site_of(item.action, item.args)
    if site:
        stored["site"] = site
    if fields and edits.has_caption(item.action):
        stored["caption"] = True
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
                   now: datetime | None = None, given: frozenset[str] | None = None) -> CheckedProposal:
    """Keep the items `agent` may offer; `allowed` (the addresses an item may hold) is given once
    the address rule applies; `given` (the addresses the reader wrote or Spyglass returned) holds
    the items of `ADDRESS_RULE_ALWAYS` to that rule from the first message on.

    A settings change with several values becomes one item per value. An item whose label or detail,
    written by Spyglass, would be longer than the limit is dropped, never shortened. `ctx` lets the
    labels name a feed or a watched name by its id and records what an id points at (an item that
    points at nothing is dropped). `checks` are Spyglass's own feed tests of the conversation: a
    feed chip shows the checks that passed, a feed whose test failed is dropped, and one never
    tested is not chosen in advance (`feed_checks`). Feed chips of one group are ordered by kind.
    Groups left without items are removed, and removals are gathered at the end in a group of their
    own. A group that takes a row of the reader's own holds its template (`edits.add_template`).
    A proposal of sources ends with the sites Spyglass tested in the conversation and could not
    read (`feed_checks.unread_sites`), in a group without items.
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
            reason = _drop_reason(agent, item, allowed, given)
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
                _shown_item(ctx, item, label, detail, target, removal, extra))
        if kept:
            template = edits.add_template(kept)
            groups.append({"label": one_line(group.label, MAX_GROUP_LABEL),
                           "items": feed_checks.order_by_kind(kept),
                           **({"add": template} if template else {})})
    if removals:
        groups.append({"label": "Remove", "items": removals})
    offered = [item for group in groups for item in group["items"]]
    unread = (feed_checks.unread_sites(checks or {}, offered)
              if any(item["action"] == feed_checks.CHECKED for item in offered) else [])
    if unread:
        # A group without items: it only tells the reader which sites could not be read.
        groups.append({"label": feed_checks.UNREAD_LABEL, "items": [], "unread": unread})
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


def proposal_view(row: AgentProposal) -> dict:
    """The proposal as the interface receives it: labels, indexes and fields, never a call as such.

    An item the reader may change carries its fields, and a group that takes a row of the reader's
    own carries that empty row; both are written by Spyglass.
    """
    groups, index = [], 0
    for group in loads(row.groups, []):
        items = []
        for item in group.get("items", []):
            shown = {"index": index, "label": item.get("label", ""),
                     "detail": item.get("detail"), "selected": bool(item.get("selected"))}
            # A feed chip also carries its kind tag and its checks, both written by Spyglass.
            shown.update({k: item[k] for k in ("tag", "checks", "fields", "site", "caption") if k in item})
            # An item an earlier press wrote while the proposal stayed open: the page locks it.
            if item.get("done") is True and not row.applied:
                shown["done"] = True
            items.append(shown)
            index += 1
        add = edits.add_view(group.get("add"))
        groups.append({"label": group.get("label", ""), "items": items, **({"add": add} if add else {}),
                       **({"unread": group["unread"]} if group.get("unread") else {})})
    return {"id": row.id, "intro": row.intro, "groups": groups, "button": row.button,
            "applied": bool(row.applied), "applied_steps": loads(row.applied_steps, [])}
