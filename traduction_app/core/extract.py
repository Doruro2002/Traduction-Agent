"""Field extraction.

The OCR text can hold several READINGS of the same page (different Tesseract
settings). For every field we extract a candidate from each reading and let the
readings VOTE; if they disagree, or only one reading saw the value, the field
is flagged so the translator checks it.

Field options in config/doctypes.json:
  kind     name | place | term | text | raw | date | academy | manual
  labels   words printed before the value on the paper ("nom", "الاسم")
           a label ending with ":" must be followed by a colon ("a :")
  pattern  regex searched in the whole text (numbers without a label)
  script   "latin": keep only the French/Latin part of a bilingual line
  upper    write the translation in capitals
  strip_prefix  words to remove before the value ("province", ...)
  year_range    [min, max] ("now" allowed) accepted years for a date
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher

from . import passes as passfmt
from .dates import fmt_date, parse_date
from .glossary import Glossary, norm_key, translate
from .textnorm import clean_value, fold, has_arabic, normalize

_RX_CACHE: dict = {}
_PARTICLES = {"el", "al", "de", "du", "la", "le", "ben", "bel", "ou", "id", "ait",
              "ibn", "abd", "abdel", "bou", "bin", "ez", "es", "ed", "en", "d", "l"}


@dataclass
class FieldResult:
    key: str
    label: str
    kind: str
    source: str = ""
    fr: str = ""                       # the translation (any target language)
    warnings: list = field(default_factory=list)
    extra: dict = field(default_factory=dict)


# ----------------------------------------------------------------- labels
def _fold_lower(s: str) -> str:
    f = fold(s).lower()
    return f if len(f) == len(s) else fold(s)


def _label_rx(label: str):
    colon = label.rstrip().endswith(":")
    words = _fold_lower(normalize(label.rstrip(" :"))).split()
    body = r"\s+".join(re.escape(w) for w in words)
    if colon:
        return re.compile(r"(?<!\w)" + body + r"\s*:")
    return re.compile(r"(?<!\w)" + body + r"(?!\w)")


def _compiled(doctype_id: str, doctype: dict):
    if doctype_id not in _RX_CACHE:
        _RX_CACHE[doctype_id] = {
            f["key"]: [_label_rx(l) for l in f.get("labels", [])]
            for f in doctype["fields"] if f.get("labels")
        }
    return _RX_CACHE[doctype_id]


def detect_doctype(text: str, doctypes: dict):
    readings, _ = passfmt.parse(text)
    low = _fold_lower(normalize("\n".join(readings)))
    best, best_score = None, 0
    for tid, dt in doctypes.items():
        score = sum(1 for k in dt.get("detect", [])
                    if _fold_lower(normalize(k)) in low)
        if score > best_score:
            best, best_score = tid, score
    return best


def _line_matches(low: str, rx_map: dict):
    cands = []
    for key, rxs in rx_map.items():
        for rx in rxs:
            for m in rx.finditer(low):
                cands.append((m.start(), m.end(), key))
    cands.sort(key=lambda c: -(c[1] - c[0]))       # longest label wins
    taken = []
    for s, e, k in cands:
        if all(e <= ts or s >= te for ts, te, _ in taken):
            taken.append((s, e, k))
    taken.sort()
    return taken


def _find_raw_values(text: str, rx_map: dict) -> dict:
    lines = normalize(text).split("\n")
    found: dict = {}
    for idx, line in enumerate(lines):
        if not line:
            continue
        taken = _line_matches(_fold_lower(line), rx_map)
        prev_end = 0
        for n, (s, e, key) in enumerate(taken):
            end = taken[n + 1][0] if n + 1 < len(taken) else len(line)
            val = clean_value(line[e:end])
            if not val and n + 1 == len(taken):          # value on the next line
                j = idx + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j < len(lines) and not _line_matches(_fold_lower(lines[j]), rx_map):
                    val = clean_value(lines[j])
            if not val:                                  # value BEFORE the label (RTL OCR)
                val = clean_value(line[prev_end:s])
            prev_end = e
            if val and key not in found:
                found[key] = val
    return found


# ------------------------------------------------- bilingual line cleaning
_LEAD_JUNK = re.compile(r"[\(\[\{|]*[A-Za-z]?[\)\]\}|]*[:.;]*")
_WORD = re.compile(r"[A-Za-zÀ-ÿ'’\-]+")
_WORD_DIGITS = re.compile(r"[A-Za-zÀ-ÿ'’\-]+|\d{1,4}|\d{1,2}(?:ème|eme|ere|ère|er|e)")


def latin_part(value: str, allow_digits: bool = True) -> str:
    """Keep the French part of a line that mixes French, Arabic and Tifinagh.
    Stops at the first Arabic word or at OCR junk; drops dotted fill lines."""
    value = re.sub(r"[.…_]{2,}", " ", value)
    tokens = [t.strip(".…_,;:|") for t in value.split()]
    while tokens and (not tokens[0] or _LEAD_JUNK.fullmatch(tokens[0])):
        tokens.pop(0)                                    # "(e) :" left over from a label
    rx = _WORD_DIGITS if allow_digits else _WORD
    out = []
    for t in tokens:
        if not t:
            continue
        if has_arabic(t) or not rx.fullmatch(t):
            break
        junk = (len(t) <= 2 and t.lower() not in _PARTICLES
                and not (len(t) == 1 and t.isupper()))
        if junk and out:
            break
        out.append(fold(t) if len(t) == 1 else t)
    return " ".join(out)


# --------------------------------------------------------------- conversion
def _year_range(f: dict):
    lo, hi = f.get("year_range", [1850, "now"])
    this_year = date.today().year
    return int(lo), (this_year if hi == "now" else int(hi))


def _convert(f: dict, source: str, gl: Glossary) -> FieldResult:
    res = FieldResult(f["key"], f["label"], f["kind"], source=source)
    if not source:
        if f["kind"] != "manual":
            res.warnings.append("Non trouvé : à compléter")
        return res
    kind = f["kind"]
    if f.get("script") == "latin":
        source = latin_part(source, allow_digits=(kind != "name"))
    if f.get("strip_prefix"):
        words = "|".join(re.escape(w) for w in f["strip_prefix"])
        m = re.match(r"(?i)(?:" + words + r")\s*[:;.,]?\s*", fold(source))   # fold keeps the length
        if m:
            source = source[m.end():]
    if kind in ("name", "place", "term"):
        # drop OCR junk (stamp ink residue): short tokens made only of digits/symbols
        source = " ".join(w for w in source.split()
                          if not (len(w) <= 2 and not any(c.isalpha() for c in w)))
    res.source = source
    if not source:
        res.warnings.append("Non trouvé : à compléter")
        return res
    if kind == "date":
        p = parse_date(source)
        lo, hi = _year_range(f)
        if p.value and lo <= p.value.year <= hi:
            res.fr = fmt_date(p.value)
            if p.hijri:
                res.warnings.append("Date hégirienne convertie (±1 jour) : à vérifier")
        elif p.value:
            res.warnings.append(f"Date invraisemblable ({fmt_date(p.value)}) : à corriger")
        else:
            res.warnings.append("Date non reconnue : saisir JJ/MM/AAAA")
        return res
    if kind == "academy":
        res.fr = source
        res.extra["title"] = gl.academies.get(source, source.title())
        res.extra["orig"] = source
        return res
    if kind == "name":
        mapping = {**gl.terms, **gl.names}
    elif kind == "place":
        mapping = {**gl.names, **gl.terms, **gl.places}
    elif kind in ("term", "text"):
        mapping = {**gl.names, **gl.places, **gl.terms}
    else:                                                # raw / manual
        res.fr = source
        return res
    source_for_translation = gl.apply_patterns(source) if kind in ("text", "place") else source
    out, unknown = translate(source_for_translation, mapping)
    res.fr = out.upper() if f.get("upper") else out
    if unknown:
        res.warnings.append("À saisir en lettres latines : " + " ".join(unknown))
    return res


# ------------------------------------------------- special field detection
def _compact(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _fold_lower(s))


def _find_academy(text: str, gl: Glossary) -> str:
    """Fuzzy search of a regional academy name (printed as 'FES - MEKNES')."""
    best, best_ratio = "", 0.8
    lines = [_compact(l) for l in normalize(text).split("\n") if l.strip()]
    for name in gl.academies:
        key = _compact(name)
        n = len(key)
        for line in lines:
            if len(line) < n - 1:
                continue
            for size in (n - 1, n, n + 1):
                for i in range(0, max(1, len(line) - size + 1)):
                    sm = SequenceMatcher(None, key, line[i:i + size])
                    if sm.real_quick_ratio() >= best_ratio and sm.ratio() > best_ratio:
                        best, best_ratio = name, sm.ratio()
    return best


def _pass_candidates(text: str, doctype_id: str, dt: dict, gl: Glossary) -> dict:
    """key -> FieldResult for ONE reading of the page."""
    labelled = _find_raw_values(text, _compiled(doctype_id, dt))
    norm_text = normalize(text)
    out = {}
    for f in dt["fields"]:
        raw = labelled.get(f["key"], "")
        if f.get("pattern"):
            m = re.search(f["pattern"], norm_text)
            raw = re.sub(r"\s+", "", m.group(0)) if m else raw
        if f["kind"] == "academy":
            raw = _find_academy(norm_text, gl)
        out[f["key"]] = _convert(f, raw, gl)
    return out


# -------------------------------------------------------------------- vote
def _similar(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if len(a) >= 3 and len(b) >= 3 and (a.startswith(b) or b.startswith(a)):
        return True                                    # truncated reading
    return SequenceMatcher(None, a, b).ratio() >= 0.8


def _pick_text(cands: list, n_readings: int):
    """Cluster similar readings (compared on the cleaned SOURCE text), take the biggest cluster."""
    def key(c):
        return norm_key(c.source or c.fr)

    groups: list = []                                  # each: list of FieldResult
    for c in cands:
        for g in groups:
            if _similar(key(c), key(g[0])):
                g.append(c)
                break
        else:
            groups.append([c])
    groups.sort(key=lambda g: (-len(g), cands.index(g[0])))
    best = groups[0]
    counts = Counter(key(c) for c in best)
    top = max(counts.values())
    winner_key = max((k for k, n in counts.items() if n == top), key=len)
    chosen = next(c for c in best if key(c) == winner_key)
    res = FieldResult(chosen.key, chosen.label, chosen.kind, chosen.source,
                      chosen.fr, list(chosen.warnings), dict(chosen.extra))

    # real disagreement = different spellings INSIDE the winning cluster, or a rival
    # cluster that is almost as well supported (a lone noisy reading is ignored)
    def distinct(keys):
        keys = sorted(set(keys), key=len, reverse=True)
        return [k for i, k in enumerate(keys) if not any(w.startswith(k) for w in keys[:i])]

    top_size = len(best)
    spellings = distinct(counts)
    if len(spellings) > 1:
        shown = []
        for k in sorted(spellings, key=lambda k: -counts[k]):
            shown.append(next(c.fr for c in best if key(c) == k or key(c).startswith(k)))
        res.warnings.append("Lectures différentes : " + " / ".join(shown[:3]) + " : vérifier")
    else:
        rivals = [g for g in groups[1:] if len(g) >= 2 and len(g) * 2 >= top_size]
        if rivals:
            res.warnings.append("Lectures différentes : " + chosen.fr + " / " + rivals[0][0].fr + " : vérifier")
        elif n_readings > 2 and top_size == 1:
            res.warnings.append(f"Lu dans 1 seule lecture sur {n_readings} : vérifier")
    return res


def _pick_date(f: dict, cands: list, orphans: Counter, taken: set, n_readings: int):
    lo, hi = _year_range(f)
    votes: Counter = Counter()
    labelled: dict = {}
    for c in cands:
        if c.fr:
            votes[c.fr] += 1
            labelled.setdefault(c.fr, c)
    orphan_only = set()
    for value, n in orphans.items():
        d = parse_date(value).value
        if d and lo <= d.year <= hi and fmt_date(d) not in taken:
            v = fmt_date(d)
            if v not in labelled:
                orphan_only.add(v)
            votes[v] += n
    if not votes:
        return _convert(f, "", Glossary({}))
    ranked = votes.most_common()
    value, top = ranked[0]
    if value in labelled:
        res = labelled[value]
    else:
        res = FieldResult(f["key"], f["label"], "date", "(chiffres lus sans étiquette)", value)
        if top < 3:
            res.warnings.append("Lu sans l'étiquette (chiffres seuls) : vérifier")
    res = FieldResult(res.key, res.label, res.kind, res.source, res.fr, list(res.warnings))
    if len(ranked) > 1 and ranked[1][1] >= 2 and ranked[1][1] * 2 >= top:
        res.warnings.append(f"Lectures différentes : {value} / {ranked[1][0]} : vérifier")
    elif n_readings > 2 and top == 1:
        res.warnings.append("Lue une seule fois : vérifier")
    taken.add(value)
    return res


def extract_fields(text: str, doctype_id: str, doctypes: dict, gl: Glossary) -> dict:
    dt = doctypes[doctype_id]
    readings, digit_lines = passfmt.parse(text)
    per_reading = [_pass_candidates(r, doctype_id, dt, gl) for r in readings]
    n = len(per_reading)
    orphans = Counter(l for l in digit_lines)
    taken: set = set()
    results: dict = {}
    for f in dt["fields"]:
        cands = [pr[f["key"]] for pr in per_reading if pr[f["key"]].fr]
        if f["kind"] == "date":
            results[f["key"]] = _pick_date(f, cands, orphans, taken, n)
        elif cands:
            results[f["key"]] = _pick_text(cands, n)
        else:
            results[f["key"]] = per_reading[0][f["key"]]
    return results
