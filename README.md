# Job crawler

A personal service. Once a day it searches job sites for senior software engineer jobs at the
companies in `config.toml`, writes a tailored CV for each new match, and emails a summary.
A Streamlit dashboard shows the jobs, your application progress, and the health of the daily run.

```
cron (daily) -> crawler.py -> JobSpy search (Indeed, LinkedIn)
                                 -> company and level filter (title rules, then Claude Haiku)
                                 -> SQLite (data/jobs.db)
                                 -> tailored CV per new match (Claude Sonnet) -> output/cv/*.pdf
                                 -> email summary
dashboard.py (Streamlit) reads and updates data/jobs.db
```

| File | Purpose |
|---|---|
| `config.toml` | Companies, locations, title rules, models, cost guard |
| `jobs.py` | Config, database and title filters |
| `crawler.py` | The daily run |
| `dashboard.py` | The dashboard |
| `cv.md` | Your master CV in Markdown, converted from `Cuong_Lai_Resume.pdf` |

## Setup on the server (Ubuntu, Python 3.11 or later)

```bash
git clone <repo> jobcrawler && cd jobcrawler
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env    # then fill in the values
```

Run once by hand:

```bash
set -a && . ./.env && set +a && .venv/bin/python crawler.py
```

## Daily run (cron)

`crontab -e`, then add this line. It runs at 14:00 UTC (06:00 Pacific).

```
0 14 * * * cd $HOME/jobcrawler && set -a && . ./.env && set +a && .venv/bin/python crawler.py >> data/cron.log 2>&1
```

## Dashboard

```bash
.venv/bin/streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501
```

The dashboard listens on localhost only. Do not open port 8501 to the internet.
To reach it from outside, put Cloudflare Tunnel with Cloudflare Access in front of
`http://127.0.0.1:8501`, or use an SSH tunnel: `ssh -L 8501:127.0.0.1:8501 <server>`.

## Tests

```bash
python test_jobs.py
```

## Known limits

- Job sites block datacenter addresses. LinkedIn returns 429 on bursts. Errors show on the dashboard and in the email.
- LinkedIn ignores the remote filter, so the crawler keeps only rows that LinkedIn marks as remote.
- The same job on Indeed and on LinkedIn has two URLs, so it appears twice.
- Tailored CVs use only facts from `cv.md`. Read each CV before you send it.
