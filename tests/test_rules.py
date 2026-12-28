"""Unit tests for the rules that are easy to get wrong."""
import duckdb
import pytest
from fastapi.testclient import TestClient

import run
from clinic import api, normalize, query
from clinic.drugs import generic_name
from clinic.sample_data import QUALIFYING, build, write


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


def test_only_a_later_day_and_a_value_above_5_7_count(tmp_path):
    tables = build()
    for i in range(15, 30):  # patients whose only later result is normal
        pid = f"p{i:02d}"
        tables["observations"] += [
            [pid, "2010-03-01T23:59:00Z", "4548-4", "9.0", "%"],  # same day as metformin
            [pid, "2010-02-01", "4548-4", "9.0", "%"],            # before metformin
            [pid, "2012-01-01", "4548-4", "5.7", "%"],            # not above 5.7
        ]
    data, out = write(tmp_path / "data", tables), tmp_path / "out"
    assert run.main(["--data", str(data), "--out", str(out), "--key", str(tmp_path / "k")]) == 0
    assert query.research_question(out) == QUALIFYING


def test_api_answers_counts_and_rejects_unknown_fields(tmp_path, monkeypatch):
    monkeypatch.setenv("CLINIC_OUT", str(outputs(tmp_path)))
    client = TestClient(api.app)
    assert client.get("/research-question").json() == {"patients": QUALIFYING}
    assert client.post("/count", json={"drug": "metformin"}).json() == {"patients": 30}
    assert client.post("/count", json={"drug": "metformin", "sql": "SELECT *"}).status_code == 422
    assert client.post("/count", json={"diagnosis": "' OR 1=1 --"}).status_code == 403


def test_funnel_hides_a_step_that_would_expose_a_few(tmp_path):
    tables = build()
    for row in tables["patients"][27:30]:  # three metformin patients become children
        row[1] = "2000-01-01"
    data, out = write(tmp_path / "data", tables), tmp_path / "out"
    assert run.main(["--data", str(data), "--out", str(out), "--key", str(tmp_path / "k")]) == 0
    steps = [step["patients"] for step in query.funnel(out)]
    assert steps == [40, 30, 30, None, QUALIFYING]


def test_dashboard_serves_aggregates_only(tmp_path, monkeypatch):
    monkeypatch.setenv("CLINIC_OUT", str(outputs(tmp_path)))
    client = TestClient(api.app)
    assert "Tiptoe" in client.get("/").text
    overview = client.get("/api/overview")
    assert overview.json()["funnel"][-1]["patients"] == QUALIFYING
    assert overview.json()["options"]["drugs"] == ["metformin"]
    assert "p00" not in overview.text  # no patient IDs from the input
    assert all(case["passed"] for case in client.post("/api/bad-inputs").json())
