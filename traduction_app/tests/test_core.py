import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import config, passes, pipeline                           # noqa: E402
from core.dates import (date_to_french_words, hijri_to_gregorian,   # noqa: E402
                        number_to_french, parse_date)
from core.extract import detect_doctype, extract_fields, latin_part  # noqa: E402

ARABIC_BIRTH = """المملكة المغربية
وزارة الداخلية
نسخة موجزة من رسم الولادة
رقم العقد : ٤٥٦٧
الاسم الشخصي : محمد
الاسم العائلي : العلوي
تاريخ الازدياد : ١٢/٠٥/١٩٩٠
مكان الازدياد : الدار البيضاء
الجنس : ذكر
اسم الاب : احمد
اسم الام : فاطمة
سلم بتاريخ : 03/02/2024
"""

FRENCH_BIRTH = """EXTRAIT D'ACTE DE NAISSANCE
Nom : ALAMI   Prénom : Sara
Né le : 5 mars 1995
Lieu de naissance : Rabat
Sexe : Féminin
Nom du père : Karim
Nom de la mère : Nadia
"""


class Numbers(unittest.TestCase):
    def test_numbers(self):
        cases = {1: "un", 16: "seize", 21: "vingt et un", 71: "soixante et onze",
                 80: "quatre-vingts", 81: "quatre-vingt-un", 91: "quatre-vingt-onze",
                 100: "cent", 200: "deux cents", 201: "deux cent un", 1000: "mille",
                 1990: "mille neuf cent quatre-vingt-dix", 2024: "deux mille vingt-quatre",
                 2000: "deux mille"}
        for n, w in cases.items():
            self.assertEqual(number_to_french(n), w, n)

    def test_date_words(self):
        self.assertEqual(date_to_french_words(date(1990, 5, 12)),
                         "douze mai mille neuf cent quatre-vingt-dix")
        self.assertEqual(date_to_french_words(date(2024, 3, 1)), "premier mars deux mille vingt-quatre")


class Dates(unittest.TestCase):
    def test_numeric(self):
        self.assertEqual(parse_date("12/05/1990").value, date(1990, 5, 12))
        self.assertEqual(parse_date("١٢-٠٥-١٩٩٠").value, date(1990, 5, 12))
        self.assertEqual(parse_date("1990/05/12").value, date(1990, 5, 12))

    def test_named(self):
        self.assertEqual(parse_date("12 ماي 1990").value, date(1990, 5, 12))
        self.assertEqual(parse_date("5 mars 1995").value, date(1995, 3, 5))
        self.assertEqual(parse_date("1er janvier 2000").value, date(2000, 1, 1))
        self.assertEqual(parse_date("3 غشت 1988").value, date(1988, 8, 3))

    def test_hijri(self):
        d = hijri_to_gregorian(1445, 1, 1)           # 19 July 2023 (+/- 1 day)
        self.assertLessEqual(abs((d - date(2023, 7, 19)).days), 1)
        p = parse_date("1/9/1444 هـ")
        self.assertTrue(p.hijri)
        self.assertLessEqual(abs((p.value - date(2023, 3, 23)).days), 1)
        self.assertTrue(parse_date("01/09/1444").hijri)   # year 1444 can't be Gregorian
        self.assertTrue(parse_date("10 رمضان 1444").hijri)

    def test_invalid(self):
        self.assertIsNone(parse_date("31/02/1990").value)
        self.assertIsNone(parse_date("n'importe quoi").value)


class Extraction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dts, cls.gl = config.load_doctypes(), config.load_glossary()

    def test_detect(self):
        self.assertEqual(detect_doctype(ARABIC_BIRTH, self.dts), "acte_naissance")
        self.assertEqual(detect_doctype(FRENCH_BIRTH, self.dts), "acte_naissance")
        self.assertEqual(detect_doctype("السجل التجاري رقم", self.dts), "registre_commerce")

    def test_arabic_birth(self):
        f = extract_fields(ARABIC_BIRTH, "acte_naissance", self.dts, self.gl)
        self.assertEqual(f["nom"].fr, "ALAOUI")
        self.assertEqual(f["prenom"].fr, "Mohamed")
        self.assertEqual(f["date_naissance"].fr, "12/05/1990")
        self.assertEqual(f["lieu_naissance"].fr, "Casablanca")
        self.assertEqual(f["sexe"].fr, "Masculin")
        self.assertEqual(f["pere"].fr, "Ahmed")
        self.assertEqual(f["mere"].fr, "Fatima")
        self.assertEqual(f["numero_acte"].fr, "4567")
        self.assertEqual(f["date_delivrance"].fr, "03/02/2024")
        self.assertEqual(f["nom"].warnings, [])

    def test_unknown_name_is_flagged(self):
        f = extract_fields("الاسم الشخصي : زكرياء\nالاسم العائلي : المنصوري", "acte_naissance", self.dts, self.gl)
        self.assertEqual(f["prenom"].fr, "زكرياء")
        self.assertTrue(f["prenom"].warnings)
        self.assertTrue(f["nom"].warnings)

    def test_french_birth(self):
        f = extract_fields(FRENCH_BIRTH, "acte_naissance", self.dts, self.gl)
        self.assertEqual(f["nom"].fr, "ALAMI")
        self.assertEqual(f["prenom"].fr, "Sara")
        self.assertEqual(f["date_naissance"].fr, "05/03/1995")
        self.assertEqual(f["pere"].fr, "Karim")

    def test_value_on_next_line(self):
        f = extract_fields("الاسم العائلي :\nالعلوي\nالاسم الشخصي : علي", "acte_naissance", self.dts, self.gl)
        self.assertEqual(f["nom"].fr, "ALAOUI")
        self.assertEqual(f["prenom"].fr, "Ali")

    def test_missing_fields_flagged(self):
        f = extract_fields("rien", "acte_naissance", self.dts, self.gl)
        self.assertTrue(all(x.warnings for k, x in f.items() if x.kind != "manual"))


class Render(unittest.TestCase):
    def test_all_templates_render(self):
        import subprocess
        import tempfile
        subprocess.run([sys.executable, str(Path(__file__).resolve().parent.parent / "make_templates.py"), "--force"],
                       check=True, capture_output=True)
        from docx import Document
        dts, gl = config.load_doctypes(), config.load_glossary()
        settings = dict(config.DEFAULT_SETTINGS, traducteur_nom="Me TEST Traducteur",
                        traducteur_numero="123", traducteur_ville="Rabat")
        for tid in dts:
            if not dts[tid].get("lines"):
                continue                  # translator-supplied template, tested below
            fields = extract_fields(ARABIC_BIRTH if tid == "acte_naissance" else "", tid, dts, gl)
            fields["cachet"].fr = "Cachet rond : Commune de Casablanca"
            ctx = pipeline.build_context(fields, settings, today=date(2026, 11, 19))
            with tempfile.TemporaryDirectory() as tmp:
                out = pipeline.render(tid, dts, ctx, Path(tmp) / "x.docx")
                text = "\n".join(p.text for p in Document(str(out)).paragraphs)
            self.assertNotIn("{{", text, tid)
            self.assertNotIn("{%", text, tid)
            self.assertIn("Me TEST Traducteur", text)
            self.assertIn("dix-neuf novembre deux mille vingt-six", text)
            self.assertIn("Cachet rond", text)
            if tid == "acte_naissance":
                self.assertIn("douze mai mille neuf cent quatre-vingt-dix", text)
                self.assertIn("ALAOUI", text)

    def test_no_cachet_line_when_empty(self):
        import tempfile
        from docx import Document
        dts, gl = config.load_doctypes(), config.load_glossary()
        fields = extract_fields(ARABIC_BIRTH, "acte_naissance", dts, gl)
        ctx = pipeline.build_context(fields, config.DEFAULT_SETTINGS)
        with tempfile.TemporaryDirectory() as tmp:
            out = pipeline.render("acte_naissance", dts, ctx, Path(tmp) / "x.docx")
            text = "\n".join(p.text for p in Document(str(out)).paragraphs)
        self.assertNotIn("[Cachet", text)
        self.assertIn("[À COMPLÉTER]", text)     # translator name not set


FIXTURES = Path(__file__).resolve().parent / "fixtures"


class Helpers(unittest.TestCase):
    def test_latin_part_bilingual_line(self):
        self.assertEqual(latin_part("ZAHIRI OMAR MR NN عجيب ايوب"), "ZAHIRI OMAR")
        self.assertEqual(latin_part("(e) : ZAHIRI OMAR", allow_digits=False), "ZAHIRI OMAR")
        self.assertEqual(latin_part("LYCEE IMAM CHOUTAIBI.......... مؤسسة"), "LYCEE IMAM CHOUTAIBI")
        self.assertEqual(latin_part("2ème Année Bac Sciences Mathématiques. A..."),
                         "2ème Année Bac Sciences Mathématiques A")
        self.assertEqual(latin_part("EL ALAMI KARIM"), "EL ALAMI KARIM")

    def test_passes_roundtrip(self):
        text = passes.build(["one", "two"], ["20-11-1998"])
        self.assertEqual(passes.parse(text), (["one", "two"], ["20-11-1998"]))
        self.assertEqual(passes.parse("plain text"), (["plain text"], []))

    def test_voting_flags_disagreement(self):
        dts, gl = config.load_doctypes(), config.load_glossary()
        three = passes.build(["Nom : ALAMI\nPrénom : Sara", "Nom : ALAMI\nPrénom : Sara", "Nom : ALAML\nPrénom : Sara"], [])
        f = extract_fields(three, "acte_naissance", dts, gl)
        self.assertEqual(f["nom"].fr, "ALAMI")
        self.assertTrue(any("différentes" in w for w in f["nom"].warnings))
        self.assertEqual(f["prenom"].warnings, [])
        # a lone noisy reading must NOT raise a warning
        noisy = passes.build(["Nom : ALAMI", "Nom : ALAMI", "Nom : ALAMI", "Nom : QZ"], [])
        self.assertEqual(extract_fields(noisy, "acte_naissance", dts, gl)["nom"].warnings, [])


class Baccalaureat(unittest.TestCase):
    """Regression test on the (anonymised) OCR text of a real, rotated, bilingual diploma."""

    @classmethod
    def setUpClass(cls):
        cls.dts = config.load_doctypes()
        cls.gl = config.glossary_for(cls.dts["baccalaureat"])
        cls.text = (FIXTURES / "bac_ocr.txt").read_text(encoding="utf-8")
        cls.fields = extract_fields(cls.text, "baccalaureat", cls.dts, cls.gl)

    def test_detected(self):
        self.assertEqual(detect_doctype(self.text, self.dts), "baccalaureat")

    def test_values(self):
        f = self.fields
        self.assertEqual(f["cne"].fr, "S987654321")
        self.assertEqual(f["nom_complet"].fr, "ZAHIRI OMAR")
        self.assertEqual(f["date_naissance"].fr, "03/04/1999")
        self.assertEqual(f["date_obtention"].fr, "22/06/2018")
        self.assertEqual(f["direction_provinciale"].fr, "TAOUNATE")
        self.assertEqual(f["session"].fr, "JUNE 2018")
        self.assertEqual(f["mention"].fr, "GOOD")
        self.assertEqual(f["branche"].fr, "2ND YEAR BACCALAUREATE MATHEMATICAL SCIENCES A")
        self.assertEqual(f["academie"].fr, "FES-MEKNES")
        self.assertEqual(f["academie"].extra["title"], "Fès-Meknès")
        self.assertEqual(f["numero_serie"].fr, "1777777B/18")

    def test_uncertain_values_are_flagged(self):
        self.assertTrue(self.fields["lieu_naissance"].warnings)     # read once, glued "DRZOUHAR"
        self.assertTrue(self.fields["etablissement"].warnings)      # I/L confusion between readings

    def test_dates_cannot_be_future_or_absurd(self):
        text = passes.build(["Fait le : 22/06/2078"], ["22/06/2078"])
        f = extract_fields(text, "baccalaureat", self.dts, self.gl)
        self.assertEqual(f["date_obtention"].fr, "")
        self.assertTrue(f["date_obtention"].warnings)

    def test_render_keeps_template_and_drops_empty_option(self):
        import tempfile
        from docx import Document
        from docx.oxml.ns import qn
        ctx = pipeline.build_context(self.fields, config.DEFAULT_SETTINGS,
                                     today=date(2026, 11, 26), doctype=self.dts["baccalaureat"])
        with tempfile.TemporaryDirectory() as tmp:
            out = pipeline.render("baccalaureat", self.dts, ctx, Path(tmp) / "bac.docx")
            doc = Document(str(out))
            text = "\n".join("".join(t.text or "" for t in p.iter(qn("w:t")))
                             for p in doc.element.body.iter(qn("w:p")))
        for expected in ("ZAHIRI OMAR", "03/04/1999", "Done on 22/06/2018", "Serial N°: 1777777B/18",
                         "REGIONAL ACADEMY OF EDUCATION AND TRAINING OF", "FES-MEKNES",
                         "Region of Fès-Meknès", "26/11/2026", "[TO BE COMPLETED]", "S987654321"):
            self.assertIn(expected, text)
        self.assertNotIn("{{", text)
        self.assertNotIn("MOUTIK", text)                 # nothing left of the example candidate
        self.assertNotIn("Option", text)                 # empty optional row removed


def _tesseract_available():
    try:
        from core.ocr import find_tesseract
        find_tesseract()
        return True
    except Exception:
        return False


@unittest.skipUnless(_tesseract_available(), "Tesseract not installed")
class OcrRotation(unittest.TestCase):
    def test_rotated_scan_is_straightened_and_read(self):
        from PIL import Image
        from core.ocr import detect_rotation, ocr_file
        import tempfile
        img = Image.open(FIXTURES / "upright.png").convert("RGB")
        self.assertEqual(detect_rotation(img, "fra"), 0)
        sideways = img.rotate(90, expand=True)           # scanned lying on its side
        self.assertEqual(detect_rotation(sideways, "fra"), 270)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sideways.png"
            sideways.save(path)
            text = ocr_file(path, dict(config.DEFAULT_SETTINGS, langs="fra", digit_pass=False))
        self.assertIn("BENNANI", text)
        self.assertIn("Rabat", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
