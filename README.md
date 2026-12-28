# Tiptoe: Mini Clinical Data Platform

Turns four raw clinical CSVs into a de-identified database that only answers
with patient counts, with a local dashboard on top.

**Research answer: 66 patients** aged 18 or over when they started metformin,
with type 2 diabetes, had at least one HbA1c above 5.7% on a later day.

![The dashboard's answer tab](docs/dashboard.png)

| Deliverable | Where |
|---|---|
| Demo video (2 min 21 s, captions) | [docs/demo.mp4](docs/demo.mp4) |
| One-page proposal | [docs/proposal.pdf](docs/proposal.pdf) |
| Design, limits, what was left out | [docs/DESIGN.md](docs/DESIGN.md) |
| AI log | [docs/AI_LOG.md](docs/AI_LOG.md) |

## Setup (Python 3.11 or newer)

macOS / Linux:

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt

Windows (PowerShell): `python -m venv .venv`, then `.venv\Scripts\Activate.ps1`,
then the same `pip` line.

## Run

One command runs the whole pipeline on any folder with the same layout and
prints the research answer:

    python run.py --data path/to/coherent-clinical-data-csv

Same pipeline, then the dashboard in your browser (Ctrl+C stops it):

    python dashboard.py --data path/to/coherent-clinical-data-csv
    python dashboard.py                  # reuse output/ without reloading

The dashboard listens on 127.0.0.1 only (`--port` if 8000 is taken).

## What happens to the data

**1. Ingestion.** Every removed row is written to `output/rejections.csv` with
file, row number and reason. Rows read must equal rows kept plus removed, or the
run stops.

| File | Read | Kept | Removed |
|---|---:|---:|---:|
| patients | 3,539 | 3,539 | 0 |
| conditions | 35,874 | 35,874 | 0 |
| medications | 371,210 | 371,210 | 0 |
| observations | 1,480,409 | 1,479,160 | 1,249 |

**2. Normalisation.** Dates become `YYYY-MM-DD` as written, drugs become generic
ingredient names, and each numeric lab test has one unit.

| Rule | File | Rows |
|---|---|---:|
| Identical row removed | observations | 1,249 |
| Blank STOP kept as ongoing | conditions | 22,007 |
| Blank STOP kept as ongoing | medications | 11,819 |
| Drug description reduced to generic ingredients | medications | 371,210 |
| Timestamp cut to the date as written | medications | 371,210 |
| Timestamp cut to the date as written | observations | 1,479,160 |
| Unit label converted to one unit per test | observations | 14,670 |
| Wrong unit label fixed (g/L holding g/dL numbers) | observations | 12,773 |
| STOP before START cleared, row kept | medications | 70 |
| Same patient, day and drug, other fields differ, kept | medications | 17,005 |
| Same test and time, other fields differ, kept | observations | 15,820 |
| Dated after death, kept | medications | 141 |
| Dated after death, kept | observations | 2,081 |
| Rare free text withheld (images, waveforms) | observations | 2,233 |

Every event must belong to a known patient, or it is rejected.

**3. Privacy.** Names, addresses and ID numbers, including patient IDs, become
stable keyed-hash IDs. Each patient's dates move by one offset, and the answer
does not change. The run publishes nothing if an original identifier is found in
the output.

**4. Query API.** Counts by diagnosis, drug or lab value, never records. A count
is refused if it is under 10, leaves out 1 to 9 patients, or differs by 1 to 9
from the same query without its diagnosis, drug or lab filter.

**Several queries that together reveal one person** are not blocked: the
research question with HbA1c above 5.7 and above 5.8 differs by one patient. The
fix is to log each researcher's queries, compare patient sets and refuse
differences of 1 to 9, adding calibrated noise if researchers may collude.

## Break it

`python demo.py`, or the dashboard's "Break it" tab, runs these on made-up data:

| Bad input | Response |
|---|---|
| HbA1c 48 mmol/mol | converted to 6.5 % and kept |
| HbA1c 7.0 mg/dL | rejected: `unknown_unit` |
| HbA1c 53 % | rejected: `implausible_value` |
| HbA1c dated 2019-02-30 | rejected: `impossible_date` |
| Result for an unknown patient | rejected: `unknown_patient` |
| Line with two extra columns | rejected: `malformed_line` |
| Query aimed at one patient | refused |
| Query for everyone but one | refused |
| Patient's name inside a drug description | nothing is published |

## Own feature

`output/sensitivity.txt` asks the research question again with one rule changed
at a time. Counting a same-day HbA1c, or 5.7 itself, changes the answer.
Converting times to IST, or dropping the age or diabetes rule, does not. The
idea came from the brief's advice to look closely: a cleaning choice only
matters if it moves the answer.

## Check it

    python -m pytest                        # 34 tests, including bad inputs
    python scripts/crosscheck.py DATA       # second, independent calculation
    python run.py --data DATA --no-date-shift

## Query API

The dashboard serves it. Interactive docs are at `/docs` (that page loads its
styling from the internet). Example body for `POST /count`:

    {"diagnosis": "44054006", "drug": "metformin", "lab": "4548-4",
     "op": ">", "value": 5.7, "after_first_drug": true, "min_age_at_first_drug": 18}

A new question is a new set of these fields (`clinic/query.py`, `Cohort`).

## Layout

    run.py                one command: runs every stage in order
    dashboard.py          runs the pipeline, then serves the dashboard
    demo.py               the bad inputs in the terminal
    clinic/config.py      file layout, codes, unit rules, thresholds
    clinic/ingest.py      CSV -> raw text tables (in memory)
    clinic/drugs.py       description -> generic ingredient names
    clinic/normalize.py   cleaning rules and rejection reasons
    clinic/privacy.py     made-up IDs, date shift, leak scan, output files
    clinic/query.py       safe counts
    clinic/report.py      how fragile is the answer?
    clinic/api.py         HTTP layer
    clinic/web/           the dashboard page (no external resources)
    clinic/badinputs.py   bad-input cases shared by demo, dashboard and tests
    clinic/sample_data.py made-up test data

Data source: Coherent Data Set, MITRE, CC BY 4.0. The data is not included.
