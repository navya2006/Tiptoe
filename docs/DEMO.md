# Demo video, about 3 minutes

Before recording: activate the venv, make the terminal font large, and keep the
raw CSVs off screen.

| Time | Run | Say |
|---|---|---|
| 0:00 | (README title) | Tiptoe turns four raw clinical files into a private dataset that only answers with counts. |
| 0:20 | `python run.py --data coherent-clinical-data-csv` | One command: load, clean, de-identify. Every removed row is logged and totals must add up. |
| 0:50 | (scroll the rules) | 1,249 duplicates removed. 12,773 globulin results had a wrong unit label. ECG images are not published. |
| 1:20 | (last lines) | The answer is 66. The report shows which rules would change it. |
| 1:40 | `python scripts/crosscheck.py coherent-clinical-data-csv` | A second calculation sharing no code with the pipeline: also 66. |
| 2:00 | `python demo.py` | Wrong units, an impossible date, an unknown patient, a query aimed at one person, a name hidden in a drug description. |
| 2:40 | (docs/DESIGN.md) | The limit: two allowed queries can still differ by one person. Here is how I would stop that. |
