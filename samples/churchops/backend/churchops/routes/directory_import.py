# backend/churchops/routes/directory_import.py

from __future__ import annotations

import csv
from datetime import datetime
from io import StringIO
from typing import Dict, Any, List

from flask import request, redirect, url_for
from flask_login import login_required
from markupsafe import escape

from churchops.layout import build_nav
from .directory import (
    directory_bp,
    _load_directory,
    _save_directory,
    _normalize_name,
    _to_dd_mm,
    _parse_birthday_dd_mm,
)

# Simple helper for building HTML alert blocks
def _render_alert(message: str) -> str:
    if not message:
        return ""
    return f"""
    <div class="alert alert-error" style="
        margin-bottom: 1rem;
        padding: 0.75rem 1rem;
        border-radius: 0.5rem;
        border: 1px solid #fecaca;
        background: #fef2f2;
        color: #b91c1c;
        font-size: 0.85rem;
    ">
      {escape(message)}
    </div>
    """


