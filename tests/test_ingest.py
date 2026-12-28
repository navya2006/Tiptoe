"""Ingestion: layout checks and malformed lines."""
import pytest

from clinic import ingest, normalize
from clinic.sample_data import build, write


def test_loads_every_row(tmp_path):
    tables = build()
    con = ingest.load_raw(write(tmp_path, tables))
    for name, rows in tables.items():
        assert con.execute(f"SELECT count(*) FROM raw_{name}").fetchone()[0] == len(rows)


def test_malformed_line_is_logged_not_dropped_silently(tmp_path):
    write(tmp_path, build())
    with open(tmp_path / "conditions.csv", "a", encoding="utf-8") as handle:
        handle.write("p00,2010-01-01,,1,unexpected,extra\n")
    con = ingest.load_raw(tmp_path)
    logged = con.execute("SELECT file, reason FROM ingest_rejects").fetchall()
    assert len(logged) == 1 and logged[0][0] == "conditions"


def test_missing_file_fails_clearly(tmp_path):
    with pytest.raises(ingest.IngestError, match="patients.csv"):
        ingest.load_raw(tmp_path)


def test_empty_medications_file_does_not_crash(tmp_path):
    tables = {**build(), "medications": []}
    con = ingest.load_raw(write(tmp_path, tables))
    normalize.normalize(con)
    assert con.execute("SELECT count(*) FROM clean_medications").fetchone()[0] == 0


def test_line_with_bad_encoding_is_logged(tmp_path):
    write(tmp_path, build())
    with open(tmp_path / "conditions.csv", "ab") as handle:
        handle.write(b"p00,2010-01-01,,\xe9\r\n")
    con = ingest.load_raw(tmp_path)
    assert con.execute("SELECT count(*) FROM ingest_rejects").fetchone()[0] == 1
