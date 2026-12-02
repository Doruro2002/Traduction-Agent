"""Dates: parsing (Gregorian + Hijri) and writing dates/numbers in French words."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Optional

from .textnorm import fold, normalize

FR_MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
             "août", "septembre", "octobre", "novembre", "décembre"]

# --------------------------------------------------------------------------
# Numbers in French words (traditional spelling used in sworn translations)
# --------------------------------------------------------------------------
_UNITS = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit",
          "neuf", "dix", "onze", "douze", "treize", "quatorze", "quinze", "seize"]
_TENS = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante"}


def _below_100(n: int) -> str:
    if n < 17:
        return _UNITS[n]
    if n < 20:
        return "dix-" + _UNITS[n - 10]
    if n < 70:
        tens, unit = divmod(n, 10)
        base = _TENS[tens]
        if unit == 0:
            return base
        if unit == 1:
            return base + " et un"
        return f"{base}-{_UNITS[unit]}"
    if n < 80:
        rest = n - 60
        if rest == 11:
            return "soixante et onze"
        return "soixante-" + _below_100(rest)
    if n == 80:
        return "quatre-vingts"
    return "quatre-vingt-" + _below_100(n - 80)


def number_to_french(n: int) -> str:
    if not 0 <= n <= 9999:
        raise ValueError("number out of range")
    if n == 0:
        return "zéro"
    parts = []
    thousands, rest = divmod(n, 1000)
    if thousands:
        parts.append("mille" if thousands == 1 else _UNITS[thousands] + " mille")
    hundreds, rest = divmod(rest, 100)
    if hundreds == 1:
        parts.append("cent")
    elif hundreds > 1:
        parts.append(_UNITS[hundreds] + (" cents" if rest == 0 else " cent"))
    if rest:
        parts.append(_below_100(rest))
    return " ".join(parts)


def date_to_french_words(d: date) -> str:
    day = "premier" if d.day == 1 else number_to_french(d.day)
    return f"{day} {FR_MONTHS[d.month - 1]} {number_to_french(d.year)}"


def fmt_date(d: date) -> str:
    return d.strftime("%d/%m/%Y")


# --------------------------------------------------------------------------
# Hijri -> Gregorian (tabular calendar: can be off by +/- 1 day)
# --------------------------------------------------------------------------
def hijri_to_gregorian(year: int, month: int, day: int) -> date:
    jd = (day + math.ceil(29.5 * (month - 1)) + (year - 1) * 354
          + (3 + 11 * year) // 30 + 1948439.5 - 1)
    return date.fromordinal(int(jd - 1721424.5))


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------
_GREGORIAN_MONTHS = {
    # Morocco (Arabic)
    "يناير": 1, "فبراير": 2, "مارس": 3, "ابريل": 4, "ماي": 5, "يونيو": 6,
    "يوليوز": 7, "غشت": 8, "شتنبر": 9, "اكتوبر": 10, "نونبر": 11, "دجنبر": 12,
    # Other Arabic spellings
    "جانفي": 1, "فيفري": 2, "افريل": 4, "مايو": 5, "جوان": 6, "يوليو": 7,
    "جويلية": 7, "اغسطس": 8, "اوت": 8, "سبتمبر": 9, "نوفمبر": 11, "ديسمبر": 12,
    "كانون الثاني": 1, "شباط": 2, "اذار": 3, "نيسان": 4, "ايار": 5, "حزيران": 6,
    "تموز": 7, "ايلول": 9, "تشرين الاول": 10, "تشرين الثاني": 11, "كانون الاول": 12,
    # French
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11,
    "decembre": 12,
    # English
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
}
_HIJRI_MONTHS = {
    "محرم": 1, "صفر": 2, "ربيع الاول": 3, "ربيع الثاني": 4, "ربيع الاخر": 4,
    "جمادى الاولى": 5, "جمادى الثانية": 6, "جمادى الاخرة": 6, "رجب": 7,
    "شعبان": 8, "رمضان": 9, "شوال": 10, "ذو القعدة": 11, "ذو الحجة": 12,
}
_GREG = {fold(normalize(k)).lower(): v for k, v in _GREGORIAN_MONTHS.items()}
_HIJR = {fold(normalize(k)).lower(): v for k, v in _HIJRI_MONTHS.items()}


def _alt(names) -> str:
    ordered = sorted(names, key=len, reverse=True)
    return "|".join(r"\s+".join(re.escape(w) for w in n.split()) for n in ordered)


_NUMERIC = re.compile(r"(?<!\d)(\d{1,4})\s*[/\-.\s]\s*(\d{1,2})\s*[/\-.\s]\s*(\d{1,4})(?!\d)")
_NAMED = re.compile(
    r"(?<!\d)(\d{1,2})\s*(?:er)?\s*(?:من\s+)?(?:شهر\s+)?(?:de\s+)?"
    r"(?P<mon>" + _alt(list(_GREG) + list(_HIJR)) + r")"
    r"\s*(?:de\s+)?(?:سنة\s+)?(\d{3,4})(?!\d)",
    re.IGNORECASE,
)
_HIJRI_FLAG = re.compile(r"هـ|ھـ|هجري|هجرية|\bAH\b|\d\s*ه(?![؀-ۿ])")


@dataclass
class ParsedDate:
    value: Optional[date]
    hijri: bool = False


def _build(y: int, m: int, d: int, hijri: bool) -> ParsedDate:
    if m > 12 and d <= 12:           # obviously swapped day/month
        m, d = d, m
    try:
        if hijri:
            if not (1 <= m <= 12 and 1 <= d <= 30 and 1 <= y <= 1700):
                return ParsedDate(None)
            return ParsedDate(hijri_to_gregorian(y, m, d), True)
        if y < 1000:
            return ParsedDate(None)
        return ParsedDate(date(y, m, d), False)
    except ValueError:
        return ParsedDate(None)


def parse_date(text: str) -> ParsedDate:
    if not text or not text.strip():
        return ParsedDate(None)
    flagged_hijri = bool(_HIJRI_FLAG.search(text))
    t = fold(normalize(text))

    named = _NAMED.search(t)
    if named:
        day, year = int(named.group(1)), int(named.group(3))
        mon = re.sub(r"\s+", " ", named.group("mon").lower())
        if mon in _HIJR:
            return _build(year, _HIJR[mon], day, True)
        if mon in _GREG:
            return _build(year, _GREG[mon], day, flagged_hijri)

    num = _NUMERIC.search(t)
    if num:
        a, b, c = num.group(1), num.group(2), num.group(3)
        def _is_h(year: int) -> bool:         # years 1300-1500 cannot be Gregorian civil dates
            return flagged_hijri or 1300 <= year <= 1500
        if len(a) == 4:                       # yyyy/mm/dd
            return _build(int(a), int(b), int(c), _is_h(int(a)))
        if len(c) == 4 or flagged_hijri:      # dd/mm/yyyy
            return _build(int(c), int(b), int(a), _is_h(int(c)))
    return ParsedDate(None)
