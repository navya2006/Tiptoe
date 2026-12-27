"""Show how the pipeline responds to bad input, on made-up data.

    python demo.py
"""
import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "tests"))

import run  # noqa: E402
from clinic import query  # noqa: E402
from sample_data import build, with_bad_rows, write  # noqa: E402


def pipeline(folder: Path, tables) -> tuple[int, Path]:
    data, out = write(folder / "data", tables), folder / "out"
    code = run.main(["--data", str(data), "--out", str(out), "--key", str(folder / "key")])
    return code, out


def heading(text: str) -> None:
    print(f"\n===== {text} =====", flush=True)


def main() -> None:
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        heading("1-4: wrong unit, hidden wrong unit, impossible date, unknown patient")
        _, out = pipeline(temp / "rows", with_bad_rows())
        with open(out / "rejections.csv", newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                print(f"rejected {row['file']} row {row['data_row_or_line']}: {row['reason']}")

        heading("5: a query built to single out one patient")
        tables = build()
        tables["conditions"].append(["p00", "2006-01-01", "", "999999"])
        _, out = pipeline(temp / "query", tables)
        try:
            print(query.count(out, query.Cohort(diagnosis="999999")))
        except query.Refused as refusal:
            print(refusal)

        heading("6: a patient's name hidden inside a drug description")
        tables = build()
        tables["medications"].append(
            ["p00", "2012-01-01", "", "1", "Testfirst7 Testlast7 500 MG"])
        code, out = pipeline(temp / "leak", tables)
        sys.stderr.flush()
        print(f"exit code {code}; database published: {(out / 'clean.duckdb').exists()}")


if __name__ == "__main__":
    main()
