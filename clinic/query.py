"""Patient counts from the clean database. A closed set of filters, no raw SQL."""
from dataclasses import dataclass, replace
from pathlib import Path

import duckdb

from .config import (
    ADULT_AGE, AGE_BANDS, DIABETES_SNOMED, HBA1C_ABOVE, HBA1C_LOINC, METFORMIN, MIN_COUNT,
)

OPERATORS = (">", ">=", "<", "<=")
REFUSAL = f"refused: the answer would describe a group of fewer than {MIN_COUNT} patients"


class Refused(Exception):
    """The answer would be about too few people."""


@dataclass(frozen=True)
class Cohort:
    diagnosis: str | None = None      # SNOMED code, any date
    drug: str | None = None           # generic ingredient, e.g. "metformin"
    lab: str | None = None            # LOINC code
    op: str | None = None             # compares the lab result with `value`
    value: float | None = None
    after_first_drug: bool = False    # lab taken on a later day than the first dose
    min_age_at_first_drug: int | None = None

    def validate(self) -> None:
        if not (self.diagnosis or self.drug or self.lab):
            raise ValueError("give a diagnosis, drug or lab")
        if (self.op is None) != (self.value is None):
            raise ValueError("op and value go together")
        if self.op is not None:
            if not self.lab or self.op not in OPERATORS:
                raise ValueError(f"op needs a lab and must be one of {', '.join(OPERATORS)}")
            # Fine thresholds (5.71, 5.72 ...) would let two counts isolate one person.
            if round(self.value, 1) != self.value:
                raise ValueError("value may have at most one decimal place")
        if self.after_first_drug and not (self.lab and self.drug):
            raise ValueError("after_first_drug needs a lab and a drug")
        if self.min_age_at_first_drug is not None:
            if not self.drug or self.min_age_at_first_drug not in AGE_BANDS:
                raise ValueError(f"age needs a drug and must be one of {AGE_BANDS}")


def _patients(con, cohort: Cohort) -> set[str]:
    """Internal only: the IDs never leave this module."""
    sql = ["SELECT patient_id FROM patients p WHERE true"]
    args: list = []
    if cohort.diagnosis:
        sql.append("AND EXISTS (SELECT 1 FROM conditions c "
                   "WHERE c.patient_id = p.patient_id AND c.code = ?)")
        args.append(cohort.diagnosis)

    first_dose = ("(SELECT patient_id, min(start_date) AS day_, "
                  "arg_min(age_at_start, start_date) AS age FROM medications "
                  "WHERE list_contains(string_split(generic_name, ' / '), ?) GROUP BY patient_id)")
    if cohort.drug:
        age = ""
        sql.append(f"AND EXISTS (SELECT 1 FROM {first_dose} d WHERE d.patient_id = p.patient_id")
        args.append(cohort.drug.lower())
        if cohort.min_age_at_first_drug is not None:
            age = " AND d.age >= ?"
            args.append(cohort.min_age_at_first_drug)
        sql.append(age + ")")

    if cohort.lab:
        lab = "AND EXISTS (SELECT 1 FROM observations o "
        if cohort.after_first_drug:
            lab += f"JOIN {first_dose} f ON f.patient_id = o.patient_id AND o.obs_date > f.day_ "
            args.append(cohort.drug.lower())
        lab += "WHERE o.patient_id = p.patient_id AND o.code = ?"
        args.append(cohort.lab)
        if cohort.op:
            lab += f" AND o.value_num {cohort.op} ?"  # op is checked against OPERATORS
            args.append(cohort.value)
        sql.append(lab + ")")
    return {row[0] for row in con.execute(" ".join(sql), args).fetchall()}


def _broader(cohort: Cohort):
    """The same question with one of diagnosis, drug or lab removed."""
    no_lab = replace(cohort, lab=None, op=None, value=None, after_first_drug=False)
    options = [
        (cohort.diagnosis, replace(cohort, diagnosis=None)),
        (cohort.drug, replace(cohort, drug=None, after_first_drug=False, min_age_at_first_drug=None)),
        (cohort.lab, no_lab),
    ]
    for present, broader in options:
        if present and (broader.diagnosis or broader.drug or broader.lab):
            yield broader


def count(out_dir: Path, cohort: Cohort) -> int:
    """Number of patients matching every filter, or raise Refused."""
    cohort.validate()
    with duckdb.connect(str(Path(out_dir) / "clean.duckdb"), read_only=True) as con:
        matched = _patients(con, cohort)
        everyone = con.execute("SELECT count(*) FROM patients").fetchone()[0]
        # "Everyone except these few" identifies them just as well.
        left_out = [everyone - len(matched)]
        left_out += [len(_patients(con, b) - matched) for b in _broader(cohort)]
    if len(matched) < MIN_COUNT or any(0 < n < MIN_COUNT for n in left_out):
        raise Refused(REFUSAL)
    return len(matched)


RESEARCH_QUESTION = Cohort(
    diagnosis=DIABETES_SNOMED,
    drug=METFORMIN,
    lab=HBA1C_LOINC,
    op=">",
    value=HBA1C_ABOVE,
    after_first_drug=True,
    min_age_at_first_drug=ADULT_AGE,
)


def research_question(out_dir: Path) -> int:
    return count(out_dir, RESEARCH_QUESTION)


def funnel(out_dir: Path) -> list[dict]:
    """How the research answer narrows down, step by step.

    A step is hidden (patients = None) if its count is refused, or if it differs
    from the last step shown by 1 to 9, because subtracting would expose them.
    """
    diabetes = Cohort(diagnosis=DIABETES_SNOMED)
    treated = replace(diabetes, drug=METFORMIN)
    steps = [
        ("All patients", None),
        ("with type 2 diabetes", diabetes),
        ("and prescribed metformin", treated),
        (f"aged {ADULT_AGE} or over at the first dose",
         replace(treated, min_age_at_first_drug=ADULT_AGE)),
        (f"with an HbA1c above {HBA1C_ABOVE}% on a later day", RESEARCH_QUESTION),
    ]
    shown, result = None, []
    for label, cohort in steps:
        try:
            if cohort is None:
                with duckdb.connect(str(Path(out_dir) / "clean.duckdb"), read_only=True) as con:
                    number = con.execute("SELECT count(*) FROM patients").fetchone()[0]
                if number < MIN_COUNT:
                    raise Refused(REFUSAL)
            else:
                number = count(out_dir, cohort)
            if shown is not None and 0 < abs(shown - number) < MIN_COUNT:
                raise Refused(REFUSAL)
            shown = number
        except Refused:
            number = None
        result.append({"step": label, "patients": number})
    return result


def options(out_dir: Path) -> dict:
    """Codes and drugs that enough patients have, for filling in a query."""
    with duckdb.connect(str(Path(out_dir) / "clean.duckdb"), read_only=True) as con:
        def codes(kind):
            sql = "SELECT code, name FROM codes WHERE kind = ? ORDER BY name, code"
            return [{"code": c, "name": n} for c, n in con.execute(sql, [kind]).fetchall()]

        drugs = con.execute(
            "SELECT drug FROM (SELECT patient_id, "
            "unnest(string_split(generic_name, ' / ')) AS drug FROM medications) "
            f"GROUP BY drug HAVING count(DISTINCT patient_id) >= {MIN_COUNT} ORDER BY drug"
        ).fetchall()
        return {"diagnoses": codes("diagnosis"), "labs": codes("lab"),
                "drugs": [d for (d,) in drugs]}
