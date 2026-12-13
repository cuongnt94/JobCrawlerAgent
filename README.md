# Job crawler

A personal service that runs on GitHub Actions. Once a day it searches job sites for senior
software engineer jobs at the companies in `config.toml`. For each new match it writes a
tailored CV and opens a GitHub issue. The issues are the dashboard.

```
GitHub Actions (daily) -> crawler.py -> JobSpy search (Indeed, LinkedIn)
                                          -> company and level filter (title rules, then Claude Haiku)
                                          -> tailored CV (Claude Sonnet) -> output/cv/*.pdf
                                          -> one GitHub issue per new match
                                          -> data/seen.txt (job URLs already decided)
```

| File | Purpose |
|---|---|
| `config.toml` | Companies, locations, title rules, models, cost guard |
| `cv.md` | Your master CV in Markdown, converted from `Cuong_Lai_Resume.pdf` |
| `jobs.py` | Config and title filters |
| `crawler.py` | The daily run |
| `.github/workflows/daily.yml` | The schedule |

## Setup (once)

1. Create an API key in the Claude Console (`platform.claude.com`).
2. In the repository, open Settings, Secrets and variables, Actions.
3. Add a repository secret named `ANTHROPIC_API_KEY` with the key as the value.
4. Open the Actions tab, select "Daily job search", and click "Run workflow" for a first run.

## Daily use

| Need | Where |
|---|---|
| New jobs | Issues tab. GitHub emails you for each issue, because it is assigned to you. |
| Tailored CV | The "Tailored CV" link in the issue |
| Application progress | Add a label: `applied`, `interview`, `offer`, `rejected`. Close the issue when it is done. |
| Run health | Actions tab. Each run has a summary with counts and errors. |
| Add a company | Add one line to `companies` in `config.toml` |

GitHub emails you when a run fails. A run fails when the job sites return nothing and report errors.

## Dashboard page

`dashboard.py` builds one HTML table from the issues. The `Dashboard` workflow uploads it to the
Cloudflare Worker `lively-breeze-4096` after each daily search and after each label change.
Cloudflare Access locks the page. The workflow needs the secrets `CLOUDFLARE_API_TOKEN`
(expires after 1 year) and `CLOUDFLARE_ACCOUNT_ID`.

## Tests

```bash
python test_jobs.py
```

## Known limits

- Job sites block datacenter addresses, and GitHub runners use them. LinkedIn returns 429 on bursts.
- LinkedIn ignores the remote filter, so the crawler keeps only rows that LinkedIn marks as remote.
- The same job on Indeed and on LinkedIn has two URLs, so it gets two issues.
- Tailored CVs use only facts from `cv.md`. Read each CV before you send it.
- GitHub can start a scheduled run late.
