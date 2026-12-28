"""Cleaning rules.

Each input row gets at most one `reason`. A row with a reason is removed and
logged; a row without one is kept in clean_<name>. Changes to kept rows are
counted in `notes`. The run fails unless read = kept + removed for every file.
"""
from .config import PLAUSIBLE, REQUIRED_COLUMNS, UNIT_RULES
from .drugs import generic_name

MACROS = r"""
CREATE MACRO blank(x) AS x IS NULL OR trim(x) = '';
-- The calendar date exactly as written. No time-zone conversion.
CREATE MACRO cal_date(x) AS CASE WHEN regexp_full_match(trim(x),
  '\d{4}-\d{2}-\d{2}([T ]([01]\d|2[0-3]):[0-5]\d(:[0-5]\d(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?')
  THEN try_cast(left(trim(x), 10) AS DATE) END;
-- Whole years. Someone born on 29 February has a birthday on 1 March in other years.
CREATE MACRO age_years(born, day_) AS year(day_) - year(born)
  - CASE WHEN month(day_) * 100 + day(day_) < month(born) * 100 + day(born) THEN 1 ELSE 0 END;
CREATE MACRO bad_code(x) AS NOT regexp_full_match(trim(x), '[A-Za-z0-9.\-]{1,24}');
"""


def normalize(con) -> None:
    con.execute(MACROS)
    con.execute("CREATE TABLE rejections (file VARCHAR, row_no BIGINT, reason VARCHAR)")
    con.execute("CREATE TABLE notes (file VARCHAR, rule VARCHAR, rows BIGINT)")
    _patients(con)
    _conditions(con)
    _medications(con)
    _observations(con)
    _check_totals(con)


def _duplicate_flag(con, name: str) -> str:
    """SQL that is true for the 2nd and later copies of an identical row."""
    columns = [r[0] for r in con.execute(f"DESCRIBE raw_{name}").fetchall()]
    keys = ", ".join(f'"{c}"' for c in columns if c != "row_no")
    return f"row_number() OVER (PARTITION BY {keys} ORDER BY row_no) > 1"


def _split(con, name: str, columns: str) -> None:
    """Move stage_<name> rows into rejections or clean_<name>."""
    con.execute(
        f"INSERT INTO rejections SELECT '{name}', row_no, reason "
        f"FROM stage_{name} WHERE reason IS NOT NULL"
    )
    con.execute(
        f"CREATE TABLE clean_{name} AS SELECT {columns} FROM stage_{name} WHERE reason IS NULL"
    )


def _note(con, name: str, rule: str, table: str, condition: str) -> None:
    con.execute(
        f"INSERT INTO notes SELECT '{name}', '{rule}', count(*) FROM {table} "
        f"WHERE {condition} HAVING count(*) > 0"
    )


def _note_repeats(con, name: str, keys: str, rule: str) -> None:
    """Count near-repeats: kept, because some other field differs."""
    con.execute(
        f"INSERT INTO notes SELECT '{name}', '{rule}', sum(n) FROM "
        f"(SELECT count(*) AS n FROM clean_{name} GROUP BY {keys} HAVING n > 1) "
        "HAVING sum(n) > 0"
    )


def _patients(con) -> None:
    con.execute(
        f"""
        CREATE TABLE stage_patients AS
        WITH r AS (
            SELECT *, {_duplicate_flag(con, "patients")} AS is_copy,
                   cal_date(BIRTHDATE) AS born, cal_date(DEATHDATE) AS died
            FROM raw_patients
        ), k AS (
            SELECT *, count(*) FILTER (WHERE NOT is_copy) OVER (PARTITION BY trim(Id)) AS versions
            FROM r
        )
        SELECT *, trim(Id) AS pid,
            CASE WHEN is_copy THEN 'exact_duplicate'
                 WHEN blank(Id) THEN 'blank_patient_id'
                 WHEN versions > 1 THEN 'conflicting_patient_rows'
                 WHEN blank(BIRTHDATE) THEN 'blank_birthdate'
                 WHEN born IS NULL OR born > current_date OR year(born) < 1880
                      THEN 'impossible_birthdate'
            END AS reason
        FROM k
        """
    )
    _split(con, "patients", "*")
    bad_death = "died IS NULL AND NOT blank(DEATHDATE) OR died < born"
    _note(con, "patients", "bad_deathdate_cleared", "clean_patients", bad_death)
    con.execute(f"UPDATE clean_patients SET died = NULL WHERE {bad_death}")


def _event_checks(date_column: str) -> str:
    """Rules shared by the three event files, in priority order."""
    return f"""
        WHEN is_copy THEN 'exact_duplicate'
        WHEN blank(PATIENT) THEN 'blank_patient_id'
        WHEN born IS NULL AND known THEN 'patient_was_rejected'
        WHEN born IS NULL THEN 'unknown_patient'
        WHEN blank({date_column}) THEN 'blank_date'
        WHEN day_ IS NULL THEN 'impossible_date'
        WHEN day_ < born THEN 'date_before_birth'
        WHEN day_ > current_date THEN 'date_in_future'
        WHEN blank(CODE) THEN 'blank_code'
        WHEN bad_code(CODE) THEN 'invalid_code'
    """


def _events(con, name: str, date_column: str) -> str:
    """SQL for raw event rows joined to their patient."""
    return f"""
        SELECT r.*, p.born, p.died, cal_date(r."{date_column}") AS day_,
               k.pid IS NOT NULL AS known
        FROM (SELECT *, {_duplicate_flag(con, name)} AS is_copy FROM raw_{name}) r
        LEFT JOIN clean_patients p ON p.pid = trim(r.PATIENT)
        LEFT JOIN (SELECT DISTINCT trim(Id) AS pid FROM raw_patients) k
               ON k.pid = trim(r.PATIENT)
    """


def _clean_stop(con, name: str) -> None:
    """A wrong STOP does not invalidate the START, so clear only the STOP."""
    table = f"clean_{name}"
    _note(con, name, "blank_stop_means_ongoing", table, "blank(raw_stop)")
    _note(con, name, "impossible_stop_cleared", table, "stop_day IS NULL AND NOT blank(raw_stop)")
    _note(con, name, "stop_before_start_cleared", table, "stop_day < day_")
    _note(con, name, "kept_dated_after_death", table, "day_ > died")
    con.execute(f"UPDATE {table} SET stop_day = NULL WHERE stop_day < day_")


def _conditions(con) -> None:
    con.execute(
        f"""
        CREATE TABLE stage_conditions AS
        SELECT *, cal_date(STOP) AS stop_day, STOP AS raw_stop,
               CASE {_event_checks("START")} END AS reason
        FROM ({_events(con, "conditions", "START")})
        """
    )
    _split(con, "conditions",
           "trim(PATIENT) AS pid, trim(CODE) AS code, trim(DESCRIPTION) AS description, "
           "born, died, day_, stop_day, raw_stop")
    _clean_stop(con, "conditions")


def _medications(con) -> None:
    descriptions = con.execute(
        "SELECT DISTINCT DESCRIPTION FROM raw_medications WHERE NOT blank(DESCRIPTION)"
    ).fetchall()
    con.execute("CREATE TABLE drug_names (description VARCHAR, generic VARCHAR)")
    if descriptions:  # executemany rejects an empty list
        con.executemany("INSERT INTO drug_names VALUES (?, ?)",
                        [(d, generic_name(d)) for (d,) in descriptions])
    con.execute(
        f"""
        CREATE TABLE stage_medications AS
        SELECT e.*, n.generic, cal_date(e.STOP) AS stop_day, e.STOP AS raw_stop,
               CASE {_event_checks("START")}
                    WHEN n.generic IS NULL OR n.generic = '' THEN 'blank_drug_name'
               END AS reason
        FROM ({_events(con, "medications", "START")}) e
        LEFT JOIN drug_names n ON n.description = e.DESCRIPTION
        """
    )
    _split(con, "medications",
           "trim(PATIENT) AS pid, trim(CODE) AS code, generic, born, died, day_, "
           "stop_day, raw_stop, START AS written")
    _note(con, "medications", "drug_name_made_generic", "clean_medications", "true")
    _note(con, "medications", "time_dropped_written_date_kept", "clean_medications",
          "length(written) > 10")
    _note_repeats(con, "medications", "pid, day_, code", "same_patient_day_drug_kept")
    _clean_stop(con, "medications")


def _unit_table(con) -> None:
    """Configured conversions, plus "keep the most common unit" for other tests."""
    con.execute(
        "CREATE TABLE units (code VARCHAR, unit_in VARCHAR, unit_out VARCHAR, "
        "factor DOUBLE, offset_ DOUBLE, unscaled_below DOUBLE)"
    )
    con.executemany(
        "INSERT INTO units VALUES (?, ?, ?, ?, ?, ?)",
        [
            (code, unit_in, unit_out, *rule)
            for code, (unit_out, rules) in UNIT_RULES.items()
            for unit_in, rule in rules.items()
        ],
    )
    con.execute(
        """
        INSERT INTO units
        SELECT code, unit, unit, 1, 0, NULL FROM (
            SELECT trim(CODE) AS code, coalesce(trim(UNITS), '') AS unit, count(*) AS n
            FROM raw_observations
            WHERE try_cast(VALUE AS DOUBLE) IS NOT NULL
              AND trim(CODE) NOT IN (SELECT code FROM units)
            GROUP BY ALL
        )
        QUALIFY row_number() OVER (PARTITION BY code ORDER BY n DESC, unit) = 1
        """
    )


def _observations(con) -> None:
    _unit_table(con)
    con.execute("CREATE TABLE plausible (test_code VARCHAR, low DOUBLE, high DOUBLE)")
    con.executemany("INSERT INTO plausible VALUES (?, ?, ?)",
                    [(c, lo, hi) for c, (lo, hi) in PLAUSIBLE.items()])
    measured = ", ".join(f"'{code}'" for code in UNIT_RULES)
    con.execute(
        f"""
        CREATE TABLE stage_observations AS
        WITH e AS (
            SELECT *, try_cast(VALUE AS DOUBLE) AS number
            FROM ({_events(con, "observations", "DATE")})
        ), c AS (
            SELECT e.*, u.unit_out, u.code IS NOT NULL AS unit_known,
                   coalesce(trim(e.UNITS), '') AS unit_in,
                   CASE WHEN number < u.unscaled_below THEN number
                        ELSE number * u.factor + u.offset_ END AS converted,
                   number < u.unscaled_below AS relabelled
            FROM e LEFT JOIN units u
              ON u.code = trim(e.CODE) AND u.unit_in = coalesce(trim(e.UNITS), '')
        )
        SELECT c.*,
            CASE {_event_checks("DATE")}
                 WHEN blank(VALUE) THEN 'blank_value'
                 WHEN number IS NULL AND trim(CODE) IN ({measured}) THEN 'value_not_numeric'
                 WHEN number IS NOT NULL AND NOT isfinite(number) THEN 'value_not_finite'
                 WHEN number IS NOT NULL AND NOT unit_known THEN 'unknown_unit'
                 WHEN converted < l.low OR converted > l.high THEN 'implausible_value'
            END AS reason
        FROM c LEFT JOIN plausible l ON l.test_code = trim(c.CODE)
        """
    )
    _split(con, "observations",
           "trim(PATIENT) AS pid, trim(CODE) AS code, trim(DESCRIPTION) AS description, "
           "born, died, day_, converted AS value_num, "
           "CASE WHEN number IS NULL THEN trim(VALUE) END AS value_text, "
           "CASE WHEN number IS NOT NULL THEN nullif(unit_out, '') END AS unit, "
           "unit_in, relabelled, DATE AS written")
    table = "clean_observations"
    _note(con, "observations", "unit_label_converted", table,
          "value_num IS NOT NULL AND unit_in <> coalesce(unit, '') AND NOT coalesce(relabelled, false)")
    _note(con, "observations", "wrong_unit_label_fixed", table, "relabelled")
    _note(con, "observations", "kept_dated_after_death", table, "day_ > died")
    _note(con, "observations", "time_dropped_written_date_kept", table, "length(written) > 10")
    _note_repeats(con, "observations", "pid, written, code", "same_test_same_time_kept")


def _check_totals(con) -> None:
    for name, totals in file_totals(con).items():
        if totals["read"] != totals["kept"] + totals["removed"]:
            raise RuntimeError(f"row totals do not add up for {name}: {totals}")


def file_totals(con) -> dict:
    """Per file: rows parsed, kept, removed, and malformed lines never parsed."""
    def count(sql, *args):
        return con.execute(sql, list(args)).fetchone()[0]

    return {
        name: {
            "read": count(f"SELECT count(*) FROM raw_{name}"),
            "kept": count(f"SELECT count(*) FROM clean_{name}"),
            "removed": count("SELECT count(*) FROM rejections WHERE file = ?", name),
            "malformed": count("SELECT count(*) FROM ingest_rejects WHERE file = ?", name),
        }
        for name in REQUIRED_COLUMNS
    }


