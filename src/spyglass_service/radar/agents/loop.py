"""The loop of a page agent: one reader message in, words, steps and at most one proposal out.

For each message the model is sent its instruction file, what the page holds now, the conversation
and its actions. It answers in words and may add one block. Spyglass runs each requested action
through `run_action` with the agent's list as `allowed`, gives the results back and asks again, for
at most eight model calls per message. A reply that cannot be read is sent back once.

Which direct actions run depends on how much outside text the conversation holds (`rules.Caution`):
a turn starts at level A when a file is attached to the message or the conversation, rises to level
A when an action returns outside text, and to level B when it reads a web page or a file. From level
A on (for the Profile agent always), an action or a proposal item may use only an address the reader
wrote or one Spyglass returned in the conversation; the returned ones are kept on the conversation,
and so are the outcomes of Spyglass's own feed tests, which the chips of proposed feeds show.

`run_agent_turn` yields the events of the stream: delta, step, proposal, error, done (and ping,
which the address turns into an idle comment line).
"""

import dataclasses
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine as DbEngine
from sqlmodel import Session

from spyglass_service.radar.actions.registry import ActionContext, get_action, run_action, strict_inputs
from spyglass_service.radar.agents import feed_checks, prompt
from spyglass_service.radar.agents.addresses import addresses_written, hosts_named
from spyglass_service.radar.agents.conversations import (
    AgentThreadNotFound,
    add_addresses,
    agent_thread,
    attachment_details,
    raise_level,
    settings_data_dir,
    store_answer,
    store_user_message,
    stored_addresses,
    stored_level,
    stored_messages,
    user_texts,
)
from spyglass_service.radar.agents.definitions import Agent, actor_for, get_agent, outside_for
from spyglass_service.radar.agents.labels import refused_step, step_for
from spyglass_service.radar.agents.proposals import (
    CheckedProposal,
    check_proposal,
    drop_summary,
    new_row,
)
from spyglass_service.radar.agents.naming import said_texts
from spyglass_service.radar.agents.protocol import ActionCall, BlockFilter, parse_reply
from spyglass_service.radar.agents.rules import (  # noqa: F401 -- the sentences are part of the loop's interface
    ADDRESS_NOT_GIVEN,
    AFTER_READING,
    OUTSIDE,
    PROFILE_DIRECT,
    WRONG_TYPES,
    Caution,
)
from spyglass_service.radar.agents.standing import standing_choice
from spyglass_service.radar.assist import threads
from spyglass_service.radar.assist.context import trim_history
from spyglass_service.radar.assist.engines.base import DELTA, DONE, ERROR, PING

logger = logging.getLogger(__name__)

MAX_ROUNDS = 8
UNREADABLE = "The assistant's answer could not be read, so nothing more was done."
NOTHING_TO_OFFER = "None of the assistant's suggestions could be offered, so nothing was proposed."
TOO_MANY_ROUNDS = ("The assistant needed more than eight rounds of actions for one message and "
                   "stopped. Nothing more was changed.")
STOPPED = "Stopped before the answer was finished."
FAILED = "The assistant failed unexpectedly."
REPLACED = "This conversation was replaced while the answer was being written."


def _left_out_sentence(dropped: list[str]) -> str:
    """The fixed sentence used when the model could not say itself that items were left out."""
    n = len(dropped)
    why = ("their addresses were not ones you gave me" if set(dropped) == {"not_given"}
           else "I may not offer them")
    return f"I left out {n} suggestion{'s' if n != 1 else ''} because {why}."


class _Turn:
    """The state of one turn: what was shown, the steps, and its level of caution (`caution`)."""

    def __init__(self, db: DbEngine, settings: Any, app_state: Any, agent: Agent, thread_id: int,
                 engine: Any, engine_id: str | None, model: str, said: list[str],
                 token: str | None) -> None:
        """Hold what the turn needs; `said` are the reader's messages, `token` the conversation's code."""
        self.db, self.settings, self.agent, self.thread_id = db, settings, agent, thread_id
        self.engine, self.engine_id, self.model, self.token = engine, engine_id, model, token
        self.ctx = ActionContext(db, settings, app_state, thread_id=thread_id)
        self.caution = Caution(agent, self.ctx, hosts_named(said), said_texts(said),
                               written=addresses_written(said), messages=tuple(said))
        # Spyglass's own feed tests in the conversation, by address; the chips of feeds show them.
        self.checks: dict[str, dict] = {}
        self.saved_level = 0
        self.words: list[str] = []
        self.steps: list[dict] = []
        self.bad_replies = 0
        self.finished = False
        self._new_round = False

    def _show(self, text: str) -> Iterator[dict]:
        """Yield words for the reader; a later round's words start on a new paragraph."""
        if not text:
            return
        if self._new_round and "".join(self.words).strip():
            text = "\n\n" + text.lstrip()
        self._new_round = False
        self.words.append(text)
        yield {"type": "delta", "text": text}

    def ask(self, system: str, messages: list[dict]) -> Iterator[dict]:
        """One model call through the assistant's privacy seam; streams its words without the block.

        Returns (raw reply, error or None).
        """
        stream = threads.agent_stream(self.engine, self.settings, system=system, messages=messages,
                                      model=self.model)
        shown, raw = BlockFilter(), []
        self._new_round = True
        try:
            for event in stream:
                if event.kind == DELTA:
                    raw.append(event.text)
                    yield from self._show(shown.feed(event.text))
                elif event.kind == PING:
                    yield {"type": "ping"}
                elif event.kind == DONE:
                    break
                elif event.kind == ERROR:
                    return "".join(raw), event.text or FAILED
            yield from self._show(shown.finish())
            return "".join(raw), None
        except Exception:  # noqa: BLE001 -- an engine bug reaches the reader as a short sentence
            logger.exception("The engine of the %s agent failed", self.agent.name)
            return "".join(raw), FAILED
        finally:
            stream.close()

    def save_level(self) -> None:
        """Keep a raised level on the conversation at once, so a later turn starts from it."""
        if self.caution.level > self.saved_level:
            raise_level(self.db, self.thread_id, self.caution.level, self.token)
            self.saved_level = self.caution.level

    def _checked(self, call: ActionCall) -> tuple[ActionCall, str | None]:
        """The call as it may run (in the reader's spelling) and the sentence that refuses it, if any.

        Its inputs are checked in strict mode first, and from then on every rule, the action and the
        record of writes work from those validated values; a call whose inputs would need converting
        is refused before any rule looks at it.
        """
        if call.name not in self.agent.actions:
            return call, None  # run_action refuses it with its own sentence
        valid = strict_inputs(get_action(call.name), call.args)
        if valid is None:
            return call, WRONG_TYPES
        call = dataclasses.replace(call, args=valid)
        refusal = self.caution.refusal(call)
        if refusal:
            return call, refusal
        spelled = self.caution.spelled(call)
        if spelled is None:
            return call, PROFILE_DIRECT if self.agent.name == "profile" else AFTER_READING
        return spelled, None

    def run_call(self, index: int, call: ActionCall) -> tuple[dict, str]:
        """Run or refuse one requested action; return its step and its result text for the model."""
        name, own = call.name, call.name in self.agent.actions
        call, refusal = self._checked(call)
        result = None
        if refusal:
            step = refused_step(name, refusal)
            text = prompt.result_text(index, call, False, True, refusal)
        else:
            # The hosts and exact addresses this call may open, every redirect hop included.
            limit = self.caution.limit_for(call)
            ctx = dataclasses.replace(self.ctx, allowed_hosts=limit[0] if limit else None,
                                      allowed_addresses=limit[1] if limit else frozenset())
            result = run_action(ctx, name, call.args, actor=actor_for(self.agent),
                                allowed=self.agent.actions)
            step = step_for(name, call.args, result)
            payload = result.result if result.ok else result.error
            text = prompt.result_text(index, call, result.ok, result.refused, payload,
                                      outside=outside_for(self.agent, name))
        if own:
            # The level rises for the next replies and turns; addresses Spyglass returned are kept.
            found = self.caution.note(call, ran=refusal is None,
                                      result=result.result if result is not None and result.ok else None)
            add_addresses(self.db, self.thread_id, found, self.token)
            self.save_level()
            if name == feed_checks.TESTED and result is not None and result.ok:
                tested = feed_checks.entries_from_test(call.args, result.result)
                self.checks.update(tested)
                feed_checks.add_checks(self.db, self.thread_id, tested, self.token)
        return step, text

    def end(self, error: str | None, checked: CheckedProposal | None = None) -> Iterator[dict]:
        """Store the answer, then yield the proposal and done, or the error."""
        self.finished = True
        row = new_row(self.thread_id, self.agent, checked) if checked is not None else None
        message_id, view = store_answer(
            self.db, self.thread_id, text="".join(self.words).strip(), steps=self.steps,
            error=error, engine_id=self.engine_id, model=self.model, token=self.token,
            level=self.caution.level, proposal=row)
        if message_id is None:
            yield {"type": "error", "message": REPLACED}
            return
        if error:
            yield {"type": "error", "message": error}
            return
        if view is not None:
            yield {"type": "proposal", "proposal": view}
        yield {"type": "done", "message_id": message_id}

    def tell_drops(self, system: str, messages: list[dict], raw: str, checked: CheckedProposal,
                   rounds_left: bool) -> Iterator[dict]:
        """Tell the model how many proposal items were left out, so it can say so in its words."""
        said = ""
        if rounds_left:
            note = prompt.dropped_message(checked.item_count, len(checked.dropped),
                                          drop_summary(checked.dropped))
            before = len(self.words)
            _reply, error = yield from self.ask(
                system, [*messages, {"role": "assistant", "content": raw},
                         {"role": "user", "content": note}])
            said = "" if error else "".join(self.words[before:]).strip()
        if not said:
            self._new_round = True
            yield from self._show(_left_out_sentence(checked.dropped))

    def run(self, system: str, messages: list[dict]) -> Iterator[dict]:
        """The rounds of the turn, until a final answer, a proposal, an error or the round limit."""
        for round_no in range(1, MAX_ROUNDS + 1):
            raw, error = yield from self.ask(system, messages)
            if error:
                yield from self.end(error)
                return
            parsed = parse_reply(raw)
            sent_back = parsed.error
            if parsed.proposal is not None:
                checked = check_proposal(self.agent, parsed.proposal,
                                         self.caution.proposal_limit(), self.ctx, self.checks,
                                         given=self.caution.given_addresses())
                if checked.item_count and checked.outside:
                    # Spyglass took a name or a check from outside to write a chip: the conversation
                    # has now seen outside text, as if the model had read it itself.
                    self.caution.raise_to(OUTSIDE)
                    self.save_level()
                if checked.item_count:
                    if checked.dropped:
                        yield from self.tell_drops(system, messages, raw, checked,
                                                   round_no < MAX_ROUNDS)
                    yield from self.end(None, checked)
                    return
                sent_back = prompt.nothing_kept_message(drop_summary(checked.dropped))
            if sent_back:
                if self.bad_replies:
                    yield from self.end(NOTHING_TO_OFFER if parsed.proposal is not None
                                        else UNREADABLE)
                    return
                self.bad_replies += 1
                # The reason only (a parse error or the counted drop reasons), never the reply:
                # without it a second try is invisible to whoever looks for its cause.
                logger.warning("agent %s: reply sent back once: %s", self.agent.name,
                               sent_back[:300])
                note = (sent_back if parsed.proposal is not None
                        else prompt.reply_error_message(sent_back))
                messages = [*messages, {"role": "assistant", "content": raw},
                            {"role": "user", "content": note}]
                continue
            if not parsed.calls:
                yield from self.end(None)
                return
            if round_no == MAX_ROUNDS:
                break
            parts = []
            self.caution.begin_reply()  # every call of this reply is judged by the same level
            for index, call in enumerate(parsed.calls, 1):
                step, text = self.run_call(index, call)
                self.steps.append(step)
                parts.append(text)
                yield {"type": "step", "step": step}
            messages = [*messages, {"role": "assistant", "content": raw},
                        {"role": "user", "content": prompt.results_message(parts)}]
        yield from self.end(TOO_MANY_ROUNDS)


@dataclass(frozen=True)
class _Start:
    """What a turn starts from: the agent, the earlier messages, the engine and the conversation's code."""

    agent: Agent
    prior: list
    engine: Any
    engine_id: str | None
    model: str
    problem: str | None
    token: str | None


def _start(db: DbEngine, settings: Any, thread_id: int, content: str, engine: Any,
           model: str | None, transport: Any) -> _Start:
    """Load the conversation and choose the engine.

    A given `engine` is used as it is; otherwise the default engine is chosen, with the app's HTTP
    transport when it has one (tests give one).
    """
    with Session(db) as session:
        thread = agent_thread(session, thread_id)
        agent = get_agent(thread.agent) if thread is not None else None
        if agent is None:
            raise AgentThreadNotFound(thread_id)
        prior, token = stored_messages(session, thread_id), thread.agent_token
        if engine is not None:
            return _Start(agent, prior, engine, getattr(engine, "id", "engine"), model or "", None,
                          token)
        found, engine_id, used_model, problem = threads.resolve_engine(
            settings, session, transport, content=content)
        return _Start(agent, prior, found, engine_id, used_model or "", problem, token)


def run_agent_turn(db: DbEngine, settings: Any, app_state: Any, thread_id: int, content: str,
                   attachment_ids: list[int] | None = None, *, engine: Any = None,
                   model: str | None = None, open_choice: dict | None = None) -> Iterator[dict]:
    """Store the reader's message, run the agent's rounds, store the answer; yield the stream's events.

    `engine` replaces the configured engine (the stand-in, for tests and evaluations); without it,
    `app_state.agent_engine` is used when set, and otherwise the default engine. Raises
    AgentThreadNotFound for a conversation that is not a page agent's, and AttachmentError for a
    file not attached to it, both before anything is stored or yielded. A turn whose conversation
    is replaced while it runs stores nothing more. `open_choice` is how the conversation's open
    proposal stands in the reader's window (`standing`); the model is told it for this turn only.
    """
    if engine is None:
        engine = getattr(app_state, "agent_engine", None)
    transport = getattr(app_state, "assist_transport", None)
    start = _start(db, settings, thread_id, content, engine, model, transport)
    attachments = attachment_details(settings_data_dir(settings), thread_id, attachment_ids or [])
    return _turn_events(db, settings, app_state, start, thread_id, content, attachments, open_choice)


def _turn_events(db: DbEngine, settings: Any, app_state: Any, start: _Start, thread_id: int,
                 content: str, attachments: list[dict],
                 open_choice: dict | None = None) -> Iterator[dict]:
    """The generator behind `run_agent_turn`; nothing runs until the first event is asked for."""
    agent, token = start.agent, start.token
    if store_user_message(db, thread_id, content, attachments, start.engine_id, start.model,
                          token) is None:
        yield {"type": "error", "message": REPLACED}
        return
    if start.engine is None:
        store_answer(db, thread_id, text="", steps=[], error=start.problem,
                     engine_id=start.engine_id, model=start.model, token=token)
        yield {"type": "error", "message": start.problem}
        return
    turn = _Turn(db, settings, app_state, agent, thread_id, start.engine, start.engine_id,
                 start.model, [*user_texts(start.prior), content], token)
    try:
        turn.saved_level = stored_level(db, thread_id)
        turn.caution.raise_to(turn.saved_level)  # a conversation never goes back to a lower level
        turn.caution.returned.update(stored_addresses(db, thread_id))
        turn.checks.update(feed_checks.stored_checks(db, thread_id))
        state, outside = prompt.page_state(turn.ctx, agent)
        # A file's name is outside text: a message or a conversation with a file starts at level A.
        if outside or attachments or any(s.attachments for s in start.prior):
            turn.caution.raise_to(OUTSIDE)
            turn.save_level()
        system = prompt.build_system(agent, state)
        asked = prompt.user_turn(content, attachments)
        stands = standing_choice(db, thread_id, token, open_choice)
        if stands is not None:
            # An address the reader typed into a row of their own counts as written by them, so
            # a new proposal may keep that row.
            turn.caution.written = turn.caution.written | addresses_written(stands.addresses)
            asked = f"{asked}\n\n{stands.note}"
        messages = trim_history([*prompt.history(start.prior), {"role": "user", "content": asked}])
        yield from turn.run(system, messages)
    except Exception:  # noqa: BLE001 -- any failure reaches the reader as a short sentence
        logger.exception("The %s agent's turn failed", agent.name)
        if not turn.finished:
            yield from turn.end(FAILED)
    finally:
        if not turn.finished:
            turn.finished = True
            store_answer(db, thread_id, text="".join(turn.words).strip(), steps=turn.steps,
                         error=STOPPED, engine_id=start.engine_id, model=start.model, token=token,
                         level=turn.caution.level)
