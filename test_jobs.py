"""Run: python test_jobs.py (or pytest)."""
from dashboard import parse, render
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


def test_dashboard():
    issue = {"number": 7, "url": "https://github.com/o/r/issues/7", "state": "OPEN", "title": "Uber: Sr <b>SWE</b>",
             "labels": [{"name": "applied"}, {"name": "interview"}],
             "body": "https://x.test/job\n\n- Location: SF\n- Site: indeed\n- Posted: 2026-12-11\n"
                     "- Tailored CV: none (the job has no description)\n\n<details>- Site: fake</details>"}
    row = parse(issue)
    assert (row["company"], row["status"], row["site"], row["job"]) == ("Uber", "interview", "indeed", "https://x.test/job")
    page = render([row], None)
    assert "Sr &lt;b&gt;SWE&lt;/b&gt;" in page and ">CV</a>" not in page
    assert parse({**issue, "labels": [], "state": "CLOSED"})["status"] == "closed"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
