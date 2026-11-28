"""Tests for reading a projects folder by fixed rules (radar/project_scan.py)."""

from pathlib import Path

import pytest

from spyglass_service.radar.project_scan import (
    DESCRIPTION_MAX,
    MAX_LISTED,
    ScanError,
    first_paragraph,
    note_description,
    names_inside,
    scan_folder,
)


def make(root: Path, tree: dict) -> Path:
    """Create folders (dict values) and files (text values) below `root` and return it."""
    root.mkdir(parents=True, exist_ok=True)
    for name, value in tree.items():
        if isinstance(value, dict):
            make(root / name, value)
        else:
            (root / name).write_text(value, encoding="utf-8")
    return root


def test_most_folders_with_their_own_note_mean_several_projects(tmp_path):
    root = make(tmp_path / "Work", {
        "Garden": {"Garden.md": "# Garden\n\nA new plan for the beds.\n", "a.txt": "x"},
        "Kitchen": {"kitchen.MD": "Plans for the kitchen."},
        "Templates": {"t.md": "x"},
    })
    scan = scan_folder(root)
    assert scan.holds == "several"
    assert scan.reason == "2 of the 3 folders inside hold their own project note."
    assert [c.name for c in scan.folders] == ["Garden", "Kitchen", "Templates"]
    garden, kitchen, templates = scan.folders
    assert (garden.description, garden.files, garden.has_note) == ("A new plan for the beds.", 2, True)
    assert kitchen.has_note and kitchen.description == "Plans for the kitchen."
    assert (templates.description, templates.has_note, templates.files) == ("", False, 1)


def test_exactly_half_is_not_several(tmp_path):
    root = make(tmp_path / "Work", {"A": {"A.md": "One."}, "B": {"x.md": "y"}})
    assert scan_folder(root).holds == "unclear"


def test_the_sub_folder_sign_is_checked_before_the_folders_own_note(tmp_path):
    root = make(tmp_path / "Projects", {
        "Projects.md": "An index.", "A": {"A.md": "One."}, "B": {"B.md": "Two."}})
    assert scan_folder(root).holds == "several"


def test_a_folder_with_its_own_note_is_one_project(tmp_path):
    root = make(tmp_path / "Thesis", {
        "Thesis.md": "---\ntype: project\n---\n# Thesis\n\nWater use in small farms.\nSecond line.\n\nMore.",
        "Chapters": {"one.md": "x"}, "Figures": {}})
    scan = scan_folder(root)
    assert scan.holds == "one"
    assert scan.reason == "This folder holds its own project note, Thesis.md."
    assert scan.own.name == "Thesis"
    assert scan.own.description == "Water use in small farms. Second line."
    assert scan.own.has_note is True


def test_a_folder_without_folders_is_one_project(tmp_path):
    root = make(tmp_path / "Solo", {"a.md": "x", "b.txt": "y"})
    scan = scan_folder(root)
    assert (scan.holds, scan.own.files, scan.own.has_note) == ("one", 2, False)
    assert scan.reason == "This folder holds no folders."


def test_folders_without_notes_are_unclear(tmp_path):
    root = make(tmp_path / "Mixed", {"Chapters": {"a.md": "x"}, "Figures": {"b.png": "x"}})
    scan = scan_folder(root)
    assert scan.holds == "unclear"
    assert scan.reason == "None of the 2 folders inside holds its own project note."


def test_an_empty_folder_is_unclear(tmp_path):
    scan = scan_folder(make(tmp_path / "Empty", {}))
    assert scan.holds == "unclear"
    assert scan.reason == "This folder is empty."


def test_hidden_folders_are_left_out_and_nothing_deeper_is_listed(tmp_path):
    root = make(tmp_path / "Work", {
        ".obsidian": {"x.json": "{}"},
        "A": {"A.md": "One.", "deep": {"deep.md": "never read", "more": {}}},
    })
    scan = scan_folder(root)
    assert [c.name for c in scan.folders] == ["A"]
    assert scan.folders[0].files == 1


def test_the_scan_refuses_paths_that_are_not_an_existing_absolute_folder(tmp_path):
    with pytest.raises(ScanError, match="full path"):
        scan_folder("relative/folder")
    with pytest.raises(ScanError, match="cannot find"):
        scan_folder(tmp_path / "nope")
    note = tmp_path / "note.md"
    note.write_text("x", encoding="utf-8")
    with pytest.raises(ScanError, match="not a folder"):
        scan_folder(note)
    with pytest.raises(ScanError, match="Choose a folder"):
        scan_folder("   ")


def test_the_list_is_cut_but_the_sign_counts_every_folder(tmp_path):
    tree = {f"P{i:03d}": {f"P{i:03d}.md": "Text."} for i in range(MAX_LISTED + 3)}
    scan = scan_folder(make(tmp_path / "Many", tree))
    assert len(scan.folders) == MAX_LISTED
    assert scan.truncated is True
    assert scan.reason.startswith(f"{MAX_LISTED + 3} of the {MAX_LISTED + 3} folders")


def test_a_linked_folder_or_note_is_left_out(tmp_path):
    outside = make(tmp_path / "outside", {"Linked.md": "Secret text."})
    root = make(tmp_path / "Work", {"Real": {"Real.md": "Fine."}, "Linked": {}})
    try:
        (root / "Linked" / "Linked.md").symlink_to(outside / "Linked.md")
        (root / "Away").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("this computer does not allow links")
    scan = scan_folder(root)
    assert [c.name for c in scan.folders] == ["Linked", "Real"]
    assert scan.folders[0].description == "" and scan.folders[0].has_note is False


@pytest.mark.parametrize(("text", "expected"), [
    ("", ""),
    ("# Only a heading\n", ""),
    ("---\ntitle: x\n---\n\n![[picture.png]]\n\n> a quote\n\n- item\n1. item\n\nReal text here.\n", "Real text here."),
    ("See [[Garden plan|the plan]] and [[Beds]] and [a page](https://example.org).", "See the plan and Beds and a page."),
    ("Some **bold** and `code` and _soft_ words.", "Some bold and code and soft words."),
    ("| a | b |\n|---|---|\n\n```\ncode\n```\n\nAfter the code.", "After the code."),
    ("﻿First with a mark.", "First with a mark."),
    ("---\nnever closed\ntext", ""),
    ("<!-- note -->\n%% hidden %%\nShown.", "Shown."),
])
def test_first_paragraph(text, expected):
    assert first_paragraph(text) == expected


def test_first_paragraph_is_cut_to_the_longest_description():
    text = first_paragraph("word " * 400)
    assert len(text) <= DESCRIPTION_MAX
    assert text.endswith("…")


def test_a_note_with_empty_bytes_gives_no_description(tmp_path):
    root = make(tmp_path / "Work", {"A": {}, "B": {"B.md": "Fine."}, "C": {"C.md": "Fine too."}})
    (root / "A" / "A.md").write_bytes(b"Text\x00more")
    scan = scan_folder(root)
    assert scan.folders[0].has_note is True
    assert scan.folders[0].description == ""


def test_names_inside_lists_names_one_level_deep_only(tmp_path):
    root = make(tmp_path / "Mixed", {
        "Chapters": {"secret.md": "x"}, ".git": {}, "notes.md": "x", "plan.docx": "x", ".hidden": "x"})
    assert names_inside(root) == {"name": "Mixed", "folders": ["Chapters"], "files": ["notes.md", "plan.docx"]}


def test_a_note_named_readme_or_the_like_is_a_project_note_too(tmp_path):
    root = make(tmp_path / "Code", {
        "Parser": {"README.md": "# Parser\n\nTurns text into a tree."},
        "Viewer": {"index.md": "Shows the tree.", "about.md": "Not this one."},
        "Scratch": {"notes.md": "x"},
    })
    scan = scan_folder(root)
    assert scan.holds == "several"
    assert scan.reason == "2 of the 3 folders inside hold their own project note."
    parser, scratch, viewer = scan.folders
    assert (parser.note, parser.has_note, parser.description) == ("README.md", False, "Turns text into a tree.")
    assert (viewer.note, viewer.description) == ("index.md", "Shows the tree.")
    assert (scratch.note, scratch.has_note, scratch.description) == (None, False, "")


def test_the_note_named_like_the_folder_wins_over_a_readme(tmp_path):
    root = make(tmp_path / "Thesis", {"README.md": "From the readme.", "thesis.md": "From the own note.", "Chapters": {}})
    scan = scan_folder(root)
    assert (scan.holds, scan.own.note, scan.own.has_note, scan.own.description) == ("one", "thesis.md", True, "From the own note.")
    assert scan.reason == "This folder holds its own project note, thesis.md."


@pytest.mark.parametrize(("text", "expected"), [
    ("---\ndescription: From the property.\n---\n\nFrom the paragraph.", "From the property."),
    ("---\nSummary: \"A quoted: summary\"\ndescription: ''\n---\nParagraph.", "A quoted: summary"),
    ("---\nabout: >\n  Folded over\n  two lines.\n---\nParagraph.", "Folded over two lines."),
    ("---\ndescription: [a, list]\ntype: project\n---\nParagraph.", "Paragraph."),
    ("---\ntype: project\n---\n\nParagraph.", "Paragraph."),
    ("---\n: not: valid: yaml: [\n---\nParagraph.", "Paragraph."),
    ("No properties at all.", "No properties at all."),
])
def test_a_description_property_wins_over_the_first_paragraph(text, expected):
    assert note_description(text) == expected
