"""The coverage list: every enterable element of the Profile, Settings, Following and Watch pages and the action that serves it.

The Following page keeps its internal name "sources". The Watch content now sits on it, in the box
of the earlier way; its rows keep the page name "watch".

An element without an action is marked "by hand" with the reason for it. A test fails when a listed
action is not registered, when a by-hand reason is not one of the allowed ones, or when a field the
Settings page saves is in neither group, so a new field cannot be added without a decision.
"""

from dataclasses import dataclass

from spyglass_service.radar.actions import settings_actions as s

REASON_KEY = "a key, a token or a password"
REASON_LOCAL = "a choice that only changes this computer or how the page looks"
REASON_NO_ACTION = "no action in this version"
REASON_DELETES_ALL = "deleting all of the reader's data, which only the reader may start"
# Every reason an element may be done by hand for.
BY_HAND_REASONS = frozenset({
    REASON_KEY, s.REASON_ADDRESS, s.REASON_COMMAND, s.REASON_PATH, s.REASON_FILING, s.REASON_IDENTITY,
    s.REASON_DESTINATION,
    "switching a privacy protection off", s.REASON_RETIRED, REASON_LOCAL, REASON_NO_ACTION,
    REASON_DELETES_ALL,
})


@dataclass(frozen=True)
class Coverage:
    """One element of a page: the action that serves it, or the reason it is done by hand."""

    page: str
    element: str
    action: str | None = None
    by_hand: str | None = None


def _profile() -> list[Coverage]:
    """The elements of the Profile page."""
    rows = (
        ("The description of you", "profile_set_statement"),
        ("Add something to avoid", "profile_add_avoid"),
        ("Remove something to avoid", "profile_remove_avoid"),
        ("The whole profile, as it is read", "profile_read"),
    )
    return [Coverage("profile", element, action) for element, action in rows]


def _settings() -> list[Coverage]:
    """The elements of the Settings page: every saved field, then the parts that are not fields."""
    rows = [Coverage("settings", field, "settings_set") for fields in s.GROUPS.values() for field in fields]
    rows += [Coverage("settings", field, by_hand=reason) for field, reason in s.BY_HAND.items()]
    rows += [
        Coverage("settings", "The current settings", "settings_read"),
        Coverage("settings", "The optional parts that are installed", "settings_plugin_state"),
        Coverage("settings", "A privacy switch turned off", by_hand="switching a privacy protection off"),
        Coverage("settings", "An AI engine's key", by_hand=REASON_KEY),
        Coverage("settings", "A connector's token, key or password", by_hand=REASON_KEY),
        Coverage("settings", "A connector's mailbox, labels and Slack channels", by_hand=s.REASON_IDENTITY),
        Coverage("settings", "The key of the browser extension", by_hand=REASON_KEY),
        Coverage("settings", "The list of AI engines and custom servers", by_hand=s.REASON_ADDRESS),
        Coverage("settings", "Where filing puts notes and when it runs", by_hand=s.REASON_FILING),
        Coverage("settings", "Appearance: theme, fonts and text width", by_hand=REASON_LOCAL),
        Coverage("settings", "Start with Windows and Quit", by_hand=REASON_LOCAL),
        Coverage("settings", "Reset my data and Reset everything (the Danger zone)", by_hand=REASON_DELETES_ALL),
    ]
    return rows


def _sources() -> list[Coverage]:
    """The elements of the Following page (internal name "sources": areas, sources, From you) and the
    two reading tools."""
    rows = (
        ("sources", "The Following page as the reader sees it: areas, details and each source's tie",
         "sources_overview"),
        ("sources", "The stories kept for an area in the last 30 days", "sources_area_stories"),
        ("sources", "Add an area of interest", "profile_add_section"),
        ("sources", "An area's name and description", "profile_update_section"),
        ("sources", "Move an area up or down", "profile_move_section"),
        ("sources", "Remove an area", "profile_remove_section"),
        ("sources", "Add a detail to an area", "profile_add_detail"),
        ("sources", "Remove a detail of an area", "profile_remove_detail"),
        ("sources", "What a source is for: its areas, general, or not yet assigned", "sources_set_areas"),
        ("sources", "A source's kind", "sources_set_kind"),
        ("sources", "The feed list and each feed's item count", "sources_list"),
        ("sources", "Find the feed of a web page", "sources_find_feed"),
        ("sources", "Test an address as a feed", "sources_test_feed"),
        ("sources", "Add a feed by its address", "sources_add_feed"),
        ("sources", "A feed's on and off switch", "sources_set_feed_enabled"),
        ("sources", "A feed's name", "sources_rename_feed"),
        ("sources", "Remove a feed", "sources_remove_feed"),
        ("sources", "Test a source again (Test now)", "sources_test_source"),
        ("sources", "Try the fixes for a failing source", "sources_try_fixes"),
        ("sources", "A source's address, a built-in's included", "sources_change_address"),
        ("sources", "Add Hacker News or community papers", "sources_add_builtin"),
        ("sources", "Remove Hacker News or community papers", "sources_remove_builtin"),
        ("sources", "Send a link to From you", "sources_send_link"),
        ("sources", "Whether each From you channel is set up and working", "sources_channel_state"),
        ("reading", "A web page the assistant reads", "read_web_page"),
        ("reading", "A file the reader attached for the assistant", "read_attachment"),
    )
    unserved = [Coverage("sources", "Collect now", by_hand=REASON_NO_ACTION)]
    return [Coverage(page, element, action) for page, element, action in rows] + unserved


def _watch() -> list[Coverage]:
    """The elements of the Watch page that an action serves: names, subjects and suggestions."""
    rows = (
        ("The followed names, the suggestions and the subjects", "watch_list"),
        ("Follow a name", "watch_add_name"),
        ("Follow a subject", "watch_follow_subject"),
        ("Pause or resume a name or a subject, and follow a suggestion", "watch_set_paused"),
        ("Move a name to another group or a subject to another section", "watch_move"),
        ("Remove a name", "watch_remove"),
        ("Stop following a subject", "watch_unfollow_subject"),
        ("Find organisations to follow for a topic", "watch_propose_names"),
    )
    unserved = [Coverage("watch", element, by_hand=REASON_NO_ACTION) for element in (
        "Rename a watch group", "Remove a watch group", "Order the watch groups",
        "The AI review of the watch list")]
    return [Coverage("watch", element, action) for element, action in rows] + unserved


def coverage() -> list[Coverage]:
    """Every element of the Profile, Settings, Sources and Watch pages, and the status action that reads them."""
    return (_profile() + _settings() + _sources() + _watch()
            + [Coverage("status", "Whether Spyglass is set up and what fails", "status_read")])
