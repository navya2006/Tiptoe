"""HTTP layer: the dashboard and the count API. No endpoint returns patient rows.

    python dashboard.py --data FOLDER     (listens on 127.0.0.1 only)

Reads output/ unless the CLINIC_OUT environment variable names another folder.
"""
import json
import os
from pathlib import Path

import duckdb
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict

from . import badinputs, query

app = FastAPI(title="Tiptoe")
PAGE = Path(__file__).parent / "web" / "index.html"


class CountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are an error

    diagnosis: str | None = None
    drug: str | None = None
    lab: str | None = None
    op: str | None = None
    value: float | None = None
    after_first_drug: bool = False
    min_age_at_first_drug: int | None = None


def _out_dir() -> Path:
    return Path(os.environ.get("CLINIC_OUT", "output"))


def _answer(cohort: query.Cohort) -> dict:
    try:
        return {"patients": query.count(_out_dir(), cohort)}
    except query.Refused as refusal:
        raise HTTPException(403, str(refusal)) from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


@app.post("/count")
def count(request: CountRequest) -> dict:
    return _answer(query.Cohort(**request.model_dump()))


@app.get("/research-question")
def research_question() -> dict:
    return _answer(query.RESEARCH_QUESTION)


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(PAGE)


@app.get("/api/overview")
def overview() -> dict:
    """Everything the dashboard shows on load. Aggregates only."""
    out = _out_dir()
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    report = (out / "sensitivity.txt").read_text(encoding="utf-8").splitlines()
    with duckdb.connect(str(out / "clean.duckdb"), read_only=True) as con:
        tables = {
            name: [row[0] for row in con.execute(f"DESCRIBE {name}").fetchall()]
            for (name,) in con.execute("SHOW TABLES").fetchall()
        }
    return {
        "funnel": query.funnel(out),
        "files": summary["files"],
        "rules": summary["rules"],
        "sensitivity": [line[2:].split(": ", 1) for line in report if line.startswith("- ")],
        "options": query.options(out),
        "tables": tables,
        "privacy_example": badinputs.privacy_example(),
    }


@app.post("/api/bad-inputs")
def bad_inputs() -> list[dict]:
    return badinputs.run_all()
