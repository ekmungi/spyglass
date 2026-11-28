"""How an open proposal stands in the reader's window when they send a message.

The reader can switch items, change values and add rows of their own in a proposal without pressing
its button. When they then write to the assistant, the interface sends that choice along, and this
module turns it into one fenced line for the model, so that a new proposal starts from the reader's
version and not from the assistant's first draft. Nothing is run and nothing is stored: the choice is
checked by the rules of an apply (`applying`, `edits`). A choice that does not fit the conversation's
newest open proposal is left out without an error, because the message itself must still be answered.
"""

import json
from dataclasses import dataclass

from sqlalchemy import Engine as DbEngine
from sqlmodel import Session, select

from spyglass_service.radar.agents import edits as edit_rules
from spyglass_service.radar.agents.applying import (
    ProposalChoiceError,
    changed_args,
    chosen_indexes,
    field_changes,
    own_rows,
    stored_items,
)
from spyglass_service.radar.agents.prompt import PROFILE_TEXT_CHARS, outside_text
from spyglass_service.radar.models import AgentProposal, loads
from spyglass_service.radar.privacy import fence

# The sentence above the line. It is Spyglass's own; what the reader chose and wrote follows fenced.
NOTE = ("[Since you offered the open proposal, the reader has changed it in its own boxes without "
        "pressing its button. The line below says how it stands now; an item it does not name "
        "stands as you offered it. These are the reader's own choices and words, so a new proposal "
        "keeps them: each changed value as the reader wrote it, each row the reader added, and what "
        "the reader switched off either left out or offered with \"selected\" false.]")


@dataclass(frozen=True)
class Standing:
    """The reader's version of the open proposal: the note for the model, and the addresses the
    reader typed into rows of their own."""

    note: str
    addresses: tuple[str, ...]


def _said(action: object, args: dict) -> str:
    """An action and its inputs as the model reads them. A text keeps the length the profile's
    longest text may have, because the reader wrote it and a new proposal has to hold it whole."""
    inputs = json.dumps(outside_text(args, limit=PROFILE_TEXT_CHARS), ensure_ascii=False, default=str)
    return f"{action} {inputs}"


def _newest_open(session: Session, thread_id: int, token: str | None) -> AgentProposal | None:
    """The conversation's newest proposal when it is still open, otherwise None."""
    newest = session.exec(select(AgentProposal).where(AgentProposal.thread_id == thread_id)
                          .order_by(AgentProposal.id.desc())).first()
    if newest is None or newest.applied or newest.thread_token != (token or ""):
        return None
    return newest


def _item_words(items: list[dict], chosen: set[int], changes: dict[int, dict]) -> list[str]:
    """One phrase for each item the reader switched or changed; a change that an apply would refuse
    is left out, so the item counts as unchanged."""
    words = []
    for index, item in enumerate(items):
        offered_on, on = bool(item.get("selected")), index in chosen
        merged = None
        if on and index in changes:
            try:
                merged = changed_args(item, changes[index])
            except edit_rules.EditRefused:
                merged = None
        if merged is not None and merged != (item.get("args") or {}):
            words.append(f"{index + 1}. changed by the reader to {_said(item.get('action'), merged)}")
        elif on != offered_on:
            words.append(f"{index + 1}. switched {'on' if on else 'off'} by the reader")
    return words


def _row_words(rows: list[tuple[int, dict, object]]) -> tuple[list[str], list[str]]:
    """(one phrase for each row the reader added, the addresses typed into those rows); a row that
    an apply would refuse is left out."""
    words, addresses = [], []
    for _group, template, values in rows:
        try:
            action, args = edit_rules.added_args(template, values)
        except (edit_rules.EditRefused, TypeError, ValueError):
            continue
        words.append(f"added by the reader: {_said(action, args)}")
        if isinstance(args.get("url"), str):
            addresses.append(args["url"])
    return words, addresses


def standing_choice(db: DbEngine, thread_id: int, token: str | None,
                    choice: dict | None) -> Standing | None:
    """What to tell the model about the reader's version of the open proposal, or None.

    `choice` is `{"id", "selected", "edits", "added"}` as an apply would receive it, with the id of
    the proposal it belongs to. None is returned when no choice came, when it names another proposal
    than the conversation's newest open one, when it does not fit that proposal, and when it leaves
    the proposal as it was offered.
    """
    if not isinstance(choice, dict):
        return None
    with Session(db) as session:
        row = _newest_open(session, thread_id, token)
        if row is None or row.id != choice.get("id"):
            return None
        items, groups = stored_items(row), loads(row.groups, [])
    try:
        chosen = set(chosen_indexes(list(choice.get("selected") or []), len(items)))
        changes = field_changes(choice.get("edits"), len(items))
        rows = own_rows(choice.get("added"), groups)
    except (ProposalChoiceError, TypeError):
        return None
    row_words, addresses = _row_words(rows)
    words = [*_item_words(items, chosen, changes), *row_words]
    if not words:
        return None
    return Standing(f"{NOTE}\n{fence('; '.join(words))}", tuple(addresses))
