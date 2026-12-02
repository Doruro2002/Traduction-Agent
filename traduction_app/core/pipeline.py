"""Glue: OCR text -> fields -> template context -> .docx"""
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from . import paths
from .dates import date_to_french_words, fmt_date, parse_date
from .extract import FieldResult, detect_doctype, extract_fields  # noqa: F401

PLACEHOLDER = "[À COMPLÉTER]"


def build_context(fields: dict, settings: dict, today: date | None = None,
                  doctype: dict | None = None) -> dict:
    today = today or date.today()
    ph = (doctype or {}).get("placeholder", PLACEHOLDER)
    required = {f["key"] for f in (doctype or {}).get("fields", []) if f.get("required")}
    ctx: dict = {}
    for key, f in fields.items():
        value = (f.fr or "").strip()
        if f.kind == "manual":
            ctx[key] = value or (ph if key in required else "")   # optional ones may stay empty
            continue
        if f.kind == "date":
            p = parse_date(value)
            ctx[key] = fmt_date(p.value) if p.value else ph
            ctx[key + "_lettres"] = (date_to_french_words(p.value)
                                     if p.value else ph)
        elif f.kind == "academy":
            ctx[key] = value or ph
            same = f.extra.get("title") and value.upper() == f.extra.get("orig", value).upper()
            ctx[key + "_title"] = (f.extra["title"] if same else value.title()) if value else ph
        else:
            ctx[key] = value or ph
    ctx.update({
        "traducteur_nom": settings.get("traducteur_nom") or ph,
        "traducteur_numero": settings.get("traducteur_numero") or ph,
        "ville": settings.get("traducteur_ville") or ph,
        "date_traduction": fmt_date(today),
        "date_traduction_lettres": date_to_french_words(today),
        "langue_source": "arabe",
    })
    return ctx


def render(doctype_id: str, doctypes: dict, context: dict, out_path) -> Path:
    from docxtpl import DocxTemplate
    template = paths.TEMPLATES_DIR / doctypes[doctype_id]["template_file"]
    if not template.exists():
        raise FileNotFoundError(
            f"Modèle introuvable : {template}\n"
            "Lancez make_templates.py pour recréer les modèles.")
    doc = DocxTemplate(str(template))
    doc.render(context, autoescape=True)
    _drop_empty_rows(doc.docx, doctypes[doctype_id].get("optional_rows", []), context)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path


def _drop_empty_rows(document, optional_rows: list, context: dict) -> None:
    """Remove table rows (e.g. 'Option:') whose value was left empty."""
    for spec in optional_rows:
        if context.get(spec["key"], "").strip():
            continue
        label = spec["label"].lower()
        for table in document.tables:
            for row in list(table.rows):
                first = row.cells[0].text.strip().lower().rstrip(":").strip()
                if first == label:
                    table._tbl.remove(row._tr)


def suggest_output_path(doctype_id: str, context: dict) -> Path:
    who = context.get("nom") or context.get("epoux") or context.get("denomination") \
        or context.get("nom_complet") or ""
    who = "" if who.startswith("[") else who
    who = re.sub(r"[^A-Za-z0-9]+", "_", who).strip("_")[:30]
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = "_".join(p for p in (doctype_id, who, stamp) if p) + ".docx"
    return paths.OUTPUT_DIR / name
