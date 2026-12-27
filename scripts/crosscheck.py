"""Answer the research question again, sharing no code with the pipeline.

    python scripts/crosscheck.py path/to/data

Plain csv and datetime on the raw files. It should print the same number as run.py.
"""
import csv
import sys
from datetime import date
from pathlib import Path


def rows(folder: Path, name: str):
    csv.field_size_limit(10_000_000)  # observations hold base64 images
    with open(folder / f"{name}.csv", newline="", encoding="utf-8") as handle:
        yield from csv.DictReader(handle)


def day(text: str) -> date:
    return date.fromisoformat(text[:10])


def answer(folder: Path) -> int:
    born = {r["Id"]: day(r["BIRTHDATE"]) for r in rows(folder, "patients")}
    diabetic = {r["PATIENT"] for r in rows(folder, "conditions") if r["CODE"] == "44054006"}
    first_dose: dict[str, date] = {}
    for r in rows(folder, "medications"):
        if "metformin" in r["DESCRIPTION"].lower():
            start = day(r["START"])
            first_dose[r["PATIENT"]] = min(start, first_dose.get(r["PATIENT"], start))

    def adult(patient: str) -> bool:
        b, d = born[patient], first_dose[patient]
        return d.year - b.year - ((d.month, d.day) < (b.month, b.day)) >= 18

    cohort = {p for p in first_dose if p in born and p in diabetic and adult(p)}
    high = {
        r["PATIENT"]
        for r in rows(folder, "observations")
        if r["CODE"] == "4548-4" and r["PATIENT"] in cohort and r["VALUE"]
        and float(r["VALUE"]) > 5.7 and day(r["DATE"]) > first_dose[r["PATIENT"]]
    }
    return len(high)


if __name__ == "__main__":
    print(answer(Path(sys.argv[1])))
