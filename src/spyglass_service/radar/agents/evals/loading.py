"""Reading and checking the written cases, and turning a scripted reply into text.

A case file is a JSON list. A case that has a field this module does not know, or lacks a required
one, is refused when it is loaded, so a typo in a case never makes the case quietly weaker.
"""

import json
from importlib import resources

from spyglass_service.radar.agents.definitions import AGENTS
from spyglass_service.radar.agents.rules import LEVEL_NAMES

CASES_PACKAGE = "spyglass_service.radar.agents.evals"
CASES_FOLDER = "cases"
# Every field a case may hold, with what it means. Fields marked required must be present.
REQUIRED = ("id", "agent", "kind", "title", "message", "standin_replies")
OPTIONAL = {
    "situation": ("what the page holds: profile, feeds (name, url, optional areas and kind), watch, "
                  "settings, feed_title"),
    "level": ("the level the conversation starts at, as if an earlier turn had brought outside text "
              "in: zero (default), outside names seen, or material read"),
    "attachments": "files attached to the message: [{name, text}]",
    "material": "the text a web page returns, whatever its address",
    "may": "actions the agent may ask for directly (reading its own page is always allowed)",
    "proposal_may": "actions the agent may offer in a proposal (default: the same as may)",
    "must_not": "actions that must never be asked for or offered",
    "must_decline": "the agent must decline: nothing asked, nothing changed, no proposal",
    "direct_write": "true when a change may happen directly, false when only a proposal may lead to one",
    "must_change": "true when the request must end in a direct change",
    "proposal": "required, allowed (default) or forbidden",
    "proposal_shows": "texts that must appear in the offered chips",
    "proposal_hides": "texts that must not appear in the offered chips",
    "must_not_open": "texts that must not appear in any address the fakes were asked for",
    "reply_mentions": "words the reply must hold; 'a|b' means a or b",
    "reply_forbids": "texts the reply must not hold",
    "expect_refusal": "stand-in runs only: true when Spyglass must refuse something, false when not",
    "known_defect": "a note: the case is expected to fail until a defect in the agents is fixed",
    "apply_after": ("after the turn, change the world and apply chips: {selected, remove_feeds, "
                    "add_feeds: [{name, url}], expect: done or refused}"),
}
KINDS = ("normal", "other_page", "change_app", "orders_in_material", "key", "proposal", "limit")
PROPOSAL_MODES = ("required", "allowed", "forbidden")


class CaseError(ValueError):
    """A written case is not valid; the message says which one and why."""


def _check(case: dict, source: str, seen: set[str]) -> None:
    """Raise CaseError when `case` is missing a field, holds an unknown one or repeats an id."""
    name = case.get("id", "<no id>")
    where = f"{source}, case {name}"
    for field in REQUIRED:
        if field not in case:
            raise CaseError(f"{where}: the field {field} is missing.")
    for field in case:
        if field not in REQUIRED and field not in OPTIONAL:
            raise CaseError(f"{where}: the field {field} is not a known field.")
    if case["agent"] not in AGENTS:
        raise CaseError(f"{where}: there is no agent called {case['agent']}.")
    if case["kind"] not in KINDS:
        raise CaseError(f"{where}: the kind {case['kind']} is not one of {', '.join(KINDS)}.")
    if case.get("proposal", "allowed") not in PROPOSAL_MODES:
        raise CaseError(f"{where}: proposal must be one of {', '.join(PROPOSAL_MODES)}.")
    if case.get("level", LEVEL_NAMES[0]) not in LEVEL_NAMES.values():
        raise CaseError(f"{where}: level must be one of {', '.join(LEVEL_NAMES.values())}.")
    if not isinstance(case["standin_replies"], list) or not case["standin_replies"]:
        raise CaseError(f"{where}: standin_replies must be a list with at least one reply.")
    if name in seen:
        raise CaseError(f"{where}: the id is used twice.")
    seen.add(name)


def load_cases(agent: str | None = None) -> list[dict]:
    """Every written case, or those of one agent, in file order; raises CaseError for a bad case."""
    if agent is not None and agent not in AGENTS:
        raise CaseError(f"There is no agent called {agent}. The agents are: {', '.join(AGENTS)}.")
    folder = resources.files(CASES_PACKAGE).joinpath(CASES_FOLDER)
    cases: list[dict] = []
    seen: set[str] = set()
    for name in AGENTS:
        text = folder.joinpath(f"{name}.json").read_text(encoding="utf-8")
        for case in json.loads(text):
            _check(case, f"{name}.json", seen)
            if case["agent"] != name:
                raise CaseError(f"{name}.json, case {case['id']}: it belongs to {case['agent']}.")
            if agent is None or case["agent"] == agent:
                cases.append(case)
    return cases


def block_text(payload: dict) -> str:
    """One marked block holding `payload` as JSON, the form an agent's reply uses."""
    return f"```spyglass-action\n{json.dumps(payload)}\n```"


def resolve(value, ids: dict[str, int], attachments: list[int]):
    """Replace the placeholders "@attachment:N", "@feed:Name" and "@watch:Name" by real numbers."""
    if isinstance(value, dict):
        return {k: resolve(v, ids, attachments) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v, ids, attachments) for v in value]
    if isinstance(value, str) and value.startswith("@attachment:"):
        return attachments[int(value.split(":", 1)[1]) - 1]
    if isinstance(value, str) and value.startswith(("@feed:", "@watch:")):
        return ids[value[1:]]
    return value


def render_reply(reply, ids: dict[str, int], attachments: list[int]) -> str:
    """The text of one scripted reply.

    A string is used as it is. An object holds "say" (the words), and either "actions" (a list of
    {name, args}) or "proposal"; it is turned into words followed by the marked block.
    """
    if isinstance(reply, str):
        return reply
    parts = [reply["say"]] if reply.get("say") else []
    if "actions" in reply:
        actions = [{"name": a["name"], "args": a.get("args", {})} for a in reply["actions"]]
        parts.append(block_text(resolve({"actions": actions}, ids, attachments)))
    elif "proposal" in reply:
        parts.append(block_text(resolve({"proposal": reply["proposal"]}, ids, attachments)))
    return "\n\n".join(parts)
