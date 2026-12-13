"""Run: python test_jobs.py (or pytest)."""
from jobs import load_config, match_company, title_level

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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
