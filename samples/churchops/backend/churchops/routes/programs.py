# backend/churchops/routes/programs.py

from __future__ import annotations

import calendar
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from flask import Blueprint, abort, redirect, request, url_for, session, g, session, g
from flask_login import current_user, login_required
from flask_wtf.csrf import generate_csrf
from markupsafe import escape

from churchops.layout import wrap_page

programs_bp = Blueprint("programs", __name__)

BASE_DIR = Path(__file__).resolve().parents[1]

# Global (legacy) data files (kept for backward compatibility / migration)
LEGACY_EPICS_FILE = BASE_DIR / "epics_data.json"
LEGACY_STORIES_FILE = BASE_DIR / "stories_data.json"  # Action Items
LEGACY_TASKS_FILE = BASE_DIR / "tasks_data.json"
LEGACY_PROGRAM_REVIEWS_FILE = BASE_DIR / "program_reviews.json"


# -----------------------------
# i18n helpers (EN/FR)
# -----------------------------
def _lang() -> str:
    """Return 'fr' when the UI language is French, else 'en'."""
    try:
        v = getattr(g, "lang", None) or getattr(g, "language", None)
        if v:
            return str(v).strip().lower()
    except Exception:
        pass
    try:
        v = session.get("lang") or session.get("language")
        if v:
            return str(v).strip().lower()
    except Exception:
        pass
    try:
        v = request.args.get("lang")
        if v:
            return str(v).strip().lower()
    except Exception:
        pass
    return "en"


_I18N_FR: dict[str, str] = {
    # Program page controls
    "Programs": "Programmes",
    "Search programs…": "Rechercher programmes…",
    "Search programs...": "Rechercher programmes…",
    "Apply": "Appliquer",
    "Reset": "Réinitialiser",

    # Calendar helpers
    "No programs": "Aucun programme",
    "Tip: click an empty date to create a new Program. Click a dotted date to jump to its Programs on the board.": (
        "Astuce : cliquez sur une date vide pour créer un nouveau programme. "
        "Cliquez sur une date pointillée pour accéder à ses programmes sur le tableau."
    ),

    # Common labels used in this page
    "Scheduled:": "Planifié :",
    "Actions": "Actions",
    "Tasks": "Tâches",
    "Action Items": "Actions",
}


_FR_MONTHS: dict[int, str] = {
    1: "Janvier",
    2: "Février",
    3: "Mars",
    4: "Avril",
    5: "Mai",
    6: "Juin",
    7: "Juillet",
    8: "Août",
    9: "Septembre",
    10: "Octobre",
    11: "Novembre",
    12: "Décembre",
}

_FR_DOW = ["Dim", "Lun", "Mar", "Mer", "Jeu", "Ven", "Sam"]


def _t(en_text: str) -> str:
    if _lang() != "fr":
        return en_text
    return _I18N_FR.get(en_text, en_text)


def _calendar_month_title(month: date) -> str:
    """Month header like 'January 2026' (EN) or 'Janvier 2026' (FR)."""
    if _lang() != "fr":
        return month.strftime("%B %Y")
    return f"{_FR_MONTHS.get(month.month, month.strftime('%B'))} {month.year}"


def _calendar_dow_labels() -> list[str]:
    if _lang() == "fr":
        return list(_FR_DOW)
    return ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


def _apply_i18n(html: str) -> str:
    """Apply simple EN->FR substitutions to an HTML string."""
    if _lang() != "fr" or not isinstance(html, str) or not html:
        return html

    # Longest keys first to avoid partial replacements overriding larger strings.
    for en in sorted(_I18N_FR.keys(), key=len, reverse=True):
        html = html.replace(en, _I18N_FR[en])
    return html


# -----------------------------
# Multi-tenancy helpers
# -----------------------------
def _norm(v: Any) -> str:
    return (str(v) if v is not None else "").strip()


def _slug(v: str) -> str:
    s = _norm(v).lower()
    s = re.sub(r"[^a-z0-9_\-]+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    return s or "default"


def _tenant_from_user() -> str:
    """
    Best-effort tenant resolution.
    Tries common attributes on current_user (tenant_id / church_id / org_id...).
    """
    for attr in (
        "tenant_id",
        "tenant",
        "church_id",
        "church",
        "org_id",
        "organization_id",
        "account_id",
    ):
        try:
            v = _norm(getattr(current_user, attr, ""))
            if v:
                return v
        except Exception:
            continue
    return ""


def _tenant_from_request() -> str:
    """Best-effort tenant lookup from request/session context."""
    # 1) explicit header (API / reverse proxy)
    for key in ("X-Tenant", "X-ChurchOps-Tenant", "X-ChurchOps-Tenant-Id", "X-Tenant-Id"):
        try:
            v = _norm(request.headers.get(key))
            if v:
                return v
        except Exception:
            pass

    # 2) query param
    try:
        v = _norm(request.args.get("tenant") or request.args.get("tenant_id") or request.args.get("t"))
        if v:
            return v
    except Exception:
        pass

    # 3) cookie
    try:
        v = _norm(request.cookies.get("tenant") or request.cookies.get("tenant_id"))
        if v:
            return v
    except Exception:
        pass

    # 4) session (UI tenant switcher usually stores it here)
    for key in ("tenant", "tenant_id", "tenant_slug", "active_tenant", "active_tenant_id", "active_tenant_slug"):
        try:
            v = _norm(session.get(key))
            if v:
                return v
        except Exception:
            pass

    # 5) flask.g (set by middleware, if any)
    for key in ("tenant", "tenant_id", "tenant_slug", "org", "org_id", "org_slug"):
        try:
            v = _norm(getattr(g, key, ""))
            if v:
                return v
        except Exception:
            pass

    return 
def _current_tenant() -> str:
    """Returns the active tenant slug. Evaluated per-request (no caching)."""
    return _slug(_tenant_from_user() or _tenant_from_request() or "demo")



def _ensure_dir(p: Path) -> None:
    try:
        p.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass


def _tenant_dir() -> Path:
    """Tenant data directory: backend/instance/tenants/<tenant>/"""
    backend_dir = Path(__file__).resolve().parents[2]  # .../backend
    tenants_root = backend_dir / "instance" / "tenants"
    td = tenants_root / _current_tenant()
    _ensure_dir(td)
    return td



def _tenant_file_or_legacy(filename: str, legacy_path: Path) -> Path:
    """
    Use tenant-scoped file if it exists; else fall back to legacy global file if present.
    Writes always go to tenant-scoped path (created if needed).
    """
    tpath = _tenant_dir() / filename
    if tpath.exists():
        return tpath
    if legacy_path.exists():
        return legacy_path
    return tpath


def _epics_file() -> Path:
    return _tenant_file_or_legacy("epics_data.json", LEGACY_EPICS_FILE)


def _stories_file() -> Path:
    return _tenant_file_or_legacy("stories_data.json", LEGACY_STORIES_FILE)


def _tasks_file() -> Path:
    return _tenant_file_or_legacy("tasks_data.json", LEGACY_TASKS_FILE)


def _program_reviews_file() -> Path:
    return _tenant_file_or_legacy("program_reviews.json", LEGACY_PROGRAM_REVIEWS_FILE)


# -----------------------------
# Role / permission helpers
# -----------------------------
def _current_role() -> str:
    try:
        return (getattr(current_user, "role", "") or "").lower().strip()
    except Exception:
        return ""


def _can_manage() -> bool:
    return _current_role() in {"admin", "pastor"}


# -----------------------------
# CSRF helpers (Flask-WTF)
# -----------------------------
def _csrf_input() -> str:
    """
    Returns a hidden input with a Flask-WTF CSRF token.
    Works with global CSRFProtect() enabled.
    """
    try:
        token = generate_csrf()
        return f'<input type="hidden" name="csrf_token" value="{escape(token)}" />'
    except Exception:
        return ""


# -----------------------------
# Helpers: load / save JSON
# -----------------------------
def _epic_date_key(e: Dict[str, Any]):
    d = _norm(e.get("start_date"))
    try:
        return datetime.fromisoformat(d)
    except Exception:
        return datetime.max  # undated programs go last


def _load_json_list(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_json_list(path: Path, rows: List[Dict[str, Any]]) -> None:
    """
    Saves to tenant-scoped path if the caller passed a legacy file path.
    This prevents accidentally writing tenant data into the shared legacy files.
    """
    # If someone passed the legacy file path, redirect write to tenant path.
    if path == LEGACY_EPICS_FILE:
        path = _tenant_dir() / "epics_data.json"
    elif path == LEGACY_STORIES_FILE:
        path = _tenant_dir() / "stories_data.json"
    elif path == LEGACY_TASKS_FILE:
        path = _tenant_dir() / "tasks_data.json"
    elif path == LEGACY_PROGRAM_REVIEWS_FILE:
        path = _tenant_dir() / "program_reviews.json"

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    try:
        with path.open("w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _now_z() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def _new_id(prefix: str) -> str:
    return f"{prefix}_{int(datetime.utcnow().timestamp() * 1000)}"


def _find(rows: List[Dict[str, Any]], row_id: str) -> Dict[str, Any] | None:
    rid = _norm(row_id)
    for r in rows:
        if _norm(r.get("id")) == rid:
            return r
    return None


def _quarter_label_and_sort(start_date: str) -> Tuple[str, Tuple[int, int]]:
    """
    Returns ("Qx YYYY" or "No date", (YYYY, quarter) sort key).
    "No date" goes last.
    """
    sd = _norm(start_date)
    try:
        dt = datetime.fromisoformat(sd)
        qnum = ((dt.month - 1) // 3) + 1
        return f"Q{qnum} {dt.year}", (dt.year, qnum)
    except Exception:
        return "No date", (9999, 9)


# -----------------------------
# Program Review helpers
# -----------------------------
def _find_review(rows: List[Dict[str, Any]], program_id: str) -> Dict[str, Any] | None:
    pid = _norm(program_id)
    for r in rows:
        if _norm(r.get("program_id")) == pid:
            return r
    return None


def _current_username() -> str:
    for attr in ("username", "email", "name"):
        try:
            v = _norm(getattr(current_user, attr, ""))
            if v:
                return v
        except Exception:
            continue
    role = _current_role()
    return role or "user"


def _safe_parse_iso(dt_str: str) -> datetime:
    s = _norm(dt_str)
    if not s:
        return datetime.min
    try:
        # supports "....Z" from _now_z()
        if s.endswith("Z"):
            s = s[:-1]
        return datetime.fromisoformat(s)
    except Exception:
        return datetime.min


def _text_lines(v: str) -> List[str]:
    """
    Turn a block of text into reasonable "insight" lines.
    Splits on newlines and bullets, trims, removes empties.
    """
    s = _norm(v)
    if not s:
        return []
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    raw: List[str] = []
    for line in s.split("\n"):
        line = line.strip()
        line = re.sub(r"^[\-\*\u2022]+\s*", "", line)  # remove leading bullets -,*,•
        if line:
            raw.append(line)
    # also split very long single lines by ";"
    out: List[str] = []
    for item in raw:
        if ";" in item and len(item) > 140:
            parts = [p.strip() for p in item.split(";") if p.strip()]
            out.extend(parts)
        else:
            out.append(item)
    # de-dup while preserving order
    seen = set()
    final: List[str] = []
    for x in out:
        k = x.lower()
        if k in seen:
            continue
        seen.add(k)
        final.append(x)
    return final


def _extract_review_insights(review: Dict[str, Any]) -> List[Dict[str, str]]:
    """
    Returns list of insight dicts:
      {"source": "improvements|didnt_go_well|decisions|went_well", "text": "..."}
    We prioritize improvements + didnt_go_well + decisions.
    """
    insights: List[Dict[str, str]] = []
    for field in ("improvements", "didnt_go_well", "decisions", "went_well"):
        lines = _text_lines(_norm(review.get(field)))
        for t in lines:
            if len(t) < 8:
                continue
            insights.append({"source": field, "text": t})
    return insights


def _title_tokens(title: str) -> List[str]:
    """
    Basic tokenization for "similar program" matching.
    """
    t = re.sub(r"[^a-zA-Z0-9\s]", " ", _norm(title).lower())
    toks = [x.strip() for x in t.split() if x.strip()]
    stop = {"program", "service", "meeting", "event", "the", "and", "of", "for", "to", "a", "in", "on"}
    toks = [x for x in toks if x not in stop and len(x) >= 3]
    return toks[:10]


def _similar_past_insights(
    new_title: str,
    selected_date: str,
    reviews: List[Dict[str, Any]],
    limit_reviews: int = 6,
    limit_insights: int = 12,
) -> List[Dict[str, Any]]:
    """
    Pull "similar" insights from past reviews.
    Similarity rules (simple + stable):
      - If title has tokens, prefer reviews whose title_snapshot shares any token
      - Also prefer reviews in same quarter as selected_date (if provided)
    Returns list items:
      {"program_id":..., "title":..., "updated_at":..., "updated_by":..., "insights":[{"source":..., "text":...}, ...]}
    """
    toks = _title_tokens(new_title)
    sd = _norm(selected_date)

    want_q = None
    if sd:
        try:
            dt = datetime.fromisoformat(sd)
            want_q = (dt.year, ((dt.month - 1) // 3) + 1)
        except Exception:
            want_q = None

    scored: List[Tuple[int, datetime, Dict[str, Any]]] = []
    for r in reviews:
        title_snap = _norm(r.get("title_snapshot"))
        start_snap = _norm(r.get("start_date_snapshot"))
        updated_at = _safe_parse_iso(_norm(r.get("updated_at")))
        score = 0

        if toks:
            tt = " ".join(_title_tokens(title_snap))
            for tok in toks:
                if tok in tt:
                    score += 3

        if want_q and start_snap:
            try:
                dts = datetime.fromisoformat(start_snap)
                q = ((dts.month - 1) // 3) + 1
                if (dts.year, q) == want_q:
                    score += 2
            except Exception:
                pass

        scored.append((score, updated_at, r))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)

    picked: List[Dict[str, Any]] = []
    total_insights = 0
    for score, _, r in scored:
        if len(picked) >= limit_reviews:
            break
        ins = _extract_review_insights(r)
        if not ins:
            continue
        if toks and score == 0 and picked:
            continue

        ins = ins[:6]
        total_insights += len(ins)
        picked.append(
            {
                "program_id": _norm(r.get("program_id")),
                "title": _norm(r.get("title_snapshot")) or "Program",
                "start_date": _norm(r.get("start_date_snapshot")),
                "updated_at": _norm(r.get("updated_at")) or "—",
                "updated_by": _norm(r.get("updated_by")) or "—",
                "insights": ins,
            }
        )
        if total_insights >= limit_insights:
            break

    return picked


def _make_action_item(epic_id: str, title: str, description: str, source: str, source_program_id: str) -> Dict[str, Any]:
    """
    Create a conservative Action Item object that won't break older boards.
    """
    t = _norm(title) or "Action Item"
    d = _norm(description)

    if len(t) > 90:
        t = t[:87].rstrip() + "…"

    meta_bits = []
    if source:
        meta_bits.append(f"Source: {source}")
    if source_program_id:
        meta_bits.append(f"From Program: {source_program_id}")
    if meta_bits:
        meta = " | ".join(meta_bits)
        if d:
            d = f"{d}\n\n---\n{meta}"
        else:
            d = meta

    return {
        "id": _new_id("story"),
        "epic_id": _norm(epic_id),
        "title": t,
        "description": d,
        "status": "backlog",
        "created_at": _now_z(),
        "updated_at": _now_z(),
        "created_by": _current_username(),
        "updated_by": _current_username(),
        "source": "review" if source else "",
        "source_ref": source_program_id or "",
        "tenant_id": _current_tenant(),
    }


# -----------------------------
# Rollup helpers (for Programs page)
# -----------------------------
def _task_status_norm(v: str) -> str:
    s = (v or "").strip().lower()
    if s in {"backlog", "todo", "in_progress", "blocked", "done"}:
        return s
    if s in {"open"}:
        return "todo"
    return "todo"


def _story_task_rollup(tasks: List[Dict[str, Any]], story_id: str) -> Tuple[int, int, bool]:
    sid = _norm(story_id)
    total = 0
    done = 0
    any_blocked = False
    for t in tasks:
        if _norm(t.get("story_id")) != sid:
            continue
        total += 1
        st = _task_status_norm(_norm(t.get("status")))
        if st == "done":
            done += 1
        if st == "blocked":
            any_blocked = True
    return done, total, any_blocked


def _rollup_program_counts(
    epic_id: str,
    stories: List[Dict[str, Any]],
    tasks: List[Dict[str, Any]],
) -> Tuple[int, int, int, int, bool]:
    """
    Returns:
      (action_items_total, action_items_done, tasks_total, tasks_done, any_blocked)
    """
    eid = _norm(epic_id)
    action_items = [s for s in stories if _norm(s.get("epic_id")) == eid]
    ai_total = len(action_items)

    ai_done = 0
    tasks_total = 0
    tasks_done = 0
    any_blocked = False

    for s in action_items:
        sid = _norm(s.get("id"))
        d, t, blk = _story_task_rollup(tasks, sid)
        tasks_total += t
        tasks_done += d
        if blk:
            any_blocked = True
        if t > 0 and d == t:
            ai_done += 1

    return ai_total, ai_done, tasks_total, tasks_done, any_blocked


def _program_bucket(ai_total: int, ai_done: int, tasks_total: int, tasks_done: int, any_blocked: bool) -> str:
    if any_blocked:
        return "blocked"

    if ai_total > 0:
        if ai_done == ai_total:
            return "done"
        return "in_progress"

    if tasks_total > 0:
        return "done" if tasks_done == tasks_total else "in_progress"

    return "backlog"


KANBAN = [
    ("backlog", "Backlog"),
    ("in_progress", "In Progress"),
    ("blocked", "Blocked"),
    ("done", "Done"),
]


# -----------------------------
# Calendar helpers (Programs page)
# -----------------------------
def _safe_int(v: Any, default: int) -> int:
    try:
        i = int(str(v))
        return i
    except Exception:
        return default


def _clamp(v: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, v))


def _render_month_calendar(
    year: int,
    month: int,
    date_marks: Dict[str, Dict[str, int]] | None = None,
    focus_date: str = "",
) -> str:
    """
    Renders a clean month calendar.

    Behaviour:
      - If a day has programs (dots/count), clicking it focuses the board on that date:
          /programs?y=YYYY&m=MM&focus=YYYY-MM-DD
      - If a day has no programs, clicking it creates a new program for that date:
          /programs/new?date=YYYY-MM-DD
    """
    cal = calendar.Calendar(firstweekday=6)  # Sunday
    weeks = cal.monthdayscalendar(year, month)

    month_name = _calendar_month_title(date(year, month, 1))

    if month == 1:
        py, pm = year - 1, 12
    else:
        py, pm = year, month - 1

    if month == 12:
        ny, nm = year + 1, 1
    else:
        ny, nm = year, month + 1

    prev_url = f"/programs?y={py}&m={pm}"
    next_url = f"/programs?y={ny}&m={nm}"

    headers = _calendar_dow_labels()
    head_html = "".join([f"<div class='cal-head-cell'>{h}</div>" for h in headers])

    tip_text = _t("Tip: click an empty date to create a new Program. Click a dotted date to jump to its Programs on the board.")

    today = date.today()
    cells: List[str] = []
    marks_map = date_marks or {}
    fdate = _norm(focus_date)

    for w in weeks:
        for d in w:
            if d == 0:
                cells.append("<div class='cal-cell cal-empty'></div>")
                continue

            day_date = date(year, month, d)
            day_str = day_date.isoformat()
            is_today = (day_date == today)
            is_focus = (fdate == day_str)

            marks = marks_map.get(day_str, {})
            total_marks = 0
            try:
                total_marks = int(sum(marks.values()))
            except Exception:
                total_marks = 0

            marks_html = ""
            if total_marks > 0:
                dots: List[str] = []
                for k in ["blocked", "in_progress", "backlog", "done"]:
                    if int(marks.get(k, 0) or 0) > 0:
                        dots.append(
                            f"<span class='cal-dot cal-dot-{escape(k)}' title='{escape(k)}: {int(marks[k])}'></span>"
                        )
                dots_html = "".join(dots)
                marks_html = (
                    f"<div class='cal-marks'><div class='cal-dots'>{dots_html}</div></div>"
                    f"<span class='cal-count' aria-label='Programs on {escape(day_str)}: {total_marks}'>{total_marks}</span>"
                )

            if total_marks > 0:
                href = f"/programs?y={year}&m={month}&focus={escape(day_str)}"
                title = f"View programs on {day_str}"
            else:
                href = f"/programs/new?date={escape(day_str)}"
                title = f"Create Program on {day_str}"

            cls = "cal-cell cal-day"
            if is_today:
                cls += " cal-today"
            if is_focus:
                cls += " cal-focus"

            cells.append(
                f"""
                <a class="{cls}" href="{href}" title="{escape(title)}">
                  <div class="cal-num">{d}</div>
                  {marks_html}
                </a>
                """
            )

    grid_html = "".join(cells)

    return f"""
    <div class="programs-calendar">
      <div class="cal-top">
        <div class="cal-title">{escape(month_name)}</div>
        <div class="cal-nav">
          <a class="btn btn-small" href="{escape(prev_url)}">←</a>
          <a class="btn btn-small" href="{escape(next_url)}">→</a>
        </div>
      </div>

      <div class="cal-grid cal-head">{head_html}</div>
      <div class="cal-grid cal-body">{grid_html}</div>

      <div class="muted" style="margin-top:10px; font-size:.9rem;">
        {tip_text}
      </div>
    </div>
    """


# -----------------------------
# ROUTES
# -----------------------------
@programs_bp.route("/programs", strict_slashes=False)
@programs_bp.route("/programs/", strict_slashes=False)
@programs_bp.route("/programs/overview", strict_slashes=False)
@login_required
def programs_overview() -> str:
    epics_file = _epics_file()
    stories_file = _stories_file()
    tasks_file = _tasks_file()

    # DEBUG: helps confirm tenant routing in logs
    try:
        print(f"[programs] tenant={_current_tenant()} epics_file={epics_file} stories_file={stories_file} tasks_file={tasks_file}")
    except Exception:
        pass

    epics = _load_json_list(epics_file)
    stories = _load_json_list(stories_file)
    tasks = _load_json_list(tasks_file)

    q = _norm(request.args.get("q")).lower()
    focus = _norm(request.args.get("focus"))  # YYYY-MM-DD

    epics_sorted = sorted(epics, key=_epic_date_key)

    cards_by_col: Dict[str, List[Dict[str, Any]]] = {k: [] for k, _ in KANBAN}
    date_marks: Dict[str, Dict[str, int]] = {}

    for e in epics_sorted:
        eid = _norm(e.get("id"))
        title = _norm(e.get("title")) or "Untitled Program"
        desc = _norm(e.get("description"))
        owner = _norm(e.get("owner"))
        start_date = _norm(e.get("start_date"))

        if q:
            hay = " ".join([title, desc, owner, eid, start_date]).lower()
            if q not in hay:
                continue

        ai_total, ai_done, t_total, t_done, any_blocked = _rollup_program_counts(eid, stories, tasks)
        bucket = _program_bucket(ai_total, ai_done, t_total, t_done, any_blocked)

        if start_date:
            date_marks.setdefault(start_date, {})
            date_marks[start_date][bucket] = int(date_marks[start_date].get(bucket, 0) or 0) + 1

        view_url = url_for("programs.programs_view", program_id=eid)
        action_items_url = f"/action-items/board?epic={escape(eid)}"
        tasks_url = f"/tasks?epic={escape(eid)}"

        owner_html = f"<span class='muted'>{escape(owner)}</span>" if owner else "<span class='muted'>—</span>"
        desc_html = f"<div class='program-card-desc muted'>{escape(desc)}</div>" if desc else ""

        badge_html_parts = [
            f'<span class="program-badge">Action Items: {ai_done}/{ai_total}</span>',
            f'<span class="program-badge">Tasks: {t_done}/{t_total}</span>',
        ]
        if any_blocked:
            badge_html_parts.append('<span class="program-badge program-badge-danger">Blocked</span>')

        q_label, q_sort = _quarter_label_and_sort(start_date)

        card_html = f"""
        <div class="program-card board-card"
             data-program-id="{escape(eid)}"
             data-start-date="{escape(start_date)}"
             data-status="{escape(bucket)}"
             tabindex="0"
             onclick="window.location.href='{escape(view_url)}'">
          <div class="program-card-top">
            <div class="program-card-title">{escape(title)}</div>
            <div class="program-card-actions">
              <a class="btn btn-small" href="{escape(action_items_url)}" onclick="event.stopPropagation()">Action Items</a>
              <a class="btn btn-small" href="{escape(tasks_url)}" onclick="event.stopPropagation()">Tasks</a>
            </div>
          </div>
          <div class="program-card-meta">{owner_html}</div>
          {desc_html}
          <div class="program-card-badges">{" ".join(badge_html_parts)}</div>
        </div>
        """

        cards_by_col[bucket].append(
            {
                "id": eid,
                "title": title,
                "start_date": start_date,
                "quarter": q_label,
                "quarter_sort": q_sort,
                "html": card_html,
            }
        )

    new_btn = ""
    if _can_manage():
        new_btn = f'<a class="btn btn-primary" href="{escape(url_for("programs.programs_new"))}">+ New Program</a>'

    q_html = escape(_norm(request.args.get("q")))

    today = date.today()
    y = _safe_int(request.args.get("y"), today.year)
    m = _safe_int(request.args.get("m"), today.month)
    m = _clamp(m, 1, 12)
    y = _clamp(y, 2000, 2100)

    calendar_html = _render_month_calendar(y, m, date_marks, focus_date=focus)

    columns_html_parts: List[str] = []
    for key, label in KANBAN:
        col_cards = cards_by_col.get(key) or []

        def _card_date_sort_key(c: Dict[str, Any]) -> Tuple[int, str]:
            sd = _norm(c.get("start_date"))
            try:
                return (0, datetime.fromisoformat(sd).isoformat())
            except Exception:
                return (1, "9999-12-31")

        col_cards_sorted = sorted(col_cards, key=_card_date_sort_key)

        if col_cards_sorted:
            groups: Dict[Tuple[int, int], Dict[str, Any]] = {}
            for c in col_cards_sorted:
                qsort = c.get("quarter_sort") or (9999, 9)
                qname = _norm(c.get("quarter")) or "No date"
                groups.setdefault(qsort, {"name": qname, "items": []})
                groups[qsort]["items"].append(c["html"])

            parts: List[str] = []
            for qsort in sorted(groups.keys()):
                parts.append(f'<div class="program-group-head">{escape(groups[qsort]["name"])}</div>')
                parts.append("\n".join(groups[qsort]["items"]))
            cards_html = "\n".join(parts)
            col_count = len(col_cards_sorted)
        else:
            cards_html = f'<div class="program-lane-empty muted">{_t("No programs")}</div>'
            col_count = 0

        columns_html_parts.append(
            f"""
            <section class="program-col" data-status="{escape(key)}" id="lane-{escape(key)}">
              <header class="program-col-head">
                <div class="program-col-title">{escape(label)}</div>
                <div class="program-col-count">{col_count}</div>
              </header>
              <div class="program-lane">
                {cards_html}
              </div>
            </section>
            """
        )

    columns_html = "\n".join(columns_html_parts)

    focus_banner = ""
    if focus:
        focus_banner = f"""
        <div class="focus-banner" data-focus="{escape(focus)}">
          <div>
            <strong>Showing Programs for:</strong> {escape(focus)}
            <span class="muted" style="margin-left:6px;">(auto-jump to Backlog first)</span>
          </div>
          <div>
            <a class="btn btn-small" href="/programs?y={y}&m={m}">Clear</a>
          </div>
        </div>
        """

    focus_js = ""
    if focus:
        focus_js = f"""
<script>
(function() {{
  var focus = {json.dumps(focus)};
  if (!focus) return;

  function pickTarget() {{
    var preferred = document.querySelector('.program-card[data-start-date="' + focus + '"][data-status="backlog"]');
    if (preferred) return preferred;
    var any = document.querySelector('.program-card[data-start-date="' + focus + '"]');
    return any || null;
  }}

  function highlightAll() {{
    var nodes = document.querySelectorAll('.program-card[data-start-date="' + focus + '"]');
    nodes.forEach(function(n) {{ n.classList.add('program-card-focus-hit'); }});
  }}

  var target = pickTarget();
  if (target) {{
    highlightAll();
    target.scrollIntoView({{ behavior: "smooth", block: "center", inline: "nearest" }});
    target.classList.add('program-card-focus-main');
    try {{
      var lane = target.closest('.program-col');
      if (lane && lane.scrollIntoView) {{
        lane.scrollIntoView({{ behavior: "smooth", block: "nearest", inline: "start" }});
      }}
    }} catch (e) {{}}
  }}
}})();
</script>
"""

    body_html = f"""
<style>
  .programs-page .muted {{ color: var(--color-text-muted, #6b7280); }}
  body.dark-mode .programs-page .muted {{ color: #9ca3af; }}

  .programs-page .page-container {{
    padding-top: 20px;
    max-width: 1380px;
    margin: 0 auto;
  }}
  .programs-page .page-section {{
    max-width: 1380px;
    margin: 0 auto;
  }}

  .programs-toolbar {{
    display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap;
    align-items:center; margin: 12px 0 14px;
  }}

  .programs-filters {{
    display:flex; gap:8px; flex-wrap:wrap; align-items:center;
  }}

  .programs-filters input {{
    padding:8px 10px; border-radius:10px;
    border:1px solid rgba(148,163,184,.6);
    background:#fff; min-width: 240px;
  }}

  body.dark-mode .programs-filters input {{
    background:#020617; border-color: rgba(51,65,85,.9); color:#e5e7eb;
  }}

  .programs-layout {{
    display:grid;
    grid-template-columns: 380px 1fr;
    gap: 14px;
    align-items:start;
    justify-content: center;
  }}
  @media (max-width: 980px) {{
    .programs-layout {{ grid-template-columns: 1fr; }}
  }}

  .focus-banner {{
    display:flex;
    align-items:center;
    justify-content:space-between;
    gap:10px;
    padding: 10px 12px;
    border-radius: 14px;
    border: 1px solid rgba(91,33,255,.25);
    background: rgba(91,33,255,.08);
    margin: 10px 0 12px;
  }}
  body.dark-mode .focus-banner {{
    background: rgba(91,33,255,.12);
    border-color: rgba(91,33,255,.30);
  }}

  .programs-calendar {{
    border: 1px solid rgba(148,163,184,.35);
    border-radius: 14px;
    background: rgba(255,255,255,.55);
    backdrop-filter: blur(6px);
    padding: 12px;
  }}
  body.dark-mode .programs-calendar {{
    background: rgba(2,6,23,.55);
    border-color: rgba(51,65,85,.65);
  }}

  .cal-top {{ display:flex; align-items:center; justify-content:space-between; gap: 10px; margin-bottom: 10px; }}
  .cal-title {{ font-weight: 900; }}
  .cal-nav {{ display:flex; gap:8px; }}

  .cal-grid {{ display:grid; grid-template-columns: repeat(7, 1fr); gap: 6px; }}
  .cal-head-cell {{
    font-size: .78rem; font-weight: 800;
    color: var(--color-text-muted, #6b7280);
    text-align:center; padding: 6px 0;
  }}
  body.dark-mode .cal-head-cell {{ color: #9ca3af; }}

  .cal-cell {{
    border-radius: 12px;
    border: 1px solid rgba(148,163,184,.35);
    background: rgba(255,255,255,.78);
    min-height: 44px;
    display:flex;
    flex-direction: column;
    align-items:flex-start;
    justify-content:flex-start;
    padding: 8px 10px;
    text-decoration:none;
    color: inherit;
    transition: transform 180ms ease, box-shadow 180ms ease, border-color 180ms ease;
    position: relative;
  }}
  body.dark-mode .cal-cell {{
    background: rgba(2,6,23,.78);
    border-color: rgba(51,65,85,.85);
  }}
  .cal-empty {{ opacity: .35; pointer-events:none; }}
  .cal-day:hover {{
    transform: translateY(-2px);
    box-shadow: 0 10px 24px rgba(15,23,42,.10);
    border-color: rgba(79, 70, 229, 0.45);
  }}
  .cal-day:focus {{
    outline: none;
    box-shadow: 0 0 0 3px rgba(91, 33, 255, 0.22), 0 10px 24px rgba(15,23,42,.10);
    border-color: rgba(91, 33, 255, 0.45);
  }}
  .cal-num {{ font-weight: 900; font-size: .95rem; }}
  .cal-today {{
    border-color: rgba(91, 33, 255, 0.45);
    box-shadow: inset 0 0 0 2px rgba(91,33,255,.14);
  }}
  .cal-focus {{
    border-color: rgba(91,33,255,.55);
    box-shadow: inset 0 0 0 2px rgba(91,33,255,.22);
  }}

  .cal-marks {{
    margin-top: auto;
    display:flex;
    align-items:center;
    gap:6px;
  }}
  .cal-dots {{
    display:flex;
    gap:6px;
    align-items:center;
  }}
  .cal-dot {{
    width:8px; height:8px; border-radius:999px;
    display:inline-block;
    border:1px solid rgba(148,163,184,.55);
  }}
  .cal-dot-blocked {{ background: rgba(239,68,68,.85); border-color: rgba(239,68,68,.75); }}
  .cal-dot-in_progress {{ background: rgba(245,158,11,.85); border-color: rgba(245,158,11,.75); }}
  .cal-dot-backlog {{ background: rgba(59,130,246,.85); border-color: rgba(59,130,246,.75); }}
  .cal-dot-done {{ background: rgba(34,197,94,.85); border-color: rgba(34,197,94,.75); }}

  .cal-count {{
    position: absolute;
    top: 6px;
    right: 6px;
    font-size: .68rem;
    font-weight: 900;
    padding: 0 6px;
    line-height: 16px;
    height: 16px;
    border-radius: 999px;
    border: 1px solid rgba(148,163,184,.45);
    background: rgba(255,255,255,.55);
    opacity: .72;
  }}
  body.dark-mode .cal-count {{
    background: rgba(2,6,23,.55);
    border-color: rgba(51,65,85,.75);
    opacity: .78;
  }}

  .program-board {{
    display:grid;
    grid-template-columns: repeat(4, minmax(280px, 1fr));
    gap:14px;
    align-items:start;
    width:100%;
    justify-content: center;
  }}

  @media (max-width: 980px) {{
    .program-board {{
      display:flex; gap:14px; overflow-x:auto; padding-bottom: 10px;
      scroll-snap-type: x proximity;
      justify-content: flex-start;
    }}
    .program-col {{
      min-width: 320px; flex: 0 0 auto; scroll-snap-align: start;
    }}
  }}

  .program-col {{
    border: 1px solid rgba(148,163,184,.35);
    border-radius: 14px;
    background: rgba(255,255,255,.55);
    backdrop-filter: blur(6px);
    padding: 10px;
    transition: transform 220ms ease, box-shadow 220ms ease, border-color 220ms ease;
  }}
  body.dark-mode .program-col {{
    background: rgba(2,6,23,.55);
    border-color: rgba(51,65,85,.65);
  }}

  .program-col-head {{
    display:flex; align-items:center; justify-content:space-between;
    gap:10px; padding: 6px 6px 10px;
  }}
  .program-col-title {{ font-weight: 900; font-size: .95rem; }}
  .program-col-count {{
    font-size: .78rem;
    padding: 2px 10px;
    border-radius: 999px;
    border: 1px solid rgba(148,163,184,.55);
    background: rgba(255,255,255,.7);
  }}
  body.dark-mode .program-col-count {{
    background: rgba(2,6,23,.7);
    border-color: rgba(51,65,85,.9);
  }}

  .program-lane {{ display:flex; flex-direction:column; gap:10px; padding: 6px; min-height: 140px; }}
  .program-lane-empty {{
    padding: 10px; border-radius: 12px;
    border: 1px dashed rgba(148,163,184,.55);
    text-align:center;
  }}
  body.dark-mode .program-lane-empty {{ border-color: rgba(51,65,85,.9); }}

  .program-group-head {{
    font-weight: 900;
    font-size: .8rem;
    letter-spacing: .02em;
    color: var(--color-text-muted, #6b7280);
    padding: 6px 10px;
    margin: 4px 0 2px;
    border-radius: 10px;
    border: 1px dashed rgba(148,163,184,.45);
    background: rgba(255,255,255,.55);
  }}
  body.dark-mode .program-group-head {{
    color:#9ca3af;
    background: rgba(2,6,23,.45);
    border-color: rgba(51,65,85,.75);
  }}

  .program-card {{
    border: 1px solid rgba(148,163,184,.35);
    border-radius: 14px;
    background: rgba(255,255,255,.88);
    padding: 12px;
    cursor: pointer;
    transition: transform 180ms cubic-bezier(0.22, 1, 0.36, 1),
                box-shadow 180ms cubic-bezier(0.22, 1, 0.36, 1),
                border-color 180ms ease,
                background-color 180ms ease;
    will-change: transform;
    transform: translateZ(0);
  }}
  body.dark-mode .program-card {{
    background: rgba(2,6,23,.88);
    border-color: rgba(51,65,85,.85);
  }}
  .program-card:hover {{
    transform: translateY(-2px);
    box-shadow: 0 14px 34px rgba(15,23,42,.12);
    border-color: rgba(79, 70, 229, 0.45);
  }}
  .program-card:focus {{
    outline: none;
    box-shadow: 0 0 0 3px rgba(91, 33, 255, 0.22), 0 14px 34px rgba(15,23,42,.12);
    border-color: rgba(91, 33, 255, 0.45);
  }}

  .program-badge {{
    font-size: .75rem;
    padding: 2px 10px;
    border-radius: 999px;
    border: 1px solid rgba(148,163,184,.55);
    background: rgba(255,255,255,.7);
    white-space: nowrap;
  }}
  body.dark-mode .program-badge {{
    background: rgba(2,6,23,.7);
    border-color: rgba(51,65,85,.9);
  }}
  .program-badge-danger {{ border-color: rgba(239,68,68,.55); }}

  .program-card, .program-card * {{ min-width: 0; }}
  .program-card-title, .program-card-meta, .program-card-desc, .program-card-badges, .program-badge {{
    white-space: normal;
    overflow-wrap: anywhere;
    word-break: break-word;
  }}

  /* Mobile drag support helpers (non-destructive) */
  .program-board, .program-col, .program-lane {{ -webkit-user-select: none; user-select: none; }}
  .program-card.program-dragging {{
    opacity: .72;
    transform: scale(0.995);
  }}
  .program-col.program-drop-target {{
    border-color: rgba(91, 33, 255, 0.55);
    box-shadow: 0 0 0 3px rgba(91, 33, 255, 0.12);
  }}

  @media (prefers-reduced-motion: reduce) {{
    .program-card, .program-col, .cal-day, .board-card {{
      transition: none !important;
    }}
  }}
</style>

<div class="programs-page">
  <div class="page-container">
    <section class="page-section">
      <h1>Programs</h1>
      <p class="subtitle"></p>

      {focus_banner}

      <div class="programs-toolbar">
        <form class="programs-filters" method="get" action="/programs">
          <input name="q" placeholder="{_t("Search programs…")}" value="{q_html}" />
          <button class="btn btn-small" type="submit">{_t("Apply")}</button>
          <a class="btn btn-small" href="/programs">Reset</a>
        </form>

        <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
          {new_btn}
          <a class="btn" href="/action-items/board">Action Items</a>
          <a class="btn" href="/tasks">Tasks</a>
        </div>
      </div>

      <div class="programs-layout">
        {calendar_html}

        <div class="program-board">
          {columns_html}
        </div>
      </div>
    </section>
  </div>
</div>

<script>
/*
  Mobile drag-and-drop enablement (touch/pointer) for .program-card cards.
  This is a polyfill-style bridge: it synthesizes drag/drop events so the existing
  desktop DnD logic (already wired elsewhere) can react the same way on mobile.
*/
(function() {{
  function supportsPointer() {{
    return typeof window !== "undefined" && !!window.PointerEvent;
  }}

  function makeDataTransfer() {{
    var store = {{}};
    return {{
      dropEffect: "move",
      effectAllowed: "move",
      files: [],
      items: [],
      types: [],
      setData: function(type, val) {{
        store[type] = String(val);
        if (this.types.indexOf(type) === -1) this.types.push(type);
      }},
      getData: function(type) {{
        return store[type] || "";
      }},
      clearData: function(type) {{
        if (!type) {{
          store = {{}};
          this.types = [];
          return;
        }}
        delete store[type];
        var idx = this.types.indexOf(type);
        if (idx >= 0) this.types.splice(idx, 1);
      }}
    }};
  }}

  function dispatchDnDEvent(el, type, dt, clientX, clientY) {{
    if (!el) return;
    var ev;
    try {{
      ev = new Event(type, {{ bubbles: true, cancelable: true }});
    }} catch (e) {{
      ev = document.createEvent("Event");
      ev.initEvent(type, true, true);
    }}
    try {{ ev.dataTransfer = dt; }} catch (e) {{}}
    try {{ ev.clientX = clientX; ev.clientY = clientY; }} catch (e) {{}}
    el.dispatchEvent(ev);
  }}

  function closestLane(x, y) {{
    var el = document.elementFromPoint(x, y);
    if (!el) return null;
    return el.closest ? el.closest(".program-col") : null;
  }}

  function init() {{
    var cards = Array.prototype.slice.call(document.querySelectorAll(".program-card.board-card"));
    if (!cards.length) return;

    // Ensure draggable is enabled (desktop uses this; harmless on mobile)
    cards.forEach(function(card) {{
      try {{
        card.setAttribute("draggable", "true");
      }} catch (e) {{}}
    }});

    // If no pointer support, do nothing (keeps behavior unchanged)
    if (!supportsPointer()) return;

    var active = {{
      dragging: false,
      pointerId: null,
      startX: 0,
      startY: 0,
      lastX: 0,
      lastY: 0,
      card: null,
      dt: null,
      overLane: null,
      pressTimer: null,
      pressArmed: false
    }};

    function clearDropTargets() {{
      var lanes = document.querySelectorAll(".program-col.program-drop-target");
      lanes.forEach(function(l) {{ l.classList.remove("program-drop-target"); }});
    }}

    function setDropTarget(lane) {{
      if (active.overLane && active.overLane !== lane) {{
        active.overLane.classList.remove("program-drop-target");
      }}
      active.overLane = lane;
      if (lane) lane.classList.add("program-drop-target");
    }}

    function startDrag(card, x, y) {{
      if (!card) return;
      active.dragging = true;
      active.card = card;
      active.dt = makeDataTransfer();

      var pid = card.getAttribute("data-program-id") || "";
      var status = card.getAttribute("data-status") || "";
      // Common payload patterns (safe even if ignored)
      active.dt.setData("text/plain", pid);
      active.dt.setData("application/x-churchops-program-id", pid);
      active.dt.setData("application/x-churchops-status", status);

      card.classList.add("program-dragging");

      dispatchDnDEvent(card, "dragstart", active.dt, x, y);
    }}

    function endDrag(x, y) {{
      if (!active.card) return;

      var lane = closestLane(x, y);
      setDropTarget(lane);

      if (lane) {{
        dispatchDnDEvent(lane, "dragover", active.dt, x, y);
        dispatchDnDEvent(lane, "drop", active.dt, x, y);
      }}

      dispatchDnDEvent(active.card, "dragend", active.dt, x, y);

      active.card.classList.remove("program-dragging");
      clearDropTargets();

      active.dragging = false;
      active.pointerId = null;
      active.card = null;
      active.dt = null;
      active.overLane = null;
      active.pressArmed = false;

      if (active.pressTimer) {{
        clearTimeout(active.pressTimer);
        active.pressTimer = null;
      }}
    }}

    function onPointerDown(e) {{
      var card = e.target && e.target.closest ? e.target.closest(".program-card.board-card") : null;
      if (!card) return;

      // Don't start dragging when interacting with links/buttons inside the card
      if (e.target && e.target.closest && e.target.closest("a,button,input,select,textarea,label")) {{
        return;
      }}

      active.pointerId = e.pointerId;
      active.startX = e.clientX;
      active.startY = e.clientY;
      active.lastX = e.clientX;
      active.lastY = e.clientY;
      active.dragging = false;
      active.card = card;
      active.pressArmed = false;

      // Long-press to arm drag (prevents accidental scroll on mobile)
      if (active.pressTimer) clearTimeout(active.pressTimer);
      active.pressTimer = setTimeout(function() {{
        active.pressArmed = true;
        // Start drag immediately on long press (even without movement)
        startDrag(card, active.lastX, active.lastY);
        try {{ card.setPointerCapture(active.pointerId); }} catch (err) {{}}
      }}, 160);
    }}

    function onPointerMove(e) {{
      if (active.pointerId === null || e.pointerId !== active.pointerId) return;

      active.lastX = e.clientX;
      active.lastY = e.clientY;

      // If user moves enough before long-press, arm drag and start
      var dx = Math.abs(active.lastX - active.startX);
      var dy = Math.abs(active.lastY - active.startY);
      var movedEnough = (dx + dy) >= 10;

      if (!active.dragging && active.card && movedEnough) {{
        active.pressArmed = true;
        if (active.pressTimer) {{
          clearTimeout(active.pressTimer);
          active.pressTimer = null;
        }}
        startDrag(active.card, active.lastX, active.lastY);
        try {{ active.card.setPointerCapture(active.pointerId); }} catch (err) {{}}
      }}

      if (!active.dragging) return;

      // While dragging, prevent scrolling and feed dragover to lanes
      try {{ e.preventDefault(); }} catch (err) {{}}

      var lane = closestLane(active.lastX, active.lastY);
      setDropTarget(lane);
      if (lane) {{
        dispatchDnDEvent(lane, "dragover", active.dt, active.lastX, active.lastY);
      }}
    }}

    function onPointerUp(e) {{
      if (active.pointerId === null || e.pointerId !== active.pointerId) return;
      if (active.pressTimer) {{
        clearTimeout(active.pressTimer);
        active.pressTimer = null;
      }}
      if (active.dragging) {{
        try {{ e.preventDefault(); }} catch (err) {{}}
        endDrag(e.clientX, e.clientY);
      }} else {{
        // Not dragging: allow normal click behavior to proceed unchanged
        active.pointerId = null;
        active.card = null;
        active.pressArmed = false;
      }}
    }}

    function onPointerCancel(e) {{
      if (active.pointerId === null || e.pointerId !== active.pointerId) return;
      if (active.pressTimer) {{
        clearTimeout(active.pressTimer);
        active.pressTimer = null;
      }}
      if (active.dragging) {{
        endDrag(active.lastX, active.lastY);
      }} else {{
        active.pointerId = null;
        active.card = null;
        active.pressArmed = false;
      }}
    }}

    // Capture phase so we can preventDefault while dragging
    document.addEventListener("pointerdown", onPointerDown, true);
    document.addEventListener("pointermove", onPointerMove, true);
    document.addEventListener("pointerup", onPointerUp, true);
    document.addEventListener("pointercancel", onPointerCancel, true);

    // Safety: clear highlight if page loses focus mid-drag
    window.addEventListener("blur", function() {{
      try {{
        if (active.dragging) endDrag(active.lastX, active.lastY);
      }} catch (e) {{}}
    }});
  }}

  if (document.readyState === "loading") {{
    document.addEventListener("DOMContentLoaded", init);
  }} else {{
    init();
  }}
}})();
</script>

{focus_js}
"""
    return wrap_page(title="Programs", active="programs", body_html=body_html)


@programs_bp.route("/programs/new", methods=["GET", "POST"], strict_slashes=False)
@login_required
def programs_new() -> str:
    if not _can_manage():
        abort(403)

    epics_file = _epics_file()
    stories_file = _stories_file()
    reviews_file = _program_reviews_file()

    epics = _load_json_list(epics_file)
    stories = _load_json_list(stories_file)

    selected_date = _norm(request.args.get("date"))
    default_title = ""
    if selected_date:
        default_title = f"Program • {selected_date}"

    reviews_all = _load_json_list(reviews_file)
    past_groups = _similar_past_insights(default_title or "Program", selected_date, reviews_all)

    flat_insights: List[Dict[str, str]] = []
    for g in past_groups:
        for ins in (g.get("insights") or []):
            flat_insights.append(
                {
                    "text": _norm(ins.get("text")),
                    "source": _norm(ins.get("source")),
                    "from_title": _norm(g.get("title")),
                    "from_program_id": _norm(g.get("program_id")),
                    "from_start_date": _norm(g.get("start_date")),
                }
            )

    flat_insights = [x for x in flat_insights if x.get("text")]
    flat_insights = flat_insights[:12]

    if request.method == "POST":
        title = _norm(request.form.get("title"))
        description = _norm(request.form.get("description"))
        owner = _norm(request.form.get("owner"))
        start_date = _norm(request.form.get("start_date"))

        if title:
            new_epic_id = _new_id("epic")
            epics.append(
                {
                    "id": new_epic_id,
                    "title": title,
                    "description": description,
                    "owner": owner,
                    "start_date": start_date,
                    "created_at": _now_z(),
                    "updated_at": _now_z(),
                    "tenant_id": _current_tenant(),
                }
            )
            _save_json_list(epics_file, epics)

            created_any = False
            for k in request.form.keys():
                if not k.startswith("insight_"):
                    continue
                payload = _norm(request.form.get(k))
                if not payload:
                    continue
                try:
                    obj = json.loads(payload)
                except Exception:
                    obj = {}

                text = _norm(obj.get("text"))
                src = _norm(obj.get("source"))
                from_pid = _norm(obj.get("from_program_id"))
                from_title = _norm(obj.get("from_title"))
                if not text:
                    continue

                desc_bits = []
                if from_title:
                    desc_bits.append(f"From review of: {from_title}")
                if from_pid:
                    desc_bits.append(f"From program_id: {from_pid}")
                if src:
                    desc_bits.append(f"Review section: {src}")
                provenance = " | ".join(desc_bits)
                full_desc = text if not provenance else f"{text}\n\n---\n{provenance}"

                stories.append(_make_action_item(new_epic_id, text, full_desc, src, from_pid))
                created_any = True

            if created_any:
                _save_json_list(stories_file, stories)

            return redirect(url_for("programs.programs_view", program_id=new_epic_id))

        return redirect("/programs/new")

    csrf_html = _csrf_input()

    insights_html = ""
    if flat_insights:
        items: List[str] = []
        for i, ins in enumerate(flat_insights):
            payload = json.dumps(ins, ensure_ascii=False)
            label_bits = []
            if ins.get("from_title"):
                label_bits.append(f"From: {ins['from_title']}")
            if ins.get("from_start_date"):
                label_bits.append(f"({ins['from_start_date']})")
            if ins.get("source"):
                label_bits.append(f"[{ins['source'].replace('_', ' ')}]")
            meta = " ".join(label_bits).strip()

            items.append(
                f"""
                <label class="insight-item">
                  <input type="checkbox" name="insight_{i}" value="{escape(payload)}" />
                  <div class="insight-body">
                    <div class="insight-text">{escape(ins.get("text") or "")}</div>
                    <div class="insight-meta muted">{escape(meta)}</div>
                  </div>
                </label>
                """
            )

        insights_html = f"""
        <div class="page-card" style="padding:14px; border-radius:14px; margin: 12px 0;">
          <div>
            <div style="font-weight:900;">Insights from past reviews</div>
            <div class="muted" style="margin-top:2px;">Select any to auto-create Action Items in this new Program.</div>
          </div>
          <div class="insight-list" style="margin-top:10px;">
            {''.join(items)}
          </div>
        </div>
        """

    body_html = f"""
<style>
  .insight-list {{
    display:flex;
    flex-direction:column;
    gap:10px;
  }}
  .insight-item {{
    display:flex;
    gap:10px;
    align-items:flex-start;
    padding:10px 10px;
    border-radius:12px;
    border:1px solid rgba(148,163,184,.35);
    background: rgba(255,255,255,.7);
    cursor:pointer;
  }}
  body.dark-mode .insight-item {{
    background: rgba(2,6,23,.55);
    border-color: rgba(51,65,85,.75);
  }}
  .insight-item input {{
    margin-top: 4px;
  }}
  .insight-text {{
    font-weight: 700;
    line-height: 1.25;
  }}
  .insight-meta {{
    margin-top: 4px;
    font-size: .85rem;
  }}
</style>

<div class="page-container">
  <section class="page-section">
    <h1>New Program</h1>
    <p class="subtitle">Create a new Program (saved in epics_data.json).</p>

    <form method="post" class="form-card">
      {csrf_html}

      <div class="form-row">
        <label for="title">Program Title</label>
        <input id="title" name="title" value="{escape(default_title)}" required />
      </div>

      <div class="form-row">
        <label for="start_date">Start Date (optional)</label>
        <input id="start_date" name="start_date" value="{escape(selected_date)}" placeholder="YYYY-MM-DD" />
      </div>

      {insights_html}

      <div class="form-row">
        <label for="description">Description (optional)</label>
        <textarea id="description" name="description" rows="4" style="width:100%; resize:vertical;"></textarea>
      </div>

      <div class="form-row">
        <label for="owner">Owner (optional)</label>
        <input id="owner" name="owner" />
      </div>

      <div class="form-actions">
        <button class="btn btn-primary" type="submit">Create</button>
        <a class="btn" href="/programs">Cancel</a>
      </div>
    </form>
  </section>
</div>
"""
    return wrap_page(title="New Program", active="programs", body_html=body_html)


@programs_bp.route("/programs/view/<program_id>", strict_slashes=False)
@login_required
def programs_view(program_id: str) -> str:
    epics = _load_json_list(_epics_file())
    stories = _load_json_list(_stories_file())
    tasks = _load_json_list(_tasks_file())

    e = _find(epics, program_id)
    if not e:
        return redirect("/programs")

    eid = _norm(e.get("id"))
    title = _norm(e.get("title")) or "Program"
    desc = _norm(e.get("description")) or "—"
    owner = _norm(e.get("owner")) or "—"
    start_date = _norm(e.get("start_date")) or "—"

    ai_total, ai_done, t_total, t_done, any_blocked = _rollup_program_counts(eid, stories, tasks)

    edit_btn = ""
    delete_form = ""
    if _can_manage():
        edit_btn = f'<a class="btn btn-primary" href="{escape(url_for("programs.programs_edit", program_id=eid))}">Edit</a>'
        delete_form = f"""
<form method="post" action="{escape(url_for("programs.programs_delete", program_id=eid))}" style="display:inline;">
  {_csrf_input()}
  <button class="btn" type="submit" onclick="return confirm('Delete this program?')">Delete</button>
</form>
""".strip()

    blocked_badge = '<span class="program-badge program-badge-danger">Blocked</span>' if any_blocked else ""

    review_url = url_for("programs.programs_review", program_id=eid)
    review_btn = f'<a class="btn" href="{escape(review_url)}">Post-Program Review</a>'

    body_html = f"""
<style>
  .program-badge {{
    font-size: .75rem;
    padding: 2px 10px;
    border-radius: 999px;
    border: 1px solid rgba(148,163,184,.55);
    background: rgba(255,255,255,.7);
    white-space: nowrap;
  }}
  body.dark-mode .program-badge {{
    background: rgba(2,6,23,.7);
    border-color: rgba(51,65,85,.9);
  }}
  .program-badge-danger {{
    border-color: rgba(239,68,68,.55);
  }}
</style>

<div class="page-container">
  <section class="page-section">
    <h1>{escape(title)}</h1>
    <p class="subtitle">Program details</p>

    <div class="page-card" style="padding:16px; border-radius:14px;">
      <div class="form-row"><strong>Owner:</strong> {escape(owner)}</div>
      <div class="form-row"><strong>Start Date:</strong> {escape(start_date)}</div>
      <div class="form-row"><strong>Description:</strong><br>{escape(desc)}</div>

      <div style="margin-top:12px; display:flex; gap:8px; flex-wrap:wrap;">
        <span class="program-badge">Action Items: {ai_done}/{ai_total}</span>
        <span class="program-badge">Tasks: {t_done}/{t_total}</span>
        {blocked_badge}
      </div>
    </div>

    <div class="form-actions" style="margin-top:14px; display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
      {edit_btn}
      {delete_form}
      {review_btn}
      <a class="btn" href="/action-items/board?epic={escape(eid)}">Open Action Items</a>
      <a class="btn" href="/tasks?epic={escape(eid)}">Open Tasks</a>
      <a class="btn" href="/programs">Back</a>
    </div>
  </section>
</div>
"""
    return wrap_page(title=f"Program • {title}", active="programs", body_html=body_html)


@programs_bp.route("/programs/review/<program_id>", methods=["GET", "POST"], strict_slashes=False)
@login_required
def programs_review(program_id: str) -> str:
    epics = _load_json_list(_epics_file())
    e = _find(epics, program_id)
    if not e:
        return redirect("/programs")

    eid = _norm(e.get("id"))
    program_title = _norm(e.get("title")) or "Program"
    program_start_date = _norm(e.get("start_date")) or ""

    reviews_file = _program_reviews_file()
    reviews = _load_json_list(reviews_file)
    r = _find_review(reviews, eid)

    if request.method == "POST":
        if not _can_manage():
            abort(403)

        went_well = _norm(request.form.get("went_well"))
        didnt_go_well = _norm(request.form.get("didnt_go_well"))
        improvements = _norm(request.form.get("improvements"))
        decisions = _norm(request.form.get("decisions"))

        if not r:
            r = {
                "program_id": eid,
                "title_snapshot": program_title,
                "start_date_snapshot": program_start_date,
                "updated_at": _now_z(),
                "updated_by": _current_username(),
                "went_well": went_well,
                "didnt_go_well": didnt_go_well,
                "improvements": improvements,
                "decisions": decisions,
                "tenant_id": _current_tenant(),
            }
            reviews.append(r)
        else:
            r["title_snapshot"] = program_title
            r["start_date_snapshot"] = program_start_date
            r["updated_at"] = _now_z()
            r["updated_by"] = _current_username()
            r["went_well"] = went_well
            r["didnt_go_well"] = didnt_go_well
            r["improvements"] = improvements
            r["decisions"] = decisions
            r["tenant_id"] = _current_tenant()

        _save_json_list(reviews_file, reviews)
        return redirect(url_for("programs.programs_review", program_id=eid))

    can_edit = _can_manage()
    csrf_html = _csrf_input()

    went_well_val = _norm((r or {}).get("went_well"))
    didnt_go_well_val = _norm((r or {}).get("didnt_go_well"))
    improvements_val = _norm((r or {}).get("improvements"))
    decisions_val = _norm((r or {}).get("decisions"))

    updated_at = _norm((r or {}).get("updated_at")) or "—"
    updated_by = _norm((r or {}).get("updated_by")) or "—"

    ro_attr = "" if can_edit else "readonly"
    ro_hint = "" if can_edit else "<div class='muted' style='margin-top:8px;'>Read-only: only Admin/Pastor can edit.</div>"

    save_btn = ""
    if can_edit:
        save_btn = '<button class="btn btn-primary" type="submit">Save Review</button>'

    all_epics = sorted(_load_json_list(_epics_file()), key=_epic_date_key)
    options = [f"<option value='{escape(eid)}'>This program ({escape(program_title)})</option>"]
    for ep in all_epics:
        pid = _norm(ep.get("id"))
        if not pid or pid == eid:
            continue
        t = _norm(ep.get("title")) or "Program"
        sd = _norm(ep.get("start_date"))
        label = f"{t}" + (f" • {sd}" if sd else "")
        options.append(f"<option value='{escape(pid)}'>{escape(label)}</option>")
    options_html = "\n".join(options)

    promote_form = ""
    if can_edit:
        promote_form = f"""
        <div class="page-card" style="padding:14px; border-radius:14px; margin-bottom:12px;">
          <div style="font-weight:900;">Promote insight to Action Item</div>
          <div class="muted" style="margin-top:4px;">Pick a review section, choose a target Program, and create Action Items in Backlog.</div>

          <form method="post" action="{escape(url_for("programs.programs_review_promote", program_id=eid))}" style="margin-top:10px;">
            {csrf_html}

            <div class="promote-grid">
              <div class="form-row">
                <label for="field">Review section</label>
                <select id="field" name="field" required>
                  <option value="improvements">Improvements for next time</option>
                  <option value="didnt_go_well">What didn’t go well</option>
                  <option value="decisions">Key decisions / notes</option>
                  <option value="went_well">What went well</option>
                </select>
              </div>

              <div class="form-row">
                <label for="target_program_id">Target Program</label>
                <select id="target_program_id" name="target_program_id" required>
                  {options_html}
                </select>
              </div>
            </div>

            <div class="form-actions" style="margin-top:10px; display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
              <button class="btn btn-primary" type="submit">Promote lines → Action Items</button>
              <span class="muted" style="font-size:.9rem;">Creates one Action Item per line/bullet.</span>
            </div>
          </form>
        </div>
        """

    body_html = f"""
<style>
  .review-grid {{
    display:grid;
    grid-template-columns: 1fr;
    gap: 12px;
  }}
  .review-meta {{
    display:flex;
    gap:10px;
    flex-wrap:wrap;
    align-items:center;
    margin-top: 8px;
  }}
  .review-meta .pill {{
    font-size: .78rem;
    padding: 2px 10px;
    border-radius: 999px;
    border: 1px solid rgba(148,163,184,.55);
    background: rgba(255,255,255,.7);
    white-space: nowrap;
  }}
  body.dark-mode .review-meta .pill {{
    background: rgba(2,6,23,.7);
    border-color: rgba(51,65,85,.9);
  }}
  textarea[readonly] {{
    opacity: .9;
    cursor: default;
  }}
  .promote-grid {{
    display:grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    margin-top: 10px;
  }}
  @media (max-width: 980px) {{
    .promote-grid {{ grid-template-columns: 1fr; }}
  }}
  select {{
    width: 100%;
    padding: 8px 10px;
    border-radius: 10px;
    border: 1px solid rgba(148,163,184,.6);
    background: #fff;
  }}
  body.dark-mode select {{
    background: #020617;
    border-color: rgba(51,65,85,.9);
    color: #e5e7eb;
  }}
</style>

<div class="page-container">
  <section class="page-section">
    <h1>Post-Program Review</h1>
    <p class="subtitle">Capture lessons learned for this Program.</p>

    <div class="page-card" style="padding:16px; border-radius:14px; margin-bottom:12px;">
      <div class="form-row"><strong>Program:</strong> {escape(program_title)}</div>
      <div class="form-row"><strong>Start Date:</strong> {escape(program_start_date or "—")}</div>

      <div class="review-meta">
        <span class="pill">Last Updated: {escape(updated_at)}</span>
        <span class="pill">By: {escape(updated_by)}</span>
      </div>
    </div>

    {promote_form}

    <form method="post" class="form-card">
      {csrf_html}

      <div class="review-grid">
        <div class="form-row">
          <label for="went_well">What went well</label>
          <textarea id="went_well" name="went_well" rows="5" style="width:100%; resize:vertical;" {ro_attr}>{escape(went_well_val)}</textarea>
        </div>

        <div class="form-row">
          <label for="didnt_go_well">What didn’t go well</label>
          <textarea id="didnt_go_well" name="didnt_go_well" rows="5" style="width:100%; resize:vertical;" {ro_attr}>{escape(didnt_go_well_val)}</textarea>
        </div>

        <div class="form-row">
          <label for="improvements">Improvements for next time</label>
          <textarea id="improvements" name="improvements" rows="5" style="width:100%; resize:vertical;" {ro_attr}>{escape(improvements_val)}</textarea>
        </div>

        <div class="form-row">
          <label for="decisions">Key decisions / notes</label>
          <textarea id="decisions" name="decisions" rows="5" style="width:100%; resize:vertical;" {ro_attr}>{escape(decisions_val)}</textarea>
        </div>
      </div>

      {ro_hint}

      <div class="form-actions" style="margin-top:12px; display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
        {save_btn}
        <a class="btn" href="{escape(url_for("programs.programs_view", program_id=eid))}">Back to Program</a>
        <a class="btn" href="/programs">Programs Board</a>
      </div>
    </form>
  </section>
</div>
"""
    return wrap_page(title=f"Review • {program_title}", active="programs", body_html=body_html)


@programs_bp.route("/programs/review/<program_id>/promote", methods=["POST"], strict_slashes=False)
@login_required
def programs_review_promote(program_id: str):
    if not _can_manage():
        abort(403)

    epics = _load_json_list(_epics_file())
    e = _find(epics, program_id)
    if not e:
        return redirect("/programs")

    source_program_id = _norm(e.get("id"))
    field = _norm(request.form.get("field"))
    target_program_id = _norm(request.form.get("target_program_id")) or source_program_id

    allowed_fields = {"went_well", "didnt_go_well", "improvements", "decisions"}
    if field not in allowed_fields:
        return redirect(url_for("programs.programs_review", program_id=source_program_id))

    reviews_file = _program_reviews_file()
    reviews = _load_json_list(reviews_file)
    r = _find_review(reviews, source_program_id) or {}

    block = _norm(r.get(field))
    lines = _text_lines(block)
    if not lines:
        return redirect(url_for("programs.programs_review", program_id=source_program_id))

    stories_file = _stories_file()
    stories = _load_json_list(stories_file)

    for line in lines:
        src_label = field.replace("_", " ")
        desc = f"{line}\n\n---\nPromoted from review section: {src_label}\nSource program_id: {source_program_id}"
        stories.append(_make_action_item(target_program_id, line, desc, field, source_program_id))

    _save_json_list(stories_file, stories)
    return redirect(url_for("programs.programs_view", program_id=target_program_id))


@programs_bp.route("/programs/edit/<program_id>", methods=["GET", "POST"], strict_slashes=False)
@login_required
def programs_edit(program_id: str) -> str:
    if not _can_manage():
        abort(403)

    epics_file = _epics_file()
    epics = _load_json_list(epics_file)
    e = _find(epics, program_id)
    if not e:
        return redirect("/programs")

    if request.method == "POST":
        e["title"] = _norm(request.form.get("title"))
        e["description"] = _norm(request.form.get("description"))
        e["owner"] = _norm(request.form.get("owner"))
        e["start_date"] = _norm(request.form.get("start_date"))
        e["updated_at"] = _now_z()
        e["tenant_id"] = _current_tenant()
        _save_json_list(epics_file, epics)
        return redirect(url_for("programs.programs_view", program_id=_norm(e.get("id"))))

    csrf_html = _csrf_input()

    body_html = f"""
<div class="page-container">
  <section class="page-section">
    <h1>Edit Program</h1>

    <form method="post" class="form-card">
      {csrf_html}

      <div class="form-row">
        <label for="title">Program Title</label>
        <input id="title" name="title" value="{escape(_norm(e.get("title")))}" required />
      </div>

      <div class="form-row">
        <label for="start_date">Start Date (optional)</label>
        <input id="start_date" name="start_date" value="{escape(_norm(e.get("start_date")))}" placeholder="YYYY-MM-DD" />
      </div>

      <div class="form-row">
        <label for="description">Description (optional)</label>
        <textarea id="description" name="description" rows="4" style="width:100%; resize:vertical;">{escape(_norm(e.get("description")))}</textarea>
      </div>

      <div class="form-row">
        <label for="owner">Owner (optional)</label>
        <input id="owner" name="owner" value="{escape(_norm(e.get("owner")))}" />
      </div>

      <div class="form-actions">
        <button class="btn btn-primary" type="submit">Save</button>
        <a class="btn" href="{escape(url_for("programs.programs_view", program_id=_norm(e.get("id"))))}">Cancel</a>
      </div>
    </form>
  </section>
</div>
"""
    return wrap_page(title="Edit Program", active="programs", body_html=body_html)


@programs_bp.route("/programs/delete/<program_id>", methods=["POST"], strict_slashes=False)
@login_required
def programs_delete(program_id: str):
    if not _can_manage():
        abort(403)

    epics_file = _epics_file()
    epics = [e for e in _load_json_list(epics_file) if _norm(e.get("id")) != _norm(program_id)]
    _save_json_list(epics_file, epics)
    return redirect("/programs")
