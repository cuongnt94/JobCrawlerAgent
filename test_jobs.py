"""Run: python test_jobs.py (or pytest)."""
from jobs import add_job, connect, load_config, match_company, title_level

CFG = load_config()


def test_title_level():
    level = CFG["level"]
    cases = {
        "Senior Software Engineer, Payments": "senior",
        "Sr. Software Engineer": "senior",
        "SDE III, Alexa": "senior",
        "Software Engineer II": "unknown",
        "Software Engineer, Backend (L5)": "unknown",
        "Senior Staff Software Engineer": "reject",
        "Senior Engineering Manager": "reject",
        "Software Engineer Intern": "reject",
        "Senior Product Designer": "reject",
    }
    for title, want in cases.items():
        assert title_level(title, level) == want, title


def test_match_company():
    companies = CFG["companies"]
    assert match_company("Amazon Web Services (AWS)", companies) == "Amazon"
    assert match_company("Uber Freight", companies) == "Uber"
    assert match_company("linkedin", companies) == "LinkedIn"
    assert match_company("Tuberville Software", companies) is None
    assert match_company(None, companies) is None


def test_add_job_once_per_url():
    db = connect(":memory:")
    job = dict(url="https://x/1", site="indeed", title="t", company="c",
               location="l", description="d", date_posted="2026-12-12")
    assert add_job(db, job) is True
    assert add_job(db, job) is False
    assert db.execute("SELECT status FROM jobs").fetchone()["status"] == "new"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
