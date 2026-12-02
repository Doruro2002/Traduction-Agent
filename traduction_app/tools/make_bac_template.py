"""Turns a finished translation (.docx) of a baccalaureate into a fill-in template.

Usage:  python tools/make_bac_template.py  "their_file.docx"  templates/baccalaureat.docx

Every VALUE of the example candidate is replaced by a {{ placeholder }}; fonts,
bold, borders, tables and spacing are kept exactly as in the original file.
You can do the same by hand in Word: just type {{ nom_complet }} over the name.
"""
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

# (text to find, placeholder, paragraph must be exactly this text?)
REPLACEMENTS = [
    ("R136893166", "{{ cne }}", False),
    ("MOUTIK SALMA", "{{ nom_complet }}", False),
    ("24/09/1999", "{{ date_naissance }}", False),
    ("CASABLANCA", "{{ lieu_naissance }}", True),
    ("ANOUAL TECHNICAL SECONDARY SCHOOL", "{{ etablissement }}", False),
    ("AIN CHOCK", "{{ direction_provinciale }}", False),
    ("JUNE 2017", "{{ session }}", False),
    ("SCIENCES AND TECHNOLOGIES", "{{ branche }}", True),
    ("SCIENCES AND ELECTRICAL TECHNOLOGIES", "{{ option }}", False),
    ("PASSING", "{{ mention }}", False),
    ("20/06/2017", "{{ date_obtention }}", False),
    ("1041481B/2017", "{{ numero_serie }}", False),
    ("348194", "{{ numero_secondaire }}", False),
    ("Mohammadin SMAILI", "{{ signataire }}", False),
    ("Casablanca-Settat", "{{ academie_title }}", False),
    ("CASABLANCA-SETTAT", "{{ academie }}", False),
    ("13/07/2023", "{{ date_traduction }}", False),
]


def own_texts(p):
    """The w:t elements that belong to paragraph p itself (not to a nested text box)."""
    out = []
    for t in p.iter(qn("w:t")):
        parent = t.getparent()
        while parent is not None and parent.tag != qn("w:p"):
            parent = parent.getparent()
        if parent is p:
            out.append(t)
    return out


def replace_in_paragraph(texts, old, new):
    """Replace text that may be split over several runs; the first run keeps its format."""
    full = "".join(t.text or "" for t in texts)
    start = full.find(old)
    if start < 0:
        return False
    end, pos, placed = start + len(old), 0, False
    for t in texts:
        s = t.text or ""
        a, b = max(start - pos, 0), min(end - pos, len(s))
        if a < b:
            t.text = s[:a] + ("" if placed else new) + s[b:]
            t.set(XML_SPACE, "preserve")
            placed = True
        pos += len(s)
    return True


def main(src, dst):
    doc = Document(src)
    paragraphs = list(doc.element.body.iter(qn("w:p")))   # includes tables and text boxes
    done = {}
    for old, new, exact in REPLACEMENTS:
        for p in paragraphs:
            texts = own_texts(p)
            full = "".join(t.text or "" for t in texts)
            if (exact and full.strip() != old) or old not in full:
                continue
            if replace_in_paragraph(texts, old, new):
                done[old] = done.get(old, 0) + 1
    # long values wrap inside justified cells and get ugly gaps: align them left
    for p in paragraphs:
        text = "".join(t.text or "" for t in own_texts(p))
        if text.strip() in ("{{ branche }}", "{{ option }}", "{{ etablissement }}"):
            Paragraph(p, None).alignment = WD_ALIGN_PARAGRAPH.LEFT
    for old, new, _ in REPLACEMENTS:
        print(f"{done.get(old, 0)}x  {old!r:40} -> {new}")
    missing = [o for o, _, _ in REPLACEMENTS if not done.get(o)]
    if missing:
        sys.exit(f"NOT FOUND: {missing}")
    doc.save(dst)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
