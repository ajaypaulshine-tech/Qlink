"""Arabic text for PDFs: letters are joined (reshaped) and reordered right-to-left (bidi), and a font that has
Arabic glyphs is registered with reportlab. Without such a font `font_name()` is None and callers leave Arabic out.

    name = arabic.font_name()                  # None when no usable font was found
    visual = arabic.shape(item.name_ar)        # what to hand to a reportlab Paragraph using that font
"""

from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from src.core.artifacts.constants.default import ARABIC
from src.core.config import get_settings
from src.core.utils.metering import Meter

#: Registered font name, "" once a search found nothing, None before the first search.
_font: str | None = None


def font_name() -> str | None:
    """Registers the first available Arabic-capable font (setting `ARABIC_FONT_PATH`, then the usual system fonts)."""
    global _font
    m = Meter(ARABIC.METER_FONT)
    try:
        if _font is None:
            _font = ARABIC.NO_FONT
            configured = get_settings().arabic_font_path
            for candidate in [configured, *ARABIC.FONT_CANDIDATES]:
                if candidate and Path(candidate).is_file():
                    pdfmetrics.registerFont(TTFont(ARABIC.FONT_NAME, candidate))
                    _font = ARABIC.FONT_NAME
                    break
        return _font or None
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def shape(text: str) -> str:
    """Visual-order text for a font without shaping support. Pure function."""
    return get_display(arabic_reshaper.reshape(text))
