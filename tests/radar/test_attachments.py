"""Attachments of an agent's conversation: what is accepted, where it is stored, and how it is removed."""

from pathlib import Path

import fitz
import pytest

from spyglass_service.radar import attachments
from spyglass_service.radar.attachments import (
    AttachmentError,
    delete_thread_attachments,
    read_attachment_text,
    save_attachment,
)


def _pdf(pages: int = 1, *, password: str | None = None, text: str = "Hello from a PDF") -> bytes:
    """A small PDF with `pages` pages, optionally locked with a password."""
    doc = fitz.open()
    for number in range(pages):
        doc.new_page().insert_text((72, 72), f"{text} {number}")
    if password:
        return doc.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password + "o")
    return doc.tobytes()


def _files(data_dir: Path) -> list[Path]:
    """Every file stored below the attachments folder."""
    root = data_dir / attachments.FOLDER
    meta = {attachments.NAMES_FILE, attachments._COUNTER_FILE}
    return [p for p in root.rglob("*") if p.is_file() and p.name not in meta] if root.exists() else []


def test_a_text_file_is_stored_under_the_conversation_with_a_generated_name(tmp_path) -> None:
    saved = save_attachment(tmp_path, 7, "notes.txt", "plain words".encode())
    assert saved["filename"] == "notes.txt" and saved["size"] == len("plain words")
    assert isinstance(saved["id"], int)
    stored = _files(tmp_path)
    assert len(stored) == 1
    assert stored[0].parent.name == "7" and stored[0].name != "notes.txt"
    assert "notes" not in stored[0].name


def test_ids_are_never_reused_across_conversations(tmp_path) -> None:
    first = save_attachment(tmp_path, 1, "a.txt", b"one")
    second = save_attachment(tmp_path, 2, "b.txt", b"two")
    assert first["id"] != second["id"]
    assert read_attachment_text(tmp_path, second["id"], 2)[0] == "two"


def test_the_shown_name_is_cleaned_of_path_parts(tmp_path) -> None:
    saved = save_attachment(tmp_path, 1, "C:\\Users\\someone\\..\\secret\\paper.TXT", b"x")
    assert saved["filename"] == "paper.TXT"
    saved = save_attachment(tmp_path, 1, "../../etc/pass\x00wd.md", b"x")
    assert saved["filename"] == "passwd.md"


def test_an_empty_file_is_refused_and_nothing_is_stored(tmp_path) -> None:
    with pytest.raises(AttachmentError, match="empty"):
        save_attachment(tmp_path, 1, "a.txt", b"")
    assert _files(tmp_path) == []


def test_a_file_over_the_size_limit_is_refused_and_nothing_is_stored(tmp_path) -> None:
    with pytest.raises(AttachmentError, match="20 MB"):
        save_attachment(tmp_path, 1, "big.txt", b"a" * (attachments.MAX_BYTES + 1))
    assert _files(tmp_path) == []


def test_an_unsupported_kind_is_refused(tmp_path) -> None:
    with pytest.raises(AttachmentError, match="PDF"):
        save_attachment(tmp_path, 1, "photo.png", b"\x89PNG\r\n")
    with pytest.raises(AttachmentError, match="PDF"):
        save_attachment(tmp_path, 1, "noextension", b"words")
    assert _files(tmp_path) == []


def test_a_file_that_does_not_match_its_name_is_refused(tmp_path) -> None:
    with pytest.raises(AttachmentError, match="not a PDF"):
        save_attachment(tmp_path, 1, "fake.pdf", b"just words")
    with pytest.raises(AttachmentError, match="not plain text"):
        save_attachment(tmp_path, 1, "binary.txt", b"abc\x00def\xff\xfe")
    assert _files(tmp_path) == []


def test_a_protected_pdf_is_refused(tmp_path) -> None:
    with pytest.raises(AttachmentError, match="protected"):
        save_attachment(tmp_path, 1, "locked.pdf", _pdf(password="secret"))
    assert _files(tmp_path) == []


def test_a_pdf_over_the_page_limit_is_refused(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(attachments, "MAX_PAGES", 3)
    assert save_attachment(tmp_path, 1, "ok.pdf", _pdf(3))["size"] > 0
    with pytest.raises(AttachmentError, match="3 pages"):
        save_attachment(tmp_path, 1, "long.pdf", _pdf(4))
    assert len([p for p in _files(tmp_path) if p.suffix == ".pdf"]) == 1


def test_a_pdf_is_read_as_text(tmp_path) -> None:
    saved = save_attachment(tmp_path, 3, "paper.pdf", _pdf(2))
    text, name = read_attachment_text(tmp_path, saved["id"], 3)
    assert name == "paper.pdf" and "Hello from a PDF 0" in text and "Hello from a PDF 1" in text


def test_reading_an_unknown_id_or_another_conversations_file_is_refused(tmp_path) -> None:
    saved = save_attachment(tmp_path, 3, "a.txt", b"words")
    with pytest.raises(AttachmentError, match="no attachment"):
        read_attachment_text(tmp_path, saved["id"] + 50, 3)
    with pytest.raises(AttachmentError, match="no attachment"):
        read_attachment_text(tmp_path, saved["id"], thread_id=4)
    assert read_attachment_text(tmp_path, saved["id"], thread_id=3)[0] == "words"


def test_a_pdf_with_no_text_says_so(tmp_path) -> None:
    doc = fitz.open()
    doc.new_page()
    saved = save_attachment(tmp_path, 1, "scan.pdf", doc.tobytes())
    with pytest.raises(AttachmentError, match="no text"):
        read_attachment_text(tmp_path, saved["id"], 1)


def test_deleting_a_conversation_removes_its_attachments_only(tmp_path) -> None:
    keep = save_attachment(tmp_path, 2, "keep.txt", b"keep")
    save_attachment(tmp_path, 1, "a.txt", b"one")
    save_attachment(tmp_path, 1, "b.txt", b"two")
    assert delete_thread_attachments(tmp_path, 1) == 2
    assert read_attachment_text(tmp_path, keep["id"], 2)[0] == "keep"
    assert not (tmp_path / attachments.FOLDER / "1").exists()
    assert delete_thread_attachments(tmp_path, 1) == 0


def test_a_conversation_id_cannot_leave_the_attachments_folder(tmp_path) -> None:
    assert delete_thread_attachments(tmp_path, -1) == 0
    with pytest.raises(AttachmentError):
        save_attachment(tmp_path, -1, "a.txt", b"x")


def _lying_pdf() -> bytes:
    """A one-page PDF whose page tree claims 100,000 pages: the PDF library fails when it counts them."""
    import re

    return re.sub(rb"/Count 1", b"/Count 100000", _pdf(1))


def test_a_pdf_that_breaks_the_pdf_library_is_refused_with_a_sentence_and_nothing_is_stored(tmp_path) -> None:
    with pytest.raises(AttachmentError, match="not a PDF"):
        save_attachment(tmp_path, 1, "lying.pdf", _lying_pdf())
    assert _files(tmp_path) == []


def test_every_failure_of_the_pdf_library_at_any_step_is_the_plain_refusal(tmp_path, monkeypatch) -> None:
    class Broken:
        """A document whose every property fails, as a malformed file can make a real one."""

        is_encrypted = False

        @property
        def needs_pass(self):
            raise RuntimeError("boom")

        @property
        def page_count(self):
            raise RuntimeError("boom")

        def close(self):
            raise RuntimeError("boom")

    data = _pdf(1)
    monkeypatch.setattr(fitz, "open", lambda *a, **k: Broken())
    with pytest.raises(AttachmentError, match="not a PDF"):
        save_attachment(tmp_path, 1, "weird.pdf", data)
    assert _files(tmp_path) == []
