"""Daily run: search jobs, filter, store, tailor a CV per new match, email a summary."""
import hashlib
import os
import re
import smtplib
import time
import traceback
from email.message import EmailMessage

import anthropic
from jobspy import scrape_jobs
from markdown_pdf import MarkdownPdf, Section
from pydantic import BaseModel

from jobs import ROOT, add_job, connect, load_config, match_company, title_level

CV_FILE = ROOT / "cv.md"
CV_DIR = ROOT / "output" / "cv"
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


def send_email(subject, body):
    user, password = os.environ.get("GMAIL_USER"), os.environ.get("GMAIL_APP_PASSWORD")
    if not (user and password):
        print("Email is not configured (GMAIL_USER, GMAIL_APP_PASSWORD); no email sent.")
        return
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, user, os.environ.get("EMAIL_TO") or user
    msg.set_content(body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)


def run(db, cfg, client):
    """Return (found, new_jobs, cv_count, errors)."""
    rows, errors = search(cfg)
    new_jobs = []
    for job in {r["url"]: r for r in rows}.values():
        if not match_company(job["company"], cfg["companies"]):
            continue
        level = title_level(job["title"], cfg["level"])
        if level == "reject" or db.execute("SELECT 1 FROM jobs WHERE url = ?", (job["url"],)).fetchone():
            continue
        status = "new"
        # A job with no description cannot be judged, so you decide on the dashboard.
        if level == "unknown" and job["description"]:
            try:
                status = "new" if is_senior(client, cfg["models"]["level"], job) else "filtered"
            except Exception as e:
                errors.append(f"level check {job['url']}: {e!r}")
                continue  # not stored, so the next run tries again
        if add_job(db, job, status) and status == "new":
            new_jobs.append(job)

    cvs = 0
    if CV_FILE.exists():
        cv = CV_FILE.read_text()
        todo = db.execute(
            "SELECT * FROM jobs WHERE status = 'new' AND cv_path IS NULL AND description != ''"
            " ORDER BY found_at LIMIT ?", (cfg["cv"]["max_per_run"],)).fetchall()
        for job in todo:
            try:
                path = save_cv(job, tailor(client, cfg["models"]["cv"], cv, job))
            except Exception as e:
                errors.append(f"CV {job['url']}: {e!r}")
                continue
            db.execute("UPDATE jobs SET cv_path = ? WHERE url = ?", (path, job["url"]))
            db.commit()
            cvs += 1
    else:
        errors.append(f"{CV_FILE.name} is missing; no CV was tailored.")
    return len(rows), new_jobs, cvs, errors


def main():
    cfg, db = load_config(), connect()
    run_id = db.execute("INSERT INTO runs DEFAULT VALUES").lastrowid
    db.commit()
    found, new_jobs, cvs, errors = 0, [], 0, []
    try:
        found, new_jobs, cvs, errors = run(db, cfg, anthropic.Anthropic())
    except Exception:
        errors.append(traceback.format_exc())
        raise
    finally:
        db.execute(
            "UPDATE runs SET finished_at = CURRENT_TIMESTAMP, found = ?, new = ?, cvs = ?, errors = ? WHERE id = ?",
            (found, len(new_jobs), cvs, "\n".join(errors), run_id))
        db.commit()
        print(f"found={found} new={len(new_jobs)} cvs={cvs} errors={len(errors)}")
        if new_jobs or errors:
            lines = [f"{j['title']} | {j['company']} | {j['location']}\n{j['url']}\n" for j in new_jobs]
            if errors:
                lines += ["Errors:"] + errors
            send_email(f"Job crawler: {len(new_jobs)} new, {len(errors)} errors", "\n".join(lines))


if __name__ == "__main__":
    main()
