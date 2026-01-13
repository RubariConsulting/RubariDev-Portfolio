# backend/routes/public.py

from fastapi import APIRouter, HTTPException
from bson import ObjectId
from datetime import datetime

from database import forms_collection, submissions_collection
from models import FormOut, SubmissionCreate

public_bp = APIRouter(
    prefix="/forms/public",  # /api/forms/public/...
    tags=["public"],
)


@public_bp.get("/{form_id}", response_model=FormOut)
async def get_public_form(form_id: str):
    try:
        oid = ObjectId(form_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Form not found")

    doc = forms_collection.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Form not found")

    # normalize for FormOut
    doc["id"] = str(doc["_id"])
    doc.pop("_id", None)

    # ensure fields always exist
    if "fields" not in doc or doc["fields"] is None:
        doc["fields"] = []

    return FormOut(**doc)


@public_bp.post("/{form_id}/submit")
async def submit_public_form(form_id: str, payload: SubmissionCreate):
    """Store a public submission for this form."""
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
    result = submissions_collection.insert_one(doc)
    return {"id": str(result.inserted_id)}