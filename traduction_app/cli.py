"""Command-line version (useful to test without the window).

  python cli.py scan.pdf                      -> OCR + detect + fill + .docx
  python cli.py scan.pdf --type acte_naissance --stamp remove_color
  python cli.py --text ocr.txt --type diplome  -> skip OCR, use a text file
"""
import argparse
import sys
from pathlib import Path

from core import config, pipeline
from core.extract import detect_doctype, extract_fields
from core.ocr import OcrError, ocr_file


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", nargs="?", help="scan (PDF or image)")
    ap.add_argument("--text", help="text file to use instead of OCR")
    ap.add_argument("--type", help="document type id (default: auto-detect)")
    ap.add_argument("--stamp", choices=["none", "remove_color"], help="stamp handling")
    ap.add_argument("--out", help="output .docx path")
    a = ap.parse_args()

    settings = config.load_settings()
    if a.stamp:
        settings["stamp_mode"] = a.stamp
    doctypes = config.load_doctypes()

    try:
        if a.text:
            text = Path(a.text).read_text(encoding="utf-8")
        elif a.file:
            text = ocr_file(a.file, settings, lambda i, n: print(f"OCR page {min(i + 1, n)}/{n}", end="\r"))
        else:
            ap.error("give a scan file or --text")
    except OcrError as e:
        sys.exit(f"Erreur OCR : {e}")

    tid = a.type or detect_doctype(text, doctypes)
    if not tid or tid not in doctypes:
        sys.exit("Type de document non reconnu. Utilisez --type : " + ", ".join(doctypes))
    print("\nType :", doctypes[tid]["label"])

    fields = extract_fields(text, tid, doctypes, config.glossary_for(doctypes[tid]))
    for f in fields.values():
        warn = f"   !! {'; '.join(f.warnings)}" if f.warnings else ""
        print(f"  {f.label:36} {f.source[:34]!r:36} -> {f.fr!r}{warn}")

    ctx = pipeline.build_context(fields, settings, doctype=doctypes[tid])
    out = Path(a.out) if a.out else pipeline.suggest_output_path(tid, ctx)
    pipeline.render(tid, doctypes, ctx, out)
    print("\nFichier créé :", out)


if __name__ == "__main__":
    main()
