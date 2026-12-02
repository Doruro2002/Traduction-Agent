"""Text normalisation shared by extraction, dates and glossary.

normalize(): cleans OCR / PDF text (Arabic presentation forms, diacritics,
Arabic-Indic digits, bidi marks, alef variants).
fold(): lets us match French labels without caring about accents. It keeps the
SAME LENGTH as its input so positions found in the folded text can be used to
slice the original text.
"""
import re
import unicodedata

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_ALEF = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي"})
_DIACRITICS = re.compile("[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_BIDI = re.compile("[​-‏‪-‮⁦-⁩﻿]")
_ARABIC = re.compile("[؀-ۿݐ-ݿ]")

_ACCENTS = {}
for _chars, _base in {
    "àâäáãå": "a", "ç": "c", "éèêë": "e", "íìîï": "i",
    "ñ": "n", "óòôöõ": "o", "úùûü": "u", "ýÿ": "y",
}.items():
    for _ch in _chars:
        _ACCENTS[ord(_ch)] = _base
        _ACCENTS[ord(_ch.upper())] = _base.upper()

_EDGE = " \t:：-–—_.…،,;|/\\*\"'«»()[]"


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("’", "'").replace("‘", "'").replace(" ", " ")
    text = _BIDI.sub("", text)
    text = _DIACRITICS.sub("", text)
    text = text.translate(_AR_DIGITS).translate(_ALEF)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    return "\n".join(lines)


def fold(text: str) -> str:
    """Remove French accents, same length as the input."""
    return text.translate(_ACCENTS)


def has_arabic(text: str) -> bool:
    return bool(_ARABIC.search(text or ""))


def clean_value(text: str) -> str:
    text = re.sub(r"[._…\-]{3,}", " ", text)
    text = text.strip(_EDGE)
    return re.sub(r"\s+", " ", text)
