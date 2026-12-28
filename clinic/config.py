"""Facts about the input layout and the fixed rules. No patient IDs or answers here."""

# file stem -> columns the pipeline cannot work without
REQUIRED_COLUMNS = {
    "patients": ["Id", "BIRTHDATE"],
    "conditions": ["PATIENT", "START", "CODE"],
    "medications": ["PATIENT", "START", "CODE", "DESCRIPTION"],
    "observations": ["PATIENT", "DATE", "CODE", "VALUE", "UNITS"],
}

# Used when present; added as blank columns otherwise.
IDENTIFIER_COLUMNS = [
    "SSN", "DRIVERS", "PASSPORT", "FIRST", "LAST", "MAIDEN", "ADDRESS", "BIRTHPLACE",
]
OPTIONAL_COLUMNS = {
    "patients": ["DEATHDATE", "GENDER", "CITY", "ZIP", *IDENTIFIER_COLUMNS],
    "conditions": ["STOP", "DESCRIPTION"],
    "medications": ["STOP"],
    "observations": ["DESCRIPTION"],
}

# The research question
DIABETES_SNOMED = "44054006"
HBA1C_LOINC = "4548-4"
HBA1C_ABOVE = 5.7  # strictly above, in %
METFORMIN = "metformin"
ADULT_AGE = 18

# One unit per lab test:
#   (LOINC, unit in file) -> (factor, offset, keep_unscaled_below)
# Result = value * factor + offset. `keep_unscaled_below` handles a wrong label:
# the Coherent data tags some globulin results "g/L" although the numbers are
# already g/dL (about 2 to 4; a real g/L globulin is about 20 to 35).
UNIT_RULES = {
    "4548-4": ("%", {"%": (1, 0, None), "mmol/mol": (0.09148, 2.152, None)}),
    "6768-6": ("U/L", {"U/L": (1, 0, None), "[iU]/L": (1, 0, None)}),
    "1742-6": ("U/L", {"U/L": (1, 0, None), "[iU]/L": (1, 0, None)}),
    "1920-8": ("U/L", {"U/L": (1, 0, None), "[iU]/L": (1, 0, None)}),
    "33914-3": (
        "mL/min/{1.73_m2}",
        {"mL/min/{1.73_m2}": (1, 0, None), "mL/min": (1, 0, None)},
    ),
    "10834-0": ("g/dL", {"g/dL": (1, 0, None), "g/L": (0.1, 0, 10)}),
}
# Values outside these limits (after conversion) are rejected.
PLAUSIBLE = {"4548-4": (2.0, 20.0)}

# Privacy
MIN_COUNT = 10  # refuse any count below this, and any group this small
AGE_BANDS = (18, 40, 65)  # the only age cut-offs a query may use
TOP_AGE = 90  # ages above this are stored as this
MAX_SHIFT_DAYS = 365
