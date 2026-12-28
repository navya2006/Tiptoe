"""The "break your own pipeline" cases."""
import csv

import pytest

import run
from clinic import badinputs, privacy, query
from clinic.sample_data import QUALIFYING, build, with_bad_rows, write


def pipeline(tmp_path, tables, *extra):
    data = write(tmp_path / "data", tables)
    out = tmp_path / "out"
    code = run.main(["--data", str(data), "--out", str(out), "--key", str(tmp_path / "k"), *extra])
    return code, out


def reasons(out):
    with open(out / "rejections.csv", newline="", encoding="utf-8") as handle:
        return sorted(row["reason"] for row in csv.DictReader(handle))


def test_bad_rows_are_rejected_with_a_reason(tmp_path):
    code, out = pipeline(tmp_path, with_bad_rows())
    assert code == 0
    assert reasons(out) == [
        "implausible_value", "impossible_date", "unknown_patient", "unknown_unit",
    ]
    # The mmol/mol result was converted, so that patient now qualifies.
    assert query.research_question(out) == QUALIFYING + 1


@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    tables = build()
    tables["conditions"].append(["p00", "2006-01-01", "", "999999"])  # one rare diagnosis
    for i in range(1, 40):                                           # all but one
        tables["conditions"].append([f"p{i:02d}", "2006-01-01", "", "888888"])
    return pipeline(tmp_path_factory.mktemp("clean"), tables)[1]


def test_query_singling_out_one_patient_is_refused(clean):
    with pytest.raises(query.Refused):
        query.count(clean, query.Cohort(diagnosis="999999"))


def test_query_matching_everyone_but_one_is_refused(clean):
    with pytest.raises(query.Refused):
        query.count(clean, query.Cohort(diagnosis="888888"))


def test_extra_filter_that_isolates_a_few_is_refused(tmp_path):
    tables = build()
    for i in range(29):  # 29 of the 30 metformin patients also have this diagnosis
        tables["conditions"].append([f"p{i:02d}", "2006-01-01", "", "777777"])
    out = pipeline(tmp_path, tables)[1]
    with pytest.raises(query.Refused):
        query.count(out, query.Cohort(diagnosis="777777", drug="metformin"))


def test_fine_grained_threshold_is_not_allowed(clean):
    with pytest.raises(ValueError):
        query.count(clean, query.Cohort(lab="4548-4", op=">", value=5.71))


def test_patient_name_hidden_in_a_drug_description_stops_the_run(tmp_path, capsys):
    tables = build()
    tables["medications"].append(["p00", "2012-01-01", "", "1", "Testfirst7 Testlast7 500 MG"])
    code, out = pipeline(tmp_path, tables)
    assert code == 1
    assert not (out / "clean.duckdb").exists()
    message = capsys.readouterr().err
    assert "medications.generic_name" in message and "testfirst7" not in message.lower()


def test_rare_free_text_is_not_published(tmp_path):
    tables = build()
    tables["observations"].append(["p00", "2012-01-01", "29303009", "iVBORw0KGgoAAAA", ""])
    out = pipeline(tmp_path, tables)[1]
    assert b"iVBORw0KGgo" not in (out / "clean.duckdb").read_bytes()


def test_no_identifier_in_any_output_file(clean):
    for path in clean.iterdir():
        content = path.read_bytes()
        for secret in (b"Testfirst", b"Testlast", b"Imaginary", b"999-00-"):
            assert secret not in content, f"{secret} found in {path.name}"


def test_same_key_gives_same_ids():
    key = b"k" * 32
    assert privacy.token(key, "patient", "p00") == privacy.token(key, "patient", "p00")
    assert privacy.token(key, "patient", "p00") != privacy.token(b"j" * 32, "patient", "p00")


def test_every_demo_case_behaves_as_intended():
    cases = badinputs.run_all()
    assert len(cases) == 9
    assert [c["title"] for c in cases if not c["passed"]] == []


def test_unexpected_errors_never_print_input_values(tmp_path, capsys, monkeypatch):
    def explode(con):
        raise RuntimeError("Testfirst7 999-00-0007")

    monkeypatch.setattr(run.normalize, "normalize", explode)
    code, _ = pipeline(tmp_path, build())
    printed = capsys.readouterr()
    assert code == 1
    assert "Testfirst7" not in printed.out + printed.err
