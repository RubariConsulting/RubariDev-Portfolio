# backend/routes/forms.py

from fastapi import APIRouter, HTTPException
from typing import List
from bson import ObjectId
from datetime import datetime

from pymongo import ReturnDocument

from database import forms_collection
from models import FormCreate, FormUpdate, FormOut, FormField

forms_bp = APIRouter()


def form_to_out(doc) -> FormOut:
    return FormOut(
        id=str(doc["_id"]),
        title=doc.get("title", ""),
        fields=[FormField(**f) for f in doc.get("fields", [])],
    )


def _normalize_fields(raw_fields):
    """
    Ensures dropdown options persist correctly:
    - dropdown -> options always list[str]
    - non-dropdown -> remove options key
    """
    normalized = []
    for f in (raw_fields or []):
        fd = f.dict() if hasattr(f, "dict") else dict(f)

        ftype = fd.get("type") or "text"

        if ftype == "dropdown":
            opts = fd.get("options")
            if not isinstance(opts, list):
                opts = []
            # force list[str] and strip empties
            opts = [str(x).strip() for x in opts if str(x).strip()]
            fd["options"] = opts
        else:
            fd.pop("options", None)

        normalized.append(fd)

    return normalized


# ----------------------------
# LIST FORMS (support trailing slash + no slash)
# ----------------------------
@forms_bp.get("/forms", response_model=List[FormOut])
@forms_bp.get("/forms/", response_model=List[FormOut], include_in_schema=False)
def list_forms():
    docs = list(forms_collection.find().sort("created_at", -1))
    return [form_to_out(d) for d in docs]


# ----------------------------
# CREATE FORM (support trailing slash + no slash)
# ----------------------------
@forms_bp.post("/forms", response_model=FormOut)
@forms_bp.post("/forms/", response_model=FormOut, include_in_schema=False)
def create_form(payload: FormCreate):
    now = datetime.utcnow().isoformat() + "Z"

    doc = {
        "title": payload.title,
        "fields": _normalize_fields(payload.fields),
        "created_at": now,
        "updated_at": now,
    }

    res = forms_collection.insert_one(doc)
    doc["_id"] = res.inserted_id
    return form_to_out(doc)


# ----------------------------
# GET SINGLE FORM
# ----------------------------
@forms_bp.get("/forms/{form_id}", response_model=FormOut)
def get_form(form_id: str):
    try:
        oid = ObjectId(form_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Form not found")

    doc = forms_collection.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Form not found")

    return form_to_out(doc)


# ----------------------------
# UPDATE FORM
# ----------------------------
@forms_bp.put("/forms/{form_id}", response_model=FormOut)
def update_form(form_id: str, payload: FormUpdate):
    try:
        oid = ObjectId(form_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Form not found")

    updates = {}
    if payload.title is not None:
        updates["title"] = payload.title

    if payload.fields is not None:
        updates["fields"] = _normalize_fields(payload.fields)

    if not updates:
        doc = forms_collection.find_one({"_id": oid})
        if not doc:
            raise HTTPException(status_code=404, detail="Form not found")
        return form_to_out(doc)

    updates["updated_at"] = datetime.utcnow().isoformat() + "Z"

    doc = forms_collection.find_one_and_update(
        {"_id": oid},
        {"$set": updates},
        return_document=ReturnDocument.AFTER,
    )

    if not doc:
        raise HTTPException(status_code=404, detail="Form not found")

    return form_to_out(doc)


# ----------------------------
# DELETE FORM
# ----------------------------
@forms_bp.delete("/forms/{form_id}")
def delete_form(form_id: str):
    try:
        oid = ObjectId(form_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Form not found")

    res = forms_collection.delete_one({"_id": oid})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Form not found")

    return {"status": "deleted"}