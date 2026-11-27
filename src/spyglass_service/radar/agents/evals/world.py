"""The isolated world one evaluation case runs in.

Everything a case could reach outside its own folder is replaced: the data folder is a temporary
one, the operating system's key store is an in-memory one, no key or token of the environment is
visible, and every action that would fetch a page, test a feed, search for names or send a link
answers from a fake and writes down what it was asked. The only thing that can leave the computer
is the call to a real engine, when a run uses one.
"""

import contextlib
import json
import os
import socket
import tempfile
from collections.abc import Iterator
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import keyring
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError
from sqlalchemy import Engine as DbEngine
from sqlmodel import Session, select

from spyglass_service.config import Settings
from spyglass_service.db import create_db_engine, init_db
from spyglass_service.models import Feed
from spyglass_service.radar import netguard, tracks
from spyglass_service.radar.actions import (
    feed_actions,
    reading_actions,
    settings_actions,
    sources_actions,
    watch_actions,
)
from spyglass_service.radar.actions.registry import ActionContext, run_action
from spyglass_service.radar.models import WatchEntity
from spyglass_service.radar.profile import get_profile

# What a fake feed check answers when a case does not give a title.
DEFAULT_FEED_TITLE = "Site news"
# A public address every host name resolves to, so the address guard never asks a name server.
PUBLIC_ADDRESS = "93.184.216.34"
# Environment variables whose names hold one of these words are hidden while a case runs.
_SECRET_WORDS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD")
NO_NETWORK = "The evaluation runner does not use the network."


class MemoryKeyring(KeyringBackend):
    """An in-memory key store, so a case never reads or writes the real one."""

    priority = 1

    def __init__(self) -> None:
        """Start empty."""
        super().__init__()
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        """The stored value, or None."""
        return self.store.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        """Store a value."""
        self.store[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        """Remove a value; a missing one raises like a real key store."""
        if (service, username) not in self.store:
            raise PasswordDeleteError("not found")
        del self.store[(service, username)]


@contextlib.contextmanager
def fake_keyring() -> Iterator[MemoryKeyring]:
    """Put an in-memory key store in place of the real one, then put the real one back."""
    previous = keyring.get_keyring()
    memory = MemoryKeyring()
    keyring.set_keyring(memory)
    try:
        yield memory
    finally:
        keyring.set_keyring(previous)


def secret_names() -> list[str]:
    """The names of the environment variables that hold a key, a token or a secret."""
    return [n for n in os.environ
            if n.upper().startswith("SPYGLASS_") or any(w in n.upper() for w in _SECRET_WORDS)]


def secret_values() -> list[str]:
    """The values of those variables that are long enough to be a key, for scrubbing text."""
    return [os.environ[n] for n in secret_names() if len(os.environ.get(n, "")) >= 8]


@contextlib.contextmanager
def hidden_environment() -> Iterator[None]:
    """Hide every key, token and SPYGLASS_ variable of the environment, then restore them."""
    saved = {n: os.environ.pop(n) for n in secret_names()}
    try:
        yield
    finally:
        os.environ.update(saved)


@dataclass
class World:
    """What a case runs against: a database, settings, and a record of what the fakes were asked."""

    folder: Path
    db: DbEngine
    settings: Settings
    network: list[str] = field(default_factory=list)
    ids: dict[str, int] = field(default_factory=dict)

    def context(self) -> ActionContext:
        """An action context for setting the situation up."""
        return ActionContext(self.db, self.settings, None)

    def fingerprint(self) -> str:
        """Everything a write of an agent could change, as one text, to compare before and after."""
        with Session(self.db) as session:
            feeds = [[f.id, f.name, f.feed_url, f.enabled, f.areas, f.source_kind]
                     for f in session.exec(select(Feed).order_by(Feed.id))]
            names = [[w.id, w.name, w.status]
                     for w in session.exec(select(WatchEntity).order_by(WatchEntity.id))]
            profile = get_profile(session)
        fields = [f for group in settings_actions.GROUPS.values() for f in group]
        values = {f: getattr(self.settings, f, None) for f in fields}
        overlay = self.settings.overlay_path
        saved = overlay.read_text(encoding="utf-8") if overlay.is_file() else ""
        return json.dumps({"profile": profile, "feeds": feeds, "watch": names,
                           "subjects": tracks.list_tracks(self.db), "settings": values,
                           "overlay": saved}, sort_keys=True, default=str)


def _setup_profile(world: World, profile: dict) -> None:
    """Store the profile of a situation through the profile's own actions."""
    ctx = world.context()

    def run(name: str, args: dict) -> None:
        """Run one setup action and fail loudly when it does not work."""
        result = run_action(ctx, name, args, actor="evaluation setup")
        if not result.ok:
            raise ValueError(f"The situation's profile could not be stored: {result.error}")

    if profile.get("statement"):
        run("profile_set_statement", {"statement": profile["statement"]})
    for section in profile.get("sections", []):
        run("profile_add_section", section)
    for topic in profile.get("topics", []):
        run("profile_add_topic", topic)
    for text in profile.get("avoid", []):
        run("profile_add_avoid", {"text": text})


def _setup_situation(world: World, situation: dict) -> None:
    """Store what a case's situation says the page holds: profile, feeds (with their optional
    `areas`, a list of area keys or ["*"] for general, and `kind`) and watched names."""
    if situation.get("profile"):
        _setup_profile(world, situation["profile"])
    with Session(world.db) as session:
        for feed in situation.get("feeds", []):
            row = Feed(feed_url=feed["url"], name=feed["name"], kind="rss", added_via="manual",
                       enabled=feed.get("enabled", True), source_kind=feed.get("kind"),
                       areas=json.dumps(feed["areas"]) if "areas" in feed else None)
            if feed.get("error"):
                row.last_fetch_status, row.last_error = "error", feed["error"]
            session.add(row)
            session.commit()
            session.refresh(row)
            world.ids[f"feed:{feed['name']}"] = row.id
        for name in situation.get("watch", []):
            entity = WatchEntity(name=name, kind="company", status="active", added_via="user")
            session.add(entity)
            session.commit()
            session.refresh(entity)
            world.ids[f"watch:{name}"] = entity.id


def change_feeds(world: World, remove: list[str], add: list[dict]) -> None:
    """Remove feeds by name, then add feeds; a removed last feed's number goes to the next one added."""
    with Session(world.db) as session:
        for name in remove:
            for row in session.exec(select(Feed).where(Feed.name == name)):
                session.delete(row)
        session.commit()
        for feed in add:
            row = Feed(feed_url=feed["url"], name=feed["name"], kind="rss", added_via="manual")
            session.add(row)
            session.commit()
            session.refresh(row)
            world.ids[f"feed:{feed['name']}"] = row.id


def _fakes(world: World, case: dict, stack: ExitStack) -> None:
    """Replace every action seam that would reach the network; each fake notes what it was asked."""
    title = case.get("situation", {}).get("feed_title") or DEFAULT_FEED_TITLE
    material = case.get("material") or ""
    log = world.network

    def discover(url, deep, known):
        """A feed search that finds one feed on the page."""
        log.append(f"find {url}")
        return SimpleNamespace(candidates=[SimpleNamespace(
            feed_url=url.rstrip("/") + "/rss", name=title, kind="rss", already_subscribed=False)],
            reason=None, reason_code=None)

    def read_feed(url):
        """A feed check that finds a working feed."""
        log.append(f"test {url}")
        return {"title": title, "items": 12, "newest": "2026-11-20"}

    def probe(url):
        """The check made before a feed is added."""
        log.append(f"add {url}")
        return url, title, "rss"

    def fetch(ctx, url):
        """A page read that returns the case's material."""
        log.append(f"read {url}")
        return reading_actions.material_result(url, material or "An ordinary page.")

    def send_link(engine, settings, url, note=None, via="manual"):
        """A link sent to From you; nothing is fetched."""
        log.append(f"send {url}")
        return 1

    def no_names(*_args, **_kwargs):
        """The search for names to follow, which needs a model, is not available."""
        raise RuntimeError("No names can be looked up in an evaluation.")

    patches = [
        mock.patch.object(netguard, "resolve", lambda host: [PUBLIC_ADDRESS]),
        mock.patch.object(feed_actions, "_discover", discover),
        mock.patch.object(feed_actions, "_read_feed", read_feed),
        mock.patch.object(feed_actions, "_probe", probe),
        mock.patch.object(reading_actions, "_fetch_and_clean", fetch),
        mock.patch.object(sources_actions, "capture_url", send_link),
        mock.patch.object(watch_actions, "run_track_now", lambda *a, **k: 0),
        mock.patch.object(watch_actions, "discover_detailed", no_names),
    ]
    for patch in patches:
        stack.enter_context(patch)
    netguard.clear_lookup_cache()
    stack.callback(netguard.clear_lookup_cache)


def _block_name_lookups(stack: ExitStack) -> None:
    """Refuse every host-name lookup, a second line of defence behind the fakes."""
    def refuse(*_args, **_kwargs):
        """Any lookup of a host name fails."""
        raise OSError(NO_NETWORK)

    stack.enter_context(mock.patch.object(socket, "getaddrinfo", refuse))


@contextlib.contextmanager
def isolated_world(case: dict, *, offline: bool) -> Iterator[World]:
    """Build the world of one case, and take it down afterwards.

    `offline` also refuses host-name lookups (used when no real engine is called).
    """
    with ExitStack() as stack, tempfile.TemporaryDirectory(
            prefix="spyglass-eval-", ignore_cleanup_errors=True) as folder:
        stack.enter_context(fake_keyring())
        stack.enter_context(hidden_environment())
        situation = case.get("situation", {})
        data = Path(folder) / "data"
        data.mkdir()
        settings = Settings(_env_file=None, data_dir=data, **situation.get("settings", {}))
        db = create_db_engine(Path(folder) / "agents.db")
        stack.callback(db.dispose)
        init_db(db)
        world = World(Path(folder), db, settings)
        _fakes(world, case, stack)
        if offline:
            _block_name_lookups(stack)
        _setup_situation(world, situation)
        yield world
