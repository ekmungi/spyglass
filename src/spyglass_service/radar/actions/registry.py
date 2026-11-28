"""The registry of actions: named operations with checked inputs that an agent or the tool server may ask for.

An action calls the same functions the page's own addresses call, so each operation has one
implementation. `run_action` is the only way to run one: it checks the name, the allowed set and the
inputs, catches every failure into an `ActionResult`, and records each write.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import Engine
from sqlmodel import Session

from spyglass_service.radar import netguard
from spyglass_service.radar.actions.log import record_write, short

logger = logging.getLogger(__name__)

# What a caller is told when an action fails in a way it should not see the detail of.
_GENERIC_FAILURE = "That did not work, and nothing was changed."
# The largest number the database stores; an id input above it is refused by the input check.
MAX_ID = 2**63 - 1


class ActionRefused(Exception):
    """An action is not allowed; the message is the plain sentence that says why. Never reaches the caller."""


class ActionError(Exception):
    """An action cannot do what was asked; the message is a plain sentence for the caller."""


@dataclass(frozen=True)
class ActionContext:
    """What an action needs: the database engine, the settings object and the app's state (may be None).

    `thread_id` is the conversation an agent's action runs in (None for the tool server).
    `allowed_hosts` limits every address the action opens, redirect hops included, to these hosts
    and to the exact `allowed_addresses`; None means no limit (the tool server, and a page agent
    before anything from outside was seen).
    """

    engine: Engine
    settings: Any
    app_state: Any = None
    thread_id: int | None = None
    allowed_hosts: frozenset[str] | None = None
    allowed_addresses: frozenset[str] = frozenset()

    def session(self) -> Session:
        """A new database session; leaving it without a commit rolls the work back."""
        return Session(self.engine)


@dataclass(frozen=True)
class Action:
    """One named operation: its page, a summary for a model, the inputs it takes and the code that runs it."""

    name: str
    page: str
    summary: str
    input_model: type[BaseModel]
    writes: bool
    run: Callable[[ActionContext, BaseModel], dict]


@dataclass(frozen=True)
class ActionResult:
    """The outcome of `run_action`: `result` on success, otherwise `error`; `refused` when not allowed."""

    ok: bool
    result: dict | None = None
    error: str | None = None
    refused: bool = False


_ACTIONS: dict[str, Action] = {}


def register(action: Action) -> Action:
    """Add `action` to the registry; a name may be registered once."""
    if action.name in _ACTIONS:
        raise ValueError(f"action {action.name!r} is already registered")
    _ACTIONS[action.name] = action
    return action


def get_action(name: str) -> Action:
    """The action called `name`; raises KeyError when there is none."""
    return _ACTIONS[name]


def actions_for(page: str) -> list[Action]:
    """The actions of one page, in registration order."""
    return [a for a in _ACTIONS.values() if a.page == page]


def all_actions() -> list[Action]:
    """Every registered action, in registration order."""
    return list(_ACTIONS.values())


def describe(actions: list[Action]) -> list[dict]:
    """The actions as plain data for a model: name, summary, whether it writes, and the JSON form of its inputs."""
    return [{"name": a.name, "summary": a.summary, "writes": a.writes,
             "input_schema": a.input_model.model_json_schema()} for a in actions]


def strict_inputs(action: Action, args: object) -> dict | None:
    """The inputs as the action reads them, checked in strict mode; None when they do not fit.

    Strict means no conversion: a text is not taken where a number or a switch is expected, a
    fraction is not taken for a whole number, and an unknown input is refused. The answer holds only
    the inputs that were given, with the values the action will run with, so a rule that looks at
    them and the action that runs them read the same thing.
    """
    if not isinstance(args, dict) or set(args) - set(action.input_model.model_fields):
        return None
    try:
        parsed = action.input_model.model_validate(args, strict=True)
    except ValidationError:
        return None
    return parsed.model_dump(mode="json", exclude_unset=True)


def _plain_validation(exc: ValidationError) -> str:
    """One plain sentence naming the first input that failed its check."""
    first = exc.errors()[0]
    where = short(".".join(str(p) for p in first.get("loc", ())))
    message = str(first.get("msg", "is not valid")).removeprefix("Value error, ")
    return f"The input {where} is not valid: {message}." if where else f"The input is not valid: {message}."


def input_problem(name: str, args: dict | None) -> str | None:
    """Why `args` are not inputs the action `name` takes, as a plain sentence, or None when they are.

    Nothing is run and nothing is recorded: this is the same check `run_action` makes first, for a
    caller that must know before it writes anything.
    """
    action = _ACTIONS.get(name)
    if action is None:
        return f"There is no action called {short(name)}."
    try:
        action.input_model.model_validate(args or {})
    except ValidationError as exc:
        return _plain_validation(exc)
    return None


def _recordable(action: Action, args: Any) -> dict:
    """The inputs as they are recorded: only the fields the action declares, the rest as a count.

    A caller chooses the names of unknown fields, so they are never stored.
    """
    if not isinstance(args, dict):
        return {}
    known = set(action.input_model.model_fields)
    kept = {k: v for k, v in args.items() if k in known}
    extra = len(args) - len(kept)
    if extra:
        kept["unknown"] = f"{extra} unknown field{'s' if extra != 1 else ''}"
    return kept


def _record(action: Action, ctx: ActionContext, actor: str, args: Any, outcome: str) -> None:
    """Record a write; reads leave no trace."""
    if action.writes:
        record_write(ctx.engine, actor=actor, action=action.name, args=_recordable(action, args),
                     outcome=outcome)


def _failed(action: Action, ctx: ActionContext, actor: str, args: Any, error: str,
            *, refused: bool = False) -> ActionResult:
    """A failed result; a write that failed after the checks is recorded."""
    _record(action, ctx, actor, args, f"failed: {error}")
    return ActionResult(False, None, error, refused)


def run_action(ctx: ActionContext, name: str, args: dict | None, *, actor: str,
               allowed: frozenset[str] | None = None) -> ActionResult:
    """Run the action `name` with `args` for `actor`.

    `allowed` limits the names the caller may run (None allows all). Nothing is raised: an unknown
    name, a refusal, bad inputs and a failure inside the action all come back as `ok False` with a
    plain `error`. Every write that gets past the name and allowed checks is recorded.
    """
    try:
        return _run(ctx, name, args, actor, allowed)
    except Exception:  # noqa: BLE001 -- the last line of defence: this function never raises
        logger.exception("Action %s could not be run", name)
        return ActionResult(False, None, _GENERIC_FAILURE)


def _run(ctx: ActionContext, name: str, args: dict | None, actor: str,
         allowed: frozenset[str] | None) -> ActionResult:
    """The checks, the run and the record behind `run_action`."""
    action = _ACTIONS.get(name)
    if action is None:
        return ActionResult(False, None, f"There is no action called {short(name)}.")
    if allowed is not None and name not in allowed:
        return ActionResult(False, None, f"The action {name} is not available to you here.", True)
    try:
        parsed = action.input_model.model_validate(args or {})
    except ValidationError as exc:
        return _failed(action, ctx, actor, args, _plain_validation(exc))
    try:
        with netguard.only_hosts(ctx.allowed_hosts, ctx.allowed_addresses):
            result = action.run(ctx, parsed)
    except ActionRefused as exc:
        return _failed(action, ctx, actor, args, str(exc), refused=True)
    except ActionError as exc:
        return _failed(action, ctx, actor, args, str(exc))
    except Exception:  # noqa: BLE001 -- an action must never take its caller down
        logger.exception("Action %s failed", name)
        return _failed(action, ctx, actor, args, _GENERIC_FAILURE)
    _record(action, ctx, actor, args, "ok")
    return ActionResult(True, result, None, False)
