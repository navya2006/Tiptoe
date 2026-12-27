# AI log

Add your own entries. Record only what really happened.

**Used AI (Claude) for:** reading the brief, proposing the design and plan,
profiling the data, writing the code, tests and first draft of the documents.

**What the AI got wrong, and how it was caught**

| What | Caught by | Fix |
|---|---|---|
| First plan converted units by their label, which would have divided 12,773 globulin values by ten | profiling value ranges | relabel values already in g/dL |
| First outline treated text results as harmless; some are ECG images | profiling the values | keep only text shared by 10+ patients |
| First query joined two columns both named `code` | first full run | renamed one |
| Loader guessed the CSV layout, so one malformed line crashed the run | bad-line test | layout read from the header |
| Mixed line endings still crashed it | same test | retry on a normalised temporary copy |
| "Vitamin B 12" became "vitamin b" | reading the list of drug names | do not treat 12 as a strength |
| A test expected a count that the privacy rule rightly refused | test run | larger test data |
| An empty medications file crashed the run | stress test | skip the insert when empty |
| One non-UTF-8 byte crashed the run | stress test | bad lines are now logged |
| Refusal rules miss two queries that differ by one patient | comparing query variants | documented as a limit |

**What I changed or rejected:** _write this yourself as you review the code._

**Ideas that came from the AI:** pipeline shape, ages before date shifting,
the sensitivity report.
