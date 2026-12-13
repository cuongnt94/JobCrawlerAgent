"""Daily run on GitHub Actions: search jobs, filter, tailor a CV and open an issue per new match."""
import hashlib
import os
import re
import subprocess
import sys
import time

import anthropic
from jobspy import scrape_jobs
from markdown_pdf import MarkdownPdf, Section
from pydantic import BaseModel

from jobs import ROOT, load_config, match_company, title_level

CV_FILE = ROOT / "cv.md"
CV_DIR = ROOT / "output" / "cv"
# Every job URL already decided (issue opened, or judged not senior), one per line.
SEEN_FILE = ROOT / "data" / "seen.txt"
CV_CSS = "body {font-family: sans-serif; font-size: 10pt;} h1 {font-size: 18pt;} h2 {font-size: 12pt;}"

CV_SYSTEM = """You tailor a CV to one job description.
Return only the tailored CV in Markdown, with the same sections as the master CV.
Use only facts from the master CV. Do not add employers, titles, dates, skills, numbers or
achievements that the master CV does not state. You may reorder, select, shorten and rephrase
content so that the experience most relevant to the job comes first and uses the job's wording
where the master CV supports it. Keep the CV to the length of the master CV or shorter."""


class Level(BaseModel):
    senior: bool


def search(cfg):
    """Return (rows, errors). One search per company and location, on every configured site."""
    s, rows, errors = cfg["search"], [], []
    for company in cfg["companies"]:
        for loc in cfg["locations"]:
            where = f"{company} / {loc['name']}"
            try:
                df = scrape_jobs(
                    site_name=s["sites"],
                    search_term=f"{s['term']} {company}",
                    location=loc["location"],
                    is_remote=loc["remote"],
                    hours_old=s["hours_old"],
                    results_wanted=s["results_wanted"],
                    fetch_description=True,
                    verbose=0,
                )
            except Exception as e:
                errors.append(f"search {where}: {e!r}")
                continue
            errors += [f"search {where} on {site}: {err}" for site, err in df.attrs.get("errors", {}).items()]
            # Missing values become None, not NaN.
            for r in df.astype(object).where(df.notna(), None).to_dict("records"):
                # LinkedIn ignores the remote filter, so check the row's own flag.
                if loc["remote"] and not r["is_remote"]:
                    continue
                rows.append({
                    "url": r["job_url"],
                    "site": r["site"],
                    "title": r["title"],
                    "company": r["company"] or "",
                    "location": ", ".join(v for v in (r["location"] or {}).values() if isinstance(v, str))
                                or loc["name"],
                    "description": r["description"] or "",
                    "date_posted": str(r["date_posted"] or ""),
                })
            time.sleep(s["pause_seconds"])
    return rows, errors


def is_senior(client, model, job):
    response = client.messages.parse(
        model=model,
        max_tokens=2000,
        messages=[{
            "role": "user",
            "content": "Is this job senior level for a software engineer: about 5 or more years of "
                       "experience, the level of a Senior Software Engineer (for example Google L5, "
                       "Amazon SDE III, Microsoft 63-64)? Answer false for mid level and below, and "
                       "for staff level and above.\n\n"
                       f"Company: {job['company']}\nTitle: {job['title']}\n\n{job['description']}",
        }],
        output_format=Level,
    )
    return response.parsed_output.senior


def tailor(client, model, cv, job):
    response = client.messages.create(
        model=model,
        max_tokens=16000,
        system=CV_SYSTEM,
        messages=[{
            "role": "user",
            "content": f"<master_cv>\n{cv}\n</master_cv>\n\n"
                       f"<job>\nCompany: {job['company']}\nTitle: {job['title']}\n\n{job['description']}\n</job>",
        }],
    )
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"CV not finished: stop_reason={response.stop_reason}")
    return "".join(block.text for block in response.content if block.type == "text")


def save_cv(job, markdown):
    """Write the tailored CV as .md and .pdf. Return the PDF path relative to ROOT."""
    CV_DIR.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", f"{job['company']} {job['title']}".lower()).strip("-")[:60]
    base = CV_DIR / f"{slug}-{hashlib.sha1(job['url'].encode()).hexdigest()[:8]}"
    base.with_suffix(".md").write_text(markdown)
    pdf = MarkdownPdf(toc_level=0)
    pdf.add_section(Section(markdown, toc=False), user_css=CV_CSS)
    pdf.save(str(base.with_suffix(".pdf")))
    return str(base.with_suffix(".pdf").relative_to(ROOT))


def create_issue(job, cv_path):
    """Open one issue for the job, assigned to the repository owner so GitHub emails them."""
    repo = os.environ["GITHUB_REPOSITORY"]
    cv = f"https://github.com/{repo}/blob/main/{cv_path}" if cv_path else "none (the job has no description)"
    body = (f"{job['url']}\n\n"
            f"- Location: {job['location']}\n- Site: {job['site']}\n- Posted: {job['date_posted']}\n"
            f"- Tailored CV: {cv}\n\n"
            f"<details><summary>Job description</summary>\n\n{job['description']}\n\n</details>")
    subprocess.run(
        ["gh", "issue", "create", "--title", f"{job['company']}: {job['title']}",
         "--body", body[:65000], "--assignee", os.environ["GITHUB_REPOSITORY_OWNER"]],
        check=True)


def run(cfg, client):
    """Return (found, new, errors)."""
    rows, errors = search(cfg)
    cv = CV_FILE.read_text()
    seen = set(SEEN_FILE.read_text().split()) if SEEN_FILE.exists() else set()
    new = 0
    try:
        for job in {r["url"]: r for r in rows}.values():
            if new >= cfg["cv"]["max_per_run"]:
                break  # cost guard; the rest are still unseen, so the next run takes them
            if job["url"] in seen or not match_company(job["company"], cfg["companies"]):
                continue
            level = title_level(job["title"], cfg["level"])
            if level == "reject":
                continue
            try:
                # A job with no description cannot be judged or tailored. It still gets an issue.
                if level == "unknown" and job["description"] and not is_senior(client, cfg["models"]["level"], job):
                    seen.add(job["url"])
                    continue
                cv_path = save_cv(job, tailor(client, cfg["models"]["cv"], cv, job)) if job["description"] else None
                create_issue(job, cv_path)
            except Exception as e:
                errors.append(f"{job['url']}: {e!r}")
                continue  # not marked seen, so the next run tries again
            seen.add(job["url"])
            new += 1
    finally:
        SEEN_FILE.parent.mkdir(exist_ok=True)
        SEEN_FILE.write_text("\n".join(sorted(seen)) + "\n")
    return len(rows), new, errors


def main():
    found, new, errors = run(load_config(), anthropic.Anthropic())
    summary = f"Jobs found: {found}. New issues: {new}. Errors: {len(errors)}.\n\n" + "\n".join(f"- {e}" for e in errors)
    print(summary)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(summary + "\n")
    # Fail the run (GitHub emails you) only when the sites returned nothing and reported errors.
    sys.exit(1 if errors and not found else 0)


if __name__ == "__main__":
    main()
