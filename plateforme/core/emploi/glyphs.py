"""The embedded font and what it can print (ADR-079), apart from the renderer so that the profile
is checked when it is read (``core/emploi/profile.py``), long before a render.

A character the font lacks would print as an empty box. For the profile's identity, the refusal
names the field only (``identite.nom : caractère non imprimable par la police``): the code points
of a name or an address would spell it out, and an error reaches the model and the journal. For
the other texts (the public profile, the model's own words), it names the code points.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from functools import cache
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import paragraph as rl_paragraph

FONT_DIR = Path(__file__).resolve().parent / "fonts"
REGULAR, BOLD = "NotoSans", "NotoSans-Bold"
FONT_FILES = {REGULAR: "NotoSans-Regular.ttf", BOLD: "NotoSans-Bold.ttf"}
NNBSP = " "
UNPRINTABLE = "caractère non imprimable par la police"

# ReportLab breaks lines at a narrow no-break space (``_wsc`` in reportlab/platypus/paragraph.py
# lists U+202F) and, without a no-break space in the text, at every Unicode space: the spaces of
# French typography would vanish or break. Its word splitter is replaced, once, by one that keeps
# both spaces inside a word (a test extracts them from the PDF).
_KEPT = "  "
_BREAKING = re.compile(
    "[" + re.escape("".join(ch for ch in rl_paragraph._wsc if ch not in _KEPT)) + "]+"
)


class RenderError(Exception):
    """The document cannot be written; the message names no value of the profile's identity."""


def _split(text: str | bytes, delim: str | bytes | None = None) -> list[str]:
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    if delim is not None:
        return text.split(delim.decode("utf-8") if isinstance(delim, bytes) else delim)
    return _BREAKING.split(text)


@cache
def fonts() -> tuple[str, str]:
    """Register Noto Sans once; refuse a font file that cannot print a narrow no-break space."""
    for name, file in FONT_FILES.items():
        font = TTFont(name, str(FONT_DIR / file))
        if ord(NNBSP) not in font.face.charToGlyph:
            raise RenderError(f"police {file} sans espace fine insécable (U+202F)")
        pdfmetrics.registerFont(font)
    rl_paragraph.split = _split
    pdfmetrics.registerFontFamily(
        REGULAR, normal=REGULAR, bold=BOLD, italic=REGULAR, boldItalic=BOLD
    )
    return REGULAR, BOLD


def _unprintable(texts: Iterable[str]) -> set[str]:
    fonts()
    known = [
        pdfmetrics.getFont(name).face.charToGlyph  # type: ignore[attr-defined]
        for name in FONT_FILES
    ]
    return {
        ch
        for text in texts
        for ch in text
        if ch not in "\n\r\t" and any(ord(ch) not in k for k in known)
    }


def missing_glyphs(texts: Iterable[str]) -> list[str]:
    """The code points of ``texts`` that the regular or the bold font cannot print: for texts
    that are not the identity only."""
    return [f"U+{ord(ch):04X}" for ch in sorted(_unprintable(texts))]


def identity_glyph_problems(values: Mapping[str, str | None]) -> list[str]:
    """The identity fields the font cannot print, by name only, never a character of them."""
    return [
        f"identite.{name} : {UNPRINTABLE}"
        for name, value in values.items()
        if value and _unprintable([value])
    ]


__all__ = [
    "BOLD",
    "FONT_DIR",
    "FONT_FILES",
    "REGULAR",
    "UNPRINTABLE",
    "RenderError",
    "fonts",
    "identity_glyph_problems",
    "missing_glyphs",
]
