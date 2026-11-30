"""The steps the reader sees: one short sentence in the past tense for each action that ran or was refused.

A write's result carries its own `label` and `detail`, which are used first. Otherwise the label comes
from the table below (what was done, and the words for "could not ..." and "did not ..."), and for an
action the table does not know, from the action's one-sentence summary.
"""

from spyglass_service.radar.actions.log import short
from spyglass_service.radar.actions.registry import ActionResult, get_action

# Action name -> (label when it worked, the verb phrase used when it failed or was refused).
LABELS: dict[str, tuple[str, str]] = {
    "profile_read": ("Read the profile", "read the profile"),
    "profile_set_statement": ("Wrote the text about you", "write the text about you"),
    "profile_add_section": ("Added an area", "add the area"),
    "profile_update_section": ("Changed an area", "change the area"),
    "profile_move_section": ("Moved an area", "move the area"),
    "profile_remove_section": ("Removed an area", "remove the area"),
    "profile_add_detail": ("Added a detail", "add the detail"),
    "profile_remove_detail": ("Removed a detail", "remove the detail"),
    "profile_add_topic": ("Added a topic", "add the topic"),
    "profile_move_topic": ("Moved a topic", "move the topic"),
    "profile_remove_topic": ("Removed a topic", "remove the topic"),
    "profile_add_avoid": ("Added a line to leave out", "add the line to leave out"),
    "profile_remove_avoid": ("Removed a line to leave out", "remove the line to leave out"),
    "settings_read": ("Read the settings", "read the settings"),
    "settings_set": ("Changed settings", "change the settings"),
    "settings_plugin_state": ("Checked the optional parts", "check the optional parts"),
    "status_read": ("Checked the state of Spyglass", "check the state of Spyglass"),
    "sources_overview": ("Read the Following page", "read the Following page"),
    "sources_area_stories": ("Read the stories kept for an area", "read the stories kept for the area"),
    "sources_set_areas": ("Changed what a source is for", "change what the source is for"),
    "sources_set_kind": ("Set the kind of a source", "set the kind of the source"),
    "sources_list": ("Read the list of sources", "read the list of sources"),
    "sources_find_feed": ("Looked for feeds on a page", "look for feeds on the page"),
    "sources_test_feed": ("Tested a feed", "test the feed"),
    "sources_add_feed": ("Added a feed", "add the feed"),
    "sources_set_feed_enabled": ("Switched a feed on or off", "switch the feed on or off"),
    "sources_rename_feed": ("Renamed a feed", "rename the feed"),
    "sources_remove_feed": ("Removed a feed", "remove the feed"),
    "sources_test_source": ("Tested a source", "test the source"),
    "sources_try_fixes": ("Tried the fixes for a source", "try the fixes for the source"),
    "sources_change_address": ("Changed a source's address", "change the source's address"),
    "sources_add_builtin": ("Added a built-in source", "add the built-in source"),
    "sources_remove_builtin": ("Removed a built-in source", "remove the built-in source"),
    "sources_send_link": ("Sent a link to From you", "send the link to From you"),
    "sources_channel_state": ("Checked the From you channels", "check the From you channels"),
    "watch_list": ("Read the watch list", "read the watch list"),
    "watch_add_name": ("Followed a name", "follow the name"),
    "watch_follow_subject": ("Followed a subject", "follow the subject"),
    "watch_set_paused": ("Paused or resumed an entry", "pause or resume the entry"),
    "watch_move": ("Moved an entry", "move the entry"),
    "watch_remove": ("Removed a name from the watch list", "remove the name"),
    "watch_unfollow_subject": ("Stopped following a subject", "stop following the subject"),
    "watch_propose_names": ("Looked for names to suggest", "look for names to suggest"),
    "read_web_page": ("Read a web page", "read the web page"),
    "read_attachment": ("Read an attached file", "read the attached file"),
}
# Inputs whose value says what an action was about, in the order they are tried.
_ABOUT = ("name", "label", "url", "text", "kind", "topic", "group", "statement", "key", "id")
_DETAIL_CHARS = 120


def _summary(name: str) -> str | None:
    """The first sentence of the action's summary, or None when there is no such action."""
    try:
        summary = get_action(name).summary
    except KeyError:
        return None
    return summary.split(". ")[0].rstrip(".")


def _writes(name: str) -> bool:
    """Whether the action changes something (False for a name that is not an action)."""
    try:
        return get_action(name).writes
    except KeyError:
        return False


def _about(args: dict | None) -> str | None:
    """A short text saying what the action was about, from its inputs."""
    if not isinstance(args, dict):
        return None
    for key in _ABOUT:
        value = args.get(key)
        if isinstance(value, str | int) and not isinstance(value, bool) and str(value).strip():
            return " ".join(str(value).split())[:_DETAIL_CHARS]
    return None


def _labels(name: str) -> tuple[str, str]:
    """(label when it worked, verb phrase) for an action name."""
    if name in LABELS:
        return LABELS[name]
    summary = _summary(name)
    if summary is None:
        return "Asked for an action that does not exist", "run an action that does not exist"
    return summary, f"do this: {summary[0].lower()}{summary[1:]}"


def _text(value: object) -> str | None:
    """A non-empty text value, or None."""
    return value.strip() if isinstance(value, str) and value.strip() else None


def step_for(name: str, args: dict | None, result: ActionResult) -> dict:
    """The step for one action that ran (or was refused by `run_action`)."""
    done, verb = _labels(name)
    if result.ok:
        found = result.result if isinstance(result.result, dict) else {}
        label = _text(found.get("label")) or done
        detail = _text(found.get("detail")) or _text(found.get("source")) or _about(args)
        return {"action": short(name), "label": label[:200], "detail": detail,
                "ok": True, "refused": False, "writes": _writes(name)}
    prefix = "Did not" if result.refused else "Could not"
    return {"action": short(name), "label": f"{prefix} {verb}", "detail": result.error,
            "ok": False, "refused": bool(result.refused), "writes": False}


def refused_step(name: str, reason: str) -> dict:
    """The step for an action the loop refused before running it (the rules after reading)."""
    _done, verb = _labels(name)
    return {"action": short(name), "label": f"Did not {verb}", "detail": reason,
            "ok": False, "refused": True, "writes": False}
