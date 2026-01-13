# backend/routes/submissions.py

from fastapi import APIRouter, HTTPException
from typing import List
from bson import ObjectId
from datetime import datetime

from database import forms_collection, submissions_collection
from models import SubmissionCreate, SubmissionOut

submissions_bp = APIRouter()


def submission_to_out(doc) -> SubmissionOut:
    return SubmissionOut(
        id=str(doc["_id"]),
        form_id=doc["form_id"],
        answers=doc.get("answers", {}),
        created_at=doc.get("created_at", ""),
    )


def _ensure_form_exists(form_id: str) -> None:
    try:
        oid = ObjectId(form_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Form not found")

    if not forms_collection.find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="Form not found")


# -------------------------------
# LIST SUBMISSIONS (ADMIN)
# -------------------------------
@submissions_bp.get("/forms/{form_id}/submissions", response_model=List[SubmissionOut])
def list_submissions(form_id: str):
    _ensure_form_exists(form_id)

    docs = list(submissions_collection.find({"form_id": form_id}).sort("created_at", -1))
    return [submission_to_out(d) for d in docs]


# -------------------------------
# CREATE SUBMISSION (ADMIN/INTERNAL)  ✅ matches frontend api.js
# POST /api/forms/{form_id}/submissions
# -------------------------------
@submissions_bp.post("/forms/{form_id}/submissions", response_model=SubmissionOut)
def create_submission(form_id: str, payload: SubmissionCreate):
    _ensure_form_exists(form_id)

    now = datetime.utcnow().isoformat() + "Z"
    doc = {
        "form_id": form_id,
        "answers": payload.answers,
        "created_at": now,
    }

    res = submissions_collection.insert_one(doc)
    doc["_id"] = res.inserted_id
    return submission_to_out(doc)


# -------------------------------
# PUBLIC SUBMIT (legacy endpoint you were testing)
# POST /api/forms/{form_id}/submit
# -------------------------------
@submissions_bp.post("/forms/{form_id}/submit", response_model=SubmissionOut, include_in_schema=False)
def submit_form(form_id: str, payload: SubmissionCreate):
    return create_submission(form_id, payload)