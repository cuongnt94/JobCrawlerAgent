"""Build dashboard/index.html from the GitHub issues. Run: python dashboard.py (needs gh)."""
import json
import re
import subprocess
from collections import Counter
from datetime import datetime, timezone
from html import escape

from jobs import ROOT

STATUSES = ["offer", "interview", "applied", "rejected"]  # first match wins
CSS = """
body{font:14px system-ui,sans-serif;margin:2rem;color:#222}
table{border-collapse:collapse;width:100%}
th,td{text-align:left;padding:.4rem .6rem;border-bottom:1px solid #ddd}
.s{padding:.1rem .5rem;border-radius:1rem;background:#eee}
.offer{background:#c8f7c5}.interview{background:#cfe2ff}.applied{background:#fff3bf}.rejected,.closed{background:#f8d7da}
"""


def gh(*args):
    return json.loads(subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout)


def parse(issue):
    """Turn one issue into a table row. crawler.create_issue writes the body format."""
    body = issue["body"]
    field = lambda key: (re.search(rf"^- {key}: (.*)$", body, re.M) or ["", ""])[1].strip()
    labels = {label["name"] for label in issue["labels"]}
    status = next((s for s in STATUSES if s in labels), "closed" if issue["state"] == "CLOSED" else "new")
    company, _, title = issue["title"].partition(": ")
    return {"number": issue["number"], "issue": issue["url"], "company": company, "title": title,
            "status": status, "job": body.split("\n", 1)[0].strip(), "location": field("Location"),
            "site": field("Site"), "posted": field("Posted"), "cv": field("Tailored CV")}


def link(url, text):
    return f'<a href="{escape(url)}">{escape(text)}</a>' if url.startswith("https://") else ""


def render(rows, run):
    counts = Counter(r["status"] for r in rows)
    summary = " · ".join(f"{counts[s]} {s}" for s in ["new", *STATUSES, "closed"] if counts[s])
    health = f'Last search: {link(run["url"], run["conclusion"] or run["status"])} at {escape(run["createdAt"])}' if run else ""
    trs = "".join(
        f'<tr><td>{link(r["issue"], "#" + str(r["number"]))}</td><td>{escape(r["company"])}</td>'
        f'<td>{link(r["job"], r["title"]) or escape(r["title"])}</td><td>{escape(r["location"])}</td>'
        f'<td>{escape(r["site"])}</td><td>{escape(r["posted"])}</td>'
        f'<td><span class="s {r["status"]}">{r["status"]}</span></td><td>{link(r["cv"], "CV")}</td></tr>'
        for r in rows)
    return (f'<!DOCTYPE html><meta charset="utf-8"><title>Job dashboard</title><style>{CSS}</style>'
            f"<h1>Job dashboard</h1><p>{len(rows)} jobs: {summary}</p><p>{health}</p>"
            f"<p>Page built {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. Set a status with a label on the issue.</p>"
            "<table><tr><th>Issue<th>Company<th>Title<th>Location<th>Site<th>Posted<th>Status<th>CV</tr>"
            f"{trs}</table>")


def main():
    issues = gh("issue", "list", "--state", "all", "--limit", "1000", "--json", "number,title,labels,state,body,url")
    runs = gh("run", "list", "--workflow", "daily.yml", "--limit", "1", "--json", "status,conclusion,createdAt,url")
    out = ROOT / "dashboard" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(render([parse(i) for i in issues], runs[0] if runs else None))
    print(f"Wrote {out} with {len(issues)} jobs")


if __name__ == "__main__":
    main()
