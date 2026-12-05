"""The single typeface for watermark text, captions and notes.

Noto Sans (from pymupdf-fonts) covers Latin, including Vietnamese, so text is
drawn exactly as typed. The browser preview loads the same family, so its
measurements match the export.
"""
import unicodedata
from functools import lru_cache

import pymupdf

NAME = 'notos'
ITALIC = 'notosit'      # Noto Sans Italic, for note lines.


@lru_cache(maxsize=2)
def font(name: str = NAME) -> pymupdf.Font:
    return pymupdf.Font(name)


def register(page, name: str = NAME) -> str:
    """Make a font available on a page and return the name to draw with."""
    page.insert_font(fontname=name, fontbuffer=font(name).buffer)
    return name


def clean_text(value: str) -> str:
    """Normalize user text for drawing; raise ValueError if it cannot be drawn."""
    value = unicodedata.normalize('NFC', value).strip()
    if not value:
        raise ValueError('Enter some text.')
    if any(unicodedata.category(character).startswith('C') for character in value):
        raise ValueError('Text cannot contain line breaks or control characters.')
    missing = sorted({character for character in value if not character.isspace() and not font().has_glyph(ord(character))})
    if missing:
        raise ValueError(f"The watermark font cannot draw these characters: {' '.join(missing[:8])}")
    return value
