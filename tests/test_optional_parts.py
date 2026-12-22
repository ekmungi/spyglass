"""Spyglass when a library cannot be loaded: PyMuPDF for PDFs, fastembed for the local AI model.

Both are part of every installation, so this happens only when one is damaged. Each test blocks the
import and checks that the rest still works: PDFs are read with pypdf, and what needs the model
says so instead of failing.
"""

import io
import sys
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from spyglass_service import capabilities
from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.embeddings import (
    ARCTIC_DIM,
    ARCTIC_MODEL,
    EmbeddingIndex,
    embed_pending,
    fastembed_embedder,
)
from spyglass_service.extractors.pdf import extract_pdf
from spyglass_service.models import Card, Item


def _block(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """Make `import name` fail for each name, as a damaged installation does."""
    for name in names:
        for loaded in [m for m in sys.modules if m == name or m.startswith(name + ".")]:
            monkeypatch.delitem(sys.modules, loaded)
        monkeypatch.setitem(sys.modules, name, None)


def _pdf_with_text(text: str) -> bytes:
    """A one-page PDF holding `text`, made with PyMuPDF before any import is blocked."""
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    out = io.BytesIO(doc.tobytes())
    doc.close()
    return out.getvalue()


def test_pdf_is_read_with_pypdf_without_pymupdf(monkeypatch: pytest.MonkeyPatch) -> None:
    content = _pdf_with_text("Spyglass reads this page")
    _block(monkeypatch, "fitz", "pymupdf")
    assert "Spyglass reads this page" in extract_pdf(content)


def test_unreadable_pdf_gives_empty_text_without_pymupdf(monkeypatch: pytest.MonkeyPatch) -> None:
    _block(monkeypatch, "fitz", "pymupdf")
    assert extract_pdf(b"not a pdf at all") == ""


def test_embedding_without_the_model_says_it_cannot_be_loaded(monkeypatch: pytest.MonkeyPatch) -> None:
    _block(monkeypatch, "fastembed")
    embed = fastembed_embedder()
    with pytest.raises(capabilities.LocalModelMissing, match="local AI model could not be loaded"):
        embed(["a text"])


def test_embed_pending_skips_quietly_without_the_model(engine) -> None:
    """The background pass embeds nothing and raises nothing; no half-written rows remain."""
    def missing(_texts: list[str]) -> np.ndarray:
        raise capabilities.LocalModelMissing()

    with Session(engine) as session:
        item = Item(source="rss", external_id="e1", url="https://example.com/a", title="A")
        session.add(item)
        session.commit()
        session.refresh(item)
        item_id = item.id
        session.add(Card(item_id=item_id, summary="a summary"))
        session.commit()
    index = EmbeddingIndex(missing, ARCTIC_MODEL, ARCTIC_DIM)
    assert embed_pending(engine, index) == 0
    assert not index.has(item_id)


def _client(tmp_path: Path) -> tuple[TestClient, object]:
    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    app = create_app(settings, started_by="desktop")
    return TestClient(app), app


def test_a_request_that_needs_the_model_gets_503(tmp_path: Path) -> None:
    """Any route whose work reaches the missing model answers with a plain reason, not a 500."""
    client, app = _client(tmp_path)

    @app.get("/test-only/embed")
    def needs_the_model() -> dict:
        raise capabilities.LocalModelMissing()

    try:
        reply = client.get("/test-only/embed")
    finally:
        app.state.engine.dispose()
    assert reply.status_code == 503
    assert "local AI model could not be loaded" in reply.json()["detail"]


def test_related_items_fall_back_to_text_without_the_model(tmp_path: Path) -> None:
    """Search by meaning is off; the related-items search still answers from the words."""
    settings = Settings(_env_file=None, data_dir=tmp_path / "data")

    def missing(_texts: list[str]) -> np.ndarray:
        raise capabilities.LocalModelMissing()

    app = create_app(settings, index=EmbeddingIndex(missing, ARCTIC_MODEL, ARCTIC_DIM),
                     skip_startup_embed=True)
    try:
        with TestClient(app) as client:
            reply = client.get("/api/radar/feed/related", params={"text": "retina imaging"})
    finally:
        app.state.engine.dispose()
    assert reply.status_code == 200
    assert reply.json()["items"] == []


def test_find_papers_skips_collected_papers_without_the_model(engine) -> None:
    """Collected papers are matched by meaning; without the model that part is skipped, not 502."""
    from spyglass_service.radar.models import Assessment
    from spyglass_service.radar.papers import search

    def missing(_texts: list[str]) -> np.ndarray:
        raise capabilities.LocalModelMissing()

    index = EmbeddingIndex(missing, ARCTIC_MODEL, ARCTIC_DIM)
    with Session(engine) as session:
        item = Item(source="rss", external_id="p1", url="https://arxiv.org/abs/1", title="P")
        session.add(item)
        session.commit()
        session.refresh(item)
        session.add(Assessment(item_id=item.id, kind="paper"))
        session.commit()
        index.add(item.id, np.ones(ARCTIC_DIM, dtype=np.float32).tobytes())
        assert search._local_papers(session, index, "retina") == []
