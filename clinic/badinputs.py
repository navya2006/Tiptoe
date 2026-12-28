"""The "break your own pipeline" cases, run for real on made-up data.

Used by demo.py, the dashboard and the tests. Nothing here is scripted: each
response is read back from what the pipeline actually did.
"""
import tempfile
from pathlib import Path

from . import ingest, normalize, privacy, query
from .sample_data import build, with_bad_rows, write

KEY = b"made-up-key-for-made-up-data-only"


def _publish(folder: Path, tables: dict, broken_line: bool = False):
    """Run the pipeline on `tables`; returns (connection, output folder)."""
    data, out = write(folder / "data", tables), folder / "out"
    if broken_line:
        with open(data / "conditions.csv", "a", encoding="utf-8") as handle:
            handle.write("p00,2010-01-01,,1,extra,columns\n")
    con = ingest.load_raw(data)
    normalize.normalize(con)
    privacy.publish(con, out, KEY)
    return con, out


def _case(title: str, sent: str, response: str, passed: bool) -> dict:
    return {"title": title, "input": sent, "response": response, "passed": passed}


def _row_cases(folder: Path) -> list[dict]:
    tables = with_bad_rows()
    first = len(tables["observations"]) - 4  # data row of the first bad observation
    con, out = _publish(folder, tables, broken_line=True)
    reasons = dict(con.execute(
        "SELECT row_no, reason FROM rejections WHERE file = 'observations'").fetchall())
    converted = con.execute(
        "SELECT converted FROM stage_observations WHERE row_no = ?", [first]).fetchone()[0]
    malformed = con.execute("SELECT reason FROM ingest_rejects").fetchall()
    con.close()

    kept = first not in reasons
    cases = [_case(
        "Lab result in another unit", "HbA1c 48 mmol/mol",
        f"Converted to {converted:.1f} % and kept" if kept else f"Rejected: {reasons[first]}",
        kept and round(converted, 1) == 6.5)]
    for offset, title, sent, expected in [
        (1, "Unit that cannot be converted", "HbA1c 7.0 mg/dL", "unknown_unit"),
        (2, "Wrong value behind a right label", "HbA1c 53 %", "implausible_value"),
        (3, "Impossible date", "HbA1c dated 2019-02-30", "impossible_date"),
        (4, "Unknown patient", "HbA1c for patient 'nobody'", "unknown_patient"),
    ]:
        got = reasons.get(first + offset)
        cases.append(_case(title, sent, f"Rejected and logged: {got}" if got else "Accepted",
                           got == expected))
    cases.append(_case(
        "Broken line in a file", "a conditions row with two extra columns",
        f"Rejected and logged: {malformed[0][0]}" if malformed else "Accepted",
        len(malformed) == 1))
    return cases


def _query_cases(folder: Path) -> list[dict]:
    tables = build()
    tables["conditions"].append(["p00", "2006-01-01", "", "999999"])
    tables["conditions"] += [[f"p{i:02d}", "2006-01-01", "", "888888"] for i in range(1, 40)]
    con, out = _publish(folder, tables)
    con.close()
    cases = []
    for title, sent, code in [
        ("Query aimed at one patient", "count a diagnosis only one patient has", "999999"),
        ("Query for everyone but one", "count a diagnosis all but one patient have", "888888"),
    ]:
        try:
            response, passed = f"Answered: {query.count(out, query.Cohort(diagnosis=code))}", False
        except query.Refused as refusal:
            response, passed = str(refusal).capitalize(), True
        cases.append(_case(title, sent, response, passed))
    return cases


def _leak_case(folder: Path) -> list[dict]:
    tables = build()
    tables["medications"].append(["p00", "2012-01-01", "", "1", "Testfirst7 Testlast7 500 MG"])
    try:
        con, out = _publish(folder, tables)
        con.close()
        response, passed = "Published", False
    except privacy.LeakError as error:
        response = str(error)[0].upper() + str(error)[1:]
        passed = not (folder / "out" / "clean.duckdb").exists()
    return [_case("Patient's name hidden in a drug name",
                  "prescription 'Testfirst7 Testlast7 500 MG'", response, passed)]


def run_all() -> list[dict]:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        temp = Path(temp)
        return (_row_cases(temp / "rows") + _query_cases(temp / "queries")
                + _leak_case(temp / "leak"))


def privacy_example() -> list[dict]:
    """One made-up patient before and after de-identification."""
    name, ssn = "Testfirst7 Testlast7", "999-00-0007"
    return [
        {"field": "Patient ID", "before": "p07", "after": privacy.token(KEY, "patient", "p07")},
        {"field": "Name", "before": name, "after": privacy.token(KEY, "name", name)},
        {"field": "SSN", "before": ssn, "after": privacy.token(KEY, "ssn", ssn)},
        {"field": "Birth date", "before": "1970-06-15", "after": "not published (age only)"},
    ]
