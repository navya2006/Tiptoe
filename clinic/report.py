"""Own feature: how fragile is the research answer?

Re-asks the question with one rule changed at a time and reports how many
patients move in or out. Works on the cleaned data before de-identification
(it needs the written timestamps). Groups under MIN_COUNT are never numbered.
"""
from pathlib import Path

from .config import (
    ADULT_AGE, DIABETES_SNOMED, HBA1C_ABOVE, HBA1C_LOINC, METFORMIN, MIN_COUNT,
)

IST_DATE = "CAST(try_cast(left(written, 19) AS TIMESTAMP) + INTERVAL 330 MINUTE AS DATE)"


def _cohort(con, *, day="day_", compare=">", later=">", adults=True, diabetes=True) -> set:
    dose_day = f"coalesce({day}, day_)"
    sql = f"""
        WITH dose AS (
            SELECT pid, min({dose_day}) AS first_day, any_value(born) AS born
            FROM clean_medications
            WHERE list_contains(string_split(generic, ' / '), '{METFORMIN}') GROUP BY pid
        )
        SELECT pid FROM dose d
        WHERE EXISTS (SELECT 1 FROM clean_observations o WHERE o.pid = d.pid
                      AND o.code = '{HBA1C_LOINC}' AND o.value_num {compare} {HBA1C_ABOVE}
                      AND {dose_day} {later} d.first_day)
    """
    if adults:
        sql += f" AND age_years(born, first_day) >= {ADULT_AGE}"
    if diabetes:
        sql += (" AND EXISTS (SELECT 1 FROM clean_conditions c "
                f"WHERE c.pid = d.pid AND c.code = '{DIABETES_SNOMED}')")
    return {row[0] for row in con.execute(sql).fetchall()}


VARIANTS = {
    "count an HbA1c taken the same day as the first metformin": {"later": ">="},
    "count HbA1c equal to 5.7 as well": {"compare": ">="},
    "convert timestamps to IST before taking the date": {"day": IST_DATE},
    "drop the age rule": {"adults": False},
    "drop the diabetes rule": {"diabetes": False},
}


def sensitivity(con, out_dir: Path) -> str:
    base = _cohort(con)
    lines = ["How much does the research answer depend on each rule?", ""]
    for label, change in VARIANTS.items():
        moved = len(base ^ _cohort(con, **change))
        if moved == 0:
            effect = "same patients"
        elif moved < MIN_COUNT:
            effect = f"changes, fewer than {MIN_COUNT} patients move"
        else:
            effect = f"changes, {moved} patients move"
        lines.append(f"- {label}: {effect}")
    text = "\n".join(lines) + "\n"
    (Path(out_dir) / "sensitivity.txt").write_text(text, encoding="utf-8")
    return text
