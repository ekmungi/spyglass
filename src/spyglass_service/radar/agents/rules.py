"""The outside-text rules: when a page agent's direct action is refused, by the level of the turn.

Level zero: nothing from outside Spyglass is in the turn. Writes run (the Profile agent's only with
the reader's own words), and addresses may be opened.

Level A, "outside names seen": the page description holds a name from outside (a feed title, a
watched name), or an action that returns outside text ran. A direct write runs only when it is not a
removal and the reader named the thing it acts on; any other write is refused and goes through a
proposal. An address on a host the reader did not name is opened only when it is plain.

Level B, "material read": the turn read a web page or an attached file. Every direct write is
refused, and only addresses on hosts the reader named are opened.
"""

from dataclasses import dataclass

from spyglass_service.radar.actions.registry import ActionContext, get_action
from spyglass_service.radar.agents.addresses import addresses_in, host_allowed
from spyglass_service.radar.agents.definitions import READING_TOOLS, Agent, returns_outside
from spyglass_service.radar.agents.naming import (
    is_removal,
    plain_address,
    profile_text_named,
    target_named,
)
from spyglass_service.radar.agents.protocol import ActionCall

AFTER_READING = "After reading a page or a file, changes are offered as a proposal."
AFTER_READING_ADDRESS = "After reading a page or a file, I can only open addresses you gave me."
NOT_PLAIN = "I can only open a plain address on a site you did not name."
PROFILE_DIRECT = ("Only words you wrote yourself go into your profile directly; anything else is "
                  "offered as a proposal.")


def _writes(name: str) -> bool:
    """Whether the action changes something (False for a name that is not an action)."""
    try:
        return get_action(name).writes
    except KeyError:
        return False


@dataclass
class Caution:
    """The level of one turn and the reader's words it is checked against.

    `hosts` are the hosts and `said` the words (in normal form) of the reader's messages in this
    conversation. The levels only rise during a turn.
    """

    agent: Agent
    ctx: ActionContext
    hosts: frozenset[str]
    said: str
    outside_seen: bool = False
    material_read: bool = False

    def refusal(self, call: ActionCall) -> str | None:
        """The sentence that refuses a call of the agent's own, or None when it may run."""
        name, writes = call.name, _writes(call.name)
        found = addresses_in(call.args)
        if self.material_read:
            if writes:
                return AFTER_READING
            if not all(host_allowed(a, self.hosts) for a in found):
                return AFTER_READING_ADDRESS
            return None
        if writes and self.agent.name == "profile" and not profile_text_named(
                self.ctx, call, self.said):
            return PROFILE_DIRECT
        if not self.outside_seen:
            return None
        if writes:
            if is_removal(name) or (self.agent.name != "profile"
                                    and not target_named(self.ctx, call, self.said, self.hosts)):
                return AFTER_READING
            return None
        if any(not host_allowed(a, self.hosts) and not plain_address(a) for a in found):
            return NOT_PLAIN
        return None

    def note(self, call: ActionCall) -> None:
        """Raise the level after a call of the agent's own (whether it ran or was refused)."""
        if call.name in READING_TOOLS:
            self.material_read = True
        elif returns_outside(call.name):
            self.outside_seen = True

    @property
    def material(self) -> bool:
        """Whether the turn is at level B (proposal items on unnamed hosts are then dropped)."""
        return self.material_read
