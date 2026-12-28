# Tiptoe: design

**Flow.** CSVs -> text tables in memory -> cleaning (every row kept or removed
with a reason; totals must add up) -> de-identification -> leak scan -> DuckDB
file -> count-only API and local dashboard. DuckDB: 1.9 million rows, no server.

**Cleaning choices**
- Dates are the calendar date as written; no time-zone conversion.
- 1,249 identical observation rows removed. Near-repeats are kept and counted.
- A blank STOP means ongoing. 70 STOP-before-START values are cleared, row kept.
- Events after death are kept (cause-of-death and yearly quality records).
- One unit per test. 12,773 globulin results labelled g/L hold g/dL numbers, so
  they are relabelled, not divided by ten.

**Privacy.** Only listed columns are published. IDs are keyed hashes (HMAC).
Each patient gets one date offset; ages are computed from true dates first, so
leap years cannot move anyone across age 18. Birth and death dates are not
published. Some "lab values" are ECG images and waveforms: free text is kept
only if 10 or more patients share it. The run publishes nothing if any original
name, address or ID number is found.

**Small groups.** A count is refused if it is under 10, if it leaves out 1 to 9
patients, or if removing the diagnosis, drug or lab filter adds only 1 to 9.

**Queries that together reveal one person (not coded).** The rules above compare
one query only with its own simpler forms. Two allowed queries, sent separately,
can still differ by one patient: on this data, the research question with HbA1c
above 5.7 and above 5.8 is answered both times and differs by exactly one. We
would log each researcher's queries, compare each new patient set with earlier
ones and refuse differences of 1 to 9; for researchers who may collude, add
calibrated noise (differential privacy) with a fixed total budget.

**Own feature.** The sensitivity report re-asks the question with one rule
changed. The idea came from the brief's warning to "look closely": a cleaning
choice only matters if it moves the answer. Counting a same-day HbA1c does;
converting times to IST does not, on this data.

**Limits.** A person with the key and the source files can re-identify. Shifted
dates make calendar-year questions approximate. Brand-only drug names come from
a hand-written list. The age rule removes nobody in this data, so only tests
exercise it. Raw data is held in memory, and the operating system may swap it.
An unclosed quote in a CSV can swallow the lines after it. A file with mixed
line endings is re-read from a temporary copy that is deleted at once.

**Left out, and why.** Logins and rate limits (the dashboard and API listen only
on this machine) and the query log described above (the brief asks for it in
writing).

**AI log.** Claude wrote the plan, code, tests, dashboard and documents. It got
wrong: converting globulin by its unit label (caught by checking value ranges);
treating text results as harmless when some are ECG images (caught by reading
values); a loader that one malformed line could crash (caught by a test).
Changed: Claude had left out a user interface as not scored; I asked for a live
dashboard. Full log: AI_LOG.md.
