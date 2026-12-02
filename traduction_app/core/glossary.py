"""Glossary-based translation of names, places and fixed terms.

Names are NOT machine-translated: a word is only converted when it exists in
the glossary file (the translator grows it over time). Unknown ARABIC words are
kept as they are and flagged so the translator types them by hand (spelling
must follow the passport / CIN anyway). Matching ignores case and accents.

Glossary file sections:
  names / places / terms : "source word(s)": "translation"
  patterns               : [regex, replacement]  e.g. word-order changes
                           ("lycée X" -> "X SECONDARY SCHOOL")
  academies              : "UPPER FORM": "Title form"   (regional academies)
"""
import re

from .textnorm import fold, has_arabic, normalize


def norm_key(text: str) -> str:
    return fold(normalize(text)).lower()


def _prepare(mapping: dict) -> dict:
    return {norm_key(k): v for k, v in mapping.items() if not k.startswith("_")}


def translate(text: str, mapping: dict, max_words: int = 5):
    """Greedy longest-match translation. Returns (text, unknown_arabic_words)."""
    words = normalize(text).split()
    keys = [norm_key(w) for w in words]
    out, unknown, i = [], [], 0
    while i < len(words):
        for n in range(min(max_words, len(words) - i), 0, -1):
            key = " ".join(keys[i:i + n])
            if key in mapping:
                out.append(mapping[key])
                i += n
                break
        else:
            out.append(words[i])
            if has_arabic(words[i]):
                unknown.append(words[i])
            i += 1
    return " ".join(out), unknown


class Glossary:
    def __init__(self, data: dict):
        self.names = _prepare(data.get("names", {}))
        self.places = _prepare(data.get("places", {}))
        self.terms = _prepare(data.get("terms", {}))
        self.patterns = [(re.compile(p, re.IGNORECASE), r)
                         for p, r in data.get("patterns", [])]
        self.academies = {k: v for k, v in data.get("academies", {}).items()
                          if not k.startswith("_")}

    def apply_patterns(self, text: str) -> str:
        for rx, repl in self.patterns:
            new, n = rx.subn(repl, text, count=1)
            if n:
                return new
        return text
