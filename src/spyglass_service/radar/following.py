"""The read model of the Following page: the areas, their sources, general and not yet assigned ones.

`following_view` answers GET /api/radar/following. A source is a `Feed` row (a feed, or one of the
two built-in entries). Its state and counts come from the items it collected: a feed's items carry
its address (`Item.feed_url`), a built-in entry's items carry the name its collector stores them
under (`Item.source`). A story that came through a channel (mail, Slack, Raindrop, a news search)
has no source row here, so it is counted nowhere on this page.
"""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import case
from sqlmodel import Session, func, select

from spyglass_service.feed_registry import BUILTIN_ITEM_SOURCE, BUILTIN_READ_ADDRESS, BUILTIN_SOURCES
from spyglass_service.models import Feed, Item, RunLog
from spyglass_service.radar import source_ties
from spyglass_service.radar.page_sources import NO_LIST, failure_sentence, is_page
from spyglass_service.radar.models import Assessment, RadarDoc, WatchEntity, loads
from spyglass_service.radar.profile_defaults import load_profile, profile_sections
from spyglass_service.radar.setup_state import _from_you_channel
from spyglass_service.radar.source_reasons import reason_from_page_code, reason_from_text, reason_phrase
from spyglass_service.radar.sources import RUN_SOURCES
from spyglass_service.radar.tracks import TRACKS_KEY

logger = logging.getLogger(__name__)

# A source is quiet when it works and brought nothing for this long.
QUIET_DAYS = 14
# The window of the counts.
COUNT_DAYS = 30
# The judged tiers that put a story in a brief (Top, Worth knowing and Skim); "out" and "unjudged" never do.
BRIEF_TIERS = ("top", "notable", "skim")
# The watch names the reader chose to follow, as opposed to suggestions and rejected ones.
_HELD_NAMES = ("active", "muted")


def _naive(value: datetime | None) -> datetime | None:
    """A datetime as naive UTC, the way SQLite stores them; None stays None."""
    if value is None:
        return None
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


def _iso(value: datetime | None) -> str | None:
    """ISO text of a naive-UTC datetime with its zone, or None."""
    return value.replace(tzinfo=UTC).isoformat() if value else None


def _group_key(feed: Feed) -> tuple[str, str | None]:
    """How the items of a source are found: ("feed", address) or ("source", collector name)."""
    if feed.kind in BUILTIN_SOURCES:
        return ("source", BUILTIN_ITEM_SOURCE.get(feed.kind))
    return ("feed", feed.feed_url)


def _item_stats(session: Session, feeds: list[Feed], now: datetime) -> dict[tuple, dict]:
    """Per source key: newest collection, stories in 14 and 30 days, and stories in a brief in 30 days."""
    d14, d30 = now - timedelta(days=QUIET_DAYS), now - timedelta(days=COUNT_DAYS)
    keys = {_group_key(f) for f in feeds}
    stats: dict[tuple, dict] = {}
    for kind, column in (("feed", Item.feed_url), ("source", Item.source)):
        wanted = [v for k, v in keys if k == kind and v]
        if not wanted:
            continue
        rows = session.exec(
            select(column, func.max(Item.fetched_at),
                   func.sum(case((Item.fetched_at >= d14, 1), else_=0)),
                   func.sum(case((Item.fetched_at >= d30, 1), else_=0)))
            .where(column.in_(wanted)).group_by(column)).all()  # type: ignore[attr-defined]
        for value, newest, n14, n30 in rows:
            stats[(kind, value)] = {"newest": _naive(newest), "n14": int(n14 or 0), "n30": int(n30 or 0),
                                    "brief": 0}
        briefed = session.exec(
            select(column, func.count(Item.id)).join(Assessment, Assessment.item_id == Item.id)
            .where(column.in_(wanted), Item.fetched_at >= d30, Assessment.tier.in_(BRIEF_TIERS))  # type: ignore[attr-defined]
            .group_by(column)).all()
        for value, count in briefed:
            stats[(kind, value)]["brief"] = int(count)
    return stats


def _last_runs(session: Session, feeds: list[Feed], status: str | None = None) -> dict[str, RunLog]:
    """The newest RunLog row of each built-in entry's collector, by collector name; with `status`,
    the newest row of that status (the last good read uses "ok")."""
    runs: dict[str, RunLog] = {}
    for feed in feeds:
        collector = BUILTIN_ITEM_SOURCE.get(feed.kind)
        if collector and collector not in runs:
            query = select(RunLog).where(RunLog.source == RUN_SOURCES[collector])
            if status is not None:
                query = query.where(RunLog.status == status)
            row = session.exec(query.order_by(RunLog.id.desc())).first()  # type: ignore[attr-defined]
            if row is not None:
                runs[collector] = row
    return runs


def _why(raw: str | None) -> str:
    """The plain reason for a failure text; the text itself is never shown (it is kept for the log).

    The reason comes from the shared set every kind of source uses; a failure that kept no text at
    all says so, as it always has.
    """
    if not " ".join((raw or "").split()):
        return "no reason was given"
    return reason_phrase(reason_from_text(raw))


# The collection log names of the feed collector and the page collector: their newest run dates
# the outcome a feed or page source carries on its row.
_FEED_RUNS = "rss"
_PAGE_RUNS = RUN_SOURCES["pages"]


def _collection_times(session: Session) -> dict[str, datetime]:
    """When the newest feed collection and page collection started, by "feed" and "page" (naive UTC)."""
    times: dict[str, datetime] = {}
    for key, name in (("feed", _FEED_RUNS), ("page", _PAGE_RUNS)):
        started = session.exec(select(func.max(RunLog.started_at)).where(RunLog.source == name)).one()
        if started is not None:
            times[key] = _naive(started)  # type: ignore[assignment]
    return times


def _collected(feed: Feed, run: RunLog | None,
               times: dict[str, datetime]) -> tuple[str | None, datetime | None, str | None]:
    """(status, when, raw failure text) of a source's newest collection; status None when never read.

    A built-in entry is read by its collector, whose newest run says how it went; its row only
    carries a fetch status when something else wrote one. A feed or page source carries its outcome
    on its row, dated by the start of the newest run of its collector: every outcome that run wrote
    came after it, and an edit of the row never moves it. Without a logged run, `updated_at` dates it
    (the collectors stamp it with every outcome; `last_fetch_at` keeps the last success only).
    """
    if feed.kind in BUILTIN_SOURCES and run is not None:
        return run.status, _naive(run.finished_at or run.started_at), run.detail
    logged = times.get("page" if is_page(feed) else "feed")
    return feed.last_fetch_status, logged or _naive(feed.updated_at), feed.last_error


def _tested_last(feed: Feed, when: datetime | None, status: str | None) -> bool:
    """True when the reader's last test is the newest outcome of the source (a tie goes to the test)."""
    tested = _naive(feed.last_test_at)
    if not feed.last_test_status or tested is None:
        return False
    return status is None or when is None or tested >= when


def _failure_sentence(feed: Feed, code: str, raw: str | None, from_test: bool) -> str:
    """The row's sentence for a failure, from the collection's own text or from a test's reason."""
    builtin = feed.kind in BUILTIN_SOURCES
    if is_page(feed):
        if not from_test:
            return failure_sentence(raw)
        return failure_sentence(NO_LIST) if code == "not_a_feed" else \
            f"The page could not be read: {reason_phrase(code)}."
    why = reason_phrase(code) if from_test else _why(raw)
    return f"The {'service' if builtin else 'feed'} could not be read: {why}."


def _outcome(feed: Feed, run: RunLog | None,
             times: dict[str, datetime]) -> tuple[bool, bool, str | None, str | None]:
    """(failed, from a test, shared reason code, sentence) of the newest outcome of a source."""
    status, when, raw = _collected(feed, run, times)
    if _tested_last(feed, when, status):
        if feed.last_test_status != "error":
            return False, True, None, None
        code = feed.last_test_reason or "other"
        return True, True, code, _failure_sentence(feed, code, None, from_test=True)
    if status != "error":
        return False, False, None, None
    logger.debug("source %r failed: %s", feed.name, raw)
    code = reason_from_page_code(raw) if is_page(feed) else reason_from_text(raw)
    return True, False, code, _failure_sentence(feed, code, raw, from_test=False)


def _state(feed: Feed, stat: dict | None, outcome: tuple[bool, bool, str | None, str | None],
           now: datetime) -> tuple[str, str | None]:
    """(state, one sentence) of a source: off, failing, quiet or working.

    `outcome` is the newest of the last collection and the reader's last test (`_outcome`). A
    passing test that is newer than the collection shows the source working: the reader has just
    seen it answer.
    """
    if not feed.enabled:
        return "off", None
    failed, from_test, _code, sentence = outcome
    if failed:
        return "failing", sentence
    if from_test:
        return "working", None
    # A source added a few days ago has not had time to be quiet.
    old_enough = (_naive(feed.created_at) or now) <= now - timedelta(days=QUIET_DAYS)
    if old_enough and (stat is None or stat["n14"] == 0):
        return "quiet", f"Nothing new has come from this source in the last {QUIET_DAYS} days."
    return "working", None


def _last_good(feed: Feed, good_run: RunLog | None) -> datetime | None:
    """When the source last worked: its newest successful collection or passing test (naive UTC)."""
    if feed.kind in BUILTIN_SOURCES:
        collected = _naive(good_run.finished_at or good_run.started_at) if good_run else None
    else:
        collected = _naive(feed.last_fetch_at)
    tested = _naive(feed.last_test_at) if feed.last_test_status == "ok" else None
    return max((t for t in (collected, tested) if t is not None), default=None)


def _source_dict(feed: Feed, stat: dict | None, runs: tuple[RunLog | None, RunLog | None], keys: list[str],
                 now: datetime, times: dict[str, datetime]) -> dict:
    """One Source of the page, from a feed row, its item statistics, its collector's newest run and
    newest good run (built-ins) and the times of the newest feed and page collections."""
    run, good_run = runs
    builtin = feed.kind in BUILTIN_SOURCES
    stored, general = source_ties.read_areas(feed.areas, builtin=builtin)
    outcome = _outcome(feed, run, times)
    state, detail = _state(feed, stat, outcome, now)
    failed, _from_test, code, _sentence = outcome
    traceable = _group_key(feed)[1] is not None  # a built-in entry without a collector name cannot be told apart
    return {
        # A built-in shows the web address its reader reads; its internal label never reaches the page.
        "id": feed.id, "name": feed.name,
        "address": BUILTIN_READ_ADDRESS.get(feed.kind, feed.feed_url) if builtin else feed.feed_url,
        "builtin": feed.kind if builtin else None,
        "page": is_page(feed),  # a site without a feed, read from its listing page
        "kind": feed.source_kind, "areas": [k for k in stored if k in keys], "general": general,
        "enabled": feed.enabled, "state": state, "state_detail": detail,
        # The shared reason of the newest outcome when it failed (also for a source switched off).
        "reason": code if failed else None,
        "last_good_at": _iso(_last_good(feed, good_run)),
        "search_words": feed.search_text if feed.kind == "hacker_news" else None,
        "newest_at": _iso(stat["newest"]) if stat else None,
        "stories_30d": stat["n30"] if stat else 0,
        "in_brief_30d": (stat["brief"] if stat else 0) if traceable else None,
    }


def _sources(session: Session, feeds: list[Feed], keys: list[str], now: datetime) -> list[dict]:
    """The Source dicts of `feeds`, in the order given, as of `now` (naive UTC)."""
    stats, runs = _item_stats(session, feeds, now), _last_runs(session, feeds)
    good, times = _last_runs(session, feeds, status="ok"), _collection_times(session)
    return [_source_dict(f, stats.get(_group_key(f)),
                         (runs.get(BUILTIN_ITEM_SOURCE.get(f.kind, "")), good.get(BUILTIN_ITEM_SOURCE.get(f.kind, ""))),
                         keys, now, times)
            for f in feeds]


def _now(now: datetime | None) -> datetime:
    """`now` as naive UTC, or the current time (a fixed `now` is for tests)."""
    return _naive(now or datetime.now(UTC))


def source_view(session: Session, feed_id: int, now: datetime | None = None) -> dict | None:
    """The Source of one feed row (the answer of a change), or None when there is no such row."""
    feed = session.get(Feed, feed_id)
    if feed is None:
        return None
    keys = [s["key"] for s in profile_sections(session)]
    return _sources(session, [feed], keys, _now(now))[0]


def _area_story_counts(session: Session, now: datetime) -> dict[str, int]:
    """Judged stories that were kept (not tier "out"), collected in the last 30 days, per area key."""
    rows = session.exec(select(Assessment.section, func.count(Assessment.id))
                        .join(Item, Item.id == Assessment.item_id)
                        .where(Item.fetched_at >= now - timedelta(days=COUNT_DAYS),
                               Assessment.section != "", Assessment.tier != "out")
                        .group_by(Assessment.section)).all()
    return {section: int(count) for section, count in rows}


def _earlier(session: Session) -> dict:
    """What the data folder holds of the earlier way: watch names and followed subjects."""
    names = session.exec(select(func.count(WatchEntity.id))
                         .where(WatchEntity.status.in_(_HELD_NAMES))).one()  # type: ignore[attr-defined]
    row = session.get(RadarDoc, TRACKS_KEY)
    doc = loads(row.body if row else None, None)
    tracks = doc.get("tracks") if isinstance(doc, dict) else None
    return {"watch_names": int(names), "subjects": len([t for t in tracks or [] if isinstance(t, dict)])}


def following_view(session: Session, settings, now: datetime | None = None) -> dict:
    """Everything the Following page shows, as of `now` (the current time unless a test fixes it).

    Returns:
        {"areas": [Area], "general": [Source], "unassigned": [Source], "earlier": {...},
        "sent_by_you": bool}. A source tied to two areas is listed under both. A source whose
        keys all name areas that no longer exist is listed as not yet assigned.
    """
    sections = profile_sections(session)
    keys = [s["key"] for s in sections]
    feeds = sorted(session.exec(select(Feed)).all(), key=lambda f: ((f.name or "").casefold(), f.id or 0))
    now = _now(now)
    sources = _sources(session, feeds, keys, now)
    counts = _area_story_counts(session, now)
    stored_topics = (load_profile(session) or {}).get("topics")
    topics = [t for t in stored_topics if isinstance(t, dict)] if isinstance(stored_topics, list) else []
    areas = [{"key": s["key"], "label": s.get("label") or s["key"], "description": s.get("description") or "",
              "details": [t["name"] for t in topics if t.get("section") == s["key"]],
              "sources": [src for src in sources if s["key"] in src["areas"]],
              "stories_30d": counts.get(s["key"], 0)} for s in sections]
    return {"areas": areas,
            "general": [s for s in sources if s["general"]],
            "unassigned": [s for s in sources if not s["general"] and not s["areas"]],
            "earlier": _earlier(session), "sent_by_you": bool(_from_you_channel(settings))}


def area_view(session: Session, settings, key: str) -> dict | None:
    """The Area of one key as the page shows it (the answer of a change), or None when there is none."""
    return next((a for a in following_view(session, settings)["areas"] if a["key"] == key), None)
