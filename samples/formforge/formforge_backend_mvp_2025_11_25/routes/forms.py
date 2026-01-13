# backend/routes/forms.py

from fastapi import APIRouter, HTTPException
from typing import List
from bson import ObjectId
from datetime import datetime

from database import forms_collection
from models import FormCreate, FormUpdate, FormOut, FormField

forms_bp = APIRouter()


def form_to_out(doc) -> FormOut:
    return FormOut(
        id=str(doc["_id"]),
        title=doc["title"],
        description=doc.get("description", ""),
        fields=[FormField(**f) for f in doc.get("fields", [])],
        created_at=doc.get("created_at", ""),
        updated_at=doc.get("updated_at", ""),
    )


@forms_bp.get("/", response_model=List[FormOut])
def list_forms():
    docs = list(forms_collection.find().sort("created_at", -1))
    return [form_to_out(d) for d in docs]


@forms_bp.post("/", response_model=FormOut)
def create_form(payload: FormCreate):
    now = datetime.utcnow().isoformat() + "Z"
    doc = {
        "title": payload.title,
        "description": payload.description,
        "fields": [f.dict() for f in payload.fields],
        "created_at": now,
        "updated_at": now,
    }
    res = forms_collection.insert_one(doc)
    doc["_id"] = res.inserted_id
    return form_to_out(doc)


@forms_bp.get("/{form_id}", response_model=FormOut)
def get_form(form_id: str):
    try:
        oid = ObjectId(form_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Form not found")

    doc = forms_collection.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Form not found")

    return form_to_out(doc)


@forms_bp.put("/{form_id}", response_model=FormOut)
def update_form(form_id: str, payload: FormUpdate):
    try:
        oid = ObjectId(form_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Form not found")

    updates = {}
    if payload.title is not None:
        updates["title"] = payload.title
    if payload.description is not None:
        updates["description"] = payload.description
    if payload.fields is not None:
        updates["fields"] = [f.dict() for f in payload.fields]

    if not updates:
        # Nothing to update; just return the existing form
        doc = forms_collection.find_one({"_id": oid})
        if not doc:
            raise HTTPException(status_code=404, detail="Form not found")
        return form_to_out(doc)

    updates["updated_at"] = datetime.utcnow().isoformat() + "Z"

    result = forms_collection.find_one_and_update(
        {"_id": oid},
        {"$set": updates},
        return_document=True,
    )

    if not result:
        raise HTTPException(status_code=404, detail="Form not found")

    return form_to_out(result)


@forms_bp.delete("/{form_id}")
def delete_form(form_id: str):
    try:
        oid = ObjectId(form_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Form not found")

    res = forms_collection.delete_one({"_id": oid})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Form not found")

    return {"status": "deleted"}