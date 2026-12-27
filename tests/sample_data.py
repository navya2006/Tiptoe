"""A tiny, entirely made-up data folder with a known answer."""
import csv
from pathlib import Path

PATIENT_COLUMNS = ["Id", "BIRTHDATE", "SSN", "FIRST", "LAST", "ADDRESS"]
EVENT_COLUMNS = {
    "conditions": ["PATIENT", "START", "STOP", "CODE"],
    "medications": ["PATIENT", "START", "STOP", "CODE", "DESCRIPTION"],
    "observations": ["PATIENT", "DATE", "CODE", "VALUE", "UNITS"],
}
METFORMIN = "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet"
QUALIFYING = 15  # patients p00..p14 have a high HbA1c after metformin
TOTAL = 40
DIABETIC = 30   # p00..p29 have diabetes and take metformin


def build() -> dict[str, list[list[str]]]:
    tables = {name: [] for name in ["patients", *EVENT_COLUMNS]}
    for i in range(TOTAL):
        pid = f"p{i:02d}"
        tables["patients"].append(
            [pid, "1970-06-15", f"999-00-{i:04d}", f"Testfirst{i}", f"Testlast{i}",
             f"{i} Imaginary Lane"])
        if i < DIABETIC:
            tables["conditions"].append([pid, "2005-01-01", "", "44054006"])
            tables["medications"].append(
                [pid, "2010-03-01T23:00:00Z", "", "860975", METFORMIN])
            level = "6.5" if i < QUALIFYING else "5.0"
            tables["observations"].append([pid, "2011-01-01T08:00:00Z", "4548-4", level, "%"])
    return tables


def write(folder: Path, tables: dict[str, list[list[str]]]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        header = PATIENT_COLUMNS if name == "patients" else EVENT_COLUMNS[name]
        with open(folder / f"{name}.csv", "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
    return folder


def with_bad_rows() -> dict[str, list[list[str]]]:
    """The "break your own pipeline" inputs."""
    tables = build()
    tables["observations"] += [
        ["p15", "2012-01-01", "4548-4", "48", "mmol/mol"],   # other unit: 6.5 %
        ["p16", "2012-01-01", "4548-4", "7.0", "mg/dL"],     # unit we cannot convert
        ["p17", "2012-01-01", "4548-4", "53", "%"],          # wrong unit behind a right label
        ["p18", "2019-02-30", "4548-4", "9.0", "%"],         # impossible date
        ["nobody", "2012-01-01", "4548-4", "9.0", "%"],      # unknown patient
    ]
    return tables
