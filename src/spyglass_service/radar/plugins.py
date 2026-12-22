"""The list of Spyglass plug-ins, each with a state, what it needs and (for a connector) its form.

A plug-in is a reader or connector that Spyglass uses to bring material in. The built-in readers
are always ready; the three connectors need keys; the video transcriber is a separate program.
A ready plug-in whose collector's last run failed is shown as failing, with that run's error.
The addresses live in `radar/api/plugins.py`; the secrets are in `connector_secrets.py`.
"""

import shutil
from pathlib import Path

from sqlalchemy import Engine
from sqlmodel import Session, select

from spyglass_service.models import RunLog
from spyglass_service.radar import privacy
from spyglass_service.radar.connector_defs import BY_ID, PLUGINS, FieldDef, PluginDef
from spyglass_service.radar.connector_secrets import SECRET_SETTINGS, connector_secret

__all__ = ["connector_secret", "list_plugins", "plugin_row", "SECRET_SETTINGS"]

# Plug-in id -> the RunLog source whose last run decides whether it is failing.
RUN_SOURCES = {"feed_reader": "rss", "news_search": "radar:news", "slack": "radar:slack",
               "mail": "radar:gmail", "raindrop": "raindrop"}
# The longest error text shown as the reason a plug-in is failing.
REASON_CHARS = 200
# The transcript program comes from its own repository, at a commit that was reviewed for this
# release. The bare name must never be suggested: on the public package index it is someone else's.
TRANSCRIBER_SOURCE = ("yt-transcribe @ https://github.com/ekmungi/youtube-transcribe/archive/"
                      "ebc0ed330f281a21edc3c8f8a41add051f786526.zip#subdirectory=server")
TRANSCRIBER_NEEDS = [f'the yt-transcribe program. Install it in a terminal: uv tool install "{TRANSCRIBER_SOURCE}"']


def _field_row(settings: object, field: FieldDef) -> dict:
    """One form field as the interface shows it. A secret's value is never included."""
    if field.secret:
        value, source = connector_secret(settings, field.name)
        return {"name": field.name, "label": field.label, "secret": True, "value": None,
                "set": value is not None, "source": source, "help": field.help,
                "required": field.required}
    text = getattr(settings, field.name, None)
    text = str(text) if text else None
    return {"name": field.name, "label": field.label, "secret": False, "value": text,
            "set": text is not None, "source": None, "help": field.help,
            "required": field.required}


def _missing(settings: object, plugin: PluginDef) -> list[str]:
    """Plain words for each required field of a connector that is still empty."""
    words = {"slack_bot_token": "The bot token from Slack.", "slack_capture_channel":
             "The ID of the Slack channel.", "gmail_address": "Your Gmail address.",
             "gmail_app_password": "An app password from Google.",
             "raindrop_token": "An access token from Raindrop."}
    return [words.get(f.name, f"{f.label}.") for f in plugin.fields
            if f.required and not _field_row(settings, f)["set"]]


def _transcriber_installed(settings: object) -> bool:
    """True when the yt-transcribe program is configured and present, or can be found."""
    from spyglass_service.yt_discovery import discover_yt_transcribe

    configured = str(getattr(settings, "yt_transcribe_cmd", "") or "")
    if configured:
        return bool(shutil.which(configured) or Path(configured).is_file())
    return discover_yt_transcribe(getattr(settings, "vault_path", None)) is not None


def _last_error(engine: Engine, plugin_id: str, settings: object) -> str | None:
    """One sentence on the last run's error when that run failed, else None."""
    source = RUN_SOURCES.get(plugin_id)
    if source is None:
        return None
    with Session(engine) as session:
        run = session.exec(select(RunLog).where(RunLog.source == source)
                           .order_by(RunLog.id.desc())).first()  # type: ignore[attr-defined]
    if run is None or run.status != "error":
        return None
    lines = (run.detail or "").strip().splitlines()
    detail = privacy.scrub(lines[0].strip()[:REASON_CHARS], settings) if lines else ""
    return f"The last run failed: {detail.rstrip('.')}." if detail else "The last run failed."


def plugin_row(engine: Engine, settings: object, plugin_id: str) -> dict | None:
    """One plug-in's row, or None for an unknown id."""
    plugin = BY_ID.get(plugin_id)
    if plugin is None:
        return None
    needs: list[str] = []
    state, reason = "ready", None
    if plugin.fields:
        needs = _missing(settings, plugin)
    elif plugin.id == "video_transcriber" and not _transcriber_installed(settings):
        needs = list(TRANSCRIBER_NEEDS)
    if needs:
        state = "needs_key" if plugin.fields else "not_installed"
    else:
        reason = _last_error(engine, plugin.id, settings)
        state = "failing" if reason else "ready"
    return {"id": plugin.id, "name": plugin.name, "state": state, "reason": reason,
            "summary": plugin.summary, "used_by": plugin.used_by, "needs": needs,
            "fields": [_field_row(settings, f) for f in plugin.fields],
            "guide": list(plugin.guide)}


def list_plugins(engine: Engine, settings: object) -> list[dict]:
    """Every plug-in's row, in the order the tab shows them."""
    return [plugin_row(engine, settings, p.id) for p in PLUGINS]  # type: ignore[misc]
