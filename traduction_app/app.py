"""Traduction Assistée - local desktop app (Tkinter, 100% offline)."""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from core import config, pipeline
from core.extract import detect_doctype, extract_fields
from core.ocr import OcrError, ocr_file

AUTO = "Détection automatique"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Traduction Assistée")
        self.geometry("1050x720")
        self.minsize(900, 600)

        self.settings = config.load_settings()
        self.doctypes = config.load_doctypes()
        self.fields = {}
        self.field_vars = {}
        self.current_type = None
        self.scan_path = None
        self.jobs = queue.Queue()

        self._build_ui()
        self.after(100, self._poll)

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        ttk.Button(top, text="Ouvrir un scan (PDF / image)…", command=self.open_scan).pack(side="left")
        self.file_label = ttk.Label(top, text="Aucun fichier", foreground="#666")
        self.file_label.pack(side="left", padx=10)

        opts = ttk.Frame(self, padding=(8, 0))
        opts.pack(fill="x")
        ttk.Label(opts, text="Type de document :").pack(side="left")
        self.type_var = tk.StringVar(value=AUTO)
        ttk.Combobox(opts, textvariable=self.type_var, state="readonly", width=38,
                     values=[AUTO] + [d["label"] for d in self.doctypes.values()]).pack(side="left", padx=6)
        self.stamp_var = tk.BooleanVar(value=self.settings["stamp_mode"] == "remove_color")
        ttk.Checkbutton(opts, text="Atténuer le cachet coloré (bleu/rouge)",
                        variable=self.stamp_var).pack(side="left", padx=12)
        self.layer_var = tk.BooleanVar(value=self.settings["use_text_layer"])
        ttk.Checkbutton(opts, text="Utiliser le texte du PDF s'il existe",
                        variable=self.layer_var).pack(side="left")

        act = ttk.Frame(self, padding=8)
        act.pack(fill="x")
        self.btn_ocr = ttk.Button(act, text="1. Lire le document (OCR)", command=self.run_ocr)
        self.btn_ocr.pack(side="left")
        ttk.Button(act, text="2. Extraire les champs", command=self.run_extract).pack(side="left", padx=8)
        ttk.Button(act, text="3. Générer la traduction (.docx)", command=self.generate).pack(side="left")

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=4)

        # tab 1: OCR text
        t1 = ttk.Frame(self.nb)
        self.nb.add(t1, text="Texte lu (modifiable)")
        self.text_box = ScrolledText(t1, wrap="word", font=("Segoe UI", 11))
        self.text_box.pack(fill="both", expand=True)

        # tab 2: fields
        t2 = ttk.Frame(self.nb)
        self.nb.add(t2, text="Champs à vérifier")
        canvas = tk.Canvas(t2, highlightthickness=0)
        bar = ttk.Scrollbar(t2, orient="vertical", command=canvas.yview)
        self.fields_frame = ttk.Frame(canvas)
        self.fields_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.fields_frame, anchor="nw")
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")

        # tab 3: translator settings
        t3 = ttk.Frame(self.nb, padding=16)
        self.nb.add(t3, text="Traducteur")
        self.set_vars = {}
        for i, (key, label) in enumerate([
                ("traducteur_nom", "Nom du traducteur assermenté"),
                ("traducteur_numero", "N° d'agrément"),
                ("traducteur_ville", "Ville"),
                ("langs", "Langues OCR (ex: ara+fra)")]):
            ttk.Label(t3, text=label).grid(row=i, column=0, sticky="w", pady=6)
            var = tk.StringVar(value=str(self.settings.get(key, "")))
            ttk.Entry(t3, textvariable=var, width=45).grid(row=i, column=1, padx=10)
            self.set_vars[key] = var
        ttk.Button(t3, text="Enregistrer", command=self.save_settings).grid(row=5, column=1, sticky="w", pady=12)
        ttk.Label(t3, foreground="#666", wraplength=600, text=(
            "Les modèles Word sont dans le dossier « templates » et le glossaire (noms, villes, termes) "
            "dans « config/glossary.json ». Ouvrez-les pour les adapter.")).grid(row=6, column=0, columnspan=2, sticky="w")

        self.status = tk.StringVar(value="Prêt.")
        ttk.Label(self, textvariable=self.status, relief="sunken", anchor="w", padding=4).pack(fill="x", side="bottom")

    # ------------------------------------------------------------ helpers
    def _poll(self):
        try:
            while True:
                self.jobs.get_nowait()()
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _gather_settings(self):
        for k, v in self.set_vars.items():
            self.settings[k] = v.get().strip()
        self.settings["stamp_mode"] = "remove_color" if self.stamp_var.get() else "none"
        self.settings["use_text_layer"] = bool(self.layer_var.get())

    def save_settings(self):
        self._gather_settings()
        config.save_settings(self.settings)
        self.status.set("Paramètres enregistrés.")

    def _selected_type(self, text):
        choice = self.type_var.get()
        if choice != AUTO:
            for tid, d in self.doctypes.items():
                if d["label"] == choice:
                    return tid
        return detect_doctype(text, self.doctypes)

    # ------------------------------------------------------------ actions
    def open_scan(self):
        path = filedialog.askopenfilename(
            title="Choisir le scan",
            filetypes=[("Scans", "*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp"), ("Tous", "*.*")])
        if path:
            self.scan_path = path
            self.file_label.config(text=os.path.basename(path), foreground="#000")
            self.status.set("Fichier chargé. Cliquez sur « Lire le document ».")

    def run_ocr(self):
        if not self.scan_path:
            messagebox.showinfo("Scan", "Ouvrez d'abord un scan.")
            return
        self._gather_settings()
        self.btn_ocr.state(["disabled"])
        self.status.set("Lecture en cours… (30 à 60 secondes : plusieurs lectures sont comparées)")

        def work():
            try:
                text = ocr_file(self.scan_path, self.settings,
                                lambda i, n: self.jobs.put(lambda: self.status.set(f"Lecture page {min(i + 1, n)}/{n}…")))
                self.jobs.put(lambda: self._ocr_done(text))
            except OcrError as e:
                self.jobs.put(lambda: self._ocr_fail(str(e)))
            except Exception as e:  # noqa: BLE001
                self.jobs.put(lambda: self._ocr_fail(f"{type(e).__name__}: {e}"))

        threading.Thread(target=work, daemon=True).start()

    def _ocr_fail(self, msg):
        self.btn_ocr.state(["!disabled"])
        self.status.set("Échec de la lecture.")
        messagebox.showerror("Erreur", msg)

    def _ocr_done(self, text):
        self.btn_ocr.state(["!disabled"])
        self.text_box.delete("1.0", "end")
        self.text_box.insert("1.0", text)
        self.nb.select(0)
        self.status.set("Texte lu. Corrigez-le si besoin, puis « Extraire les champs ».")

    def run_extract(self):
        text = self.text_box.get("1.0", "end")
        if not text.strip():
            messagebox.showinfo("Texte", "Aucun texte. Lancez d'abord la lecture (OCR).")
            return
        tid = self._selected_type(text)
        if not tid:
            messagebox.showwarning("Type", "Type de document non reconnu : choisissez-le dans la liste.")
            return
        self.current_type = tid
        self.fields = extract_fields(text, tid, self.doctypes, config.glossary_for(self.doctypes[tid]))
        self._show_fields()
        self.nb.select(1)
        self.status.set(f"{self.doctypes[tid]['label']} : vérifiez chaque champ (rouge = à contrôler).")

    def _show_fields(self):
        for w in self.fields_frame.winfo_children():
            w.destroy()
        self.field_vars = {}
        for c, h in enumerate(("Champ", "Texte du document", "Version française (modifiable)", "Alerte")):
            ttk.Label(self.fields_frame, text=h, font=("Segoe UI", 10, "bold")).grid(row=0, column=c, sticky="w", padx=6, pady=4)
        for r, (key, f) in enumerate(self.fields.items(), start=1):
            ttk.Label(self.fields_frame, text=f.label).grid(row=r, column=0, sticky="w", padx=6, pady=3)
            src = ttk.Entry(self.fields_frame, width=30)
            src.insert(0, f.source)
            src.configure(state="readonly")
            src.grid(row=r, column=1, padx=6)
            var = tk.StringVar(value=f.fr)
            self.field_vars[key] = var
            ttk.Entry(self.fields_frame, textvariable=var, width=40).grid(row=r, column=2, padx=6)
            ttk.Label(self.fields_frame, text="; ".join(f.warnings), foreground="#b00020",
                      wraplength=260).grid(row=r, column=3, sticky="w", padx=6)

    def generate(self):
        if not self.current_type or not self.fields:
            messagebox.showinfo("Champs", "Extrayez d'abord les champs (étape 2).")
            return
        self._gather_settings()
        config.save_settings(self.settings)
        for key, f in self.fields.items():
            f.fr = self.field_vars[key].get().strip()
        try:
            ctx = pipeline.build_context(self.fields, self.settings, doctype=self.doctypes[self.current_type])
            out = pipeline.suggest_output_path(self.current_type, ctx)
            pipeline.render(self.current_type, self.doctypes, ctx, out)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Erreur", str(e))
            return
        ph = self.doctypes[self.current_type].get("placeholder", pipeline.PLACEHOLDER)
        missing = [v for v in ctx.values() if v == ph]
        self.status.set(f"Créé : {out}")
        note = f"\n\n{len(missing)} champ(s) marqué(s) {ph} à compléter dans Word." if missing else ""
        if messagebox.askyesno("Traduction créée", f"{out}{note}\n\nOuvrir le fichier maintenant ?"):
            self._open(out)

    @staticmethod
    def _open(path):
        if sys.platform.startswith("win"):
            os.startfile(path)                      # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])


if __name__ == "__main__":
    App().mainloop()
