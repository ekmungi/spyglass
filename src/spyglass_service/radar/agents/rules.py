"""The outside-text rules: when a page agent's direct action is refused, by the level of the conversation.

Level zero: nothing from outside Spyglass is in the conversation. Writes run (the Profile agent's
only with the reader's own words), and addresses may be opened.

Level A, "outside names seen": the page description holds a name from outside (a feed title, a
watched name), or an action that returns outside text ran. A direct write runs only when it is not a
removal, the reader named the thing it acts on, and every free-text input (any text input but an
id, a switch, a choice from a fixed list or an address) appears whole in one of the reader's
messages; any other write is refused and goes through a proposal. Only addresses on sites the
reader named are opened, and a link is sent to From you only through a proposal, because it is
fetched later outside the turn's site limit.

The Profile agent opens only sites the reader named at every level, and an address with a user name
or a password is refused everywhere.

Level B, "material read": a web page or an attached file was read. Every direct write is refused,
and only addresses on sites the reader named are opened.

The level only rises, and it is kept on the conversation, because earlier answers stay in what the
next turn sends. The calls of one model reply are all judged by the level at the start of that
reply: they were written before the model saw any of their results.
"""

from dataclasses import dataclass

from spyglass_service.radar.actions.registry import ActionContext, get_action
from spyglass_service.radar.agents.addresses import USERINFO, addresses_in, has_userinfo, host_allowed
from spyglass_service.radar.agents.definitions import READING_TOOLS, Agent, outside_for
from spyglass_service.radar.agents.naming import (
    free_text_named,
    is_removal,
    profile_text_named,
    target_named,
)
from spyglass_service.radar.agents.protocol import ActionCall

AFTER_READING = "After reading a page or a file, changes are offered as a proposal."
AFTER_READING_ADDRESS = "After reading a page or a file, I can only open addresses you gave me."
UNNAMED_SITE = ("I can only open addresses on sites you named; other sites are offered as a "
                "proposal, and Spyglass tests the ones you choose.")
NAMED_SITES = "I can only open addresses on sites you named."
# A link sent to From you is fetched later by every method Spyglass has, outside any site limit.
LINK_BY_PROPOSAL = ("While this conversation holds outside text, a link is sent to From you only "
                    "through a proposal you choose.")
# Actions whose work is done later, outside the turn and its site limit; never run directly then.
DEFERRED_FETCHES = frozenset({"sources_send_link"})
PROFILE_DIRECT = ("Only words you wrote yourself go into your profile directly; anything else is "
                  "offered as a proposal.")
# The levels as numbers (stored on the conversation) and as words (in the conversation's answer).
ZERO, OUTSIDE, MATERIAL = 0, 1, 2
LEVEL_NAMES = {ZERO: "zero", OUTSIDE: "outside names seen", MATERIAL: "material read"}


def _writes(name: str) -> bool:
    """Whether the action changes something (False for a name that is not an action)."""
    try:
        return get_action(name).writes
    except KeyError:
        return False


@dataclass
class Caution:
    """The level of a conversation during one turn, and the reader's words it is checked against.

    `hosts` are the hosts the reader wrote and `said` their messages in normal form. `level`
    rises as calls are noted; `judged` is the level the current reply's calls are judged by.
    """

    agent: Agent
    ctx: ActionContext
    hosts: frozenset[str]
    said: tuple[str, ...]
    level: int = ZERO
    judged: int = ZERO

    def begin_reply(self) -> None:
        """Judge the calls of the next model reply by the level reached before it."""
        self.judged = self.level

    def raise_to(self, level: int) -> None:
        """Raise the level; it never goes down."""
        self.level = max(self.level, level)

    def refusal(self, call: ActionCall) -> str | None:
        """The sentence that refuses a call of the agent's own, or None when it may run."""
        name, writes = call.name, _writes(call.name)
        found = addresses_in(call.args)
        if any(has_userinfo(a) for a in found):
            return USERINFO  # at every level: a user name or password could carry data out
        unnamed_site = not all(host_allowed(a, self.hosts) for a in found)
        if self.agent.named_sites_only and unnamed_site:
            return NAMED_SITES
        if name in DEFERRED_FETCHES and self.site_limit() is not None:
            return LINK_BY_PROPOSAL
        if self.judged >= MATERIAL:
            if writes:
                return AFTER_READING
            return AFTER_READING_ADDRESS if unnamed_site else None
        if writes and self.agent.name == "profile" and not profile_text_named(
                self.ctx, call, self.said):
            return PROFILE_DIRECT
        if self.judged < OUTSIDE:
            return None
        if writes:
            named = (self.agent.name == "profile" or target_named(self.ctx, call, self.said, self.hosts))
            if is_removal(name) or not named or not free_text_named(call, self.said):
                return AFTER_READING
            return None
        return UNNAMED_SITE if unnamed_site else None

    def note(self, call: ActionCall, *, ran: bool = True) -> None:
        """Raise the level after a call of the agent's own that ran (also when it failed).

        A call the loop refused before running it brought nothing in, so it raises nothing.
        """
        if not ran:
            return
        if call.name in READING_TOOLS:
            self.raise_to(MATERIAL)
        elif outside_for(self.agent, call.name):
            self.raise_to(OUTSIDE)

    def site_limit(self) -> frozenset[str] | None:
        """The sites the current reply's actions may open, redirects included; None for no limit."""
        if self.agent.named_sites_only or self.judged >= OUTSIDE:
            return self.hosts
        return None

    @property
    def material(self) -> bool:
        """Whether material was read (proposal items on sites the reader did not name are dropped)."""
        return self.level >= MATERIAL
