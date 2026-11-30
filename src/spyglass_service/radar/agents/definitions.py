"""The three page agents: which page each serves, its instruction file and the actions it may run.

The list of action names is the agent's whole power: the loop passes it to `run_action` as `allowed`,
so a name outside it is refused in code whatever the model asks. A proposal item may only use a write
action of one of the agent's own pages (`write_pages`).

The Settings agent has no reading tool: it never takes in text from the web or a file.
"""

from dataclasses import dataclass
from functools import cache
from importlib import resources

import spyglass_service.radar.actions  # noqa: F401 -- importing it registers every action
from spyglass_service.radar.actions.registry import Action, actions_for, get_action

# The two tools that bring outside material into a turn (a web page, an attached file). Calling one
# puts the turn at the level "material read".
READING_TOOLS = ("read_web_page", "read_attachment")
# Actions whose results hold nothing from outside Spyglass: the reader's own profile, its areas and
# details, the settings, the two tie actions of the Following page, which answer with a source's
# number, the reader's areas and a fixed kind but never its name, and the test and address change of
# a source, which answer numbers, switches and fixed words. Try fixes is not among them: its offer
# holds an address found on an outside page. Every other action counts as
# returning short text from outside (feed titles, names, reasons), so a new action is treated as
# outside text until it is added here.
NO_OUTSIDE = frozenset({
    "profile_read", "profile_set_statement", "profile_add_section", "profile_update_section",
    "profile_move_section", "profile_remove_section", "profile_add_detail", "profile_remove_detail",
    "profile_add_topic", "profile_move_topic", "profile_remove_topic",
    "profile_add_avoid", "profile_remove_avoid", "sources_set_areas", "sources_set_kind",
    "sources_test_source", "sources_change_address",
    "settings_read", "settings_set", "settings_plugin_state"})
# The actions known to return short text from outside; calling one puts the turn at the level
# "outside names seen". (Any action missing from NO_OUTSIDE does the same.) The overview of the
# Following page holds every source's name, so it raises the level like the feed list.
OUTSIDE_NAMES = frozenset({"sources_find_feed", "sources_test_feed", "sources_list", "sources_overview",
                           "watch_list", "watch_propose_names", "status_read"})
# How the reader may name each built-in source (compared in lower case).
BUILTIN_NAMES = {"hacker_news": ("hacker news", "hackernews", "hacker_news"),
                 "community_papers": ("community papers", "community_papers", "hugging face",
                                      "huggingface")}


def returns_outside(name: str) -> bool:
    """Whether an action's result holds short text from outside Spyglass (unknown actions do)."""
    return name in OUTSIDE_NAMES or (name not in NO_OUTSIDE and name not in READING_TOOLS)


def outside_for(agent: "Agent", name: str) -> bool:
    """Whether a result counts as outside text for this agent.

    For any agent but the Profile agent, the profile counts too: it can hold text from a CV or a
    page, and its words must not leave in an address the agent chooses.
    """
    return returns_outside(name) or (name == "profile_read" and agent.name != "profile")


# The package folder that holds the instruction files; they ship with the application.
INSTRUCTIONS_PACKAGE = "spyglass_service.radar.agents"
INSTRUCTIONS_FOLDER = "instructions"
# The rules of conversation every page assistant shares, and the line in a page's file that they
# replace. They are kept in one file so that the three assistants cannot drift apart.
CONVERSATION_FILE = "conversation.md"
CONVERSATION_PLACE = "{{HOW YOU TALK WITH THE READER}}"


@dataclass(frozen=True)
class Agent:
    """One page agent.

    `actions` is every name it may run; `write_pages` are the pages whose write actions it may offer
    in a proposal; `page_reads` are the reads that describe what the page holds now. With
    `named_sites_only` the agent opens only sites the reader named, at every level: the profile can
    hold text that came from a CV or a page. With `removals_by_proposal` every removal is refused as
    a direct change at every level, so the reader confirms each one with a chip: the agent's page
    text names its numbers and keys from the first message on. With `writes_named_only` a direct
    change runs, at every level, only when the reader named it in this conversation: the page's own
    text holds the areas' descriptions, and those can carry words that came from outside.
    """

    name: str
    page: str
    instruction_file: str
    actions: frozenset[str]
    title: str = ""
    write_pages: tuple[str, ...] = ()
    page_reads: tuple[str, ...] = ()
    named_sites_only: bool = False
    removals_by_proposal: bool = False
    writes_named_only: bool = False


def _names(*pages: str) -> list[str]:
    """The names of every action of the given pages, in registration order."""
    return [a.name for page in pages for a in actions_for(page)]


# The Profile agent writes the text about the reader and the lines to leave out. The Following
# agent (internal name "sources", the page's old name) writes the areas, their details and the
# sources with what each is for; the watch list and the followed subjects are not among its pages,
# so it never creates a search. The topic actions (page "topics") belong to no agent.
AGENTS: dict[str, Agent] = {
    "profile": Agent(
        name="profile", page="profile", instruction_file="profile.md", title="Profile",
        actions=frozenset([*_names("profile"), *READING_TOOLS]),
        write_pages=("profile",), page_reads=("profile_read",), named_sites_only=True),
    "sources": Agent(
        name="sources", page="sources", instruction_file="sources.md", title="Following",
        actions=frozenset([*_names("sources"), *READING_TOOLS, "profile_read", "status_read"]),
        write_pages=("sources",), page_reads=("sources_overview",), removals_by_proposal=True,
        writes_named_only=True),
    "settings": Agent(
        name="settings", page="settings", instruction_file="settings.md", title="Settings",
        actions=frozenset([*_names("settings"), "status_read"]),
        # A model may ask for a change nobody named, a lower retention included, which deletes
        # stored text sooner. So a direct change needs the reader's own value from the first
        # message on. A value the reader wrote still changes at once, as a plain request should.
        write_pages=("settings",), page_reads=("settings_read",), writes_named_only=True),
}


def get_agent(name: str) -> Agent | None:
    """The agent called `name`, or None."""
    return AGENTS.get(name)


def agent_actions(agent: Agent) -> list[Action]:
    """The agent's actions as registry entries, in a stable order (by name)."""
    return [get_action(name) for name in sorted(agent.actions)]


def actor_for(agent: Agent) -> str:
    """How the record of writes names this agent."""
    return f"{agent.name} agent"


@cache
def instruction_text(file_name: str) -> str:
    """The text of one instruction file shipped in the package (for example "profile.md")."""
    folder = resources.files(INSTRUCTIONS_PACKAGE).joinpath(INSTRUCTIONS_FOLDER)
    return folder.joinpath(file_name).read_text(encoding="utf-8")


def whole_instruction(file_name: str) -> str:
    """One instruction file with the shared rules of conversation in the place it marks for them.

    A file without the mark, such as the guide for an outside program, comes back as it is.
    """
    text = instruction_text(file_name)
    if CONVERSATION_PLACE not in text:
        return text
    return text.replace(CONVERSATION_PLACE, instruction_text(CONVERSATION_FILE).strip())


def load_instructions(agent: Agent) -> str:
    """The instruction file of an agent, as the model receives it."""
    return whole_instruction(agent.instruction_file)
