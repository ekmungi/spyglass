"""Remove a feed together with everything collected from it: the one routine behind every way to delete a feed."""

from sqlalchemy import Engine
from sqlmodel import Session, select

from spyglass_service.config import Settings
from spyglass_service.feed_http import use_browser_user_agent
from spyglass_service.feed_registry import delete_feed, get_feed
from spyglass_service.lifecycle import delete_cards
from spyglass_service.models import Card, Item
from spyglass_service.radar.page_state import delete_state


def remove_feed_with_items(engine: Engine, settings: Settings, feed_id: int, *, index=None) -> int | None:
    """Delete a feed, its cards and items (each tombstoned so it is not collected again).

    The sequence: find the cards whose item came from the feed, delete them with their items,
    forget the feed in the reader's own database, then drop the Feed row.

    Args:
        engine: Database engine.
        settings: Runtime settings (the data folder holds the reader database).
        feed_id: Primary key of the feed.
        index: The embedding index to keep in step, or None.

    Returns:
        The number of cards removed, or None when there is no feed with that id.
    """
    with Session(engine) as session:
        feed = get_feed(session, feed_id)
        if feed is None:
            return None
        feed_url = feed.feed_url
        card_ids: list[int] = list(session.exec(
            select(Card.id).join(Item, Card.item_id == Item.id).where(Item.feed_url == feed_url)
        ).all())

    removed = delete_cards(engine, settings, card_ids, index=index)["deleted"]

    try:
        from reader import make_reader  # noqa: PLC0415 -- imported here, like the feed endpoint did

        with make_reader(str(settings.data_dir / "reader.db")) as reader_instance:
            use_browser_user_agent(reader_instance)  # only deletes, but every reader carries the address guard
            reader_instance.delete_feed(feed_url)
    except Exception:  # noqa: BLE001 -- the reader did not know this feed, or its file is absent: safe to ignore
        pass

    with Session(engine) as session:
        delete_feed(session, feed_id)
        delete_state(session, feed_id)  # what a page source remembered goes with it
    return removed
