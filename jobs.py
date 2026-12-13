"""Config and title filters. Standard library only."""
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent


def load_config(path=ROOT / "config.toml"):
    with open(path, "rb") as f:
        return tomllib.load(f)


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
