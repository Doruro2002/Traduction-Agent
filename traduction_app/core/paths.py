"""Locations of the app folders.

Works both when running from source and from the PyInstaller .exe: config/ and
templates/ live NEXT TO the program so the client can edit them.
"""
import sys
from pathlib import Path


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _writable(folder: Path) -> bool:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".write_test"
        probe.write_text("x")
        probe.unlink()
        return True
    except OSError:
        return False


APP_DIR = app_dir()
CONFIG_DIR = APP_DIR / "config"
TEMPLATES_DIR = APP_DIR / "templates"

# Settings + generated files go next to the app, or in Documents if the app
# sits in a read-only place (e.g. C:\Program Files).
DATA_DIR = APP_DIR if _writable(APP_DIR) else Path.home() / "Documents" / "TraductionApp"
OUTPUT_DIR = DATA_DIR / "sorties"
