"""The repair actions of the Following page: test a source again, try its fixes, change its address.

Testing and trying fixes read through the guarded reader and change nothing but the test's outcome
on the source's row, so the assistant may run them directly. Changing an address is a write, which
the Following assistant only proposes (`naming.target_named` never names it), and the reader
confirms on the row. No result carries a feed's title or a site's name: each answers numbers,
switches, fixed words and, for a found feed, the address Spyglass found, because a source's name
can be text from outside.
"""

from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from spyglass_service.feed_http import PAGE_KIND
from spyglass_service.feed_registry import BUILTIN_SOURCES
from spyglass_service.models import Feed
from spyglass_service.radar.actions.registry import MAX_ID, Action, ActionContext, ActionError, register
from spyglass_service.radar.following_errors import SourceNotFound

# The repair modules read sources through the feed actions of this same package, which registers this
# module when it loads; they are imported when an action runs, so either side can be imported first.

PAGE = "sources"
NO_SOURCE = "There is no source with that number."


class _Input(BaseModel):
    """Base of every input: unknown fields are an error, so a misspelt field is noticed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SourceIdInput(_Input):
    """A source, by its number."""

    id: int = Field(ge=1, le=MAX_ID)


class AddressInput(SourceIdInput):
    """A source and its new address."""

    address: str = Field(min_length=1, max_length=2048)


def _row(session, source_id: int) -> Feed:
    """The source's row, or a plain refusal."""
    feed = session.get(Feed, source_id)
    if feed is None:
        raise ActionError(NO_SOURCE)
    return feed


def _test_source(ctx: ActionContext, args: SourceIdInput) -> dict:
    """Read a stored source once; keep the outcome on its row; answer whether it works."""
    from spyglass_service.radar import source_test  # noqa: PLC0415 -- see the note on the imports

    with ctx.session() as session:
        feed = _row(session, args.id)
        result = source_test.test_source(session, feed)
        source_test.record_test(session, feed, result, datetime.now(UTC))
    return {"id": args.id, "works": result.works, "items": result.items, "reason_code": result.reason_code}


def _try_fixes(ctx: ActionContext, args: SourceIdInput) -> dict:
    """Run the fixes that fit why a source fails; an offered feed address counts as one Spyglass returned."""
    from spyglass_service.radar import source_fixes  # noqa: PLC0415 -- see the note on the imports

    with ctx.session() as session:
        result = source_fixes.try_fixes(session, _row(session, args.id))
    offer = result.offer
    return {"id": args.id, "fixed": result.fixed, "tried": list(result.tried), "reason_code": result.reason_code,
            "offer": {"kind": offer.kind, "feed_url": offer.address, "items": offer.items} if offer else None}


def _change_address(ctx: ActionContext, args: AddressInput) -> dict:
    """Give a source a new address once it reads as the same type (a built-in becomes an ordinary
    source). A refusal for an address already in use names only the other source's number."""
    from spyglass_service.radar import source_address  # noqa: PLC0415 -- see the note on the imports

    reader_path = Path(ctx.settings.data_dir) / "reader.db"
    with ctx.session() as session:
        converted = _row(session, args.id).kind in BUILTIN_SOURCES
        try:
            feed = source_address.change_address(session, args.id, args.address, reader_path=reader_path)
        except source_address.AddressRefused as exc:
            if exc.code == "duplicate" and exc.other_id is not None:
                raise ActionError(f"That address is already used by source {exc.other_id}.") from exc
            raise ActionError(str(exc)) from exc
        except SourceNotFound as exc:
            raise ActionError(NO_SOURCE) from exc
        kind = "page" if feed.kind == PAGE_KIND else "feed"
    return {"id": args.id, "kind": kind, "converted": converted}


register(Action("sources_test_source", PAGE,
                "Test a stored source again by its number (feed, page source or built-in); answers works, "
                "items and reason_code (a fixed word) and keeps the outcome on the source's row.",
                SourceIdInput, False, _test_source))
register(Action("sources_try_fixes", PAGE,
                "Run the fixes that fit why a source fails (read again, look for the site's feed, offer a "
                "page source), within one minute; answers fixed, tried, reason_code and an offer with the "
                "found feed_url. Nothing changes but a working retry's outcome.",
                SourceIdInput, False, _try_fixes))
register(Action("sources_change_address", PAGE,
                "Change a source's address after reading it; a built-in becomes an ordinary feed or page "
                "source. Use an address the reader wrote or one Spyglass returned, tested first.",
                AddressInput, True, _change_address))
