# Tiptoe: Mini Clinical Data Platform

Turns four raw clinical CSVs into a de-identified DuckDB file that can only be
asked for patient counts.

## Setup (Python 3.11 or newer)

    python -m venv .venv
    .venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
    pip install -r requirements.txt

## Run

    python run.py --data path/to/coherent-clinical-data-csv

That one command loads, cleans, de-identifies and prints the research answer.

| Output in `output/` | What it is |
|---|---|
| `clean.duckdb` | de-identified data |
| `rejections.csv` | every removed row: file, row number, reason |
| `summary.json` | rows per file and per rule |
| `sensitivity.txt` | how the answer depends on each rule |

Options: `--out`, `--key` (secret for made-up IDs, default
`~/.mini_clinical/secret.key`), `--no-date-shift` (to verify shifting).

## Check it

    python -m pytest                        # tests, including bad inputs
    python demo.py                          # bad inputs, shown one by one
    python scripts/crosscheck.py DATA       # second, independent calculation

## Query API

    uvicorn clinic.api:app          # reads output/, or the folder in CLINIC_OUT

Open http://127.0.0.1:8000/docs. Example body for `POST /count`:

    {"diagnosis": "44054006", "drug": "metformin", "lab": "4548-4",
     "op": ">", "value": 5.7, "after_first_drug": true, "min_age_at_first_drug": 18}

A new question is a new set of these fields (`clinic/query.py`, `Cohort`).

## Layout

    run.py              one command: runs every stage in order
    clinic/config.py    file layout, codes, unit rules, thresholds
    clinic/ingest.py    CSV -> raw text tables (in memory)
    clinic/drugs.py     description -> generic ingredient names
    clinic/normalize.py cleaning rules and rejection reasons
    clinic/privacy.py   made-up IDs, date shift, leak scan, output files
    clinic/query.py     safe counts
    clinic/api.py       HTTP wrapper around query.py
    clinic/report.py    how fragile is the answer?

Data source: Coherent Data Set, MITRE, CC BY 4.0. The data is not included.
