"""Config, database and title filters. Standard library only."""
import re
import sqlite3
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent
# "filtered" = the level model said the job is not senior. It is kept so the model is not asked twice.
STATUSES = ["new", "applied", "interview", "offer", "rejected", "skipped", "filtered"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  url TEXT PRIMARY KEY,
  site TEXT, title TEXT, company TEXT, location TEXT, description TEXT, date_posted TEXT,
  found_at TEXT DEFAULT CURRENT_TIMESTAMP,
  status TEXT DEFAULT 'new',
  cv_path TEXT,
  notes TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY,
  started_at TEXT DEFAULT CURRENT_TIMESTAMP,
  finished_at TEXT,
  found INTEGER DEFAULT 0, new INTEGER DEFAULT 0, cvs INTEGER DEFAULT 0,
  errors TEXT DEFAULT ''
);
"""


def load_config(path=ROOT / "config.toml"):
    with open(path, "rb") as f:
        return tomllib.load(f)


def connect(path=ROOT / "data" / "jobs.db"):
    if str(path) != ":memory:":
        Path(path).parent.mkdir(exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


def _has(words, text):
    return re.search(rf"\b({words})\b", text, re.I) is not None


def title_level(title, level):
    """Return "senior", "reject", or "unknown" (the level model must read the description)."""
    if not _has(level["role"], title) or _has(level["reject"], title):
        return "reject"
    return "senior" if _has(level["senior"], title) else "unknown"


def match_company(company, companies):
    """Return the configured company name that appears as whole words in `company`, or None."""
    return next((c for c in companies if _has(re.escape(c), company or "")), None)


def add_job(db, job, status="new"):
    """Insert a job once per URL. Return True when the job is new."""
    cur = db.execute(
        "INSERT OR IGNORE INTO jobs (url, site, title, company, location, description, date_posted, status)"
        " VALUES (:url, :site, :title, :company, :location, :description, :date_posted, :status)",
        {**job, "status": status},
    )
    db.commit()
    return cur.rowcount == 1
