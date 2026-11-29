"""Build the active collector set from the Feed registry."""

from sqlalchemy import Engine
from sqlmodel import Session

from spyglass_service.collectors.base import Collector
from spyglass_service.collectors.raindrop import RaindropCollector
from spyglass_service.collectors.rss import RssCollector
from spyglass_service.config import Settings
from spyglass_service.feed_http import PAGE_KIND, is_builtin_address
from spyglass_service.feed_registry import list_feeds


def build_collectors(settings: Settings, engine: Engine) -> list[Collector]:
    """Return one collector per configured source; unconfigured sources are skipped.

    The Feed registry is the only source of feeds: an empty registry stays empty, and no
    note in a vault is read to fill it.

    Only *enabled* Feed rows contribute to the RSS collector; disabled rows are
    silently ignored so the user can pause a feed without losing its history. The entries for
    Hacker News and community papers are rows of the same list but are not feeds: their own
    collectors read them, so the RSS collector never receives them. A page source (a site without
    a feed) is kept out the same way: its address is a web page, which the feed reader would
    fetch and report as a broken feed.

    Args:
        settings: Runtime settings (data_dir, raindrop_token, feed_note_path).
        engine: SQLAlchemy engine connected to the Spyglass database.

    Returns:
        List of configured Collector instances (may be empty).
    """
    collectors: list[Collector] = []

    with Session(engine) as session:
        feed_urls = [
            f.feed_url for f in list_feeds(session)
            if f.enabled and not is_builtin_address(f.feed_url) and f.kind != PAGE_KIND
        ]

    if feed_urls:
        collectors.append(
            RssCollector(feed_urls=feed_urls, reader_db_path=settings.data_dir / "reader.db")
        )

    if settings.raindrop_token:
        collectors.append(RaindropCollector(token=settings.raindrop_token))

    return collectors
