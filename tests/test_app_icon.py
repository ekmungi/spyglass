"""Tests for scripts/make_icons.py, which renders every Spyglass icon file from the drawings in assets/icon/."""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[1]
ICON_DIR = ROOT / "assets" / "icon"
GOLD = (0xFF, 0xC2, 0x29)
# Toolbars and tab strips of Windows and of the browsers, light and dark.
GROUNDS = ("#f3f3f3", "#eeeeee", "#dee1e6", "#202020", "#1c1c1c")


@pytest.fixture(scope="module")
def icons():
    """Import scripts/make_icons.py, which is a script and not part of the package."""
    spec = importlib.util.spec_from_file_location("spyglass_make_icons", ROOT / "scripts" / "make_icons.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def built(icons, tmp_path_factory) -> tuple[Path, list[Path]]:
    """A scratch root holding only the drawings, after one run, and the files the run wrote (relative to it)."""
    root = tmp_path_factory.mktemp("icon-root")
    shutil.copytree(ICON_DIR, root / "assets" / "icon")
    return root, [path.relative_to(root) for path in icons.build_all(root)]


def _luminance(colour: str) -> float:
    """The relative luminance of a "#rrggbb" colour (WCAG 2)."""
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(one: str, other: str) -> float:
    """The contrast ratio of two colours."""
    low, high = sorted((_luminance(one), _luminance(other)))
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("name", ["spyglass.svg", "spyglass-small.svg"])
def test_the_feather_stands_out_on_light_and_on_dark(name: str) -> None:
    """Its outline, the vane and the stem, keeps at least 3 to 1 against every bar it can sit on."""
    outline = set(re.findall(r'<path[^>]* stroke="(#[0-9a-f]{6})"', (ICON_DIR / name).read_text(encoding="utf-8")))
    assert len(outline) == 2
    for colour in outline:
        assert min(_contrast(colour, ground) for ground in GROUNDS) >= 3


@pytest.mark.parametrize("size", [16, 48, 128, 512])
def test_a_picture_has_its_size_a_gold_eye_and_a_clear_corner(icons, size: int) -> None:
    """The gold ring is found above the dark middle of the eye."""
    picture = icons.render((ICON_DIR / "spyglass.svg").read_bytes(), size)
    assert (picture.mode, picture.size) == ("RGBA", (size, size))
    assert picture.getpixel((0, 0))[3] == 0
    ring = picture.getpixel((round(size * 0.675), round(size * 0.21)))
    assert all(abs(ring[i] - GOLD[i]) <= 30 for i in range(3)) and ring[3] == 255


def test_committed_files_match_the_drawings(built) -> None:
    """The icon files in the repository are what the generator renders from today's drawings."""
    root, names = built
    assert len(names) == 6
    for name in names:
        stale = f"{name} is stale: run scripts/make_icons.py"
        if name.suffix == ".svg":
            assert (ROOT / name).read_text(encoding="utf-8") == (root / name).read_text(encoding="utf-8"), stale
            continue
        with Image.open(ROOT / name) as now, Image.open(root / name) as then:
            assert now.size == then.size, stale
            # Other processors round a few edge pixels differently, so nearly equal is equal.
            assert max(ImageStat.Stat(ImageChops.difference(now.convert("RGBA"), then.convert("RGBA"))).mean) < 0.5, stale


@pytest.mark.parametrize("missing", ["spyglass.svg", "spyglass-small.svg"])
def test_a_missing_drawing_stops_before_anything_is_written(icons, tmp_path: Path, missing: str) -> None:
    """Pointed at a folder without one of the drawings, the generator names that file."""
    shutil.copytree(ICON_DIR, tmp_path / "assets" / "icon")
    (tmp_path / "assets" / "icon" / missing).unlink()
    with pytest.raises(FileNotFoundError, match=missing):
        icons.build_all(tmp_path)
    assert [path.name for path in tmp_path.iterdir()] == ["assets"]


def test_the_page_draws_the_same_feather() -> None:
    """The side panel's own drawing has every outline and circle of the large one."""
    drawing = (ICON_DIR / "spyglass.svg").read_text(encoding="utf-8")
    page = (ROOT / "frontend/src/radar/shell/BrandMark.tsx").read_text(encoding="utf-8")
    shapes = re.findall(r' (?:d|cx|cy|r)="([^"]+)"', drawing)
    assert len(shapes) == 9
    assert all(f'"{shape}"' in page for shape in shapes)


def test_everything_that_names_an_icon_finds_it() -> None:
    """The page, the extension and the plugin point at files that exist."""
    assert '<link rel="icon" type="image/svg+xml" href="/favicon.svg" />' in (
        ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    extension = json.loads((ROOT / "browser-extension" / "manifest.json").read_text(encoding="utf-8"))
    for size, name in extension["icons"].items():
        with Image.open(ROOT / "browser-extension" / name) as picture:
            assert picture.size == (int(size), int(size))
    with Image.open(ROOT / ".claude-plugin" / "icon.png") as picture:
        assert picture.size == (512, 512)
