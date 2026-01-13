# backend/churchops/csv_export.py

"""
Utility helpers to export ChurchOps JSON data files as CSV responses.
Used by Collections, Expenses, Attendance and Fellowships routes.
"""

from __future__ import annotations

import csv
import io
import json
import os
from typing import List, Dict, Any

from flask import Response


BASE_DIR = os.path.dirname(__file__)


def _load_json(relative_name: str) -> List[Dict[str, Any]]:
    """
    Load a JSON list from a file under backend/churchops.
    If the file doesn't exist or is invalid, return an empty list.
    """
    path = os.path.join(BASE_DIR, relative_name)

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

    if not isinstance(data, list):
        return []

    return data


def _to_csv_bytes(rows: List[Dict[str, Any]]) -> bytes:
    """
    Convert list[dict] rows to CSV (UTF-8) and return as bytes.
    Column headers are derived from all keys across rows.
    """
    output = io.StringIO()

    if not rows:
        # Empty CSV with no rows
        writer = csv.writer(output)
        writer.writerow([])
        return output.getvalue().encode("utf-8")

    # Collect all keys from all rows to form the header
    fieldnames = sorted({key for row in rows for key in row.keys()})

    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)

    return output.getvalue().encode("utf-8")


def export_json_to_csv_response(relative_json: str, download_name: str) -> Response:
    """
    Helper used by individual routes.

    relative_json: e.g. "collection_data.json"
    download_name: e.g. "collections.csv"
    """
    rows = _load_json(relative_json)
    csv_bytes = _to_csv_bytes(rows)

    response = Response(csv_bytes, mimetype="text/csv; charset=utf-8")
    response.headers["Content-Disposition"] = f'attachment; filename="{download_name}"'
    return response