"""The letter's font, inside the page: the PDF looks the same on any computer.

A font the computer does not have is replaced by another with other widths, and
a letter that fits in two pages on Windows could need three on a Mac. So the
page carries its own font: DejaVu Sans (free license, src/render/fonts/
LICENSE_DEJAVU.txt), as @font-face rules with the files in base64.
"""

import base64
from functools import cache
from pathlib import Path

from fontTools.ttLib import TTFont

FONTS_DIR = Path(__file__).parent / "fonts"
FAMILY = "Letter Sans"  # the name the stylesheets use
FILES = {"400": "DejaVuSans.ttf", "700": "DejaVuSans-Bold.ttf"}  # 600 (semibold) is drawn with the bold


def font_faces() -> str:
    """@font-face rules for the regular and bold weights, with the font files inside."""
    rules = []
    for weight, file in FILES.items():
        data = base64.b64encode((FONTS_DIR / file).read_bytes()).decode("ascii")
        rules.append(
            f'@font-face {{ font-family: "{FAMILY}"; font-weight: {weight}; font-style: normal; '
            f'src: url(data:font/ttf;base64,{data}) format("truetype"); }}'
        )
    return "\n".join(rules)


@cache
def _metrics(weight: str) -> tuple[dict[int, str], dict[str, tuple[int, int]], int]:
    """(character -> glyph, glyph -> advance width, font units per em) of one font file."""
    font = TTFont(FONTS_DIR / FILES[weight])
    return font.getBestCmap(), font["hmtx"].metrics, font["head"].unitsPerEm


def text_width(text: str, size: float, bold: bool = False) -> float:
    """How wide the text is in the page's font, in pixels: the charts leave room for labels with it.

    Measured from the same file the page carries, so a label never runs past the chart's edge.
    """
    cmap, advances, units = _metrics("700" if bold else "400")
    return sum(advances[cmap.get(ord(c), ".notdef")][0] for c in text) * size / units
