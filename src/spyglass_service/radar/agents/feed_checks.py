"""The checks a source's chip shows, taken from Spyglass's own feed tests in the conversation.

When the Following agent tests a feed (`sources_test_feed`), the loop keeps the outcome with the
conversation, under the address it tested and the address the test resolved to: whether it works,
how many items it holds and its newest date. A chip that adds a feed shows the checks that passed
from that record, written by Spyglass; nothing the model writes reaches a check. A feed whose last
test in the conversation failed is left out of a proposal. A feed never tested in the conversation
is offered with the words "not tested yet" and is never chosen in advance; pressing the button
tests it before it is added, as the add action always does. The chips of one group that add feeds
are put in the order of the five kinds.
"""

import dataclasses
import re
from datetime import UTC, datetime

from sqlalchemy import Engine as DbEngine
from sqlmodel import Session

from spyglass_service.radar.agents import ids
from spyglass_service.radar.agents.addresses import address_key, host_of
from spyglass_service.radar.agents.protocol import ProposalItem
from spyglass_service.radar.models import AssistThread, dumps, loads
from spyglass_service.radar.source_ties import KIND_LABELS, SOURCE_KINDS

# The action whose chips carry checks, and the action whose results are recorded.
CHECKED = "sources_add_feed"
TESTED = "sources_test_feed"
# The most addresses whose checks a conversation keeps; the oldest go first.
MAX_KEPT = 300
UNTESTED = "not tested yet"
# The group Spyglass adds to a proposal of sources for the sites it tested in the conversation and
# could not read, and what it says about each. The words are Spyglass's own: the reason a site gave
# is text from outside and is never shown.
UNREAD_LABEL = "Could not be read"
UNREAD_REASON = "Spyglass found no feed it can read at the address that was tried."
# The most such sites one proposal lists.
MAX_UNREAD = 20
# A model chooses the addresses it tests, so a host is listed only when it is a plain name: lower
# case letters, digits, dots and dashes, and no longer than this. Anything else could be a sentence
# dressed as a host, or a name in letters that only look like the ones the reader knows.
MAX_UNREAD_HOST = 60
_PLAIN_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+")
UNTESTED_DETAIL = "not tested yet; Spyglass tests it when you add it"


def entries_from_test(args: dict, result: object) -> dict[str, dict]:
    """The records one feed test gives, by address: {"works", "items", "newest"}.

    The record is kept under the address that was tested, and for a working feed also under the
    address the test resolved to (the one a chip will usually carry).
    """
    if not isinstance(result, dict) or not isinstance(args.get("url"), str):
        return {}
    works = bool(result.get("works"))
    items = result.get("items")
    newest = result.get("newest")
    entry = {"works": works,
             "items": items if isinstance(items, int) and not isinstance(items, bool) else 0,
             "newest": newest if isinstance(newest, str) else None}
    keys = [address_key(args["url"])]
    if works and isinstance(result.get("feed_url"), str):
        keys.append(address_key(result["feed_url"]))
    return {key: entry for key in keys if key}


def stored_checks(db: DbEngine, thread_id: int) -> dict[str, dict]:
    """The feed checks kept with a conversation (empty when there are none)."""
    with Session(db) as session:
        thread = session.get(AssistThread, thread_id)
        found = loads(thread.agent_checks, {}) if thread is not None else {}
    return {k: v for k, v in found.items() if isinstance(v, dict)} if isinstance(found, dict) else {}


def add_checks(db: DbEngine, thread_id: int, entries: dict[str, dict], token: str | None) -> None:
    """Keep more feed checks on the conversation, only while it has `token`; a new test replaces an old one."""
    if not entries:
        return
    with ids.LOCK, Session(db) as session:
        thread = session.get(AssistThread, thread_id)
        if thread is None or thread.agent_token != token:
            return
        found = loads(thread.agent_checks, {})
        kept = {k: v for k, v in found.items() if k not in entries} if isinstance(found, dict) else {}
        kept.update(entries)
        thread.agent_checks = dumps(dict(list(kept.items())[-MAX_KEPT:]))
        session.add(thread)
        session.commit()


def _parsed(text: str) -> datetime | None:
    """A date or a date and time as an aware datetime (UTC when it names no zone), or None."""
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def ago(iso: str | None, now: datetime) -> str | None:
    """How old a date is in plain words ("3 hours ago", "2 days ago"); None for no readable date."""
    found = _parsed(iso) if isinstance(iso, str) else None
    if found is None:
        return None
    hours = max(0.0, (now - found).total_seconds() / 3600)
    if hours < 1:
        return "less than an hour ago"
    if hours < 48:
        whole = int(hours)
        return f"{whole} hour{'s' if whole != 1 else ''} ago"
    days = int(hours // 24)
    if days < 60:
        return f"{days} days ago"
    return f"{days // 30} months ago"


def passed(entry: dict, now: datetime) -> list[str]:
    """The checks a working feed passed, in plain words."""
    items = entry.get("items") or 0
    checks = ["feed found", f"{items} item{'s' if items != 1 else ''}" if items else "no items yet"]
    when = ago(entry.get("newest"), now)
    if when:
        checks.append(f"newest {when}")
    return checks


def annotate(item: ProposalItem, detail: str | None, checks: dict[str, dict],
             now: datetime) -> tuple[ProposalItem, str | None, dict, str | None]:
    """A feed chip with its checks: (item, detail, fields to store, drop reason or None).

    The checks come from the conversation's own record of feed tests (`checks`). A feed whose
    test failed is dropped ("failed_check"); one never tested is kept but not chosen in advance.
    """
    url = item.args.get("url")
    entry = checks.get(address_key(url)) if isinstance(url, str) else None
    if entry is not None and not entry.get("works"):
        return item, detail, {}, "failed_check"
    kind = item.args.get("kind")
    extra: dict = {"tag": KIND_LABELS[kind]} if kind in KIND_LABELS else {}
    if entry is None:
        extra["checks"] = [UNTESTED]
        words = UNTESTED_DETAIL
        item = dataclasses.replace(item, selected=False)
    else:
        extra["checks"] = passed(entry, now)
        words = ", ".join(extra["checks"])
    return item, f"{detail}; checks: {words}" if detail else f"checks: {words}", extra, None


def _rank(item: dict) -> int:
    """Where a feed chip goes in the order of the five kinds; one without a kind goes last."""
    kind = (item.get("args") or {}).get("kind")
    return SOURCE_KINDS.index(kind) if kind in SOURCE_KINDS else len(SOURCE_KINDS)


def order_by_kind(items: list[dict]) -> list[dict]:
    """The chips of one group with those that add a feed in the order of the five kinds.

    Other chips keep their places; feeds of the same kind keep the model's order.
    """
    slots = [i for i, item in enumerate(items) if item.get("action") == CHECKED]
    ordered = sorted((items[i] for i in slots), key=_rank)
    out = list(items)
    for slot, item in zip(slots, ordered, strict=True):
        out[slot] = item
    return out


def unread_sites(checks: dict[str, dict], offered: list[dict]) -> list[dict]:
    """The sites whose test failed in the conversation and that the proposal offers no source of.

    `checks` are the conversation's feed tests by address, `offered` the kept items of the
    proposal. Each entry is `{"site": host, "reason": UNREAD_REASON}`; a site appears once.
    """
    have = {host_of((item.get("args") or {}).get("url") or "") for item in offered
            if item.get("action") == CHECKED}
    sites: list[str] = []
    for address, entry in checks.items():
        host = host_of(address)
        if (host and not entry.get("works") and host not in have and host not in sites
                and len(host) <= MAX_UNREAD_HOST and _PLAIN_HOST.fullmatch(host)):
            sites.append(host)
    return [{"site": site, "reason": UNREAD_REASON} for site in sites[:MAX_UNREAD]]
