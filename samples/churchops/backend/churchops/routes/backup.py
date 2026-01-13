# backend/churchops/routes/backup.py

from __future__ import annotations

import io
import zipfile
from datetime import date
from pathlib import Path

from flask import Blueprint, send_file, session
from flask_login import login_required

from churchops.access_control import permission_required
from churchops.layout import build_nav

backup_bp = Blueprint("backup", __name__)

# Folder where all the JSON lives
BASE_DIR = Path(__file__).resolve().parents[1]

JSON_FILES = [
    BASE_DIR / "attendance_data.json",
    BASE_DIR / "hf_attendance_data.json",
    BASE_DIR / "collections_data.json",
    BASE_DIR / "expenses_data.json",
    BASE_DIR / "volunteers_data.json",
    BASE_DIR / "directory_data.json",
    BASE_DIR / "users.json",
    BASE_DIR / "access_control.json",
]


# -----------------------------
# Language / translations (EN / FR)
# -----------------------------
def _lang() -> str:
    try:
        return str(session.get("lang") or "en").lower()
    except Exception:
        return "en"


_TRANSLATIONS_FR = {
    "Data backup – ChurchOps": "Sauvegarde des données – ChurchOps",
    "Data backup": "Sauvegarde des données",
    "Download a ZIP file containing all ChurchOps JSON data files": "Téléchargez un fichier ZIP contenant toutes les données JSON de ChurchOps",
    "(attendance, collections, expenses, volunteers, users, etc).": "(présence, collectes, dépenses, bénévoles, utilisateurs, etc.).",
    "This is a quick, manual backup of your": "Ceci est une sauvegarde rapide et manuelle de vos",
    "data.": "données.",
    "Store it somewhere safe (e.g. external drive, cloud storage).": "Conservez-la dans un endroit sûr (ex. disque externe, stockage cloud).",
    "Download data backup": "Télécharger la sauvegarde",
    "Back to settings": "Retour aux paramètres",
}


def _apply_i18n(html: str) -> str:
    if _lang() != "fr":
        return html
    for en, fr in _TRANSLATIONS_FR.items():
        html = html.replace(en, fr)
    return html


@backup_bp.route("/backup")
@login_required
@permission_required("settings", "view")
def backup_page():
    """
    Show a simple backup page: explains and gives a download button.
    """
    nav_html = build_nav("settings")

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Data backup – ChurchOps</title>
  <link rel="stylesheet" href="/static/style.css?v=4">
</head>
<body>
{nav_html}
<div class="page-container">
  <h1>Data backup</h1>
  <p class="subtitle">
    Download a ZIP file containing all ChurchOps JSON data files
    (attendance, collections, expenses, volunteers, users, etc).
  </p>

  <div class="page-card">
    <p>
      This is a quick, manual backup of your <code>.json</code> data.
      Store it somewhere safe (e.g. external drive, cloud storage).
    </p>

    <div class="form-actions">
      <a class="btn btn-primary" href="/backup/download">
        Download data backup
      </a>
      <a class="btn" href="/settings/access-control">Back to settings</a>
    </div>
  </div>
</div>
</body>
</html>
"""
    html = _apply_i18n(html)
    return html


@backup_bp.route("/backup/download")
@login_required
@permission_required("settings", "view")
def backup_download():
    """
    Build an in-memory ZIP containing all JSON data files and return
    it as a downloadable attachment.
    """
    mem = io.BytesIO()

    with zipfile.ZipFile(mem, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in JSON_FILES:
            if path.exists():
                # Use just the filename inside the zip
                zf.write(path, arcname=path.name)

    mem.seek(0)
    filename = f"churchops_backup_{date.today().isoformat()}.zip"

    return send_file(
        mem,
        mimetype="application/zip",
        as_attachment=True,
        download_name=filename,
    )
