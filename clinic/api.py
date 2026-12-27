"""HTTP layer over query.py. No endpoint returns rows.

    uvicorn clinic.api:app          (listens on 127.0.0.1 only)

Reads output/ unless the CLINIC_OUT environment variable names another folder.
"""
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict

from . import query

app = FastAPI(title="Mini Clinical Data Platform")


class CountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are an error

    diagnosis: str | None = None
    drug: str | None = None
    lab: str | None = None
    op: str | None = None
    value: float | None = None
    after_first_drug: bool = False
    min_age_at_first_drug: int | None = None


def _answer(cohort: query.Cohort) -> dict:
    out_dir = Path(os.environ.get("CLINIC_OUT", "output"))
    try:
        return {"patients": query.count(out_dir, cohort)}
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
