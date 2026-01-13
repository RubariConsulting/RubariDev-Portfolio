# backend/churchops/services/csv_export.py

from __future__ import annotations

import json
from pathlib import Path
from io import StringIO
import csv
from typing import Any, Dict, List

from flask import Response, current_app, g

BASE_DIR = Path(__file__).resolve().parents[1]  # backend/churchops


# Map dataset keys -> JSON file + columns to export
# (header, json_key) pairs
DATASET_CONFIG = {
    "collections": {
        "file": BASE_DIR / "collections_data.json",
        "fields": [
            ("Date", "service_date"),
            ("Service Type", "service_type"),
            ("Category", "category"),
            ("Amount", "amount"),
            ("Note", "note"),
        ],
    },
    "expenses": {
        "file": BASE_DIR / "expenses_data.json",
        "fields": [
            ("Date", "date"),
            ("Category", "category"),
            ("Description", "description"),  # keep for future use
            ("Amount", "amount"),
            ("Note", "note"),
        ],
    },
    "attendance": {
        "file": BASE_DIR / "attendance_data.json",
        "fields": [
            ("Date", "service_date"),
            ("Service Type", "service_type"),
            ("Adults", "adults"),
            ("Teens", "teens"),
            ("Children", "children"),
            ("Newcomers", "newcomers"),
            ("Total", "total"),
        ],
    },
    # ✅ House Fellowship ATTENDANCE
    "hf_attendance": {
        "file": BASE_DIR / "hf_attendance_data.json",
        "fields": [
            ("Date", "service_date"),
            ("Fellowship", "fellowship_name"),
            ("Adults", "adults"),
            ("Teens", "teens"),
            ("Children", "children"),
            ("Newcomers", "newcomers"),
            ("Total", "total"),
        ],
    },
    # Optional: House Fellowship locations
    "house_fellowships": {
        "file": BASE_DIR / "house_fellowships_data.json",
        "fields": [
            ("Name", "name"),
            ("Address", "address"),
            ("Latitude", "lat"),
            ("Longitude", "lon"),
        ],
    },
    # ✅ Volunteers export, matching your JSON schema (Option C style)
    "volunteers": {
        "file": BASE_DIR / "volunteers_data.json",
        "fields": [
            ("S/N", "S/N"),
            ("Name", "Name"),
            ("Title", "Title"),
            ("First name", "First name"),
            ("Last name", "Last name"),
            ("Initial", "Initial"),
            ("Departments", "Departments"),
            ("Role", "Role"),
        ],
    },
}


# -----------------------------
# Tenant-scoped resolution
# -----------------------------
def _tenant_slug() -> str:
    try:
        tid = getattr(g, "tenant_id", None) or "demo"
        tid = str(tid).strip().lower()
        return tid or "demo"
    except Exception:
        return "demo"


def _tenant_dir() -> Path:
    try:
        base = Path(current_app.instance_path)
    except Exception:
        base = Path(".") / "instance"

    tenant_dir = base / "tenants" / _tenant_slug()
    tenant_dir.mkdir(parents=True, exist_ok=True)
    return tenant_dir


def _tenant_scoped_json_path(shared_path: Path) -> Path:
    """
    For a shared file like backend/churchops/expenses_data.json,
    use instance/tenants/<tenant_slug>/expenses_data.json
    """
    return _tenant_dir() / shared_path.name


def _load_json_records(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def export_csv_response(dataset_key: str) -> Response:
    """
    Generic CSV exporter (tenant-scoped).

    dataset_key must be one of:
      - 'collections'
      - 'expenses'
      - 'attendance'
      - 'hf_attendance'
      - 'house_fellowships'
      - 'volunteers'
    """
    cfg = DATASET_CONFIG.get(dataset_key)
    if not cfg:
        return Response(
            f"Unknown dataset: {dataset_key!r}",
            status=400,
            mimetype="text/plain",
        )

    shared_json_path: Path = cfg["file"]
    fields = cfg["fields"]

    # ✅ tenant-first
    tenant_json_path = _tenant_scoped_json_path(shared_json_path)

    # Backwards compatibility:
    # If tenant file doesn't exist yet, fallback to the shared file.
    records = _load_json_records(tenant_json_path)
    if not records:
        records = _load_json_records(shared_json_path)

    # Build CSV in memory
    output = StringIO()
    writer = csv.writer(output)

    # header row
    headers = [h for (h, _key) in fields]
    writer.writerow(headers)

    # data rows
    for rec in records:
        if not isinstance(rec, dict):
            continue
        row = [rec.get(json_key, "") for (_header, json_key) in fields]
        writer.writerow(row)

    csv_data = output.getvalue()
    output.close()

    filename = f"{dataset_key}.csv"

    return Response(
        csv_data,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )