"""Runtime configuration. Everything comes from environment variables."""
import os
from pathlib import Path

VERSION = "1.13.2"
ROOT = Path(__file__).resolve().parent.parent


def _flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    return default if not raw else raw in {"1", "true", "yes", "on"}


DATA_DIR = Path(os.environ.get("DATA_DIR") or ROOT / "data")
DB_PATH = DATA_DIR / "shelf.db"
COVERS_DIR = DATA_DIR / "covers"
BACKUPS_DIR = DATA_DIR / "backups"
WEB_DIR = Path(os.environ.get("WEB_DIR") or ROOT / "web" / "dist")

DEFAULT_REGION = (os.environ.get("DEFAULT_REGION") or "PL").strip().upper()
DEFAULT_CURRENCY = (os.environ.get("DEFAULT_CURRENCY") or "").strip().upper()  # empty = the region's own
DESKTOP = _flag("SHELF_DESKTOP")  # running as a Windows app: this computer only, with a Quit button
APP_PASSWORD = os.environ.get("APP_PASSWORD") or ""
SESSION_DAYS = int(os.environ.get("SESSION_DAYS") or 30)
SEED_SAMPLE_DATA = _flag("SEED_SAMPLE_DATA")
BACKUP_KEEP = int(os.environ.get("BACKUP_KEEP") or 7)
GOOGLE_BOOKS_API_KEY = os.environ.get("GOOGLE_BOOKS_API_KEY") or ""
GOOGLE_KEY_FROM_ENV = bool(GOOGLE_BOOKS_API_KEY)


def load_saved_key() -> None:
    """A key typed in Settings lives in its own file, so exports never contain it."""
    global GOOGLE_BOOKS_API_KEY
    path = DATA_DIR / "google-books.key"
    if not GOOGLE_KEY_FROM_ENV:
        GOOGLE_BOOKS_API_KEY = path.read_text("utf-8").strip() if path.exists() else ""


def save_key(key: str) -> None:
    path = DATA_DIR / "google-books.key"
    path.unlink(missing_ok=True)
    if key:
        path.touch(mode=0o600)
        path.write_text(key, "utf-8")
    load_saved_key()

MAX_COVER_BYTES = 8 * 1024 * 1024
MAX_IMPORT_BYTES = 25 * 1024 * 1024
