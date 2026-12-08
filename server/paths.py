"""
Where saved games live. Every part of the app (server, start screen, Saves page) asks here,
so they always agree.

- Running from source:  <project>/data            (unchanged)
- Built .exe:           Documents/Euchre Tournament/Saves
  A one-file .exe unpacks itself into a temporary folder that Windows deletes when the
  app closes, so saves must never go next to the code there.
- EUCHRE_DATA_DIR (environment variable) overrides both.
"""
import glob
import logging
import os
import shutil
import sys

FROZEN = bool(getattr(sys, "frozen", False))
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _documents_folder() -> str:
    """The user's real Documents folder (follows OneDrive redirection on Windows)."""
    if sys.platform == "win32":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            # CSIDL_PERSONAL = 5 (Documents), SHGFP_TYPE_CURRENT = 0
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                return buf.value
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), "Documents")


def _choose_data_dir() -> str:
    override = os.environ.get("EUCHRE_DATA_DIR")
    if override:
        return os.path.abspath(override)
    if FROZEN:
        return os.path.join(_documents_folder(), "Euchre Tournament", "Saves")
    return os.path.join(PROJECT_ROOT, "data")


DATA_DIR = _choose_data_dir()
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
os.makedirs(DATA_DIR, exist_ok=True)


def _bring_over_old_saves():
    """Older .exe builds wrote their (round 0) save files to a data folder next to the .exe.
    Copy any that aren't here yet. Copies only: nothing is moved, overwritten or deleted."""
    if not FROZEN:
        return
    old_dirs = {os.path.join(os.path.dirname(sys.executable), "data"), os.path.abspath("data")}
    for old in old_dirs:
        if os.path.normcase(old) == os.path.normcase(DATA_DIR) or not os.path.isdir(old):
            continue
        for src in glob.glob(os.path.join(old, "*.json")):
            dst = os.path.join(DATA_DIR, os.path.basename(src))
            if os.path.basename(src).lower() != "state.json" and not os.path.exists(dst):
                try:
                    shutil.copy2(src, dst)
                    logging.info("Copied old save %s -> %s", src, dst)
                except Exception:
                    logging.exception("Couldn't copy old save %s", src)


_bring_over_old_saves()
