"""Creates the formal Word templates in templates/ from config/doctypes.json.

Run it once (install.bat does it). The client / sworn translator can then OPEN
any .docx in templates/ with Word and change the wording, fonts, margins...
Just keep the {{ placeholders }} (e.g. {{ nom }}, {{ date_naissance_lettres }}).
Existing templates are NOT overwritten unless you run:  python make_templates.py --force
"""
import json
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

BASE = Path(__file__).resolve().parent
FOOTER = [
    "Pour traduction conforme à l'original rédigé en langue {{ langue_source }}.",
    "Fait à {{ ville }}, le {{ date_traduction_lettres }}.",
    "{{ traducteur_nom }}",
    "Traducteur assermenté près les tribunaux du Royaume — Agrément n° {{ traducteur_numero }}",
    "(Signature et cachet du traducteur)",
]


def _para(doc, text, bold=False, center=False, size=12, space_after=6):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    run.font.name = "Times New Roman"
    run.font.size = Pt(size)
    p.paragraph_format.space_after = Pt(space_after)
    if center:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return p


def build(doctype: dict, out: Path):
    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(2.5)
    sec.top_margin = sec.bottom_margin = Cm(2.2)
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(12)

    _para(doc, "TRADUCTION", bold=True, center=True, size=11, space_after=14)
    for line in doctype["lines"]:
        line = line.replace("{{ title }}", doctype["title"])
        if line.startswith("## "):
            _para(doc, line[3:], bold=True, center=True, size=14, space_after=10)
        else:
            _para(doc, line)

    # optional description of the stamp, only printed when the field is filled
    _para(doc, "{%p if cachet %}", space_after=0)
    _para(doc, "[Cachet : {{ cachet }}]")
    _para(doc, "{%p endif %}", space_after=0)

    _para(doc, "", space_after=18)
    for i, line in enumerate(FOOTER):
        _para(doc, line, bold=(i == 2), center=(i >= 2), size=11 if i != 4 else 9)
    doc.save(str(out))


def main(force: bool = False):
    types = json.loads((BASE / "config" / "doctypes.json").read_text(encoding="utf-8"))
    out_dir = BASE / "templates"
    out_dir.mkdir(exist_ok=True)
    for tid, dt in types.items():
        if not dt.get("lines"):                 # template supplied by the translator (e.g. baccalaureat.docx)
            print("fourni       :", dt["template_file"])
            continue
        out = out_dir / dt["template_file"]
        if out.exists() and not force:
            print("deja present :", out.name)
            continue
        build(dt, out)
        print("cree         :", out.name)


if __name__ == "__main__":
    main(force="--force" in sys.argv)
