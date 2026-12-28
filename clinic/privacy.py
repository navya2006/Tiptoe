"""De-identification. Only the columns listed here reach the output folder."""
import csv
import hashlib
import hmac
import json
import os
import re
import secrets
from pathlib import Path

from .config import IDENTIFIER_COLUMNS, MAX_SHIFT_DAYS, MIN_COUNT, TOP_AGE
from .normalize import file_totals

DEFAULT_KEY = Path.home() / ".mini_clinical" / "secret.key"


class LeakError(Exception):
    """An original identifier was found in something about to be published."""


def load_key(path: Path = DEFAULT_KEY) -> bytes:
    """The secret behind the made-up IDs. Same key, same IDs on every run."""
    path = Path(path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(secrets.token_bytes(32))
        os.chmod(path, 0o600)
    key = path.read_bytes()
    if len(key) < 16:
        raise ValueError(f"key file is too short: {path}")
    return key


def token(key: bytes, kind: str, value: str | None) -> str | None:
    """A stable made-up ID, e.g. patient-3f9a..."""
    if value is None or not value.strip():
        return None
    digest = hmac.new(key, f"{kind}:{value.strip()}".encode(), hashlib.sha256).hexdigest()
    return f"{kind}-{digest[:16]}"


def shift_days(key: bytes, patient: str) -> int:
    """One non-zero offset per patient, between -365 and +365 days."""
    number = int.from_bytes(hmac.new(key, f"shift:{patient}".encode(), hashlib.sha256).digest()[:8])
    days = 1 + (number >> 1) % MAX_SHIFT_DAYS
    return days if number & 1 else -days


def _build_people(con, key: bytes, shift: bool) -> None:
    rows = con.execute(
        "SELECT pid, GENDER, FIRST, LAST, ADDRESS, CITY, SSN, DRIVERS, PASSPORT FROM clean_patients"
    ).fetchall()
    con.execute(
        "CREATE TABLE people (pid VARCHAR, patient_id VARCHAR, shift INTEGER, gender VARCHAR, "
        "name_token VARCHAR, address_token VARCHAR, ssn_token VARCHAR, "
        "drivers_token VARCHAR, passport_token VARCHAR)"
    )
    records = []
    for pid, gender, first, last, address, city, ssn, drivers, passport in rows:
        records.append((
            pid,
            token(key, "patient", pid),
            shift_days(key, pid) if shift else 0,
            gender if gender in ("M", "F") else None,
            token(key, "name", f"{first or ''} {last or ''}"),
            token(key, "address", f"{address or ''} {city or ''}"),
            token(key, "ssn", ssn),
            token(key, "drivers", drivers),
            token(key, "passport", passport),
        ))
    if records:
        con.executemany("INSERT INTO people VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", records)


# Ages are computed from the TRUE dates and dates are shifted afterwards, so a
# leap year can never move someone across an age limit.
PUBLISHED = {
    "patients": """
        SELECT patient_id, gender, name_token, address_token,
               ssn_token, drivers_token, passport_token
        FROM people ORDER BY patient_id""",
    "conditions": f"""
        SELECT p.patient_id, c.code, c.day_ + p.shift AS start_date,
               c.stop_day + p.shift AS stop_date,
               least(age_years(c.born, c.day_), {TOP_AGE}) AS age_at_start
        FROM clean_conditions c JOIN people p USING (pid)
        ORDER BY p.patient_id, start_date, c.code""",
    "medications": f"""
        SELECT p.patient_id, m.code, m.generic AS generic_name, m.day_ + p.shift AS start_date,
               m.stop_day + p.shift AS stop_date,
               least(age_years(m.born, m.day_), {TOP_AGE}) AS age_at_start
        FROM clean_medications m JOIN people p USING (pid)
        ORDER BY p.patient_id, start_date, m.code""",
    # Free text (images, waveforms, notes) survives only if many patients share it.
    "observations": f"""
        WITH common AS (
            SELECT code, value_text FROM clean_observations
            WHERE value_text IS NOT NULL
            GROUP BY code, value_text HAVING count(DISTINCT pid) >= {MIN_COUNT}
        )
        SELECT p.patient_id, o.code, o.day_ + p.shift AS obs_date, o.value_num,
               k.value_text, o.unit,
               least(age_years(o.born, o.day_), {TOP_AGE}) AS age_at_event
        FROM clean_observations o
        JOIN people p USING (pid)
        LEFT JOIN common k ON k.code = o.code AND k.value_text = o.value_text
        ORDER BY p.patient_id, obs_date, o.code, o.value_num""",
    # What each code means, kept only where enough patients share the wording.
    "codes": f"""
        WITH named AS (
            SELECT 'diagnosis' AS kind, code, description AS name, count(DISTINCT pid) AS n
            FROM clean_conditions WHERE description IS NOT NULL GROUP BY ALL
            UNION ALL
            SELECT 'lab', code, description, count(DISTINCT pid)
            FROM clean_observations
            WHERE description IS NOT NULL AND value_num IS NOT NULL GROUP BY ALL
        )
        SELECT kind, code, name FROM named WHERE n >= {MIN_COUNT}
        QUALIFY row_number() OVER (PARTITION BY kind, code ORDER BY n DESC, name) = 1
        ORDER BY kind, name, code""",
}
TOKEN_COLUMNS = {
    "patient_id", "name_token", "address_token", "ssn_token", "drivers_token", "passport_token",
}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())


def find_leaks(con, schema: str) -> list[str]:
    """Columns of `schema` containing any original identifier as whole words."""
    columns = ", ".join(f'"{c}"' for c in ["Id", *IDENTIFIER_COLUMNS])
    identifiers = set()
    for row in con.execute(f"SELECT {columns} FROM raw_patients").fetchall():
        for value in row:
            phrase = " ".join(_words(value or ""))
            if len(phrase) >= 4:
                identifiers.add(phrase)
    longest = max((i.count(" ") + 1 for i in identifiers), default=0)

    def leaks(value: str) -> bool:
        words = _words(value)
        return any(
            " ".join(words[i : i + n]) in identifiers
            for n in range(1, min(longest, len(words)) + 1)
            for i in range(len(words) - n + 1)
        )

    found = []
    for table in PUBLISHED:
        for column, kind, *_ in con.execute(f"DESCRIBE {schema}.{table}").fetchall():
            if kind != "VARCHAR" or column in TOKEN_COLUMNS:
                continue
            values = con.execute(f'SELECT DISTINCT "{column}" FROM {schema}.{table}').fetchall()
            if any(value and leaks(value) for (value,) in values):
                found.append(f"{table}.{column}")
    return found


def _write_logs(con, out_dir: Path, cleared_text: int) -> None:
    """Row numbers and rule names only. No values from the input."""
    removed = con.execute(
        "SELECT file, row_no, reason FROM rejections UNION ALL "
        "SELECT file, line, reason FROM ingest_rejects ORDER BY 1, 2"
    ).fetchall()
    with open(out_dir / "rejections.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["file", "data_row_or_line", "reason"])
        writer.writerows(removed)

    rules = [
        {"file": f, "rule": r, "action": "removed", "rows": n}
        for f, r, n in con.execute(
            "SELECT file, reason, count(*) FROM rejections GROUP BY ALL UNION ALL "
            "SELECT file, reason, count(*) FROM ingest_rejects GROUP BY ALL ORDER BY 1, 2"
        ).fetchall()
    ]
    rules += [
        {"file": f, "rule": r, "action": "kept", "rows": n}
        for f, r, n in con.execute("SELECT * FROM notes ORDER BY 1, 2").fetchall()
    ]
    if cleared_text:
        rules.append({"file": "observations", "rule": "rare_free_text_cleared",
                      "action": "kept", "rows": cleared_text})
    summary = {"files": file_totals(con), "rules": rules}
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


def publish(con, out_dir: Path, key: bytes, shift: bool = True) -> None:
    """Write clean.duckdb, rejections.csv and summary.json, or nothing on a leak."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    final, draft = out_dir / "clean.duckdb", out_dir / "clean.duckdb.draft"
    for old in (final, draft):
        old.unlink(missing_ok=True)

    _build_people(con, key, shift)
    path = str(draft).replace("'", "''")
    con.execute(f"ATTACH '{path}' AS pub")
    for table, query in PUBLISHED.items():
        con.execute(f"CREATE TABLE pub.{table} AS {query}")
    leaks = find_leaks(con, "pub")
    cleared = con.execute(
        "SELECT (SELECT count(value_text) FROM clean_observations) "
        "- (SELECT count(value_text) FROM pub.observations)"
    ).fetchone()[0]
    con.execute("DETACH pub")

    if leaks:
        draft.unlink()
        raise LeakError(f"identifier found in {', '.join(leaks)}; nothing was published")
    draft.replace(final)
    _write_logs(con, out_dir, cleared)
