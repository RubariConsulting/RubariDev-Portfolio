# backend/routes/submissions.py

from fastapi import APIRouter, HTTPException, Response
from typing import List
from bson import ObjectId
from datetime import datetime
import csv
import io

from database import forms_collection, submissions_collection
from models import SubmissionCreate, SubmissionOut

router = APIRouter()


def _submission_to_out(doc) -> SubmissionOut:
    return SubmissionOut(
        id=str(doc["_id"]),
        form_id=str(doc["form_id"]),
        answers=doc.get("answers", []),
        created_at=doc.get("created_at", datetime.utcnow()).isoformat() + "Z",
    )


@router.get("/{form_id}/submissions", response_model=List[SubmissionOut])
def list_submissions(form_id: str):
    try:
        oid = ObjectId(form_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Form not found")

    if not forms_collection.find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="Form not found")

    docs = list(
        submissions_collection.find({"form_id": oid}).sort("created_at", -1)
    )
    return [_submission_to_out(d) for d in docs]


@router.get("/{form_id}/submissions/export")
def export_submissions_csv(form_id: str):
    """
    Returns CSV of all submissions for a form.
    This is what your 'Download CSV' button will hit.
    """
    try:
        oid = ObjectId(form_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Form not found")

    form = forms_collection.find_one({"_id": oid})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")

    submissions = list(
        submissions_collection.find({"form_id": oid}).sort("created_at", -1)
    )

    # Build CSV in memory
    output = io.StringIO()

    # header: one column per field label + created_at
    field_labels = [f.get("label", f.get("id", "")) for f in form.get("fields", [])]
    writer = csv.writer(output)
    writer.writerow(field_labels + ["submitted_at"])

    for sub in submissions:
        answers_map = {a.get("fieldId") or a.get("id"): a.get("value", "") for a in sub.get("answers", [])}
        row = []
        for field in form.get("fields", []):
            fid = field.get("id")
            row.append(answers_map.get(fid, ""))
        created = sub.get("created_at", datetime.utcnow()).isoformat() + "Z"
        row.append(created)
        writer.writerow(row)

    csv_bytes = output.getvalue().encode("utf-8")
    output.close()

    headers = {
        "Content-Disposition": 'attachment; filename="submissions.csv"'
    }
    return Response(content=csv_bytes, media_type="text/csv", headers=headers)