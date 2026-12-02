"""OCR: scanned PDF / image -> text (Tesseract, free and offline).

Real scans are messy, so for every page we:
  1. detect the rotation (a landscape diploma scanned in a portrait page is common)
  2. read the page several times with different Tesseract settings ("passes")
The passes are returned in ONE string, separated by PASS_MARKER lines. The
extractor reads every pass and keeps, for each field, the best value found.
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from PIL import Image, ImageChops, ImageOps

from . import passes as passfmt
from . import paths

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}

# Each pass = [Tesseract page mode, image treatment]. Different treatments fail
# on different words, so the extractor lets the passes VOTE for every field.
#   remove_color : stamp ink / coloured security background removed
#   bw150, bw120 : same + black-and-white threshold (kills guilloche patterns)
#   none         : plain grayscale
DEFAULT_PASSES = [[6, "remove_color"], [4, "remove_color"], [4, "bw150"],
                  [6, "bw120"], [4, "bw120"]]


class OcrError(Exception):
    pass


def find_tesseract() -> str:
    exe = "tesseract.exe" if os.name == "nt" else "tesseract"
    bundled = paths.APP_DIR / "tesseract" / exe
    if bundled.exists():
        os.environ["TESSDATA_PREFIX"] = str(bundled.parent / "tessdata")
        return str(bundled)
    found = shutil.which("tesseract")
    if found:
        return found
    for p in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
              r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
              str(Path.home() / "AppData/Local/Programs/Tesseract-OCR/tesseract.exe")):
        if Path(p).exists():
            return p
    raise OcrError(
        "Tesseract est introuvable. Installez-le (voir README, étape 2) "
        "puis relancez le programme.")


def preprocess(img: Image.Image, stamp_mode: str = "none") -> Image.Image:
    """Grayscale + contrast. 'remove_color' makes blue/red stamp ink and the
    coloured security background disappear: each pixel keeps its BRIGHTEST
    channel, so black text stays dark while coloured ink becomes light."""
    img = img.convert("RGB")
    if stamp_mode == "none":
        gray = img.convert("L")
    else:                                   # remove_color, bw150, bw120
        r, g, b = img.split()
        gray = ImageChops.lighter(ImageChops.lighter(r, g), b)
    gray = ImageOps.autocontrast(gray, cutoff=1)
    if stamp_mode.startswith("bw"):
        level = int(stamp_mode[2:] or 140)
        gray = gray.point(lambda v: 255 if v > level else 0)
    return gray


def _tess(langs: str):
    """Returns (pytesseract module, usable languages joined by '+')."""
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = find_tesseract()
    available = set(pytesseract.get_languages(config=""))
    usable = [l for l in langs.split("+") if l in available]
    if not usable:
        raise OcrError(
            f"Langues Tesseract manquantes ({langs}). Réinstallez Tesseract en "
            "cochant Arabic et French dans 'Additional language data'.")
    return pytesseract, "+".join(usable)


def _rotation_score(pytesseract, img: Image.Image, angle: int, lang: str) -> int:
    small = img.rotate(angle, expand=True) if angle else img
    scale = 1500 / max(small.size)
    if scale < 1:
        small = small.resize((int(small.width * scale), int(small.height * scale)))
    data = pytesseract.image_to_data(
        preprocess(small, "remove_color"), lang=lang, config="--psm 6",
        output_type=pytesseract.Output.DICT)
    score = 0
    for word, conf in zip(data["text"], data["conf"]):
        w = (word or "").strip()
        try:
            c = float(conf)
        except ValueError:
            continue
        if c >= 70 and len(w) >= 4 and w.isalpha():
            score += len(w)
    return score


def detect_rotation(img: Image.Image, langs: str = "fra+ara") -> int:
    """Counter-clockwise angle (0/90/180/270) that makes the text upright.
    Rotates when another angle reads clearly better than the page as given."""
    pytesseract, lang = _tess(langs)
    s0 = _rotation_score(pytesseract, img, 0, lang)
    if s0 >= 250:
        return 0
    from concurrent.futures import ThreadPoolExecutor
    os.environ["OMP_THREAD_LIMIT"] = "1"
    scores = {0: s0}
    with ThreadPoolExecutor(max_workers=3) as ex:
        for angle, sc in zip((90, 270, 180), ex.map(
                lambda a: _rotation_score(pytesseract, img, a, lang), (90, 270, 180))):
            scores[angle] = sc
    best = max(scores, key=scores.get)
    if best != 0 and scores[best] >= 40 and scores[best] > 1.5 * max(s0, 1):
        return best
    return 0


def _read_passes(img: Image.Image, settings: dict) -> list:
    from concurrent.futures import ThreadPoolExecutor
    pytesseract, lang = _tess(settings.get("langs", "ara+fra"))
    os.environ["OMP_THREAD_LIMIT"] = "1"          # one core per Tesseract, passes run in parallel
    passes = settings.get("passes") or DEFAULT_PASSES
    if settings.get("stamp_mode", "remove_color") == "none":
        passes = [[psm, "none"] for psm, _ in passes[:2]]    # user switched colour removal off

    def one(spec):
        psm, mode = spec
        return pytesseract.image_to_string(
            preprocess(img, mode), lang=lang, config=f"--psm {psm}")

    with ThreadPoolExecutor(max_workers=max(1, min(len(passes), os.cpu_count() or 1))) as ex:
        return list(ex.map(one, passes))


DIGIT_MODES = ["remove_color", "bw110", "bw120", "bw130", "bw150", "bw160", "none"]
_DATE_LIKE = re.compile(r"\d{1,4}\s?[-/.]\s?\d{1,2}\s?[-/.]\s?\d{1,4}")


def _read_digit_dates(img: Image.Image, settings: dict) -> list:
    """Digits-only reading: Tesseract may only output 0-9 / - . so it cannot
    mistake a digit for a letter. Dates found here vote with the labelled ones."""
    from concurrent.futures import ThreadPoolExecutor
    pytesseract, lang = _tess("eng+" + settings.get("langs", "ara+fra"))
    lang = lang.split("+")[0]                       # eng if installed, else any
    cfg = "--psm 11 -c tessedit_char_whitelist=0123456789/-."

    def one(mode):
        txt = pytesseract.image_to_string(preprocess(img, mode), lang=lang, config=cfg)
        return [re.sub(r"\s+", "", m) for m in _DATE_LIKE.findall(txt)]

    modes = DIGIT_MODES if settings.get("stamp_mode", "remove_color") != "none" else ["none"]
    with ThreadPoolExecutor(max_workers=max(1, min(len(modes), os.cpu_count() or 1))) as ex:
        return [d for found in ex.map(one, modes) for d in found]


def _ocr_image(img: Image.Image, settings: dict):
    """-> (list of text readings, list of digit-date strings)"""
    if settings.get("auto_rotate", True):
        angle = detect_rotation(img, settings.get("langs", "ara+fra"))
        if angle:
            img = img.rotate(angle, expand=True)
    digits = _read_digit_dates(img, settings) if settings.get("digit_pass", True) else []
    return _read_passes(img, settings), digits


def ocr_file(path, settings: dict, progress=None) -> str:
    """Return the text of a PDF or image file (readings separated by markers)."""
    path = Path(path)
    dpi = int(settings.get("dpi", 300))
    ext = path.suffix.lower()
    readings: list = []                        # readings[k] = list of page texts
    digits: list = []

    def add(page_readings, page_digits):
        for k, txt in enumerate(page_readings):
            while len(readings) <= k:
                readings.append([])
            readings[k].append(txt)
        digits.extend(page_digits)

    if ext in IMAGE_EXT:
        with Image.open(path) as im:
            add(*_ocr_image(im.convert("RGB"), settings))
    elif ext == ".pdf":
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(str(path))
        try:
            total = len(pdf)
            for i in range(total):
                if progress:
                    progress(i, total)
                page = pdf[i]
                layer = ""
                if settings.get("use_text_layer", True):
                    try:
                        tp = page.get_textpage()
                        layer = tp.get_text_range() or ""
                        tp.close()
                    except Exception:
                        layer = ""
                if len("".join(layer.split())) >= 40:
                    add([layer], [])
                else:
                    add(*_ocr_image(page.render(scale=dpi / 72).to_pil(), settings))
            if progress:
                progress(total, total)
        finally:
            pdf.close()
    else:
        raise OcrError(f"Format non pris en charge : {ext}")

    return passfmt.build(["\n\n".join(r) for r in readings], digits)
