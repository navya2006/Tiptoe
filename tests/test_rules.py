"""Unit tests for the rules that are easy to get wrong."""
import duckdb
import pytest
from fastapi.testclient import TestClient

import run
from clinic import api, normalize, query
from clinic.drugs import generic_name
from sample_data import QUALIFYING, build, write


@pytest.mark.parametrize("description, expected", [
    ("24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", "metformin"),
    ("sitaGLIPtin 50 MG / metFORMIN 500 MG Oral Tablet", "metformin / sitagliptin"),
    ("1 ML Epoetin Alfa 4000 UNT/ML Injection [Epogen]", "epoetin alfa"),
    ("Sodium Chloride 9 MG/ML Injectable Solution", "sodium chloride"),
    ("Jolivette 28 Day Pack", "norethindrone"),
    ("Acetaminophen/Hydrocodone", "acetaminophen / hydrocodone"),
    ("Pulmozyme (Dornase Alfa)", "dornase alfa"),
    ("Vitamin B 12 5 MG/ML Injectable Solution", "vitamin b12"),
])
def test_generic_names(description, expected):
    assert generic_name(description) == expected


@pytest.mark.parametrize("born, day, age", [
    ("2000-03-10", "2018-03-09", 17),
    ("2000-03-10", "2018-03-10", 18),
    ("2000-02-29", "2018-02-28", 17),
    ("2000-02-29", "2018-03-01", 18),
])
def test_age_in_whole_years(born, day, age):
    con = duckdb.connect()
    con.execute(normalize.MACROS)
    sql = "SELECT age_years(CAST(? AS DATE), CAST(? AS DATE))"
    assert con.execute(sql, [born, day]).fetchone()[0] == age


def test_timestamp_keeps_its_written_date():
    con = duckdb.connect()
    con.execute(normalize.MACROS)
    assert str(con.execute("SELECT cal_date('2010-03-01T23:00:00Z')").fetchone()[0]) == "2010-03-01"


def outputs(tmp_path, *extra):
    data = write(tmp_path / "data", build())
    out = tmp_path / "out"
    assert run.main(["--data", str(data), "--out", str(out),
                     "--key", str(tmp_path / "key"), *extra]) == 0
    return out


def test_date_shift_moves_dates_but_not_the_answer(tmp_path):
    shifted = outputs(tmp_path / "a")
    plain = outputs(tmp_path / "b", "--no-date-shift")
    assert query.research_question(shifted) == query.research_question(plain) == QUALIFYING

    def dates(out):
        with duckdb.connect(str(out / "clean.duckdb"), read_only=True) as con:
            return {r[0] for r in con.execute("SELECT start_date FROM medications").fetchall()}

    assert dates(shifted) != dates(plain)


def test_api_answers_counts_and_rejects_unknown_fields(tmp_path, monkeypatch):
    monkeypatch.setenv("CLINIC_OUT", str(outputs(tmp_path)))
    client = TestClient(api.app)
    assert client.get("/research-question").json() == {"patients": QUALIFYING}
    assert client.post("/count", json={"drug": "metformin"}).json() == {"patients": 30}
    assert client.post("/count", json={"drug": "metformin", "sql": "SELECT *"}).status_code == 422
    assert client.post("/count", json={"diagnosis": "' OR 1=1 --"}).status_code == 403
