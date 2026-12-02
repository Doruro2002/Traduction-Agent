"""Format of the OCR result when a page was read several times.

  #### LECTURE 1 ####     text read with settings #1
  #### LECTURE 2 ####     text read with settings #2
  #### CHIFFRES ####       dates found by a digits-only reading (one per line)

A plain text without markers is simply one reading.
"""
import re

LECTURE = "#### LECTURE {n} ####"
CHIFFRES = "#### CHIFFRES ####"
_SPLIT = re.compile(r"^#### (LECTURE \d+|CHIFFRES) ####[ \t]*$", re.MULTILINE)


def build(texts: list, digits: list) -> str:
    if len(texts) == 1 and not digits:
        return texts[0]
    parts = [LECTURE.format(n=n) + "\n" + t for n, t in enumerate(texts, 1)]
    if digits:
        parts.append(CHIFFRES + "\n" + "\n".join(digits))
    return "\n".join(parts)


def parse(text: str):
    """-> (list of text readings, list of digit-date strings)"""
    pieces = _SPLIT.split(text)
    if len(pieces) == 1:
        return [text], []
    readings, digits = [], []
    for name, body in zip(pieces[1::2], pieces[2::2]):
        if name == "CHIFFRES":
            digits += [l.strip() for l in body.splitlines() if l.strip()]
        elif body.strip():
            readings.append(body.strip("\n"))
    return (readings or [""]), digits
