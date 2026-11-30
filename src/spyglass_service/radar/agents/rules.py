"""The outside-text rules: when a page agent's direct action is refused, by the level of the conversation.

Level zero: nothing from outside Spyglass was read in the conversation. Writes run (the Profile
agent's only with the reader's own words, the Following agent's only when the reader named the
change, see below), and the model may build addresses (except the Profile agent's).

Level A, "outside names seen": an action that returns outside text ran, or a file is attached to the
conversation. Level B, "material read": a web page or an attached file was read.

The address rule, at level A and B and for the Profile agent at every level: an action may use an
address only when it is EXACTLY an address the reader wrote in one of their messages, or one that
Spyglass itself returned in this conversation (`RETURNING`: the candidates of the feed search, the
address a feed test resolved to, the addresses of the stored feeds as the list gives them). A bare
host the reader wrote allows only its site's root. Every redirect hop must stay on the host of the
address it started from or be an allowed address itself.

At level A a direct write runs only when it is not a removal (lowering the retention counts as one),
the reader named the thing it acts on, and every free-text input appears whole in one of the
reader's messages; what the reader wrote is then stored in their own spelling. Anything else goes
through a proposal. At level B every direct write is refused. At every level an area's name,
description and detail go in directly only when each is the reader's own words, stored in their
spelling (`naming.AREA_TEXTS`). Every call's inputs were checked in strict mode before these rules
see them (`loop._Turn._checked`). For the Following agent a removal is
a proposal at every level, because its page text names the numbers and keys from the start; taking
an area or general away from a source, and clearing its kind, are removals too (`naming.removes`).

The Following agent's page text also holds every area's description and details, and such a text
can carry words from outside: the reader applied an area that was drafted after a page was read, or
an outside program stored it. Level zero therefore does not mean that every word the model sees is
the reader's. So for that agent the level A rule for a direct write holds from level zero on
(`Agent.writes_named_only`): the reader named the thing it acts on, every address in it is on a
site the reader named, and every free text is in the reader's own messages. Opening an address to
read or test it is not a write and stays free at level zero, because finding sources needs it.

The level only rises, and it is kept on the conversation, because earlier answers stay in what the
next turn sends. The calls of one model reply are all judged by the level at the start of that
reply: they were written before the model saw any of their results.
"""

from dataclasses import dataclass, field, replace

from spyglass_service.radar.actions.registry import ActionContext, get_action
from spyglass_service.radar.agents.addresses import (
    MAX_ADDRESS,
    USERINFO,
    address_key,
    addresses_in,
    has_userinfo,
    hosts_of,
)
from spyglass_service.radar.agents.definitions import READING_TOOLS, Agent, outside_for
from spyglass_service.radar.agents.naming import (
    AREA_TEXTS,
    area_text_named,
    free_text_named,
    profile_text_named,
    removes,
    target_named,
)
from spyglass_service.radar.agents.protocol import ActionCall
from spyglass_service.radar.agents.spelling import spelled_args

AFTER_READING = "After reading a page or a file, changes are offered as a proposal."
ADDRESS_NOT_GIVEN = ("I can only open an address you wrote yourself or one that Spyglass found for "
                     "you in this conversation. Tell me the address if you want me to use another.")
# A link sent to From you is fetched later by every method Spyglass has, outside any site limit.
LINK_BY_PROPOSAL = ("While this conversation holds outside text, a link is sent to From you only "
                    "through a proposal you choose.")
# Actions whose work is done later, outside the turn and its site limit; never run directly then.
DEFERRED_FETCHES = frozenset({"sources_send_link"})
PROFILE_DIRECT = ("Only words you wrote yourself go into your profile directly; anything else is "
                  "offered as a proposal.")
# The sentence that refuses a direct removal by an agent whose removals are always proposals.
REMOVE_BY_PROPOSAL = "A removal is always offered as a proposal, so you confirm it with a chip."
# The sentence that refuses a direct change the reader did not name, for an agent whose direct
# changes must be named by the reader at every level.
NOT_NAMED = ("I make a change directly only when you named it yourself in this conversation; "
             "anything else is offered as a proposal.")
# The sentence that refuses an area text that is not the reader's own words.
AREA_DIRECT = ("Only words you wrote yourself go into an area directly; anything else is offered as "
               "a proposal.")
# The sentence that refuses a call whose inputs do not have the types its action lists.
WRONG_TYPES = "Give each input in the type the action lists."
# The sentence that refuses a direct write with an empty text: emptying a stored text is a removal,
# and an empty text that would only be left empty is the same as leaving the input out.
EMPTY_TEXT = ("An empty text is never written directly. Leave the input out, or offer the change as "
              "a proposal.")
# The levels as numbers (stored on the conversation) and as words (in the conversation's answer).
ZERO, OUTSIDE, MATERIAL = 0, 1, 2
LEVEL_NAMES = {ZERO: "zero", OUTSIDE: "outside names seen", MATERIAL: "material read"}
# The actions whose results hold addresses that Spyglass found itself; each reads them its own way.
RETURNING = frozenset({"sources_find_feed", "sources_test_feed", "sources_list", "sources_try_fixes"})
# Proposal items held to the address rule from the first message on, not only once outside text was
# seen: a source's new address replaces one the reader chose, so it must be one the reader wrote or
# one Spyglass returned in this conversation.
ADDRESS_RULE_ALWAYS = frozenset({"sources_change_address"})


def _writes(name: str) -> bool:
    """Whether the action changes something (False for a name that is not an action)."""
    try:
        return get_action(name).writes
    except KeyError:
        return False


def returned_addresses(name: str, result: object) -> list[str]:
    """The web addresses Spyglass itself returned in the result of one action (see `RETURNING`)."""
    if name not in RETURNING or not isinstance(result, dict):
        return []
    if name == "sources_find_feed":
        found = [c.get("feed_url") for c in result.get("candidates") or [] if isinstance(c, dict)]
    elif name == "sources_test_feed":
        found = [result.get("feed_url")] if result.get("works") else []
    elif name == "sources_try_fixes":
        offer = result.get("offer")
        found = [offer.get("feed_url")] if isinstance(offer, dict) else []
    else:
        found = [f.get("feed_url") for f in result.get("feeds") or [] if isinstance(f, dict)]
    return [a for a in found if isinstance(a, str) and _usable(a)]


def _usable(address: str) -> bool:
    """Whether a returned address is a web address worth keeping (http or https, short, no user name)."""
    key = address_key(address)
    return (len(address) <= MAX_ADDRESS and key.startswith(("http://", "https://"))
            and not has_userinfo(address))


@dataclass
class Caution:
    """The level of a conversation during one turn, and the reader's words it is checked against.

    `hosts` are the hosts the reader wrote, `said` their messages in normal form and `messages` as
    written. `written` are the addresses the reader wrote and `returned` those Spyglass returned in
    the conversation (both in the spelling `address_key` gives). `level` rises as calls are noted;
    `judged` is the level the current reply's calls are judged by.
    """

    agent: Agent
    ctx: ActionContext
    hosts: frozenset[str]
    said: tuple[str, ...]
    written: frozenset[str] = frozenset()
    returned: set[str] = field(default_factory=set)
    messages: tuple[str, ...] = ()
    level: int = ZERO
    judged: int = ZERO

    def begin_reply(self) -> None:
        """Judge the calls of the next model reply by the level reached before it."""
        self.judged = self.level

    def raise_to(self, level: int) -> None:
        """Raise the level; it never goes down."""
        self.level = max(self.level, level)

    @property
    def allowed(self) -> frozenset[str]:
        """Every address an action may use once the address rule applies."""
        return self.written | frozenset(self.returned)

    def address_allowed(self, address: str) -> bool:
        """Whether an address is exactly one the reader wrote or one Spyglass returned."""
        return address_key(address) in self.allowed

    def _limited(self, level: int) -> bool:
        """Whether the address rule applies at `level` for this agent."""
        return self.agent.named_sites_only or level >= OUTSIDE

    def refusal(self, call: ActionCall) -> str | None:
        """The sentence that refuses a call of the agent's own, or None when it may run."""
        name, writes = call.name, _writes(call.name)
        found = addresses_in(call.args)
        if any(has_userinfo(a) for a in found):
            return USERINFO  # at every level: a user name or password could carry data out
        if writes and any(isinstance(v, str) and not v.strip() for v in call.args.values()):
            return EMPTY_TEXT  # at every level: an emptied text is a removal (`naming.CLEARABLE`)
        limited = self._limited(self.judged)
        if limited and not all(self.address_allowed(a) for a in found):
            return ADDRESS_NOT_GIVEN
        if name in DEFERRED_FETCHES and limited:
            return LINK_BY_PROPOSAL
        if self.judged >= MATERIAL:
            return AFTER_READING if writes else None
        if writes and self.agent.name == "profile" and not profile_text_named(
                self.ctx, call, self.said):
            return PROFILE_DIRECT
        if writes and not area_text_named(call, self.said):
            return AREA_DIRECT
        if self.judged < OUTSIDE or not writes:
            if writes and self.agent.removals_by_proposal and removes(self.ctx, name, call.args):
                return REMOVE_BY_PROPOSAL  # at level A and B a removal is refused below as before
            if writes and self.agent.writes_named_only and not self._named_by_reader(call):
                return NOT_NAMED  # the page's own text may hold outside words (see the module text)
            return None
        if removes(self.ctx, name, call.args) or not self._named_by_reader(call):
            return AFTER_READING
        return None

    def _named_by_reader(self, call: ActionCall) -> bool:
        """Whether the reader named the thing a write acts on and wrote every free text in it."""
        named = (self.agent.name == "profile"
                 or target_named(self.ctx, call, self.said, self.hosts))
        return named and free_text_named(call, self.said)

    def spelled(self, call: ActionCall) -> ActionCall | None:
        """The call with the reader's own spelling of every input that had to be in their words.

        Applies to the writes that were checked against the reader's words (the Profile agent's,
        and every write at level A). None when the reader's spelling cannot be found again, which
        refuses the call.
        """
        checked = self.agent.name == "profile" or self.judged >= OUTSIDE or call.name in AREA_TEXTS
        if not _writes(call.name) or not checked:
            return call
        args = spelled_args(call.args, self.messages)
        return None if args is None else replace(call, args=args)

    def note(self, call: ActionCall, *, ran: bool = True, result: object = None) -> list[str]:
        """Raise the level after a call of the agent's own that ran (also when it failed).

        A call the loop refused before running it brought nothing in, so it raises nothing. Returns
        the addresses Spyglass returned in the call's result that were not allowed before.
        """
        if not ran:
            return []
        if call.name in READING_TOOLS:
            self.raise_to(MATERIAL)
        elif outside_for(self.agent, call.name):
            self.raise_to(OUTSIDE)
        new = [a for a in returned_addresses(call.name, result) if address_key(a) not in self.allowed]
        self.returned.update(address_key(a) for a in new)
        return list(dict.fromkeys(address_key(a) for a in new))

    def limit_for(self, call: ActionCall) -> tuple[frozenset[str], frozenset[str]] | None:
        """The hosts and exact addresses one call may open, redirects included; None for no limit."""
        if not self._limited(self.judged):
            return None
        return hosts_of(addresses_in(call.args)), self.allowed

    def proposal_limit(self) -> frozenset[str] | None:
        """The addresses a proposal item may hold now; None when any public address may be offered."""
        return self.allowed if self._limited(self.level) else None

    def given_addresses(self) -> frozenset[str]:
        """The addresses the reader wrote or Spyglass returned, for the items of ADDRESS_RULE_ALWAYS."""
        return self.allowed
