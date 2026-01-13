# backend/churchops/routes/overview.py

from __future__ import annotations

import json
import re
from urllib.parse import quote_plus
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from datetime import date, datetime, timedelta

from flask import Blueprint, session, current_app, g
from flask_login import login_required, current_user
from markupsafe import escape

from churchops.layout import build_nav

overview_bp = Blueprint("overview", __name__)

BASE_DIR = Path(__file__).resolve().parents[1]

# -----------------------------
# Language / translations (EN / FR)
# -----------------------------
def _lang() -> str:
    try:
        return (session.get("lang") or "en").lower()
    except Exception:
        return "en"


_TRANSLATIONS_FR = {
    "Overview Dashboard": "Tableau de bord – Vue d’ensemble",
    "Operational command center.": "Centre de commandement opérationnel.",
    "Health": "Santé",
    "Total members": "Nombre total de membres",
    "Directory count": "Total du répertoire",
    "Attendance (this week)": "Présence (cette semaine)",
    "Mon–Sun": "Lun–Dim",
    "Newcomers (this week)": "Nouveaux arrivants (cette semaine)",
    "New visitors recorded": "Nouveaux visiteurs enregistrés",
    "Collections (this month)": "Collectes (ce mois-ci)",
    "All income": "Tous les revenus",
    "Expenses (this month)": "Dépenses (ce mois-ci)",
    "All expenses": "Toutes les dépenses",
    "Care & follow-up": "Accompagnement et suivi",
    "Upcoming birthdays (next 7 days)": "Anniversaires à venir (7 prochains jours)",
    "Quick calls / WhatsApp.": "Appels rapides / WhatsApp.",
    "Wedding anniversaries (next 7 days)": "Anniversaires de mariage (7 prochains jours)",
    "Celebrate couples.": "Célébrer les couples.",
    "Follow-ups breakdown": "Répartition des suivis",
    "Open:": "Ouvert :",
    "In progress:": "En cours :",
    "Closed:": "Clôturé :",
    "Keep the pipeline moving.": "Maintenir le suivi actif.",
    "Program readiness": "État de préparation des programmes",
    "Top 3 upcoming programs.": "Top 3 des programmes à venir.",
    "Execution": "Exécution",
    "Attention needed": "Attention requise",
    "Blocked Action Items:": "Actions bloquées :",
    "Blocked Tasks:": "Tâches bloquées :",
    "Post-program reviews": "Revues post-programme",
    "Top insights to reuse": "Principaux enseignements à réutiliser",
    "Next steps": "Prochaines étapes",
    "View programs": "Voir les programmes",
    "View all programs": "Voir tous les programmes",
    "No upcoming programs in the next 45 days (or none loaded yet).":
        "Aucun programme à venir dans les 45 prochains jours (ou aucun chargé).",
    "No post-program reviews yet.": "Aucune revue post-programme pour le moment.",
    "No insights yet. Once reviews are saved, key improvements will appear here.":
        "Aucun enseignement pour le moment. Une fois les revues enregistrées, les améliorations clés apparaîtront ici.",
    "No birthdays in the next 7 days.": "Aucun anniversaire dans les 7 prochains jours.",
    "No anniversaries in the next 7 days.": "Aucun anniversaire de mariage dans les 7 prochains jours.",
    "Today": "Aujourd’hui",
    "In 1 day": "Dans 1 jour",
    "In ": "Dans ",
    " days": " jours",
    "Church management made simple": "La gestion de l’église, simplifiée",
    "Built by": "Développé par",
}


def _apply_i18n(html: str) -> str:
    if _lang() != "fr":
        return html
    for en, fr in _TRANSLATIONS_FR.items():
        pat = re.compile(re.escape(en), re.IGNORECASE)
        html = pat.sub(fr, html)
    return html
    for en, fr in _TRANSLATIONS_FR.items():
        html = html.replace(en, fr)
    html = _apply_i18n(html)

    return html


# Legacy (global) fallbacks – keep for reference, but DO NOT use for tenant pages
COLLECTIONS_FILE = BASE_DIR / "collections_data.json"
EXPENSES_FILE = BASE_DIR / "expenses_data.json"
ATTENDANCE_FILE = BASE_DIR / "attendance_data.json"
FOLLOWUPS_FILE = BASE_DIR / "followups_data.json"
DIRECTORY_FILE = BASE_DIR / "directory_data.json"

PROGRAMS_FILE = BASE_DIR / "programs_data.json"
EPICS_FILE = BASE_DIR / "epics_data.json"
STORIES_FILE = BASE_DIR / "stories_data.json"
TASKS_FILE = BASE_DIR / "tasks_data.json"
PROGRAM_REVIEWS_FILE = BASE_DIR / "program_reviews.json"

PERMISSIONS_FILE = BASE_DIR / "permissions.json"


# -----------------------------
# Tenant-scoped storage
# -----------------------------
def _tenant_slug() -> str:
    """
    Use a slug folder name under instance/tenants/<slug>/...
    Prefer g.tenant_slug, then session tenant_slug, then non-numeric g.tenant_id/session tenant_id, else "demo".
    """
    try:
        slug = getattr(g, "tenant_slug", None)
        if slug:
            s = str(slug).strip().lower()
            if s:
                return s
    except Exception:
        pass

    try:
        st = session.get("tenant_slug")
        if st:
            s = str(st).strip().lower()
            if s:
                return s
    except Exception:
        pass

    # g.tenant_id may be numeric; only accept if it looks like a slug
    try:
        tid = getattr(g, "tenant_id", None)
        if tid is not None:
            s = str(tid).strip().lower()
            if s and not s.isdigit():
                return s
    except Exception:
        pass

    try:
        st = session.get("tenant_id")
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


# Canonical tenant filenames
TENANT_COLLECTIONS_FILE = "collections_data.json"
TENANT_EXPENSES_FILE = "expenses_data.json"
TENANT_ATTENDANCE_FILE = "attendance_data.json"
TENANT_FOLLOWUPS_FILE = "followups_data.json"
TENANT_DIRECTORY_FILE = "directory_data.json"

TENANT_PROGRAMS_FILE = "programs_data.json"
TENANT_EPICS_FILE = "epics_data.json"
TENANT_STORIES_FILE = "stories_data.json"
TENANT_TASKS_FILE = "tasks_data.json"
TENANT_PROGRAM_REVIEWS_FILE = "program_reviews.json"
TENANT_PERMISSIONS_FILE = "permissions.json"


# -----------------------------
# File loaders
# -----------------------------
def _load_json_file(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _load_json_dict_file(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _tenant_list(filename: str) -> List[Dict[str, Any]]:
    # NO global fallback (prevents cross-tenant contamination)
    return _load_json_file(_tenant_file(filename))


def _tenant_dict(filename: str) -> Dict[str, Any]:
    # NO global fallback (prevents cross-tenant contamination)
    return _load_json_dict_file(_tenant_file(filename))


def _load_permissions() -> Dict[str, Any]:
    # tenant-first, then global fallback (safe)
    tenant_path = _tenant_file(TENANT_PERMISSIONS_FILE)
    if tenant_path.exists():
        return _load_json_dict_file(tenant_path)
    return _load_json_dict_file(PERMISSIONS_FILE)


def _user_role() -> str:
    role = getattr(current_user, "role", None)
    if role:
        return str(role).strip().lower()
    try:
        role = current_user.get("role")  # type: ignore[attr-defined]
        if role:
            return str(role).strip().lower()
    except Exception:
        pass
    return "viewer"


def _can_view(module: str) -> bool:
    r = _user_role()
    if r == "admin":
        return True

    perms = _load_permissions()
    role_block = perms.get(r, {}) if isinstance(perms, dict) else {}
    if not isinstance(role_block, dict):
        return False

    candidates = {module, module.rstrip("s"), module + "s"}
    if "-" in module:
        candidates.add(module.replace("-", "_"))
    if "_" in module:
        candidates.add(module.replace("_", "-"))

    for m in candidates:
        mod = role_block.get(m)
        if isinstance(mod, dict) and mod.get("view") is True:
            return True

    return False


def _parse_date(value: Any) -> Optional[date]:
    if not value:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    if not isinstance(value, str):
        return None

    s = value.strip()
    if not s:
        return None

    try:
        if "T" in s:
            s = s.split("T", 1)[0]
        return datetime.fromisoformat(s).date()
    except Exception:
        return None


def _parse_dt(value: Any) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        try:
            if s.endswith("Z"):
                s = s[:-1]
            return datetime.fromisoformat(s)
        except Exception:
            return None
    return None


def _normalize_name(value: str | None) -> str:
    return (value or "").strip()


def _safe_int(x: Any) -> int:
    try:
        return int(x or 0)
    except Exception:
        return 0


def _safe_float(x: Any) -> float:
    try:
        return float(x or 0)
    except Exception:
        return 0.0


def _norm(v: Any) -> str:
    return (str(v) if v is not None else "").strip()


# -----------------------------
# Birthdays + Anniversaries (shared parsing)
# -----------------------------
def _parse_dd_mm_from_raw(value_raw: str | None) -> tuple[int | None, int | None]:
    if not value_raw:
        return (None, None)

    s = str(value_raw).strip()
    if not s:
        return (None, None)

    if "T" in s:
        s = s.split("T", 1)[0]

    s = s.replace("/", "-")
    parts = s.split("-")

    try:
        if len(parts) == 2:
            dd_str, mm_str = parts
        elif len(parts) == 3:
            if len(parts[0]) == 4:
                _, mm_str, dd_str = parts
            else:
                dd_str, mm_str, _ = parts
        else:
            return (None, None)

        dd = int(dd_str)
        mm = int(mm_str)
        if not (1 <= dd <= 31 and 1 <= mm <= 12):
            return (None, None)
        return (dd, mm)
    except Exception:
        return (None, None)


def _days_until_next_dd_mm(dd_mm_raw: str | None, today: date) -> int | None:
    dd, mm = _parse_dd_mm_from_raw(dd_mm_raw)
    if dd is None or mm is None:
        return None

    try:
        this_year = date(today.year, mm, dd)
    except ValueError:
        return None

    if this_year < today:
        try:
            next_date = date(today.year + 1, mm, dd)
        except ValueError:
            return None
    else:
        next_date = this_year

    return (next_date - today).days


def _format_dd_mm_for_display(dd_mm_raw: str | None) -> str:
    dd, mm = _parse_dd_mm_from_raw(dd_mm_raw)
    if dd is None or mm is None:
        return ""
    return f"{dd:02d}/{mm:02d}"


# -----------------------------
# Birthdays
# -----------------------------
def _directory_row_birthday_raw(row: Dict[str, Any]) -> str:
    b = row.get("birthday")
    if isinstance(b, str):
        b = b.strip()
        if b:
            return b

    day = row.get("birth_day")
    month = row.get("birth_month")
    try:
        if day is None or month is None:
            return ""
        dd = int(day)
        mm = int(month)
        if not (1 <= dd <= 31 and 1 <= mm <= 12):
            return ""
        return f"{dd:02d}-{mm:02d}"
    except Exception:
        return ""


def _get_upcoming_birthdays_for_overview(
    rows: List[Dict[str, Any]],
    days_ahead: int = 7,
    max_items: int = 6,
) -> List[Dict[str, Any]]:
    if not isinstance(rows, list):
        return []

    today = date.today()

    upcoming: List[Dict[str, Any]] = []

    for r in rows:
        b_raw = _directory_row_birthday_raw(r)
        days = _days_until_next_dd_mm(b_raw, today)
        if days is None:
            continue
        if 0 <= days <= days_ahead:
            upcoming.append(
                {
                    "first_name": _normalize_name(r.get("first_name")),
                    "last_name": _normalize_name(r.get("last_name")),
                    "phone": _normalize_name(r.get("phone")),
                    "date_display": _format_dd_mm_for_display(b_raw),
                    "days": days,
                }
            )

    upcoming_sorted = sorted(
        upcoming,
        key=lambda u: (u["days"], u["last_name"].lower(), u["first_name"].lower()),
    )
    return upcoming_sorted[:max_items]


# -----------------------------
# Wedding anniversaries
# -----------------------------
def _directory_row_anniversary_raw(row: Dict[str, Any]) -> str:
    for k in ("wedding_anniversary", "anniversary", "marriage_anniversary"):
        v = row.get(k)
        if isinstance(v, str):
            v = v.strip()
            if v:
                return v

    candidates = [
        ("anniv_day", "anniv_month"),
        ("anniversary_day", "anniversary_month"),
        ("wedding_day", "wedding_month"),
        ("wedding_anniversary_day", "wedding_anniversary_month"),
    ]

    for day_key, month_key in candidates:
        day = row.get(day_key)
        month = row.get(month_key)
        try:
            if day is None or month is None:
                continue
            dd = int(day)
            mm = int(month)
            if not (1 <= dd <= 31 and 1 <= mm <= 12):
                continue
            return f"{dd:02d}-{mm:02d}"
        except Exception:
            continue

    return ""


def _get_couple_name(row: Dict[str, Any]) -> str:
    first = _normalize_name(row.get("first_name"))
    last = _normalize_name(row.get("last_name"))
    base = f"{first} {last}".strip()

    spouse = _normalize_name(row.get("spouse_name") or row.get("spouse") or row.get("partner_name"))
    if spouse:
        return f"{base} & {spouse}".strip(" &")

    return base


def _get_upcoming_anniversaries_for_overview(
    rows: List[Dict[str, Any]],
    days_ahead: int = 7,
    max_items: int = 6,
) -> List[Dict[str, Any]]:
    if not isinstance(rows, list):
        return []

    today = date.today()
    upcoming: List[Dict[str, Any]] = []

    for r in rows:
        a_raw = _directory_row_anniversary_raw(r)
        if not a_raw:
            continue
        days = _days_until_next_dd_mm(a_raw, today)
        if days is None:
            continue
        if 0 <= days <= days_ahead:
            upcoming.append(
                {
                    "couple_name": _get_couple_name(r),
                    "phone": _normalize_name(r.get("phone")),
                    "date_display": _format_dd_mm_for_display(a_raw),
                    "days": days,
                }
            )

    upcoming_sorted = sorted(upcoming, key=lambda u: (u["days"], u["couple_name"].lower()))
    return upcoming_sorted[:max_items]


# -----------------------------
# Programs / Action Items / Tasks helpers
# -----------------------------
def _status_bucket(status: Any) -> str:
    s = str(status or "").strip().lower()

    if s in {"done", "closed", "complete", "completed"}:
        return "done"

    if s in {"in_progress", "in progress", "doing", "active", "started"}:
        return "in_progress"

    if s in {"blocked", "stuck"}:
        return "blocked"

    if s in {"backlog", "todo", "to do", "open"}:
        return "backlog"

    return "backlog"


def _is_true(x: Any) -> bool:
    if isinstance(x, bool):
        return x
    s = str(x or "").strip().lower()
    return s in {"1", "true", "yes", "y", "on"}


def _get_program_id(p: Dict[str, Any]) -> str:
    for k in ("id", "program_id", "epic_id", "pid"):
        v = p.get(k)
        if v is not None and str(v).strip():
            return str(v).strip()
    name = (p.get("name") or p.get("title") or "program").strip()
    return quote_plus(name.lower().replace(" ", "-"))


def _get_program_name(p: Dict[str, Any]) -> str:
    return (p.get("name") or p.get("title") or "Program").strip()


def _get_program_date(p: Dict[str, Any]) -> Optional[date]:
    for k in ("date", "program_date", "start_date", "service_date", "event_date"):
        d = _parse_date(p.get(k))
        if d:
            return d
    return None


def _compute_program_rollup(program_id: str, stories: List[Dict[str, Any]], tasks: List[Dict[str, Any]]) -> Dict[str, Any]:
    pid = str(program_id)

    rel_stories = [s for s in stories if str(s.get("program_id") or s.get("epic_id") or "") == pid]
    rel_tasks = [t for t in tasks if str(t.get("program_id") or t.get("epic_id") or "") == pid]

    ai_total = len(rel_stories)
    t_total = len(rel_tasks)

    ai_done = 0
    t_done = 0
    any_blocked = False

    for s in rel_stories:
        st = _status_bucket(s.get("status"))
        if st == "done":
            ai_done += 1
        if st == "blocked" or _is_true(s.get("blocked")):
            any_blocked = True

    for t in rel_tasks:
        st = _status_bucket(t.get("status"))
        if st == "done":
            t_done += 1
        if st == "blocked" or _is_true(t.get("blocked")):
            any_blocked = True

    if any_blocked:
        bucket = "blocked"
    else:
        if ai_total > 0:
            bucket = "done" if ai_done == ai_total else "in_progress"
        elif t_total > 0:
            bucket = "done" if t_done == t_total else "in_progress"
        else:
            bucket = "backlog"

    total_items = ai_total + t_total
    done_items = ai_done + t_done
    pct = int(round((done_items / total_items) * 100)) if total_items else 0

    return {
        "pct": pct,
        "bucket": bucket,
        "ai_total": ai_total,
        "ai_done": ai_done,
        "tasks_total": t_total,
        "tasks_done": t_done,
        "any_blocked": any_blocked,
    }


def _get_upcoming_programs(days_ahead: int = 45, max_items: int = 5) -> List[Dict[str, Any]]:
    # Tenant-only (no global fallback)
    tenant_epics = _tenant_file(TENANT_EPICS_FILE)
    tenant_programs = _tenant_file(TENANT_PROGRAMS_FILE)

    if tenant_epics.exists():
        programs = _load_json_file(tenant_epics)
    elif tenant_programs.exists():
        programs = _load_json_file(tenant_programs)
    else:
        programs = []

    stories = _tenant_list(TENANT_STORIES_FILE)
    tasks = _tenant_list(TENANT_TASKS_FILE)

    today = date.today()
    enriched: List[Dict[str, Any]] = []

    for p in programs:
        pid = _get_program_id(p)
        pdate = _get_program_date(p)

        if pdate:
            delta = (pdate - today).days
            if delta < 0 or delta > days_ahead:
                continue

        roll = _compute_program_rollup(pid, stories, tasks)
        enriched.append(
            {
                "id": pid,
                "name": _get_program_name(p),
                "date": pdate,
                **roll,
            }
        )

    def sort_key(x: Dict[str, Any]) -> Tuple[int, str]:
        d: Optional[date] = x.get("date")
        if d:
            return (0, d.isoformat())
        return (1, x.get("name", "").lower())

    return sorted(enriched, key=sort_key)[:max_items]


def _week_start_monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _blocked_items_snapshot(max_items: int = 6) -> Dict[str, Any]:
    # Tenant-only (no global fallback)
    stories = _tenant_list(TENANT_STORIES_FILE)
    tasks = _tenant_list(TENANT_TASKS_FILE)

    blocked_stories: List[Dict[str, Any]] = []
    blocked_tasks: List[Dict[str, Any]] = []

    for s in stories:
        st = _status_bucket(s.get("status"))
        if st == "blocked" or _is_true(s.get("blocked")):
            blocked_stories.append(s)

    for t in tasks:
        st = _status_bucket(t.get("status"))
        if st == "blocked" or _is_true(t.get("blocked")):
            blocked_tasks.append(t)

    def title_of(row: Dict[str, Any]) -> str:
        return _norm(row.get("title") or row.get("name") or row.get("summary") or row.get("task") or "Untitled")

    def epic_of(row: Dict[str, Any]) -> str:
        return _norm(row.get("epic_id") or row.get("program_id") or "")

    def sort_key(row: Dict[str, Any]) -> Tuple[int, str]:
        has_epic = 0 if epic_of(row) else 1
        return (has_epic, title_of(row).lower())

    blocked_stories = sorted(blocked_stories, key=sort_key)[:max_items]
    blocked_tasks = sorted(blocked_tasks, key=sort_key)[:max_items]

    return {
        "stories_total": len(
            [s for s in stories if (_status_bucket(s.get("status")) == "blocked" or _is_true(s.get("blocked")))]
        ),
        "tasks_total": len([t for t in tasks if (_status_bucket(t.get("status")) == "blocked" or _is_true(t.get("blocked")))]),
        "stories": blocked_stories,
        "tasks": blocked_tasks,
    }


# -----------------------------
# Reviews: recent + insights
# -----------------------------
def _extract_bullets(text: str, max_items: int) -> List[str]:
    if not text:
        return []
    lines: List[str] = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            continue
        for prefix in ("- ", "• ", "* ", "– "):
            if s.startswith(prefix):
                s = s[len(prefix) :].strip()
                break
        if not s:
            continue
        if len(s) > 180:
            s = s[:177].rstrip() + "…"
        lines.append(s)
        if len(lines) >= max_items:
            break
    return lines


def _get_recent_reviews(max_items: int = 5) -> List[Dict[str, Any]]:
    # Tenant-only (no global fallback)
    reviews = _tenant_list(TENANT_PROGRAM_REVIEWS_FILE)

    def s_key(r: Dict[str, Any]) -> Tuple[int, str]:
        dt = _parse_dt(r.get("updated_at")) or _parse_dt(r.get("signed_off_at"))
        if dt:
            return (0, dt.isoformat())
        return (1, "0000-00-00T00:00:00")

    reviews_sorted = sorted(reviews, key=s_key, reverse=True)

    out: List[Dict[str, Any]] = []
    for r in reviews_sorted[:max_items]:
        pid = _norm(r.get("program_id"))
        title = _norm(r.get("title_snapshot") or r.get("program_title") or "Program Review")
        sd = _norm(r.get("start_date_snapshot") or "")
        updated_at = _norm(r.get("updated_at") or "—")
        updated_by = _norm(r.get("updated_by") or "—")

        signed_off = bool(r.get("signed_off") is True)
        signed_off_at = _norm(r.get("signed_off_at") or "")
        signed_off_by = _norm(r.get("signed_off_by") or "")

        improvements = _norm(r.get("improvements") or "")
        decisions = _norm(r.get("decisions") or "")
        didnt = _norm(r.get("didnt_go_well") or "")
        went = _norm(r.get("went_well") or "")

        out.append(
            {
                "program_id": pid,
                "title": title,
                "start_date": sd,
                "updated_at": updated_at,
                "updated_by": updated_by,
                "signed_off": signed_off,
                "signed_off_at": signed_off_at,
                "signed_off_by": signed_off_by,
                "went_well": _extract_bullets(went, 2),
                "didnt_go_well": _extract_bullets(didnt, 2),
                "improvements": _extract_bullets(improvements, 3),
                "decisions": _extract_bullets(decisions, 2),
            }
        )

    return out


def _get_top_insights(max_items: int = 6) -> List[str]:
    # Tenant-only (no global fallback)
    reviews = _tenant_list(TENANT_PROGRAM_REVIEWS_FILE)

    pool: List[str] = []
    for r in reviews:
        pool.extend(_extract_bullets(_norm(r.get("improvements") or ""), 50))
        pool.extend(_extract_bullets(_norm(r.get("decisions") or ""), 50))

    seen = set()
    uniq: List[str] = []
    for s in pool:
        k = s.lower()
        if k in seen:
            continue
        seen.add(k)
        uniq.append(s)
        if len(uniq) >= max_items:
            break

    return uniq


@overview_bp.route("/dashboard")
@login_required
def overview_dashboard():
    today = date.today()

    # Transport manifest (next Sunday 10:00 local) used for dashboard link
    def _next_sunday_10am_local_iso() -> str:
        now = datetime.now()
        days_ahead = (6 - now.weekday()) % 7
        if days_ahead == 0:
            days_ahead = 7
        dt = now + timedelta(days=days_ahead)
        dt = dt.replace(hour=10, minute=0, second=0, microsecond=0)
        return dt.isoformat()

    transport_manifest_dt = quote_plus(_next_sunday_10am_local_iso())


    # Tenant-only reads (no global fallback)
    raw_collections = _tenant_list(TENANT_COLLECTIONS_FILE)
    raw_expenses = _tenant_list(TENANT_EXPENSES_FILE)
    raw_attendance = _tenant_list(TENANT_ATTENDANCE_FILE)
    raw_followups = _tenant_list(TENANT_FOLLOWUPS_FILE)
    directory_rows = _tenant_list(TENANT_DIRECTORY_FILE)

    # -----------------------------
    # Row 1: Health cards
    # -----------------------------
    total_members = len([r for r in directory_rows if isinstance(r, dict)])

    week_start = _week_start_monday(today)
    week_end = week_start + timedelta(days=6)

    week_attendance_total = 0
    week_newcomers_total = 0

    for e in raw_attendance:
        d = _parse_date(e.get("date"))
        if not d:
            continue
        if not (week_start <= d <= week_end):
            continue

        a = _safe_int(e.get("adults"))
        te = _safe_int(e.get("teens"))
        c = _safe_int(e.get("children"))
        n = _safe_int(e.get("newcomers"))
        week_attendance_total += (a + te + c + n)
        week_newcomers_total += n

    def in_this_month(d: Optional[date]) -> bool:
        return d is not None and d.year == today.year and d.month == today.month

    month_collections = 0.0
    for x in raw_collections:
        raw_date = x.get("date") or x.get("service_date") or x.get("collection_date")
        d = _parse_date(raw_date)
        if in_this_month(d):
            month_collections += _safe_float(x.get("amount"))

    month_expenses = 0.0
    for x in raw_expenses:
        raw_date = x.get("date") or x.get("expense_date")
        d = _parse_date(raw_date)
        if in_this_month(d):
            month_expenses += _safe_float(x.get("amount"))

    follow_open = sum(1 for r in raw_followups if (r.get("status") or "open") == "open")

    # -----------------------------
    # Row 2: Care & follow-up
    # -----------------------------
    follow_in_progress = sum(1 for r in raw_followups if r.get("status") == "in_progress")
    follow_done = sum(1 for r in raw_followups if r.get("status") == "done")

    upcoming_birthdays = _get_upcoming_birthdays_for_overview(directory_rows, days_ahead=7, max_items=6)
    upcoming_anniversaries = _get_upcoming_anniversaries_for_overview(directory_rows, days_ahead=7, max_items=6)

    if not upcoming_birthdays:
        overview_birthdays_html = '<li class="muted">No birthdays in the next 7 days.</li>'
    else:
        parts: List[str] = []
        for u in upcoming_birthdays:
            full_name = f"{u['first_name']} {u['last_name']}".strip()
            name_html = escape(full_name)

            raw_phone = u["phone"]
            phone_html = escape(raw_phone)
            date_html = escape(u["date_display"])
            days = u["days"]

            if days == 0:
                when_html = "Today 🎉"
            elif days == 1:
                when_html = "In 1 day"
            else:
                when_html = f"In {days} days"

            wa_link_html = ""
            digits = "".join(ch for ch in raw_phone if ch.isdigit())
            if digits:
                if len(digits) == 10:
                    digits = "1" + digits
                message = f"Happy birthday {full_name}! 🎂"
                wa_url = f"https://wa.me/{digits}?text={quote_plus(message)}"
                wa_link_html = f' <a href="{wa_url}" class="wa-link" target="_blank" rel="noopener">WhatsApp</a>'

            phone_text = f" – {phone_html}" if raw_phone else ""
            parts.append(
                f"<li><strong>{name_html}</strong>{phone_text} — {date_html} "
                f"<span class='muted'>({when_html})</span>{wa_link_html}</li>"
            )
        overview_birthdays_html = "\n".join(parts)

    if not upcoming_anniversaries:
        overview_anniversaries_html = '<li class="muted">No anniversaries in the next 7 days.</li>'
    else:
        parts2: List[str] = []
        for u in upcoming_anniversaries:
            couple = u["couple_name"]
            couple_html = escape(couple)

            raw_phone = u["phone"]
            phone_html = escape(raw_phone)
            date_html = escape(u["date_display"])
            days = u["days"]

            if days == 0:
                when_html = "Today 💍"
            elif days == 1:
                when_html = "In 1 day"
            else:
                when_html = f"In {days} days"

            wa_link_html = ""
            digits = "".join(ch for ch in raw_phone if ch.isdigit())
            if digits:
                if len(digits) == 10:
                    digits = "1" + digits
                message = f"Happy wedding anniversary {couple}! 💍🎉"
                wa_url = f"https://wa.me/{digits}?text={quote_plus(message)}"
                wa_link_html = f' <a href="{wa_url}" class="wa-link" target="_blank" rel="noopener">WhatsApp</a>'

            phone_text = f" – {phone_html}" if raw_phone else ""
            parts2.append(
                f"<li><strong>{couple_html}</strong>{phone_text} — {date_html} "
                f"<span class='muted'>({when_html})</span>{wa_link_html}</li>"
            )
        overview_anniversaries_html = "\n".join(parts2)

    # -----------------------------
    # Programs / Action Items / Tasks / Reviews
    # -----------------------------
    programs_all = _get_upcoming_programs(days_ahead=45, max_items=50)
    programs = programs_all[:3]
    programs_total_count = len(programs_all)

    programs_overview_url = "/programs"
    program_view_url = "/programs/view/{program_id}"
    action_items_board_url = "/action-items/board"
    action_items_filtered_url = "/action-items/board?epic={epic_id}"
    tasks_filtered_url = "/tasks?epic={epic_id}"
    review_url = "/programs/review/{program_id}"

    can_view_programs = _can_view("programs") or _can_view("epics")
    can_view_action_items = _can_view("action-items") or _can_view("action_items") or _can_view("stories")
    can_view_tasks = _can_view("tasks")
    can_view_reviews = _can_view("programs") or _can_view("epics")

    blocked = _blocked_items_snapshot(max_items=6)
    blocked_stories_total = int(blocked.get("stories_total", 0))
    blocked_tasks_total = int(blocked.get("tasks_total", 0))

    blocked_items_html_parts: List[str] = []
    if blocked_stories_total == 0 and blocked_tasks_total == 0:
        blocked_items_html_parts.append('<div class="muted">No blocked Action Items or Tasks right now.</div>')
    else:
        if blocked_stories_total > 0:
            blocked_items_html_parts.append(
                f"<div class='blocked-head'><strong>Blocked Action Items:</strong> {blocked_stories_total}</div>"
            )
            lis: List[str] = []
            for s in blocked.get("stories", []) or []:
                title = escape(_norm(s.get("title") or s.get("name") or "Untitled Action Item"))
                epic_id = _norm(s.get("epic_id") or s.get("program_id") or "")
                link = ""
                if epic_id and can_view_action_items:
                    link = action_items_filtered_url.format(epic_id=quote_plus(epic_id))
                    lis.append(f'<li><a class="mini-link" href="{link}">{title}</a></li>')
                elif can_view_action_items:
                    lis.append(f'<li><a class="mini-link" href="{action_items_board_url}">{title}</a></li>')
                else:
                    lis.append(f"<li>{title}</li>")
            blocked_items_html_parts.append(f"<ul class='landing-list'>{''.join(lis)}</ul>")

        if blocked_tasks_total > 0:
            blocked_items_html_parts.append(
                f"<div class='blocked-head' style='margin-top:8px;'><strong>Blocked Tasks:</strong> {blocked_tasks_total}</div>"
            )
            lis2: List[str] = []
            for t in blocked.get("tasks", []) or []:
                title = escape(_norm(t.get("title") or t.get("name") or "Untitled Task"))
                epic_id = _norm(t.get("epic_id") or t.get("program_id") or "")
                if epic_id and can_view_tasks:
                    link = tasks_filtered_url.format(epic_id=quote_plus(epic_id))
                    lis2.append(f'<li><a class="mini-link" href="{link}">{title}</a></li>')
                elif can_view_tasks:
                    lis2.append(f'<li><a class="mini-link" href="/tasks">{title}</a></li>')
                else:
                    lis2.append(f"<li>{title}</li>")
            blocked_items_html_parts.append(f"<ul class='landing-list'>{''.join(lis2)}</ul>")

    blocked_items_html = "".join(blocked_items_html_parts)

    if programs_total_count == 0:
        view_programs_link = (
            f'<div style="margin-top:0.5rem;"><a class="btn-link" href="{programs_overview_url}">View programs</a></div>'
            if can_view_programs
            else ""
        )
        programs_html = (
            '<div class="muted">No upcoming programs in the next 45 days (or none loaded yet).</div>'
            f"{view_programs_link}"
        )
    else:
        items: List[str] = []

        for p in programs:
            pid_raw = str(p["id"])
            pid_q = quote_plus(pid_raw)

            name = escape(p["name"])
            pct = int(p.get("pct", 0))
            bucket = str(p.get("bucket", "backlog"))

            label = "Backlog"
            badge_class = "badge-muted"
            if bucket == "blocked":
                label = "Blocked"
                badge_class = "badge-blocked"
            elif bucket == "done":
                label = "Done"
                badge_class = "badge-ready"
            elif bucket == "in_progress":
                label = "In progress"
                badge_class = "badge-progress"

            pdate: Optional[date] = p.get("date")
            date_txt = pdate.isoformat() if pdate else "No date"
            when_txt = ""
            if pdate:
                days_to = (pdate - today).days
                if days_to == 0:
                    when_txt = "Today"
                elif days_to == 1:
                    when_txt = "In 1 day"
                else:
                    when_txt = f"In {days_to} days"
            when_part = f" • {when_txt}" if when_txt else ""

            if can_view_programs:
                view_link = program_view_url.format(program_id=pid_q)
                title_html = f'<a href="{view_link}"><strong>{name}</strong></a>'
            else:
                title_html = f"<strong>{name}</strong>"

            ai_total = int(p.get("ai_total", 0))
            ai_done = int(p.get("ai_done", 0))
            t_total = int(p.get("tasks_total", 0))
            t_done = int(p.get("tasks_done", 0))

            links_bits: List[str] = []
            if can_view_action_items:
                links_bits.append(
                    f'<a class="mini-link" href="{action_items_filtered_url.format(epic_id=pid_q)}">Action Items</a>'
                )
            if can_view_action_items and can_view_tasks:
                links_bits.append('<span class="muted">•</span>')
            if can_view_tasks:
                links_bits.append(f'<a class="mini-link" href="{tasks_filtered_url.format(epic_id=pid_q)}">Tasks</a>')
            links_html = f"<div class='pr-links'>{' '.join(links_bits)}</div>" if links_bits else ""

            items.append(
                f"""
                <div class="pr-item">
                  <div class="pr-top">
                    <div class="pr-title">{title_html}</div>
                    <span class="program-badge {badge_class}">{escape(label)}</span>
                  </div>
                  <div class="pr-sub muted">{escape(date_txt)}{escape(when_part)}</div>
                  <div class="pr-meta">
                    <span class="muted">Progress:</span> <strong>{pct}%</strong>
                    <span class="muted">• AI:</span> {ai_done}/{ai_total}
                    <span class="muted">• Tasks:</span> {t_done}/{t_total}
                  </div>
                  {links_html}
                </div>
                """
            )

        footer_link = ""
        if can_view_programs:
            if programs_total_count > 3:
                footer_link = (
                    f'<div style="margin-top:0.6rem;"><a class="btn-link" href="{programs_overview_url}">View all programs ({programs_total_count})</a></div>'
                )
            else:
                footer_link = (
                    f'<div style="margin-top:0.6rem;"><a class="btn-link" href="{programs_overview_url}">View programs</a></div>'
                )

        programs_html = f"<div class='pr-list'>{''.join(items)}</div>{footer_link}"

    recent_reviews = _get_recent_reviews(max_items=5)
    top_insights = _get_top_insights(max_items=6)

    if not recent_reviews:
        reviews_html = '<div class="muted">No post-program reviews yet.</div>'
    else:
        blocks: List[str] = []
        for r in recent_reviews:
            pid = quote_plus(r.get("program_id") or "")
            title = escape(r.get("title") or "Program Review")
            sd = escape(r.get("start_date") or "")
            updated_at = escape(r.get("updated_at") or "—")
            updated_by = escape(r.get("updated_by") or "—")

            signed = bool(r.get("signed_off"))
            signed_txt = "Signed-off" if signed else "Draft"
            signed_cls = "pill-good" if signed else "pill-warn"

            view_link = review_url.format(program_id=pid) if pid else "/programs"
            view_link_html = f'<a class="mini-link" href="{view_link}">Open review</a>' if (can_view_reviews and pid) else ""

            bullets: List[str] = []
            for s in (r.get("improvements") or [])[:2]:
                bullets.append(f"<li>{escape(s)}</li>")
            for s in (r.get("decisions") or [])[:1]:
                bullets.append(f"<li>{escape(s)}</li>")

            bullets_html = (
                "<ul class='landing-list'>" + "".join(bullets) + "</ul>"
                if bullets
                else "<div class='muted'>No insights captured.</div>"
            )

            sub = f"<span class='muted'>Start:</span> {sd}" if sd else "<span class='muted'>No start date</span>"

            blocks.append(
                f"""
                <div class="review-row">
                  <div class="review-head">
                    <div class="review-title"><strong>{title}</strong></div>
                    <div class="review-pills">
                      <span class="pill {signed_cls}">{signed_txt}</span>
                      <span class="pill">Updated: {updated_at}</span>
                      <span class="pill">By: {updated_by}</span>
                    </div>
                  </div>
                  <div class="review-sub">{sub}</div>
                  {bullets_html}
                  <div class="review-actions">{view_link_html}</div>
                </div>
                """
            )

        reviews_html = f"<div class='reviews-list'>{''.join(blocks)}</div>"

    if not top_insights:
        insights_html = '<div class="muted">No insights yet. Once reviews are saved, key improvements will appear here.</div>'
    else:
        lis = "".join([f"<li>{escape(x)}</li>" for x in top_insights])
        insights_html = f"<ul class='landing-list'>{lis}</ul>"

    nav_html = build_nav(active="overview")

    base_html = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>ChurchOps Overview Dashboard</title>
  <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/static/style.css?v=4">
  <style>
    .wa-link { font-size: 0.75rem; margin-left: 0.35rem; text-decoration: none; }
    .wa-link:hover { text-decoration: underline; }

    .btn-link { color: #5b21ff; text-decoration: none; font-weight: 600; }
    .btn-link:hover { text-decoration: underline; }

    .summary-cards-5 {
      display: grid;
      grid-template-columns: repeat(5, minmax(0, 1fr));
      gap: 0.9rem;
    }
    @media (max-width: 1200px) {
      .summary-cards-5 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    }
    @media (max-width: 640px) {
      .summary-cards-5 { grid-template-columns: repeat(1, minmax(0, 1fr)); }
    }

    .summary-cards-care {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 0.85rem;
      align-items: start;
    }
    @media (max-width: 980px) {
      .summary-cards-care { grid-template-columns: 1fr; }
    }

    .care-compact .summary-card {
      padding: 0.75rem 0.9rem;
      max-height: 260px;
      overflow: hidden;
    }
    .care-compact .summary-card h3 { font-size: 0.95rem; margin-bottom: 0.35rem; }
    .care-compact .landing-list li { font-size: 0.9rem; line-height: 1.35; }

    .care-compact .card-scroll {
      overflow: auto;
      max-height: 165px;
      padding-right: 6px;
    }

    .summary-cards-2 {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 0.85rem;
    }
    @media (max-width: 980px) {
      .summary-cards-2 { grid-template-columns: 1fr; }
    }

    .program-badge {
      display: inline-flex;
      align-items: center;
      padding: 0.12rem 0.45rem;
      border-radius: 999px;
      font-size: 0.75rem;
      border: 1px solid rgba(148,163,184,0.35);
      background: rgba(148,163,184,0.08);
      color: #111827;
      font-weight: 800;
      white-space: nowrap;
    }
    body.dark-mode .program-badge { color: #e5e7eb; }

    .badge-ready { border-color: rgba(34,197,94,0.55); background: rgba(34,197,94,0.12); }
    .badge-blocked { border-color: rgba(239,68,68,0.60); background: rgba(239,68,68,0.12); }
    .badge-progress { border-color: rgba(59,130,246,0.60); background: rgba(59,130,246,0.12); }
    .badge-muted { border-color: rgba(148,163,184,0.45); background: rgba(148,163,184,0.10); }

    .mini-link { color: #5b21ff; text-decoration: none; font-weight: 700; }
    .mini-link:hover { text-decoration: underline; }

    .pr-list { display:flex; flex-direction:column; gap:.55rem; }
    .pr-item {
      border: 1px solid rgba(148, 163, 184, 0.25);
      border-radius: 0.65rem;
      background: rgba(255,255,255,0.65);
      padding: 0.55rem 0.65rem;
    }
    body.dark-mode .pr-item {
      background: rgba(2,6,23,0.5);
      border-color: rgba(51, 65, 85, 0.9);
    }
    .pr-top { display:flex; align-items:flex-start; justify-content:space-between; gap:.6rem; }
    .pr-title { line-height: 1.15; }
    .pr-sub { margin-top:.15rem; font-size:.85rem; }
    .pr-meta { margin-top:.2rem; font-size:.88rem; display:flex; flex-wrap:wrap; gap:.35rem; }
    .pr-links { margin-top:.25rem; font-size:.85rem; white-space: nowrap; }

    .attention-card {
      border: 1px solid rgba(239,68,68,0.25);
      background: rgba(239,68,68,0.05);
    }
    body.dark-mode .attention-card {
      border-color: rgba(239,68,68,0.35);
      background: rgba(239,68,68,0.08);
    }
    .blocked-head { font-size: .9rem; margin-bottom: .35rem; }
    .attention-summary {
      display:flex; gap:.6rem; flex-wrap:wrap; margin-top:.35rem;
      font-weight: 800;
    }
    .attention-chip {
      display:inline-flex; align-items:center; gap:.35rem;
      padding: .12rem .55rem; border-radius: 999px;
      border: 1px solid rgba(239,68,68,0.35);
      background: rgba(239,68,68,0.10);
      font-size: .78rem;
    }

    .reviews-list { display:flex; flex-direction:column; gap:.65rem; }
    .review-row {
      padding: .65rem .75rem;
      border: 1px solid rgba(148,163,184,0.25);
      border-radius: .65rem;
      background: rgba(255,255,255,0.65);
    }
    body.dark-mode .review-row {
      background: rgba(2,6,23,0.5);
      border-color: rgba(51,65,85,0.9);
    }
    .review-head { display:flex; align-items:flex-start; justify-content:space-between; gap:.75rem; flex-wrap:wrap; }
    .review-title { line-height: 1.2; }
    .review-sub { margin-top: .15rem; margin-bottom: .35rem; }
    .review-pills { display:flex; flex-wrap:wrap; gap:.35rem; }
    .pill {
      font-size: .75rem;
      padding: .12rem .55rem;
      border-radius: 999px;
      border: 1px solid rgba(148,163,184,0.35);
      background: rgba(148,163,184,0.08);
      font-weight: 800;
      white-space: nowrap;
    }
    .pill-good { border-color: rgba(34,197,94,0.45); background: rgba(34,197,94,0.12); }
    .pill-warn { border-color: rgba(245,158,11,0.50); background: rgba(245,158,11,0.12); }
    .review-actions { margin-top: .35rem; }

    .summary-card, .summary-card * { min-width: 0; }
    .landing-list li { overflow-wrap:anywhere; word-break:break-word; }
  </style>
</head>
<body>
<div class="mobile-header">
    <button class="menu-toggle" onclick="document.body.classList.toggle('menu-open')">☰</button>
    <div class="mobile-title">ChurchOps</div>
</div>

__NAV__

<div class="page-container">
  <div class="dashboard-header">
    <div>
      <h1>Overview Dashboard</h1>
      <p class="subtitle">Operational command center.</p>
    </div>
  </div>

  <h2>Health</h2>
  <div class="summary-cards summary-cards-5">
    <div class="summary-card">
      <h3>Total members</h3>
      <div class="value">__TOTAL_MEMBERS__</div>
      <p class="muted">Directory count</p>
    </div>

    <div class="summary-card">
      <h3>Attendance (this week)</h3>
      <div class="value">__WEEK_ATTENDANCE__</div>
      <p class="muted">Mon–Sun</p>
    </div>

    <div class="summary-card">
      <h3>Newcomers (this week)</h3>
      <div class="value">__WEEK_NEWCOMERS__</div>
      <p class="muted">New visitors recorded</p>
    </div>

    <div class="summary-card">
      <h3>Collections (this month)</h3>
      <div class="value">$__MONTH_COLLECTIONS__</div>
      <p class="muted">All income</p>
    </div>

    <div class="summary-card">
      <h3>Expenses (this month)</h3>
      <div class="value">$__MONTH_EXPENSES__</div>
      <p class="muted">All expenses</p>
    </div>
  </div>

  <h2>Care & follow-up</h2>
  <div class="summary-cards summary-cards-care care-compact">
    <div class="summary-card">
      <h3>Upcoming birthdays (next 7 days)</h3>
      <div class="card-scroll">
        <ul class="landing-list">__UPCOMING_BIRTHDAYS__</ul>
      </div>
      <p class="muted">Quick calls / WhatsApp.</p>
    </div>

    <div class="summary-card">
      <h3>Wedding anniversaries (next 7 days)</h3>
      <div class="card-scroll">
        <ul class="landing-list">__UPCOMING_ANNIVERSARIES__</ul>
      </div>
      <p class="muted">Celebrate couples.</p>
    </div>

    <div class="summary-card">
      <h3>Follow-ups breakdown</h3>
      <div class="card-scroll">
        <div style="display:flex; gap:0.75rem; flex-wrap:wrap; margin-top:0.25rem;">
          <div><strong>Open:</strong> __FOLLOW_OPEN__</div>
          <div><strong>In progress:</strong> __FOLLOW_IN_PROGRESS__</div>
          <div><strong>Closed:</strong> __FOLLOW_DONE__</div>
        </div>
      </div>
      <p class="muted" style="margin-top:0.5rem;">Keep the pipeline moving.</p>
    </div>

    <div class="summary-card">
      <h3>Program readiness</h3>
      <div class="card-scroll">
        __PROGRAMS_READINESS__
      </div>
      <p class="muted" style="margin-top:0.5rem;">Top 3 upcoming programs.</p>
    </div>
  </div>

  <h2>Execution</h2>
  <div class="summary-cards summary-cards-2">
    <div class="summary-card attention-card">
      <h3>Attention needed</h3>
      <div class="attention-summary">
        <span class="attention-chip">Blocked Action Items: <strong>__BLOCKED_STORIES__</strong></span>
        <span class="attention-chip">Blocked Tasks: <strong>__BLOCKED_TASKS__</strong></span>
      </div>
      <div style="margin-top:.6rem;">__BLOCKED_ITEMS__</div>
      <div style="margin-top:.5rem;">
        __ATTENTION_LINKS__
      </div>
    </div>

    <div class="summary-card">
      <h3>Post-program reviews</h3>
      __RECENT_REVIEWS__
      <div style="margin-top:.75rem;">
        <div class="muted" style="font-weight:800; margin-bottom:.35rem;">Top insights to reuse</div>
        __TOP_INSIGHTS__
      </div>
    </div>
  </div>

  <h2>Next steps</h2>
  <div class="quick-links-wrapper" id="quickLinksSection">
    <div class="quick-links-grid">
      <a class="quick-link-card" href="/collections/summary">
        <h4>Collections</h4>
        <p>View and enter offerings, tithes and other income.</p>
      </a>
      <a class="quick-link-card" href="/expenses/summary">
        <h4>Expenses</h4>
        <p>View and enter church expenses.</p>
      </a>
      <a class="quick-link-card" href="/attendance/summary">
        <h4>Church Attendance</h4>
        <p>Headcount by service (adults, teens, children, newcomers).</p>
      </a>
      <a class="quick-link-card" href="/fellowships/attendance">
        <h4>House Fellowship Attendance</h4>
        <p>Totals by house fellowship and detailed entries.</p>
      </a>
      <a class="quick-link-card" href="/programs">
        <h4>Programs</h4>
        <p>Plan programs and track execution via action items and tasks.</p>
      </a>
      <a class="quick-link-card" href="/action-items/board">
        <h4>Action Items</h4>
        <p>Kanban board for program action items.</p>
      </a>
      <a class="quick-link-card" href="/tasks">
        <h4>Tasks</h4>
        <p>Task list across all programs.</p>
      </a>
      <a class="quick-link-card" href="/followups/summary">
        <h4>Follow-ups</h4>
        <p>Track newcomers and pastoral care follow-ups.</p>
      </a>
      <a class="quick-link-card" href="/transport/summary">
        <h4>Transport</h4>
        <p>Plan rides, allocate seats, and notify drivers.</p>
      </a>
      <a class="quick-link-card" href="/transport/manifest?dt=__TRANSPORT_MANIFEST_DT__">
        <h4>Transport Manifest</h4>
        <p>View the driver/passenger manifest for the next service.</p>
      </a>
    </div>
  </div>
</div>

<footer class="app-footer">
  <div class="app-footer-inner">
    <div class="app-footer-left">
      <span class="footer-brand">ChurchOps</span>
      <span class="footer-separator">•</span>
      <span class="footer-tagline">Church management made simple</span>
    </div>
    <div class="app-footer-right">
      <span>©️ <span id="footerYear"></span></span>
      <span class="footer-separator">•</span>
      <span class="footer-powered">Built by <span class="footer-rubari">Rubari Consulting Ltd.</span></span>
    </div>
  </div>
</footer>

<script>
(function () {
  var el = document.getElementById('footerYear');
  if (el) el.textContent = new Date().getFullYear();
})();
</script>

</body>
</html>
"""

    attention_links: List[str] = []
    if can_view_action_items:
        attention_links.append('<a class="btn-link" href="/action-items/board">Open Action Items board</a>')
    if can_view_tasks:
        if attention_links:
            attention_links.append('<span class="muted"> • </span>')
        attention_links.append('<a class="btn-link" href="/tasks">Open Tasks</a>')

    attention_links_html = "".join(attention_links)

    html = base_html
    html = html.replace("__NAV__", nav_html)

    html = html.replace("__TOTAL_MEMBERS__", str(total_members))
    html = html.replace("__WEEK_ATTENDANCE__", str(week_attendance_total))
    html = html.replace("__WEEK_NEWCOMERS__", str(week_newcomers_total))
    html = html.replace("__MONTH_COLLECTIONS__", f"{month_collections:,.2f}")
    html = html.replace("__MONTH_EXPENSES__", f"{month_expenses:,.2f}")

    html = html.replace("__FOLLOW_OPEN__", str(follow_open))
    html = html.replace("__FOLLOW_IN_PROGRESS__", str(follow_in_progress))
    html = html.replace("__FOLLOW_DONE__", str(follow_done))

    html = html.replace("__UPCOMING_BIRTHDAYS__", overview_birthdays_html)
    html = html.replace("__UPCOMING_ANNIVERSARIES__", overview_anniversaries_html)
    html = html.replace("__PROGRAMS_READINESS__", programs_html)

    html = html.replace("__BLOCKED_STORIES__", str(blocked_stories_total))
    html = html.replace("__BLOCKED_TASKS__", str(blocked_tasks_total))
    html = html.replace("__BLOCKED_ITEMS__", blocked_items_html)
    html = html.replace("__ATTENTION_LINKS__", attention_links_html)

    html = html.replace("__RECENT_REVIEWS__", reviews_html)
    html = html.replace("__TOP_INSIGHTS__", insights_html)
    html = html.replace("__TRANSPORT_MANIFEST_DT__", transport_manifest_dt)


    html = _apply_i18n(html)
    return html