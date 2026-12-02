"""Loading / saving of config files (document types, glossary, settings)."""
import json

from . import paths
from .glossary import Glossary

DEFAULT_SETTINGS = {
    "traducteur_nom": "",
    "traducteur_numero": "",
    "traducteur_ville": "",
    "langs": "ara+fra",
    "stamp_mode": "remove_color",
    "dpi": 300,
    "psm": 6,
    "use_text_layer": True,
}


def _read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_doctypes() -> dict:
    return _read_json(paths.CONFIG_DIR / "doctypes.json")


def load_glossary(target: str = "fr") -> Glossary:
    """target = language of the translation: 'fr' -> glossary.json, 'en' -> glossary_en.json"""
    name = "glossary.json" if target == "fr" else f"glossary_{target}.json"
    return Glossary(_read_json(paths.CONFIG_DIR / name))


def glossary_for(doctype: dict) -> Glossary:
    return load_glossary(doctype.get("target_lang", "fr"))


def load_settings() -> dict:
    settings = dict(DEFAULT_SETTINGS)
    path = paths.DATA_DIR / "settings.json"
    if path.exists():
        try:
            settings.update(_read_json(path))
        except (OSError, ValueError):
            pass
    return settings


def save_settings(settings: dict) -> None:
    paths.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(paths.DATA_DIR / "settings.json", "w", encoding="utf-8") as fh:
        json.dump(settings, fh, ensure_ascii=False, indent=2)
