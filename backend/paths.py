"""Project paths, resolved from this file's location (never from the current working directory).

CASABOURSE_DB may point the application at another SQLite file (used by tests and tools).
"""
from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
ROOT = BACKEND_DIR.parent

CSV_PATH = ROOT / "data" / "stocks.csv"
CALENDAR_PATH = ROOT / "data" / "calendar" / "casablanca_exchange_holidays.json"
STATIC_API_DIR = ROOT / "data" / "api" / "v1"
DEFAULT_DB_PATH = BACKEND_DIR / "casabourse.db"
BACKUP_DIR = BACKEND_DIR / "backups"


def db_path() -> Path:
    """The application database: $CASABOURSE_DB if set, else backend/casabourse.db."""
    override = os.environ.get("CASABOURSE_DB")
    return Path(override).resolve() if override else DEFAULT_DB_PATH
