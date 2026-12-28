# Tiptoe: Mini Clinical Data Platform

Turns four raw clinical CSVs into a de-identified DuckDB file that can only be
asked for patient counts, with a local dashboard on top.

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

Same pipeline, then the live dashboard in your browser (Ctrl+C stops it):

    python dashboard.py --data path/to/coherent-clinical-data-csv
    python dashboard.py                  # reuse output/ without reloading

The dashboard listens on 127.0.0.1 only (`--port` if 8000 is taken).

| Tab | Shows |
|---|---|
| Answer | the research answer, how it narrows down, how fragile it is |
| Ask | a count query form with small-group refusal |
| Break it | nine bad inputs, run live through the real pipeline |
| Cleaning | rows read, kept and removed, and rows affected by each rule |
| Privacy | a made-up patient before and after, and every published column |

| File in `output/` | What it is |
|---|---|
| `clean.duckdb` | de-identified data |
| `rejections.csv` | every removed row: file, row number, reason |
| `summary.json` | rows per file and per rule |
| `sensitivity.txt` | how the answer depends on each rule |

Options for `run.py`: `--out`, `--key` (secret for made-up IDs, default
`~/.mini_clinical/secret.key`), `--no-date-shift` (to verify shifting),
`--debug`.

## Check it

    python -m pytest                        # tests, including bad inputs
    python demo.py                          # bad inputs in the terminal
    python scripts/crosscheck.py DATA       # second, independent calculation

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

Design, limits and AI log: `docs/DESIGN.md` and `docs/AI_LOG.md`.

Data source: Coherent Data Set, MITRE, CC BY 4.0. The data is not included.
