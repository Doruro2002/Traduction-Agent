# Traduction Assistée

Local, free, offline tool for a sworn translator (Arabic or French documents → French or English):

scan (PDF/image) → OCR (Tesseract) → fields found automatically → translator checks/corrects → formal Word translation → translator signs and stamps.

Nothing is sent over the internet. No subscription. Internet is needed only once, to download the installers.

---

## Installation on the client's Windows PC (one time)

### Step 1 — Python
Download Python 3.11 or newer from python.org. In the installer **tick "Add python.exe to PATH"**, then Install.

### Step 2 — Tesseract (the OCR engine)
Download the Windows installer of Tesseract (the "UB Mannheim" build, linked from the Tesseract GitHub page).
During installation, open **"Additional language data"** and tick **Arabic** and **French**.
Keep the default folder `C:\Program Files\Tesseract-OCR`.

### Step 3 — The app
1. Unzip `traduction_app.zip` anywhere (for example `C:\TraductionApp`).
2. Double-click **`install.bat`** and wait until it says "Installation terminee".
3. Double-click **`lancer.bat`** to open the program.

### Step 4 — First setup (2 minutes)
Open the **Traducteur** tab, type the translator's name, agrément number and city, click **Enregistrer**. They are printed in the footer of every translation.

---

## Daily use

1. **Ouvrir un scan** (PDF or image).
2. **1. Lire le document (OCR)**. Takes 30–60 seconds: the page is **straightened automatically** (a diploma scanned sideways is rotated back) and **read 5 times** with different image settings, plus a digits-only reading for dates. The text appears; you can fix mistakes right in the box.
3. **2. Extraire les champs**. The type of document is detected automatically (or pick it in the list).
   The readings **vote** for every field. Check every row: left = text found on the document, right = the translation you can edit. **Red = needs attention**:
   - "Lectures différentes : A / B" → the readings disagree (typically one letter, like I read as L). Pick the right one by looking at the scan.
   - "Lu dans 1 seule lecture sur 5" → only one reading saw it. Always check it.
   - "Lu sans l'étiquette" → a date found by the digits-only reading, not next to its label.
4. **3. Générer la traduction (.docx)**. The file opens in Word. Anything not found is printed as `[À COMPLÉTER]`.
5. Review, print, sign and stamp.

**Stamps (cachet):** tick "Atténuer le cachet coloré" when the stamp is blue/red on a colour scan: the ink is removed before reading, so it stops covering the text. A black stamp can't be removed this way. To mention a stamp in the translation, type a description in the "Description du cachet" row (example: `Cachet rond : Commune de Rabat`).

---

## Document types and output language

| Type | Output | Template |
|---|---|---|
| Baccalauréat (attestation) | **English** | `templates\baccalaureat.docx` (your own Word file) |
| Acte de naissance, acte de mariage, diplôme, registre de commerce | French | generated starting points |

Each type says in `config\doctypes.json` which language it translates into (`"target_lang"`), and uses the matching glossary: `config\glossary.json` (to French) or `config\glossary_en.json` (to English: months, mentions, series names, "Lycée X" → "X SECONDARY SCHOOL", regional academies...).

**Turn a translation you already made into a template** (no programming): open it in Word and type `{{ key }}` over each value, using the field keys of that type in `doctypes.json` (for example `{{ nom_complet }}`, `{{ date_naissance }}`). Save it in `templates\`. Fonts, borders and layout are kept exactly. `tools\make_bac_template.py` shows how this was done for the baccalaureate. A row that must disappear when empty (like "Option") is declared in `optional_rows`; a field that must never stay blank (like the signatory) has `"required": true`.

## Make it yours (no programming)

| What | Where | How |
|---|---|---|
| Wording of the formal translation | `templates\*.docx` | Open in Word and edit. Keep the `{{ placeholders }}`. |
| Names, cities, fixed terms (Arabic → French) | `config\glossary.json` | Add a line `"عربي": "Français"`. Open with Notepad. |
| Which labels are searched on each paper | `config\doctypes.json` | Add label variants to a field's `labels` list. |
| A new type of document | `config\doctypes.json` | Copy an existing block, change fields, then run `python make_templates.py`. |

The glossary is the heart of quality: **names are never machine-translated**. An Arabic name that isn't in the glossary stays in Arabic and is flagged red, so the translator types the official spelling (as on the passport/CIN) and can add it to the glossary for next time.

**The glossary and the Word templates shipped here are examples/starting points.** The translator must check every legal formula and adapt it to his own practice and the requirements of the receiving authority.

---

## Make a double-click program (optional)

After `install.bat`, run **`build_exe.bat`**. It creates `dist\TraductionApp\TraductionApp.exe`. Copy the whole `TraductionApp` folder to the client PC. Tesseract must still be installed there (Step 2), or copy the `Tesseract-OCR` folder into `TraductionApp\tesseract`.

---

## Troubleshooting

- **"Tesseract est introuvable"**: redo Step 2.
- **"Langues Tesseract manquantes"**: reinstall Tesseract and tick Arabic + French.
- **Bad reading**: rescan at 300 dpi, in colour, no shadows (sideways is fine). Try the "Atténuer le cachet" box on/off.
- **Too slow**: the 5 readings run in parallel, so a PC with 4+ cores is about twice as fast as 2 cores. In `settings.json` you can set `"digit_pass": false` or `"auto_rotate": false` to skip steps.
- **A field is empty**: the label on that paper is spelled differently. Add it to `labels` in `config\doctypes.json`, or just type the value in the row.
- **Hijri dates** are converted automatically but can be off by one day: always verify (the row is flagged).

## For developers

- `python cli.py scan.pdf --stamp remove_color` runs the whole pipeline without the window.
- `python tests/test_core.py` runs the tests (numbers/dates in French words, Hijri conversion, extraction, templates).
- Code: `core/ocr.py`, `core/extract.py`, `core/dates.py`, `core/glossary.py`, `core/pipeline.py`, `app.py` (window).

## Limits (be honest with the client)

- Reads **printed** documents well; handwriting is unreliable. The review screen is mandatory, never skip it: on a real bilingual diploma the OCR still confuses letters (I/L) and sometimes drops spaces, which is exactly what the red warnings are for.
- Spelling of names, schools and villages must be checked against the passport / CIN / original. The app never invents a spelling.
- Text under a stamp may be lost or misread.
- The tool prepares a draft. The legal value comes from the sworn translator's own review, signature and stamp.
