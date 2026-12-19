# Egyptian Tech Job Market Intelligence

**What does the Egyptian tech job market actually ask for?**

This repository answers that question from **480 real job postings** - collected from Egyptian
job boards and remote-first boards that hire from Egypt - and every number in it comes from a
SQL query you can re-run yourself. No hand-edited notebook cells, no invented figures.

![The most requested skills](results/charts/01_top_skills.png)

## What the data says

- **Python is the most requested skill**, named in **206 postings (42.9%)**. Next: AWS (163),
  CI/CD (158), SQL (138), Machine Learning (115). It is a stack, not one language.
- **Most Egyptian postings hide the salary.** Only **22 of 292 Egyptian listings (7.5%)** state
  one, against **102 of 152 remote listings (67%)**. So the salary tables here are a
  *remote-market* signal, not Egyptian pay - and the report says so instead of pretending otherwise.
- **LLM / GenAI terms appear in 38% of the most recent month's postings**, but they sit alongside
  the classic stack rather than replacing it. The most common pairs are AWS+Python, ML+Python
  and LLM+Python.
- **Software engineering dominates the sample** (211 postings, 44%); ML/AI is 9.4% of postings
  but asks for the most skills per ad (12 on average).

Read the full findings, with the tables behind each claim and the limits of the sample, in
[**REPORT.md**](REPORT.md).

- **Dataset:** 480 technical postings (305 Egypt-based, 175 remote roles open to Egypt),
  3,850 posting-skill pairs, 170 companies.
- **Dashboard:** `streamlit run dashboard/app.py` (reads the saved database, never scrapes).

## Quick start

```bash
python3 -m pip install -r requirements.txt
./run_all.sh              # rebuild everything from the cached raw responses (works offline)
./run_all.sh --refresh    # re-collect from the sources first (~1.2s per request, polite)
streamlit run dashboard/app.py
python3 -m pytest -q      # 19 tests over the cleaning rules
```

`run_all.sh` rebuilds `db/jobs.sqlite`, `results/*.csv`, `results/charts/*.png` and
`REPORT.md` from `data/raw/`. That is the reproducibility claim: delete every generated
file, run the script, get the same numbers.

## Layout

```
config/search_terms.json      what we search for (queries, cities, boards)
src/egypt_jobs/
  config.py                   paths, politeness settings, blocked-source notes
  fetcher.py                  cached, robots-respecting HTTP (rate limit + manifest)
  collect.py                  stage 1 orchestration + FX table
  sources/talent_eg.py        Egypt aggregator scraper (HTML)
  sources/remote_boards.py    six remote boards (JSON/RSS)
  sources/hn_hiring.py        HN "Who is hiring" comments mentioning Egypt
  skills.py                   controlled skill vocabulary (regex, word-boundary)
  roles.py                    title -> role family + seniority
  locations.py                city / governorate / remote normalisation
  salary.py                   salary parsing + FX conversion to USD/year
  normalize.py                stage 2: cleaning, dedup, tidy CSV + schema.md
  db.py                       stage 3: SQLite schema + load
  analyze.py                  stage 4: runs queries/*.sql -> results/*.csv
  charts.py                   stage 5: 8 PNGs
  report.py                   stage 6: generates REPORT.md from the results
  cli.py                      `python -m egypt_jobs.cli <stage>`
queries/                      14 SQL files, each answering one question
tests/                        19 tests for skills, roles, salary, locations
dashboard/app.py              Streamlit dashboard over db/jobs.sqlite
data/raw/                     cached raw responses + MANIFEST.jsonl + collection_summary.json
data/processed/               postings.csv, skills.csv, schema.md, cleaning_report.json
db/jobs.sqlite                the queryable database
results/                      one CSV per query + findings.json + charts/
```

## How collection stays honest

**Politeness.** One request at a time, at least 1.2s apart per host, with an honest
User-Agent (`EgyptTechJobsBot/1.0` plus a contact URL). `fetcher.py` also reads each
host's `robots.txt` with `urllib.robotparser` before the first request and skips
disallowed URLs instead of working around them.

**Caching.** Every response is written to `data/raw/<source>/` (HTML/XML gzipped) with a
row in `data/raw/MANIFEST.jsonl` recording URL, status, timestamp, byte size and SHA-256.
A second run replays the cache, so the analysis can be reproduced with the network off.

**Nothing is bypassed.** These sources were tried and refused us; they are recorded in
`config.py` and in `data/raw/collection_summary.json`, and the README says so:

| Source | What happened | Action |
| --- | --- | --- |
| wuzzuf.net | HTTP 403 (Cloudflare) on every search page; robots.txt carries AI-use restrictions | dropped |
| bayt.com | HTTP 403 on Egypt listings | dropped |
| eg.indeed.com | HTTP 403 bot wall | dropped |
| linkedin.com | robots.txt disallows `/jobs-guest/` and `/jobs/view/` | dropped |
| glassdoor.com | HTTP 403 | dropped |
| gulftalent.com | HTTP 403 | dropped |
| jobzella.com | client-side rendered; no postings in server HTML, no public feed | dropped |

## Data provenance and licences

The MIT licence in this repository covers **the code**. The postings themselves belong to
the sites that published them and are cached only so the pipeline can be reproduced
offline; do not republish them as a dataset.

| Source | What we take | Terms / licence | Attribution |
| --- | --- | --- | --- |
| talent.com (`eg.talent.com`) | Egypt job search results and posting pages | Public pages; `robots.txt` allows `/jobs` and `/view`; personal/non-commercial research use. Posting text remains the employer's. | Link back to each posting URL (stored in `postings.url`) |
| Remotive (`remotive.com/api`) | Remote job feed (JSON) | Free public API; jobs remain the employers' content | Remotive as the source |
| Remote OK (`remoteok.com/api`) | Remote job feed (JSON) | API terms require a follow link back to the Remote OK listing | Remote OK, linked from each `url` |
| Himalayas (`himalayas.app/jobs/api`) | Remote job feed (JSON, cursor-paginated) | Public API | Himalayas as the source |
| Jobicy (`jobicy.com/api/v2`) | Remote job feed (JSON) | Public API | Jobicy as the source |
| Working Nomads (`workingnomads.com/api`) | Remote job feed (JSON) | Public API | Working Nomads as the source |
| We Work Remotely (RSS) | Remote programming/DevOps feeds | Public RSS | We Work Remotely as the source |
| Hacker News (Algolia API) | "Who is hiring" comments that mention Egypt | HN content is user-submitted; Algolia search API is public | Link to the comment (`postings.url`) |
| open.er-api.com | USD FX rates for salary conversion | Free public endpoint | Rate snapshot stored in `data/raw/fx/rates.json` |

If you publish this repository, keep the attribution table and the blocked-source list -
they are the difference between a scraper and a documented data pipeline.

## Cleaning rules (and why they exist)

1. **Tech only.** Titles are classified into 11 role families. Titles that are clearly
   non-technical (finance, sales, civil engineering, HR, transcription...) are dropped, and
   so are titles that match no tech family - 310 rows in total. A generic "Specialist"
   title is not evidence about the tech market.
2. **Deduplicate.** Exact `source_job_id` duplicates are removed, then the same
   company + title + city appearing on two boards collapses to the row with the richest
   description.
3. **Skills from a closed vocabulary.** 108 terms with explicit regex patterns
   (`skills.py`), so "SQL" does not match inside "MySQL" and "Java" does not match inside
   "JavaScript". A posting either mentions a skill or it does not; no sentiment, no LLM.
4. **Salaries parsed, never invented.** Only amounts the posting states are used, from a
   structured field first and a labelled sentence second (`salary_source` records which).
   Currency conversion uses the cached FX table and is flagged as an approximation.
5. **Locations normalised, not guessed.** Unknown locations stay `Unknown` and the report
   states how many.

## What the pipeline produces

| Output | Where |
| --- | --- |
| Queryable database | `db/jobs.sqlite` (postings, skills, companies, runs) |
| Tidy data + schema | `data/processed/postings.csv`, `skills.csv`, `schema.md` |
| Query results | `results/01_*.csv` ... `results/14_*.csv` |
| Headline numbers | `results/findings.json` |
| Charts | `results/charts/01_*.png` ... `08_*.png` |
| Findings report | `REPORT.md` (generated, not hand-written) |
| Dashboard | `dashboard/app.py` |

## Limitations

Sample bias (only boards we could read), missing salaries (only 28.5% of postings state
one, and mostly remote ones), a short and uneven publication window, regex-based skill
extraction, and duplicate risk across boards. All of this is discussed in
[REPORT.md](REPORT.md) section 4 - a data project that hides its limits is a sales pitch.
