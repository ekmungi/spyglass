"""The coverage list: every enterable element of the Profile and Settings pages and the action that serves it.

An element without an action is marked "by hand" with the reason for it. A test fails when a listed
action is not registered, when a by-hand reason is not one of the allowed ones, or when a field the
Settings page saves is in neither group, so a new field cannot be added without a decision.
"""

from dataclasses import dataclass

from spyglass_service.radar.actions import settings_actions as s

REASON_KEY = "a key, a token or a password"
REASON_LOCAL = "a choice that only changes this computer or how the page looks"
# Every reason an element may be done by hand for.
BY_HAND_REASONS = frozenset({
    REASON_KEY, s.REASON_ADDRESS, s.REASON_COMMAND, s.REASON_PATH, s.REASON_FILING, s.REASON_IDENTITY,
    "switching a privacy protection off", s.REASON_RETIRED, REASON_LOCAL,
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
        ("A section's label and description", "profile_update_section"),
        ("Add a section", "profile_add_section"),
        ("Remove a section", "profile_remove_section"),
        ("Add a topic", "profile_add_topic"),
        ("A topic's section", "profile_move_topic"),
        ("Remove a topic", "profile_remove_topic"),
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
    ]
    return rows


def coverage() -> list[Coverage]:
    """Every element of the Profile and Settings pages, and the status action that reads both."""
    return _profile() + _settings() + [Coverage("status", "Whether Spyglass is set up and what fails", "status_read")]
