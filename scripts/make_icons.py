"""Render every Spyglass icon file from the two drawings in assets/icon/.

The icon is a peacock feather: its eye looks out for you. The small drawing leaves out what would be
a speck at 16 to 24 pixels. This writes the browser extension's PNG icons, the plugin's icon and
frontend/public/favicon.svg (the browser tab). Run it after changing a drawing; the output is
committed, so building Spyglass needs no drawing step:

    uv run python scripts/make_icons.py

The colours are chosen to stand out on a light and on a dark browser bar. The side panel of the page
draws the same feather in the colours of its theme (frontend/src/radar/shell/BrandMark.tsx).
"""

from __future__ import annotations

from pathlib import Path

import fitz
from PIL import Image

MASTER = Path("assets/icon/spyglass.svg")
SMALL_MASTER = Path("assets/icon/spyglass-small.svg")
FAVICON = Path("frontend/public/favicon.svg")
EXTENSION_ICONS = Path("browser-extension/icons")
EXTENSION_SIZES = (16, 32, 48, 128)
PLUGIN_ICON = Path(".claude-plugin/icon.png")
PLUGIN_SIZE = 512  # Claude Code asks for a square PNG of 512 to 2048 pixels.
SMALL_LIMIT = 24  # Up to this size the small drawing is used.
SUPERSAMPLE = 4  # Drawn larger and averaged down, which gives small icons smoother edges.


def render(svg: bytes, size: int) -> Image.Image:
    """Draw an SVG as a square RGBA picture of `size` pixels with a clear background."""
    with fitz.open(stream=svg, filetype="svg") as document:
        page = document[0]
        zoom = size * SUPERSAMPLE / page.rect.width
        drawn = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=True)
    # MuPDF gives colours that are already multiplied by the transparency, which Pillow calls RGBa.
    large = Image.frombytes("RGBa", (drawn.width, drawn.height), drawn.samples)
    return large.resize((size, size), Image.Resampling.BOX).convert("RGBA")


def build_all(root: Path) -> list[Path]:
    """Write every icon file below `root` and return their paths.

    Raises FileNotFoundError when a drawing is missing; nothing is written then.
    """
    master, small = (root / MASTER).read_bytes(), (root / SMALL_MASTER).read_bytes()
    pictures = {EXTENSION_ICONS / f"icon-{size}.png": size for size in EXTENSION_SIZES}
    for path, size in {**pictures, PLUGIN_ICON: PLUGIN_SIZE}.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        render(small if size <= SMALL_LIMIT else master, size).save(root / path, optimize=True)
    (root / FAVICON).parent.mkdir(parents=True, exist_ok=True)
    (root / FAVICON).write_bytes(small)
    return [root / path for path in (*pictures, PLUGIN_ICON, FAVICON)]


if __name__ == "__main__":
    for written in build_all(Path(__file__).resolve().parents[1]):
        print(written)
