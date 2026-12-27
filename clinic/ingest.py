"""Load the four CSVs as text, so nothing is silently coerced or dropped.

The connection is in memory on purpose: raw rows contain identifiers and must
never be written to the output folder.
"""
import csv
import tempfile
from pathlib import Path

import duckdb

from .config import OPTIONAL_COLUMNS, REQUIRED_COLUMNS


class IngestError(Exception):
    """The folder does not have the expected layout."""


def _read_csv(con, name: str, path: Path, header: list[str]) -> None:
    con.execute(
        f"""
        CREATE OR REPLACE TABLE raw_{name} AS
        SELECT row_number() OVER () AS row_no, *
        FROM read_csv(?, auto_detect = false, header = true, columns = ?,
                      delim = ',', quote = '"', escape = '"', store_rejects = true,
                      rejects_table = 'err_{name}', rejects_scan = 'scan_{name}')
        """,
        [str(path), {column: "VARCHAR" for column in header}],
    )


def _read_table(con, name: str, path: Path, header: list[str]) -> None:
    """Read one file. Mixed line endings abort DuckDB, so retry on a tidied copy."""
    try:
        _read_csv(con, name, path, header)
        return
    except duckdb.Error:
        pass  # the message can quote raw rows, so it is never shown
    with tempfile.TemporaryDirectory() as folder:  # deleted as soon as it is read
        tidy = Path(folder) / path.name
        with open(path, "rb") as source, open(tidy, "wb") as target:
            for line in source:
                target.write(line.rstrip(b"\r\n") + b"\n")
        try:
            con.execute(f"DROP TABLE IF EXISTS err_{name}")
            con.execute(f"DROP TABLE IF EXISTS scan_{name}")
            _read_csv(con, name, tidy, header)
        except duckdb.Error:
            raise IngestError(f"{path.name} is not a readable UTF-8 CSV file") from None


def load_raw(data_dir: Path) -> duckdb.DuckDBPyConnection:
    """Create raw_<name> tables (all VARCHAR, plus row_no) and ingest_rejects."""
    con = duckdb.connect()
    con.execute("CREATE TABLE ingest_rejects (file VARCHAR, line BIGINT, reason VARCHAR)")

    for name, required in REQUIRED_COLUMNS.items():
        path = Path(data_dir) / f"{name}.csv"
        if not path.is_file():
            raise IngestError(f"missing file: {name}.csv")

        # The layout is read from the header line and fixed. Guessing it from the
        # data lets a single bad line abort the whole load.
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as handle:
            header = next(csv.reader(handle), [])
        missing = [c for c in required if c not in header]
        if missing:
            raise IngestError(f"{name}.csv lacks columns: {', '.join(missing)}")

        _read_table(con, name, path, header)
        for column in OPTIONAL_COLUMNS[name]:
            if column not in header:
                con.execute(f'ALTER TABLE raw_{name} ADD COLUMN "{column}" VARCHAR')

        # Keep only the error type: the offending text could contain identifiers.
        con.execute(
            f"""
            INSERT INTO ingest_rejects
            SELECT '{name}', line, 'malformed_line: ' || min(error_type::VARCHAR)
            FROM err_{name} GROUP BY line
            """
        )
    return con
