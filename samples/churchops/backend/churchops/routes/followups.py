# backend/churchops/routes/followups.py

from __future__ import annotations

import json
from pathlib import Path
from datetime import date
from typing import Any, Dict, List

from flask import Blueprint, request, redirect, url_for, session, current_app, g
from flask_login import login_required

from churchops.layout import wrap_page
from churchops.access_control.permissions import permission_required

followups_bp = Blueprint("followups", __name__)

BASE_DIR = Path(__file__).resolve().parents[1]  # backend/churchops

# Legacy (global) fallback – keep, but do NOT prefer
DATA_FILE = BASE_DIR / "followups_data.json"

# -----------------------------
# i18n helpers
# -----------------------------


def _lang() -> str:
    try:
        v = (session.get("lang") or "en").strip().lower()
        return v if v in ("en", "fr") else "en"
    except Exception:
        return "en"


def _t(en: str, fr: str) -> str:
    return fr if _lang() == "fr" else en


# -----------------------------
# Tenant-scoped storage
# -----------------------------


def _tenant_slug() -> str:
    try:
        slug = getattr(g, "tenant_slug", None)
        if slug:
            s = str(slug).strip().lower()
            return s or "demo"
    except Exception:
        pass

    try:
        tid = getattr(g, "tenant_id", None)
        if tid is not None:
            s = str(tid).strip().lower()
            if s and not s.isdigit():
                return s
    except Exception:
        pass

    try:
        st = session.get("tenant_slug") or session.get("tenant_id")
        if st:
            s = str(st).strip().lower()
            if s and not s.isdigit():
                return s
    except Exception:
        pass

    return "demo"


def _tenant_dir() -> Path:
    try:
        base = Path(current_app.instance_path)
    except Exception:
        base = Path(".") / "instance"

    td = base / "tenants" / _tenant_slug()
    td.mkdir(parents=True, exist_ok=True)
    return td


def _tenant_file(filename: str) -> Path:
    return _tenant_dir() / filename


TENANT_DATA_FILE = "followups_data.json"

# ---------- helpers ----------


def load_followups() -> List[Dict[str, Any]]:
    tenant_path = _tenant_file(TENANT_DATA_FILE)

    if tenant_path.exists():
        try:
            with tenant_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []

    if DATA_FILE.exists():
        try:
            with DATA_FILE.open("r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []

    return []


def save_followups(records: List[Dict[str, Any]]) -> None:
    tenant_path = _tenant_file(TENANT_DATA_FILE)
    try:
        tenant_path.parent.mkdir(parents=True, exist_ok=True)
        with tenant_path.open("w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _next_id(records: List[Dict[str, Any]]) -> str:
    if not records:
        return "F-0001"

    nums = []
    for r in records:
        rid = str(r.get("id", "")).strip()
        if rid.startswith("F-"):
            try:
                nums.append(int(rid.split("-")[1]))
            except Exception:
                continue
    n = max(nums) + 1 if nums else 1
    return f"F-{n:04d}"


def _status_label(value: str) -> str:
    mapping = {
        "open": _t("Open", "Ouvert"),
        "in_progress": _t("In progress", "En cours"),
        "done": _t("Closed", "Fermé"),
    }
    return mapping.get(value, _t("Open", "Ouvert"))


# ---------- dashboard ----------


@followups_bp.route("/followups")
@login_required
@permission_required("followups", "view")
def followups_dashboard():
    records = load_followups()

    total = len(records)
    open_count = sum(1 for r in records if r.get("status", "open") == "open")
    in_progress = sum(1 for r in records if r.get("status") == "in_progress")
    done = sum(1 for r in records if r.get("status") == "done")

    sorted_records = sorted(
        records,
        key=lambda r: r.get("created_date", "") or "",
        reverse=True,
    )

    if not sorted_records:
        rows_html = f"""
        <tr>
          <td colspan="8" class="empty-row">
            {_t("No follow-up records yet. Click “Add follow-up” to create one.",
                "Aucun suivi pour le moment. Cliquez sur « Ajouter un suivi » pour en créer un.")}
          </td>
        </tr>
        """
    else:
        rows = []
        for r in sorted_records:
            rec_id = r.get("id", "")
            rows.append(
                f"""
            <tr>
              <td>{r.get("name","")}</td>
              <td>{r.get("category","")}</td>
              <td>{r.get("assigned_to","")}</td>
              <td>{_status_label(r.get("status","open"))}</td>
              <td>{r.get("last_contact_date","")}</td>
              <td>{r.get("phone","")}</td>
              <td>{r.get("note","")}</td>
              <td>
                <a href="/followups/{rec_id}/edit" class="btn-sm">{_t("Update","Modifier")}</a>
              </td>
            </tr>
            """
            )
        rows_html = "\n".join(rows)

    body_html = f"""
<div class="page-container">
  <h1>{_t("Follow-up Dashboard","Tableau de suivi")}</h1>
  <p class="subtitle">
    {_t("Track newcomers, absentees and members who need follow-up.",
        "Suivez les nouveaux, les absents et les membres nécessitant un suivi.")}
  </p>

  <div class="summary-cards summary-cards-4">
    <div class="summary-card">
      <h3>{_t("Total follow-ups","Total des suivis")}</h3>
      <div class="value">{total}</div>
      <p class="muted">{_t("All records","Tous les enregistrements")}</p>
    </div>
    <div class="summary-card">
      <h3>{_t("Open","Ouvert")}</h3>
      <div class="value">{open_count}</div>
      <p class="muted">{_t("Needs attention","Nécessite une attention")}</p>
    </div>
    <div class="summary-card">
      <h3>{_t("In progress","En cours")}</h3>
      <div class="value">{in_progress}</div>
      <p class="muted">{_t("Being worked on","En traitement")}</p>
    </div>
    <div class="summary-card summary-card-total">
      <h3>{_t("Closed","Fermé")}</h3>
      <div class="value">{done}</div>
      <p class="muted">{_t("Marked done","Terminé")}</p>
    </div>
  </div>

  <div class="toolbar">
    <span>{total} {_t("record(s)","enregistrement(s)")}</span>
    <a href="/followups/new" class="btn btn-primary">{_t("Add follow-up","Ajouter un suivi")}</a>
  </div>

  <div class="entries-table-wrapper">
    <table class="entries-table">
      <thead>
        <tr>
          <th>{_t("Name","Nom")}</th>
          <th>{_t("Category","Catégorie")}</th>
          <th>{_t("Assigned to","Assigné à")}</th>
          <th>{_t("Status","Statut")}</th>
          <th>{_t("Last contact","Dernier contact")}</th>
          <th>{_t("Phone","Téléphone")}</th>
          <th>{_t("Note","Note")}</th>
          <th>{_t("Actions","Actions")}</th>
        </tr>
      </thead>
      <tbody>
        {rows_html}
      </tbody>
    </table>
  </div>
</div>
"""
    return wrap_page(_t("Follow-ups – ChurchOps","Suivis – ChurchOps"), "followups", body_html)


# ---------- create form ----------


@followups_bp.route("/followups/new", methods=["GET", "POST"])
@login_required
@permission_required("followups", "edit")
def followups_new():
    if request.method == "POST":
        records = load_followups()

        today_iso = date.today().isoformat()

        name = (request.form.get("name") or "").strip()
        phone = (request.form.get("phone") or "").strip()
        email = (request.form.get("email") or "").strip()
        category = (request.form.get("category") or "").strip()
        assigned_to = (request.form.get("assigned_to") or "").strip()
        status = request.form.get("status") or "open"
        last_contact_date = request.form.get("last_contact_date") or today_iso
        note = (request.form.get("note") or "").strip()

        new_record = {
            "id": _next_id(records),
            "name": name,
            "phone": phone,
            "email": email,
            "category": category,
            "assigned_to": assigned_to,
            "status": status,
            "last_contact_date": last_contact_date,
            "created_date": today_iso,
            "note": note,
        }

        records.append(new_record)
        save_followups(records)

        return redirect(url_for("followups.followups_dashboard"))

    today_iso = date.today().isoformat()

    body_html = f"""
<div class="page-container">

  <h1>{_t("New Follow-up","Nouveau suivi")}</h1>
  <p class="subtitle">
    {_t("Capture someone who needs follow-up so they are not forgotten.",
        "Enregistrez une personne nécessitant un suivi afin qu’elle ne soit pas oubliée.")}
  </p>

  <form method="post" class="form-card">

    <div class="form-row">
      <label for="name">{_t("Name","Nom")} *</label>
      <input type="text" id="name" name="name" required />
    </div>

    <div class="form-row">
      <label for="category">{_t("Category","Catégorie")}</label>
      <select id="category" name="category">
        <option value="">{_t("-- Select category --","-- Sélectionner une catégorie --")}</option>
        <option value="Newcomer">{_t("Newcomer","Nouveau")}</option>
        <option value="Absentee">{_t("Absentee","Absent")}</option>
        <option value="Counselling">{_t("Counselling","Accompagnement")}</option>
        <option value="Welfare">{_t("Welfare","Bien-être")}</option>
        <option value="Other">{_t("Other","Autre")}</option>
      </select>
    </div>

    <div class="form-grid">
      <div class="form-row">
        <label for="phone">{_t("Phone","Téléphone")}</label>
        <input type="text" id="phone" name="phone" />
      </div>
      <div class="form-row">
        <label for="email">{_t("Email","Email")}</label>
        <input type="text" id="email" name="email" />
      </div>
    </div>

    <div class="form-row">
      <label for="assigned_to">{_t("Assigned to","Assigné à")}</label>
      <input
        type="text"
        id="assigned_to"
        name="assigned_to"
        placeholder="{_t("Who will follow up?","Qui assurera le suivi ?")}"
      />
    </div>

    <div class="form-grid">
      <div class="form-row">
        <label for="status">{_t("Status","Statut")}</label>
        <select id="status" name="status">
          <option value="open">{_t("Open","Ouvert")}</option>
          <option value="in_progress">{_t("In progress","En cours")}</option>
          <option value="done">{_t("Closed","Fermé")}</option>
        </select>
      </div>
      <div class="form-row">
        <label for="last_contact_date">{_t("Last contact date","Dernier contact")}</label>
        <input
          type="date"
          id="last_contact_date"
          name="last_contact_date"
          value="{today_iso}"
        />
      </div>
    </div>

    <div class="form-row">
      <label for="note">{_t("Note","Note")}</label>
      <textarea id="note" name="note" rows="3"></textarea>
    </div>

    <div class="form-actions">
      <button type="submit" class="btn btn-primary">{_t("Save follow-up","Enregistrer le suivi")}</button>
      <a href="/followups" class="btn">{_t("Cancel","Annuler")}</a>
    </div>

  </form>
</div>
"""
    return wrap_page(_t("Add follow-up – ChurchOps","Ajouter un suivi – ChurchOps"), "followups", body_html)


# ---------- edit/update form ----------


@followups_bp.route("/followups/<record_id>/edit", methods=["GET", "POST"])
@login_required
@permission_required("followups", "edit")
def followups_edit(record_id: str):
    records = load_followups()
    record = next((r for r in records if str(r.get("id")) == str(record_id)), None)

    if not record:
        return redirect(url_for("followups.followups_dashboard"))

    if request.method == "POST":
        today_iso = date.today().isoformat()

        record["name"] = (request.form.get("name") or "").strip()
        record["phone"] = (request.form.get("phone") or "").strip()
        record["email"] = (request.form.get("email") or "").strip()
        record["category"] = (request.form.get("category") or "").strip()
        record["assigned_to"] = (request.form.get("assigned_to") or "").strip()
        record["status"] = request.form.get("status") or record.get("status", "open")
        record["last_contact_date"] = (
            request.form.get("last_contact_date")
            or record.get("last_contact_date")
            or today_iso
        )
        record["note"] = (request.form.get("note") or "").strip()

        save_followups(records)
        return redirect(url_for("followups.followups_dashboard"))

    name = record.get("name", "")
    phone = record.get("phone", "")
    email = record.get("email", "")
    category = record.get("category", "")
    assigned_to = record.get("assigned_to", "")
    status = record.get("status", "open")
    last_contact_date = record.get("last_contact_date") or date.today().isoformat()
    note = record.get("note", "")

    def _opt(val: str, label_en: str, label_fr: str) -> str:
        return f'<option value="{val}" {"selected" if status == val else ""}>{_t(label_en,label_fr)}</option>'

    body_html = f"""
<div class="page-container">

  <h1>{_t("Edit Follow-up","Modifier le suivi")}</h1>
  <p class="subtitle">
    {_t("Update the status, last contact date, and notes for this follow-up.",
        "Mettez à jour le statut, la date du dernier contact et les notes de ce suivi.")}
  </p>

  <form method="post" class="form-card">

    <div class="form-row">
      <label for="name">{_t("Name","Nom")} *</label>
      <input type="text" id="name" name="name" required value="{name}" />
    </div>

    <div class="form-row">
      <label for="category">{_t("Category","Catégorie")}</label>
      <select id="category" name="category">
        <option value="">{_t("-- Select category --","-- Sélectionner une catégorie --")}</option>
        <option value="Newcomer" {"selected" if category=="Newcomer" else ""}>{_t("Newcomer","Nouveau")}</option>
        <option value="Absentee" {"selected" if category=="Absentee" else ""}>{_t("Absentee","Absent")}</option>
        <option value="Counselling" {"selected" if category=="Counselling" else ""}>{_t("Counselling","Accompagnement")}</option>
        <option value="Welfare" {"selected" if category=="Welfare" else ""}>{_t("Welfare","Bien-être")}</option>
        <option value="Other" {"selected" if category=="Other" else ""}>{_t("Other","Autre")}</option>
      </select>
    </div>

    <div class="form-grid">
      <div class="form-row">
        <label for="phone">{_t("Phone","Téléphone")}</label>
        <input type="text" id="phone" name="phone" value="{phone}" />
      </div>
      <div class="form-row">
        <label for="email">{_t("Email","Email")}</label>
        <input type="text" id="email" name="email" value="{email}" />
      </div>
    </div>

    <div class="form-row">
      <label for="assigned_to">{_t("Assigned to","Assigné à")}</label>
      <input
        type="text"
        id="assigned_to"
        name="assigned_to"
        value="{assigned_to}"
      />
    </div>

    <div class="form-grid">
      <div class="form-row">
        <label for="status">{_t("Status","Statut")}</label>
        <select id="status" name="status">
          {_opt("open","Open","Ouvert")}
          {_opt("in_progress","In progress","En cours")}
          {_opt("done","Closed","Fermé")}
        </select>
      </div>
      <div class="form-row">
        <label for="last_contact_date">{_t("Last contact date","Dernier contact")}</label>
        <input
          type="date"
          id="last_contact_date"
          name="last_contact_date"
          value="{last_contact_date}"
        />
      </div>
    </div>

    <div class="form-row">
      <label for="note">{_t("Note","Note")}</label>
      <textarea id="note" name="note" rows="3">{note}</textarea>
    </div>

    <div class="form-actions">
      <button type="submit" class="btn btn-primary">{_t("Save changes","Enregistrer les modifications")}</button>
      <a href="/followups" class="btn">{_t("Cancel","Annuler")}</a>
    </div>

  </form>
</div>
"""
    return wrap_page(_t("Edit follow-up – ChurchOps","Modifier le suivi – ChurchOps"), "followups", body_html)
