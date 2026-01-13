# backend/routes/public.py

from fastapi import APIRouter, HTTPException
from bson import ObjectId
from datetime import datetime

from database import forms_collection, submissions_collection
from models import FormOut, FormField, SubmissionCreate, SubmissionOut

public_bp = APIRouter()


def form_to_out(doc) -> FormOut:
    return FormOut(
        id=str(doc["_id"]),
        title=doc["title"],
        description=doc.get("description", ""),
        fields=[FormField(**f) for f in doc.get("fields", [])],
        created_at=doc.get("created_at", ""),
        updated_at=doc.get("updated_at", ""),
    )


def submission_to_out(doc) -> SubmissionOut:
    return SubmissionOut(
        id=str(doc["_id"]),
        form_id=doc["form_id"],
        answers=doc.get("answers", {}),
        created_at=doc.get("created_at", ""),
    )


@public_bp.get("/{form_id}", response_model=FormOut)
def get_public_form(form_id: str):
    """Public endpoint to fetch a form definition."""
    try:
        oid = ObjectId(form_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Form not found")

    doc = forms_collection.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Form not found")

    return form_to_out(doc)


@public_bp.post("/{form_id}/submit", response_model=SubmissionOut)
def submit_public_form(form_id: str, payload: SubmissionCreate):
    """Public endpoint to submit answers for a form."""
    try:
        oid = ObjectId(form_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Form not found")

    if not forms_collection.find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="Form not found")

    now = datetime.utcnow().isoformat() + "Z"
    doc = {
        "form_id": form_id,
        "answers": payload.answers,
        "created_at": now,
    }

    res = submissions_collection.insert_one(doc)
    doc["_id"] = res.inserted_id
    return submission_to_out(doc)