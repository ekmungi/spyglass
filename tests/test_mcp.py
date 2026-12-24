"""Tests for the MCP server tools (in-memory fastmcp client, no network)."""

import json
from pathlib import Path

import pytest
from fastmcp import Client
from sqlmodel import Session, select

from spyglass_service.config import Settings
from spyglass_service.db import create_db_engine, init_db
from spyglass_service.mcp_server import ServiceState, build_mcp
from spyglass_service.models import Card, CardState, Item, Tombstone


@pytest.fixture
def state(tmp_path: Path) -> ServiceState:
    vault = tmp_path / "vault"
    vault.mkdir()
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path / "data",
        vault_path=vault,
        interest_note_path=vault / "interests.md",
    )
    engine = create_db_engine(settings.db_path)
    init_db(engine)
    return ServiceState(settings=settings, engine=engine)


def add_item(state: ServiceState, ext_id: str) -> int:
    with Session(state.engine) as session:
        item = Item(source="rss", external_id=ext_id, title=f"T {ext_id}", url="https://x.test")
        session.add(item)
        session.commit()
        session.refresh(item)
        return item.id


async def call(state: ServiceState, tool: str, **kwargs):
    """Invoke one MCP tool in-memory and return its parsed payload."""
    async with Client(build_mcp(state)) as client:
        result = await client.call_tool(tool, kwargs)
    return json.loads(result.content[0].text)


async def test_get_interest_profile_returns_note_text(state: ServiceState) -> None:
    state.settings.interest_note_path.write_text("agentic AI only", encoding="utf-8")
    payload = await call(state, "get_interest_profile")
    assert "agentic AI" in payload["profile"]


async def test_selection_roundtrip(state: ServiceState) -> None:
    """The dashboard marks a selection; a Claude session reads it back."""
    state.set_selection([3, 5])
    payload = await call(state, "get_selection")
    assert payload["card_ids"] == [3, 5]


async def test_fetch_document_downloads_and_returns_text(state: ServiceState, monkeypatch) -> None:
    add_item(state, "a")
    from spyglass_service.cards import materialize_cards
    materialize_cards(state.engine)
    with Session(state.engine) as session:
        card_id = session.exec(select(Card)).first().id

    def fake_fetch(url, dest, **kwargs):
        return {"path": str(dest / "p.pdf"), "content_type": "application/pdf", "text": "PAPER"}

    monkeypatch.setattr("spyglass_service.documents.fetch_document", fake_fetch)
    payload = await call(state, "fetch_document", card_id=card_id)
    assert payload["text"] == "PAPER"
    assert payload["path"].endswith("p.pdf")


async def test_store_fulltext_fetches_and_stores_markdown(state: ServiceState, monkeypatch) -> None:
    """A session calls store_fulltext to fetch and store an item's full text."""
    add_item(state, "a")
    from spyglass_service.cards import materialize_cards
    materialize_cards(state.engine)
    with Session(state.engine) as session:
        card_id = session.exec(select(Card)).first().id

    def stub(url: str) -> dict:
        return {"markdown": "# Body", "content_type": "text/html", "status": "ok",
                "error": None, "source_url": url}

    monkeypatch.setattr("spyglass_service.fulltext.fetch_fulltext", stub)
    payload = await call(state, "store_fulltext", card_id=card_id)
    assert payload["status"] == "ok"
    assert payload["text_chars"] == len("# Body")


async def test_get_fulltext_returns_stored_markdown(state: ServiceState) -> None:
    item_id = add_item(state, "a")
    from spyglass_service.cards import materialize_cards
    from spyglass_service.content_store import store_fulltext
    materialize_cards(state.engine)
    with Session(state.engine) as session:
        card_id = session.exec(select(Card)).first().id
    store_fulltext(state.engine, item_id=item_id, markdown="# Body", source_url="u", content_type="text/html", status="ok")
    payload = await call(state, "get_fulltext", card_id=card_id)
    assert payload["status"] == "ok"
    assert payload["markdown"] == "# Body"


async def test_get_fulltext_absent_reports_status(state: ServiceState) -> None:
    add_item(state, "a")
    from spyglass_service.cards import materialize_cards
    materialize_cards(state.engine)
    with Session(state.engine) as session:
        card_id = session.exec(select(Card)).first().id
    payload = await call(state, "get_fulltext", card_id=card_id)
    assert payload["status"] == "absent"
    assert payload["markdown"] is None


async def test_get_preferences_returns_note(state: ServiceState) -> None:
    """The preference skill reads the learned-preferences note."""
    state.settings.preferences_note_path = state.settings.vault_path / "preferences.md"
    state.settings.preferences_note_path.write_text("Prefer agentic AI.", encoding="utf-8")
    payload = await call(state, "get_preferences")
    assert "agentic AI" in payload["preferences"]


async def test_get_overrides_lists_user_changes(state: ServiceState) -> None:
    """The preference skill reads the user's override signals to learn from them."""
    add_item(state, "a")
    from spyglass_service.cards import materialize_cards
    from spyglass_service.relevance import set_user_relevance
    materialize_cards(state.engine)
    with Session(state.engine) as session:
        card = session.exec(select(Card)).first()
        card_id = card.id
        # The value an automatic pass gave the card, which the user then changes.
        card.relevance = card.relevance_ai = "high"
        session.add(card)
        session.commit()
    set_user_relevance(state.engine, card_id, "low")
    payload = await call(state, "get_overrides")
    assert payload["overrides"][0]["card_id"] == card_id


async def test_get_feedback_lists_thumbed_cards(state: ServiceState) -> None:
    """The preference skill reads the user's thumbs-up/down as a learning signal."""
    add_item(state, "a")
    from spyglass_service.cards import materialize_cards
    from spyglass_service.feedback import set_feedback
    materialize_cards(state.engine)
    with Session(state.engine) as session:
        card_id = session.exec(select(Card)).first().id
    set_feedback(state.engine, card_id, "up")
    payload = await call(state, "get_feedback")
    assert payload["feedback"][0]["card_id"] == card_id
    assert payload["feedback"][0]["feedback"] == "up"


async def test_save_briefing_writes_note_and_finishes_the_card(state: ServiceState) -> None:
    item_id = add_item(state, "a")
    with Session(state.engine) as session:
        card = Card(item_id=item_id, summary="s", state=CardState.QUEUED)
        session.add(card)
        session.commit()
        session.refresh(card)
        card_id = card.id
    payload = await call(
        state, "save_briefing", card_id=card_id, title="Sync engines", markdown="# B"
    )
    briefing = Path(payload["path"])
    assert briefing.is_file()
    with Session(state.engine) as session:
        refreshed = session.get(Card, card_id)
    assert refreshed.state == CardState.FINISHED
    assert refreshed.briefing_path == str(briefing)


def _materialize_card_id(state: ServiceState, item_id: int) -> int:
    """Materialize the raw card for an item and return its card_id."""
    from spyglass_service.cards import materialize_cards

    materialize_cards(state.engine)
    with Session(state.engine) as session:
        return session.exec(select(Card).where(Card.item_id == item_id)).one().id


async def test_archive_items_dismisses_cards(state: ServiceState) -> None:
    """archive_items soft-archives a processed card (state DISMISSED), not deleted."""
    card_id = _materialize_card_id(state, add_item(state, "a"))
    payload = await call(state, "archive_items", card_ids=[card_id])
    assert payload["archived"] == 1
    with Session(state.engine) as session:
        assert session.get(Card, card_id).state == CardState.DISMISSED


async def test_unarchive_items_restores_cards(state: ServiceState) -> None:
    """unarchive_items returns an archived card to NEW so it reappears."""
    card_id = _materialize_card_id(state, add_item(state, "a"))
    await call(state, "archive_items", card_ids=[card_id])
    payload = await call(state, "unarchive_items", card_ids=[card_id])
    assert payload["unarchived"] == 1
    with Session(state.engine) as session:
        assert session.get(Card, card_id).state == CardState.NEW


async def test_archive_items_raindrop_cascade_reports_missing_token(state: ServiceState) -> None:
    """remove_from_raindrop with no token configured archives anyway and reports the
    cascade error -- no network call, no move to Processed (the fixture has no raindrop_token)."""
    card_id = _materialize_card_id(state, add_item(state, "a"))
    payload = await call(
        state, "archive_items", card_ids=[card_id], remove_from_raindrop=True
    )
    assert payload["archived"] == 1
    assert payload["raindrop_removed"] == 0
    assert "raindrop_error" in payload


async def test_delete_items_removes_card(state: ServiceState) -> None:
    """delete_items hard-deletes the card and leaves a tombstone to block re-collection."""
    card_id = _materialize_card_id(state, add_item(state, "del-1"))
    payload = await call(state, "delete_items", card_ids=[card_id])
    assert payload["deleted"] == 1
    with Session(state.engine) as session:
        assert session.get(Card, card_id) is None
        tombstones = session.exec(select(Tombstone)).all()
    assert len(tombstones) == 1


async def test_delete_items_reports_count_zero_for_unknown(state: ServiceState) -> None:
    """delete_items silently skips unknown card ids and returns deleted=0."""
    payload = await call(state, "delete_items", card_ids=[9999])
    assert payload["deleted"] == 0


async def test_find_similar_returns_neighbours(state: ServiceState) -> None:
    """find_similar returns id/title/score neighbours for a card."""
    from sqlmodel import Session, select

    from spyglass_service.cards import materialize_cards
    from spyglass_service.embeddings import embed_pending
    from spyglass_service.models import Card

    add_item(state, "a")
    add_item(state, "b")
    materialize_cards(state.engine)
    embed_pending(state.engine, state.ensure_index())
    with Session(state.engine) as session:
        cid = session.exec(select(Card)).first().id

    payload = await call(state, "find_similar", card_id=cid)

    assert "similar" in payload
    assert len(payload["similar"]) == 1
    neighbour = payload["similar"][0]
    assert set(neighbour) == {"card_id", "title", "score"}


async def test_store_fulltext_stores_without_deep_embed(state: ServiceState) -> None:
    """store_fulltext persists content but no longer creates a deep embedding."""
    from sqlmodel import Session, select

    from spyglass_service.cards import materialize_cards
    from spyglass_service.models import Card, Embedding

    add_item(state, "a")
    materialize_cards(state.engine)
    with Session(state.engine) as s:
        card_id = s.exec(select(Card)).first().id
    result = await call(state, "store_fulltext", card_id=card_id, markdown="a body about the topic")
    assert result["status"] == "ok"
    with Session(state.engine) as s:
        deep = s.exec(select(Embedding).where(Embedding.text_source == "deep")).first()
    assert deep is None  # deep / mean-pool embedding is retired


async def test_get_handoff_returns_the_long_prompt(state: ServiceState) -> None:
    """A prompt too long for the claude:// link is fetched by the session."""
    handoff_id = state.handoffs.put("the whole transcript")
    assert await call(state, "get_handoff", handoff_id=handoff_id) == {"text": "the whole transcript"}
    missing = await call(state, "get_handoff", handoff_id="nope")
    assert missing["error"] == "not_found"
