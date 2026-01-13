# backend/churchops/routes/tasks.py

from __future__ import annotations

import inspect
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from flask import Blueprint, abort, flash, make_response, redirect, request, url_for, current_app, g, session
from flask_login import current_user, login_required
from flask_wtf.csrf import generate_csrf, validate_csrf
from markupsafe import escape

from churchops.layout import wrap_page

tasks_bp = Blueprint("tasks", __name__)

BASE_DIR = Path(__file__).resolve().parents[1]
TASKS_FILE = BASE_DIR / "tasks_data.json"  # keep as-is

# -----------------------------
# i18n (EN/FR)
# -----------------------------
def _lang() -> str:
    """Return current UI language ('en' or 'fr')."""
    try:
        v = (request.args.get("lang") or session.get("lang") or "en").strip().lower()
        if v in {"en", "fr"}:
            return v
    except Exception:
        pass
    return "en"


_I18N_FR: Dict[str, str] = {
    # Page / sections
    "Tasks": "Tâches",
    "Tasks (Table)": "Tâches (Table)",
    "View Task": "Voir la tâche",
    "Edit Task": "Modifier la tâche",
    "Kanban board. Swimlanes by Action Item.": "Tableau Kanban. Couloirs par élément d’action.",
    # Filters / buttons
    "All programs": "Tous programmes",
    "All action items": "Tous les éléments d’action",
    "Search tasks...": "Rechercher des tâches...",
    "Apply": "Appliquer",
    "Reset": "Réinitialiser",
    "Board": "Tableau",
    "Table": "Table",
    "Programs": "Programmes",
    "Action Items": "Éléments d’action",
    # Status labels
    "Backlog": "À faire",
    "To Do": "À faire",
    "In Progress": "En cours",
    "Blocked": "Bloqué",
    "Done": "Terminé",
    "No tasks": "Aucune tâche",
    # Tips / misc
    "Tip: drag tasks across columns to update status. Rollups update automatically.": "Astuce : faites glisser les tâches entre les colonnes pour mettre à jour le statut. Les cumuls se mettent à jour automatiquement.",
}


def _apply_i18n(html: str) -> str:
    """Translate visible UI text to French, without touching CSS/JS/URLs."""
    if _lang() != "fr":
        return html

    # 1) Remove <script> / <style> blocks from the translation pass (to avoid breaking layout/JS)
    blocks: List[str] = []

    def _stash_block(m: re.Match) -> str:
        blocks.append(m.group(0))
        return f"__I18N_BLOCK_{len(blocks)-1}__"

    html2 = re.sub(r"(?is)<(script|style)\b[^>]*>.*?</\1>", _stash_block, html)

    # 2) Remove URL-bearing attributes from the translation pass
    attrs: List[str] = []

    def _stash_attr(m: re.Match) -> str:
        attrs.append(m.group(0))
        return f"__I18N_ATTR_{len(attrs)-1}__"

    html2 = re.sub(r'(?is)\b(?:href|src|action)=(["\'])[^"\']*\1', _stash_attr, html2)

    # 3) Apply string replacements (visible text only)
    for en, fr in _I18N_FR.items():
        html2 = html2.replace(en, fr)

    # 4) Restore attributes + blocks
    for i, val in enumerate(attrs):
        html2 = html2.replace(f"__I18N_ATTR_{i}__", val)
    for i, val in enumerate(blocks):
        html2 = html2.replace(f"__I18N_BLOCK_{i}__", val)

    return html2

STORIES_FILE = BASE_DIR / "stories_data.json"  # keep as-is
EPICS_FILE = BASE_DIR / "epics_data.json"  # keep as-is

# -----------------------------
# Multi-tenancy data file resolution
# -----------------------------
# NOTE:
# - When a tenant is active, each tenant MUST read/write its own JSON files under:
#     <instance_path>/tenants/<tenant_slug>/
# - When no tenant is active, we fall back to legacy single-tenant files in BASE_DIR.

TENANT_DATA_FILENAMES = {
    "tasks_data.json",
    "stories_data.json",
    "epics_data.json",
}


def _active_tenant_slug() -> str:
    """Best-effort tenant slug resolver (matches the rest of ChurchOps)."""
    # 1) Flask g (set by tenant middleware)
    try:
        v = (getattr(g, "tenant_slug", "") or "").strip()
        if v:
            return v
    except Exception:
        pass
    try:
        t = getattr(g, "tenant", None)
        if isinstance(t, dict):
            v = (t.get("slug") or t.get("id") or "").strip()
            if v:
                return v
    except Exception:
        pass

    # 2) Session (set by tenant switcher)
    for key in ("active_tenant_slug", "active_tenant", "tenant_slug", "tenant", "tenant_id"):
        try:
            v = (session.get(key) or "").strip()
            if v:
                return v
        except Exception:
            continue

    # 3) Current user (some deployments store tenant on the user model)
    for attr in ("tenant_slug", "tenant", "tenant_id", "org", "org_id"):
        try:
            v = (getattr(current_user, attr, "") or "").strip()
            if v:
                return v
        except Exception:
            continue

    return ""


def _tenant_root_dir(tenant_slug: str) -> Path:
    # Use Flask instance_path (authoritative) so prod/dev both match.
    base = Path(getattr(current_app, "instance_path", "") or (BASE_DIR.parent / "instance"))
    return base / "tenants" / tenant_slug


def _ensure_parent_dir(p: Path) -> None:
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass


def _tenant_data_path(legacy_path: Path) -> Path:
    """Map legacy_path -> tenant-specific path when tenant is active."""
    try:
        tenant_slug = _active_tenant_slug()
        if not tenant_slug:
            return legacy_path

        filename = legacy_path.name
        if filename not in TENANT_DATA_FILENAMES:
            return legacy_path

        troot = _tenant_root_dir(tenant_slug)
        # Ensure tenant directory exists (and parents)
        _ensure_parent_dir(troot / "._touch")
        return troot / filename
    except Exception:
        return legacy_path



# -----------------------------
# Kanban columns (Tasks)
# -----------------------------
TASK_KANBAN = [
    ("backlog", "Backlog"),
    ("todo", "To Do"),
    ("in_progress", "In Progress"),
    ("blocked", "Blocked"),
    ("done", "Done"),
]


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
# JSON helpers
# -----------------------------
def _load_json_list(path: Path) -> List[Dict[str, Any]]:
    path = _tenant_data_path(path)
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_json_list(path: Path, rows: List[Dict[str, Any]]) -> None:
    path = _tenant_data_path(path)
    _ensure_parent_dir(path)
    try:
        with path.open("w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _now_z() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def _new_id(prefix: str) -> str:
    return f"{prefix}_{int(datetime.utcnow().timestamp() * 1000)}"


def _norm(v: Any) -> str:
    return (str(v) if v is not None else "").strip()


def _find(rows: List[Dict[str, Any]], row_id: str) -> Dict[str, Any] | None:
    rid = _norm(row_id)
    for r in rows:
        if _norm(r.get("id")) == rid:
            return r
    return None


def _json_ok(payload: Dict[str, Any]) -> Any:
    resp = make_response(json.dumps(payload))
    resp.headers["Content-Type"] = "application/json; charset=utf-8"
    return resp


def _json_err(msg: str, code: int = 400) -> Any:
    resp = make_response(json.dumps({"ok": False, "error": msg}), code)
    resp.headers["Content-Type"] = "application/json; charset=utf-8"
    return resp


def _safe_next(next_url: str) -> str:
    """
    Only allow relative next URLs to avoid open redirects.
    Accepts paths like "/tasks?x=1". Rejects "//evil.com", "http://...", etc.
    """
    n = (next_url or "").strip()
    if not n:
        return ""
    if not n.startswith("/"):
        return ""
    if n.startswith("//"):
        return ""
    return n


# -----------------------------
# CSRF helpers (manual validation)
# -----------------------------
def _extract_csrf_token() -> str:
    """
    Flask-WTF accepts tokens from:
      - form field named "csrf_token"
      - headers "X-CSRFToken" / "X-CSRF-Token"
    We'll also accept JSON body field "csrf_token" as a fallback.
    """
    tok = _norm(request.form.get("csrf_token"))
    if tok:
        return tok

    tok = _norm(request.headers.get("X-CSRFToken"))
    if tok:
        return tok

    tok = _norm(request.headers.get("X-CSRF-Token"))
    if tok:
        return tok

    try:
        payload = request.get_json(silent=True) or {}
        tok = _norm(payload.get("csrf_token"))
        if tok:
            return tok
    except Exception:
        pass

    return ""


def _require_csrf_or_400(as_json: bool = False) -> None:
    """
    Enforce CSRF for state-changing requests in these routes, even if
    global CSRFProtect is not wired up.
    """
    token = _extract_csrf_token()
    if not token:
        if as_json:
            raise ValueError("Missing CSRF token")
        abort(400)

    try:
        validate_csrf(token)
    except Exception:
        if as_json:
            raise ValueError("Invalid CSRF token")
        abort(400)


# -----------------------------
# Status normalization
# -----------------------------
def _task_status_norm(v: str) -> str:
    s = (v or "").strip().lower()
    valid = {k for k, _ in TASK_KANBAN}
    if s in valid:
        return s
    if s in {"open"}:
        return "todo"
    if s in {"active"}:
        return "in_progress"
    return "todo"


def _status_label(status_key: str) -> str:
    for k, label in TASK_KANBAN:
        if k == status_key:
            return label
    return status_key or "—"


def _priority_norm(v: Any) -> int:
    s = _norm(v)
    if s.isdigit():
        x = int(s)
        if 1 <= x <= 5:
            return x
    return 3


# -----------------------------
# Rollup compatibility wrapper
# -----------------------------
def _call_recalc_rollups(
    tasks: List[Dict[str, Any]],
    stories: List[Dict[str, Any]],
    epics: List[Dict[str, Any]],
) -> None:
    try:
        from churchops.routes.rollup import recalc_rollups  # type: ignore
    except Exception:
        return

    try:
        sig = inspect.signature(recalc_rollups)
        if len(sig.parameters) == 0:
            recalc_rollups()
        else:
            recalc_rollups(tasks, stories, epics)
    except Exception:
        return


# -----------------------------
# Story/Epic maps + swimlanes
# -----------------------------
def _build_story_maps(
    stories: List[Dict[str, Any]], epics: List[Dict[str, Any]]
) -> Tuple[Dict[str, str], Dict[str, str]]:
    story_title_by_id = {
        _norm(s.get("id")): (_norm(s.get("title")) or "Untitled") for s in stories
    }
    epic_title_by_id = {
        _norm(e.get("id")): (_norm(e.get("title")) or "Untitled") for e in epics
    }
    return story_title_by_id, epic_title_by_id


def _group_story_ids_in_view(display_tasks: List[Dict[str, Any]]) -> List[str]:
    story_ids = {_norm(t.get("story_id")) for t in display_tasks if _norm(t.get("story_id"))}
    out = [sid for sid in story_ids if sid]
    out.sort()
    return out


def _filter_tasks(
    tasks: List[Dict[str, Any]],
    stories: List[Dict[str, Any]],
    epics: List[Dict[str, Any]],
    epic_filter: str,
    story_filter: str,
    q: str,
) -> Tuple[List[Dict[str, Any]], Dict[str, str], Dict[str, str]]:
    story_title_by_id, epic_title_by_id = _build_story_maps(stories, epics)

    q_lc = (q or "").strip().lower()
    display_tasks: List[Dict[str, Any]] = []

    for t in tasks:
        if epic_filter and _norm(t.get("epic_id")) != epic_filter:
            continue
        if story_filter and _norm(t.get("story_id")) != story_filter:
            continue

        if q_lc:
            hay = " ".join(
                [
                    _norm(t.get("title")),
                    _norm(t.get("description")),
                    _norm(t.get("assigned_to")),
                    _norm(t.get("status")),
                    story_title_by_id.get(_norm(t.get("story_id")), ""),
                    epic_title_by_id.get(_norm(t.get("epic_id")), ""),
                ]
            ).lower()
            if q_lc not in hay:
                continue

        display_tasks.append(t)

    return display_tasks, story_title_by_id, epic_title_by_id


def _build_filter_selects(
    stories: List[Dict[str, Any]],
    epics: List[Dict[str, Any]],
    epic_filter: str,
    story_filter: str,
) -> Tuple[str, str]:
    epic_options = ['<option value="">All programs</option>']
    for e in sorted(epics, key=lambda x: _norm(x.get("title")).lower()):
        eid = _norm(e.get("id"))
        title = _norm(e.get("title")) or "Untitled"
        sel = " selected" if epic_filter and epic_filter == eid else ""
        epic_options.append(f'<option value="{escape(eid)}"{sel}>{escape(title)}</option>')
    epic_options_html = "\n".join(epic_options)

    story_options = ['<option value="">All action items</option>']
    story_source = stories
    if epic_filter:
        story_source = [s for s in stories if _norm(s.get("epic_id")) == epic_filter]
    for s in sorted(story_source, key=lambda x: _norm(x.get("title")).lower()):
        sid = _norm(s.get("id"))
        title = _norm(s.get("title")) or "Untitled"
        sel = " selected" if story_filter and story_filter == sid else ""
        story_options.append(f'<option value="{escape(sid)}"{sel}>{escape(title)}</option>')
    story_options_html = "\n".join(story_options)

    return epic_options_html, story_options_html


def _build_new_task_form_html(
    can_manage: bool,
    csrf_token: str,
    epics: List[Dict[str, Any]],
    stories: List[Dict[str, Any]],
    epic_filter: str,
    story_filter: str,
) -> str:
    if not can_manage:
        return ""

    epic_select_opts = ['<option value="">— Select program (optional) —</option>']
    for e in sorted(epics, key=lambda x: _norm(x.get("title")).lower()):
        eid = _norm(e.get("id"))
        title = _norm(e.get("title")) or "Untitled"
        sel = " selected" if epic_filter and epic_filter == eid else ""
        epic_select_opts.append(f'<option value="{escape(eid)}"{sel}>{escape(title)}</option>')

    story_select_opts = ['<option value="">— Select action item (optional) —</option>']
    story_source2 = stories
    if epic_filter:
        story_source2 = [s for s in stories if _norm(s.get("epic_id")) == epic_filter]
    for s in sorted(story_source2, key=lambda x: _norm(x.get("title")).lower()):
        sid = _norm(s.get("id"))
        title = _norm(s.get("title")) or "Untitled"
        sel = " selected" if story_filter and story_filter == sid else ""
        story_select_opts.append(f'<option value="{escape(sid)}"{sel}>{escape(title)}</option>')

    return f"""
    <details class="tasks-new">
      <summary class="btn btn-primary">+ New Task</summary>
      <div class="tasks-new-card">
        <form method="post" action="{escape(url_for("tasks.tasks_board"))}" class="form-card" style="margin-top:12px;">
          <input type="hidden" name="csrf_token" value="{escape(csrf_token)}" />
          <div class="form-row">
            <label>Title</label>
            <input name="title" required />
          </div>

          <div class="form-row">
            <label>Description (optional)</label>
            <textarea name="description" rows="3" style="width:100%; resize:vertical;"></textarea>
          </div>

          <div class="form-row">
            <label>Program (optional)</label>
            <select name="epic_id">
              {''.join(epic_select_opts)}
            </select>
          </div>

          <div class="form-row">
            <label>Action Item (optional)</label>
            <select name="story_id">
              {''.join(story_select_opts)}
            </select>
          </div>

          <div class="tasks-new-grid">
            <div class="form-row">
              <label>Priority (1-5)</label>
              <select name="priority">
                <option value="1">1</option>
                <option value="2">2</option>
                <option value="3" selected>3</option>
                <option value="4">4</option>
                <option value="5">5</option>
              </select>
            </div>

            <div class="form-row">
              <label>Start in</label>
              <select name="status">
                <option value="backlog">Backlog</option>
                <option value="todo" selected>To Do</option>
                <option value="in_progress">In Progress</option>
                <option value="blocked">Blocked</option>
                <option value="done">Done</option>
              </select>
            </div>

            <div class="form-row">
              <label>Assigned To (optional)</label>
              <input name="assigned_to" placeholder="e.g., Media Team" />
            </div>

            <div class="form-row">
              <label>Due Date (optional)</label>
              <input name="due_date" placeholder="YYYY-MM-DD" />
            </div>
          </div>

          <div class="form-actions" style="margin-top:12px;">
            <button class="btn btn-primary" type="submit">Create</button>
          </div>
        </form>
      </div>
    </details>
    """


# -----------------------------
# Routes
# IMPORTANT: this blueprint is registered with url_prefix="/tasks"
# so routes here must NOT include "/tasks" again.
# NOTE: Flask/Werkzeug requires rules start with "/".
# -----------------------------
@tasks_bp.route("/", strict_slashes=False, methods=["GET", "POST"])
@login_required
def tasks_board() -> str:
    tasks = _load_json_list(TASKS_FILE)
    stories = _load_json_list(STORIES_FILE)
    epics = _load_json_list(EPICS_FILE)

    can_manage = _can_manage()
    csrf_token = generate_csrf() if can_manage else ""

    # -------------------------
    # Create Task (POST)
    # -------------------------
    if request.method == "POST":
        if not can_manage:
            abort(403)

        _require_csrf_or_400(as_json=False)

        title = _norm(request.form.get("title"))
        description = _norm(request.form.get("description"))
        epic_id = _norm(request.form.get("epic_id"))
        story_id = _norm(request.form.get("story_id"))
        priority_raw = _norm(request.form.get("priority")) or "3"
        assigned_to = _norm(request.form.get("assigned_to"))
        due_date = _norm(request.form.get("due_date"))
        status = _task_status_norm(_norm(request.form.get("status")) or "todo")

        if not title:
            flash("Please enter a task title.", "error")
            return redirect(url_for("tasks.tasks_board", epic=epic_id or None, story=story_id or None))

        # infer epic from story if story chosen
        if story_id:
            s = _find(stories, story_id)
            if s:
                epic_id = epic_id or _norm(s.get("epic_id"))

        priority = int(priority_raw) if priority_raw.isdigit() else 3

        tasks.append(
            {
                "id": _new_id("tsk"),
                "title": title,
                "description": description,
                "epic_id": epic_id,
                "story_id": story_id,
                "priority": priority,
                "assigned_to": assigned_to,
                "due_date": due_date,
                "status": status,
                "created_at": _now_z(),
                "updated_at": _now_z(),
            }
        )

        _save_json_list(TASKS_FILE, tasks)
        _call_recalc_rollups(tasks, stories, epics)

        flash("Task created ✅", "success")
        return redirect(url_for("tasks.tasks_board", epic=epic_id or None, story=story_id or None))

    # -------------------------
    # Filters (GET)
    # -------------------------
    epic_filter = _norm(request.args.get("epic"))
    story_filter = _norm(request.args.get("story"))
    q = _norm(request.args.get("q"))

    display_tasks, story_title_by_id, epic_title_by_id = _filter_tasks(
        tasks=tasks,
        stories=stories,
        epics=epics,
        epic_filter=epic_filter,
        story_filter=story_filter,
        q=q,
    )

    # Stories that appear in the filtered view (for swimlanes)
    story_ids_in_view = set(_group_story_ids_in_view(display_tasks))
    story_rows_in_view = [s for s in stories if _norm(s.get("id")) in story_ids_in_view]
    story_rows_in_view.sort(
        key=lambda s: (
            epic_title_by_id.get(_norm(s.get("epic_id")), "—").lower(),
            _norm(s.get("title")).lower(),
            _norm(s.get("id")),
        )
    )

    # Current page URL for "next" redirects (preserve filters)
    next_url = url_for(
        "tasks.tasks_board",
        epic=epic_filter or None,
        story=story_filter or None,
        q=q or None,
    )

    epic_options_html, story_options_html = _build_filter_selects(
        stories=stories, epics=epics, epic_filter=epic_filter, story_filter=story_filter
    )
    q_html = escape(q)

    new_task_html = _build_new_task_form_html(
        can_manage=can_manage,
        csrf_token=csrf_token,
        epics=epics,
        stories=stories,
        epic_filter=epic_filter,
        story_filter=story_filter,
    )

    # -------------------------
    # Kanban HTML
    # -------------------------
    columns_html_parts: List[str] = []

    for status_key, status_label in TASK_KANBAN:
        lane_blocks: List[str] = []

        for s in story_rows_in_view:
            sid = _norm(s.get("id"))
            stasks = [
                t
                for t in display_tasks
                if _norm(t.get("story_id")) == sid and _task_status_norm(_norm(t.get("status"))) == status_key
            ]

            if not stasks:
                continue

            story_title = _norm(s.get("title")) or "Untitled"
            epic_title = epic_title_by_id.get(_norm(s.get("epic_id")), "—") or "—"

            def task_sort_key(t: Dict[str, Any]) -> Tuple[int, str, str]:
                pr_i = _priority_norm(t.get("priority"))
                return (pr_i, _norm(t.get("title")).lower(), _norm(t.get("id")))

            stasks.sort(key=task_sort_key)

            cards: List[str] = []
            for t in stasks:
                tid = _norm(t.get("id"))
                title = _norm(t.get("title")) or "Untitled"
                assigned = _norm(t.get("assigned_to"))
                pr = _norm(t.get("priority") or "")
                due = _norm(t.get("due_date") or "")

                view_url = url_for("tasks.tasks_view", task_id=tid)

                # Badges (kept INSIDE card)
                badge_bits: List[str] = []
                if pr:
                    badge_bits.append(f'<span class="task-badge">P{escape(pr)}</span>')
                if due:
                    badge_bits.append(f'<span class="task-badge task-badge-due">Due {escape(due)}</span>')

                # Card actions (Edit + Delete) INSIDE card
                actions_html = ""
                if can_manage:
                    edit_url = url_for("tasks.tasks_edit", task_id=tid)
                    del_url = url_for("tasks.tasks_delete", task_id=tid)
                    actions_html = f"""
                      <div class="task-card-actions" onclick="event.stopPropagation();">
                        <a class="task-card-action-btn" href="{escape(edit_url)}" title="Edit" aria-label="Edit">✎</a>
                        <form method="post"
                              action="{escape(del_url)}"
                              style="margin:0;"
                              onsubmit="event.stopPropagation(); return confirm('Delete this task?');">
                          <input type="hidden" name="csrf_token" value="{escape(csrf_token)}" />
                          <input type="hidden" name="next" value="{escape(next_url)}" />
                          <button class="task-card-x" type="submit" title="Delete" aria-label="Delete">×</button>
                        </form>
                      </div>
                    """

                assigned_html = (
                    f"<span class='muted'>{escape(assigned)}</span>" if assigned else "<span class='muted'>—</span>"
                )

                # Put due badge in the same row (inside card) with assigned/meta
                meta_right = f"<div class='task-card-meta-right'>{' '.join(badge_bits)}</div>" if badge_bits else ""

                cards.append(
                    f"""
                    <div class="task-card"
                         draggable="{str(can_manage).lower()}"
                         data-task-id="{escape(tid)}"
                         role="button" tabindex="0"
                         onclick="window.location.href='{escape(view_url)}'">
                      {actions_html}
                      <div class="task-card-top">
                        <div class="task-card-title">{escape(title)}</div>
                      </div>
                      <div class="task-card-meta-row">
                        <div class="task-card-meta-left">{assigned_html}</div>
                        {meta_right}
                      </div>
                    </div>
                    """
                )

            lane_blocks.append(
                f"""
                <div class="task-lane">
                  <div class="task-lane-title">
                    <div class="task-lane-story"><strong>{escape(story_title)}</strong></div>
                    <div class="muted" style="font-size:.85rem;">Program: {escape(epic_title)}</div>
                  </div>
                  <div class="task-lane-cards">
                    {''.join(cards)}
                  </div>
                </div>
                """
            )

        lanes_html = "\n".join(lane_blocks) if lane_blocks else '<div class="task-lane-empty muted">No tasks</div>'
        count_in_col = sum(1 for t in display_tasks if _task_status_norm(_norm(t.get("status"))) == status_key)

        columns_html_parts.append(
            f"""
            <section class="tasks-col" data-status="{escape(status_key)}">
              <header class="tasks-col-head">
                <div class="tasks-col-title">{escape(status_label)}</div>
                <div class="tasks-col-count">{count_in_col}</div>
              </header>
              <div class="tasks-dropzone" data-drop-status="{escape(status_key)}">
                {lanes_html}
              </div>
            </section>
            """
        )

    columns_html = "\n".join(columns_html_parts)

    table_link = url_for("tasks.tasks_table", epic=epic_filter or None, story=story_filter or None, q=q or None)
    board_link = url_for("tasks.tasks_board", epic=epic_filter or None, story=story_filter or None, q=q or None)

    body_html = f"""
<style>
  .tasks-page .muted {{ color: var(--color-text-muted, #6b7280); }}
  body.dark-mode .tasks-page .muted {{ color: #9ca3af; }}
  .tasks-page .page-container {{ padding-top: 20px; }}

  .tasks-toolbar {{
    display:flex;
    justify-content:space-between;
    gap:12px;
    flex-wrap:wrap;
    align-items:center;
    margin: 12px 0 14px;
  }}

  .tasks-filters {{
    display:flex;
    gap:8px;
    flex-wrap:wrap;
    align-items:center;
  }}

  .tasks-filters input,
  .tasks-filters select {{
    padding:8px 10px;
    border-radius:10px;
    border:1px solid rgba(148,163,184,.6);
    background:#fff;
    min-width: 220px;
  }}

  .tasks-filters select {{ min-width: 180px; }}

  body.dark-mode .tasks-filters input,
  body.dark-mode .tasks-filters select {{
    background:#020617;
    border-color: rgba(51,65,85,.9);
    color:#e5e7eb;
  }}

  .view-tabs {{
    display:inline-flex;
    border:1px solid rgba(148,163,184,.55);
    border-radius: 999px;
    overflow:hidden;
    background: rgba(255,255,255,.6);
  }}
  body.dark-mode .view-tabs {{
    background: rgba(2,6,23,.55);
    border-color: rgba(51,65,85,.85);
  }}
  .view-tabs a {{
    padding: 8px 12px;
    font-weight: 800;
    font-size: .85rem;
    text-decoration:none;
    color: inherit;
    opacity: .78;
  }}
  .view-tabs a.active {{
    opacity: 1;
    background: rgba(91,33,255,.12);
  }}
  body.dark-mode .view-tabs a.active {{
    background: rgba(91,33,255,.18);
  }}

  .tasks-new {{ display:block; margin: 10px 0 14px; }}
  .tasks-new > summary {{ list-style:none; cursor:pointer; display:inline-flex; align-items:center; gap:8px; }}
  .tasks-new > summary::-webkit-details-marker {{ display:none; }}
  .tasks-new-card {{ margin-top: 8px; }}

  .tasks-new-grid {{
    display:grid;
    grid-template-columns: repeat(2, minmax(240px, 1fr));
    gap: 12px;
  }}
  @media (max-width: 980px) {{ .tasks-new-grid {{ grid-template-columns: 1fr; }} }}

  .tasks-board {{
    display:grid;
    grid-template-columns: repeat(5, minmax(280px, 1fr));
    gap:14px;
    align-items:start;
    width:100%;
  }}

  @media (max-width: 1200px) {{
    .tasks-board {{
      display:flex;
      gap:14px;
      overflow-x:auto;
      padding-bottom: 10px;
      scroll-snap-type: x proximity;
    }}
    .tasks-col {{
      min-width: 340px;
      flex: 0 0 auto;
      scroll-snap-align: start;
    }}
  }}

  .tasks-col {{
    border: 1px solid rgba(148,163,184,.35);
    border-radius: 14px;
    background: rgba(255,255,255,.55);
    backdrop-filter: blur(6px);
    padding: 10px;
  }}

  body.dark-mode .tasks-col {{
    background: rgba(2,6,23,.55);
    border-color: rgba(51,65,85,.65);
  }}

  .tasks-col-head {{
    display:flex;
    align-items:center;
    justify-content:space-between;
    gap:10px;
    padding: 6px 6px 10px;
  }}

  .tasks-col-title {{ font-weight: 900; font-size: .95rem; }}

  .tasks-col-count {{
    font-size: .78rem;
    padding: 2px 10px;
    border-radius: 999px;
    border: 1px solid rgba(148,163,184,.55);
    background: rgba(255,255,255,.7);
  }}

  body.dark-mode .tasks-col-count {{
    background: rgba(2,6,23,.7);
    border-color: rgba(51,65,85,.9);
  }}

  .tasks-dropzone {{ padding: 6px; border-radius: 12px; min-height: 160px; }}
  .tasks-dropzone.drop-hover {{ outline: 2px dashed rgba(91,33,255,.55); outline-offset: 2px; }}

  .task-lane-empty {{
    padding: 10px;
    border-radius: 12px;
    border: 1px dashed rgba(148,163,184,.55);
    text-align:center;
  }}

  body.dark-mode .task-lane-empty {{ border-color: rgba(51,65,85,.9); }}

  .task-lane {{
    border: 1px solid rgba(148,163,184,.25);
    border-radius: 12px;
    padding: 10px;
    background: rgba(255,255,255,.35);
    margin-bottom: 10px;
  }}

  body.dark-mode .task-lane {{
    background: rgba(2,6,23,.35);
    border-color: rgba(51,65,85,.55);
  }}

  .task-lane-title {{ font-weight: 900; font-size: .88rem; margin-bottom: 10px; }}
  .task-lane-cards {{ display:flex; flex-direction:column; gap:10px; }}

  .task-card {{
    position: relative;
    border: 1px solid rgba(148,163,184,.35);
    border-radius: 14px;
    background: rgba(255,255,255,.88);
    padding: 12px;
    cursor: pointer;

    transition: transform 220ms cubic-bezier(0.22, 1, 0.36, 1),
                box-shadow 220ms cubic-bezier(0.22, 1, 0.36, 1),
                border-color 220ms ease,
                background-color 220ms ease;
    will-change: transform;
    transform: translateZ(0);

    animation: taskCardIn 240ms ease-out both;

    overflow: hidden; /* keeps pills/actions inside */
  }}

  @keyframes taskCardIn {{
    from {{ opacity: 0; transform: translateY(6px); }}
    to   {{ opacity: 1; transform: translateY(0); }}
  }}

  body.dark-mode .task-card {{
    background: rgba(2,6,23,.88);
    border-color: rgba(51,65,85,.85);
  }}

  .task-card:hover {{
    transform: translateY(-3px);
    box-shadow: 0 14px 34px rgba(15,23,42,.12);
    border-color: rgba(79,70,229,.45);
  }}

  .task-card:focus {{
    outline:none;
    box-shadow: 0 0 0 3px rgba(91,33,255,.22), 0 14px 34px rgba(15,23,42,.12);
    border-color: rgba(91,33,255,.45);
  }}

  .task-card.dragging {{ opacity: .55; transform: scale(.99); cursor: grabbing; }}

  .task-card-ghost {{
    position: fixed;
    z-index: 9999;
    pointer-events: none;
    opacity: .92;
    box-shadow: 0 18px 42px rgba(15,23,42,.18);
    border-color: rgba(79,70,229,.55);
  }}

  /* Improve touch behavior on mobile */
  .task-card {{
    touch-action: manipulation;
    -webkit-user-select: none;
    user-select: none;
  }}

  .task-card-actions {{
    position:absolute;
    top:10px;
    right:10px;
    display:flex;
    gap:8px;
    align-items:center;
  }}

  .task-card-action-btn {{
    width:26px;
    height:26px;
    border-radius:999px;
    display:flex;
    align-items:center;
    justify-content:center;
    text-decoration:none;
    font-size:14px;
    border: 1px solid rgba(148,163,184,.6);
    background: rgba(255,255,255,.85);
    color: #111827;
  }}
  .task-card-action-btn:hover {{
    box-shadow: 0 10px 22px rgba(15,23,42,.10);
    transform: translateY(-1px);
  }}
  body.dark-mode .task-card-action-btn {{
    background: rgba(2,6,23,.75);
    border-color: rgba(51,65,85,.9);
    color:#e5e7eb;
  }}

  .task-card-x {{
    width:26px;
    height:26px;
    border-radius:999px;
    display:flex;
    align-items:center;
    justify-content:center;
    font-size:18px;
    line-height:1;
    border: 1px solid rgba(148,163,184,.6);
    background: rgba(255,255,255,.85);
    color: #111827;
    cursor:pointer;
  }}
  .task-card-x:hover {{
    border-color: rgba(239,68,68,.6);
    box-shadow: 0 10px 22px rgba(15,23,42,.10);
    transform: translateY(-1px);
  }}
  body.dark-mode .task-card-x {{
    background: rgba(2,6,23,.75);
    border-color: rgba(51,65,85,.9);
    color:#e5e7eb;
  }}

  .task-card-top {{
    display:flex;
    align-items:flex-start;
    justify-content:space-between;
    gap:10px;
  }}

  .task-card-title {{
    font-weight: 900;
    font-size: 1rem;
    line-height: 1.2;
    padding-right: 72px; /* room for edit + delete */
    word-break: break-word;
  }}

  .task-card-meta-row {{
    margin-top: 8px;
    display:flex;
    align-items:center;
    justify-content:space-between;
    gap:10px;
    flex-wrap:wrap;
  }}

  .task-card-meta-left {{
    min-width: 120px;
  }}

  .task-card-meta-right {{
    display:flex;
    gap:8px;
    flex-wrap:wrap;
    justify-content:flex-end;
  }}

  .task-badge {{
    font-size: .75rem;
    padding: 2px 10px;
    border-radius: 999px;
    border: 1px solid rgba(148,163,184,.55);
    background: rgba(255,255,255,.7);
    white-space: nowrap;
  }}

  body.dark-mode .task-badge {{
    background: rgba(2,6,23,.7);
    border-color: rgba(51,65,85,.9);
  }}

  .task-badge-due {{
    border-color: rgba(245,158,11,.55);
  }}

  @media (prefers-reduced-motion: reduce) {{
    .task-card, .tasks-col {{ transition: none !important; animation: none !important; }}
  }}
</style>

<div class="tasks-page">
  <div class="page-container">
    <section class="page-section">
      <h1>Tasks</h1>
      <p class="subtitle">Kanban board. Swimlanes by Action Item.</p>

      <div class="tasks-toolbar">
        <form class="tasks-filters" method="get" action="{escape(url_for('tasks.tasks_board'))}">
          <select name="epic">{epic_options_html}</select>
          <select name="story">{story_options_html}</select>
          <input name="q" placeholder="Search tasks…" value="{q_html}" />
          <button class="btn btn-small" type="submit">Apply</button>
          <a class="btn btn-small" href="{escape(url_for('tasks.tasks_board'))}">Reset</a>
        </form>

        <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
          <div class="view-tabs" aria-label="View switch">
            <a class="active" href="{escape(board_link)}">Board</a>
            <a href="{escape(table_link)}">Table</a>
          </div>
          {new_task_html}
          <a class="btn" href="/programs">Programs</a>
          <a class="btn" href="/action-items/board">Action Items</a>
        </div>
      </div>

      <div class="tasks-board" id="kanban">
        {columns_html}
      </div>

      <div class="muted" style="margin-top:10px; font-size:.9rem;">
        Tip: drag tasks across columns to update status. Rollups update automatically.
      </div>
    </section>
  </div>
</div>

<script>
(function() {{
  const canManage = {str(can_manage).lower()};
  if (!canManage) return;

  const csrfToken = "{escape(csrf_token)}";

  async function moveTask(taskId, newStatus) {{
    const url = `{url_for("tasks.tasks_move", task_id="__ID__")}`.replace("__ID__", encodeURIComponent(taskId));
    const res = await fetch(url, {{
      method: "POST",
      credentials: "same-origin",
      headers: {{
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken
      }},
      body: JSON.stringify({{ status: newStatus }})
    }});
    const text = await res.text();
    if (!res.ok) {{
      try {{
        const j = JSON.parse(text);
        alert(j.error || "Move failed");
      }} catch (e) {{
        alert("Move failed: " + text);
      }}
      return false;
    }}
    return true;
  }}

  function onDragStart(e) {{
    const card = e.target.closest(".task-card");
    if (!card) return;

    // if dragging started on an action button/link, ignore
    if (e.target.closest(".task-card-actions")) {{
      e.preventDefault();
      return;
    }}

    card.classList.add("dragging");
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", card.getAttribute("data-task-id") || "");
  }}

  function onDragEnd(e) {{
    const card = e.target.closest(".task-card");
    if (card) card.classList.remove("dragging");
    document.querySelectorAll(".drop-hover").forEach(el => el.classList.remove("drop-hover"));
  }}

  function onDragOver(e) {{
    const zone = e.target.closest(".tasks-dropzone");
    if (!zone) return;
    e.preventDefault();
    zone.classList.add("drop-hover");
  }}

  function onDragLeave(e) {{
    const zone = e.target.closest(".tasks-dropzone");
    if (!zone) return;
    zone.classList.remove("drop-hover");
  }}

  async function onDrop(e) {{
    const zone = e.target.closest(".tasks-dropzone");
    if (!zone) return;
    e.preventDefault();
    zone.classList.remove("drop-hover");

    const newStatus = zone.getAttribute("data-drop-status");
    const taskId = e.dataTransfer.getData("text/plain");
    if (!taskId || !newStatus) return;

    const ok = await moveTask(taskId, newStatus);
    if (!ok) return;

    window.location.reload();
  }}


  // -------------------------
  // Mobile drag & drop (touch / pen) via Pointer Events
  // Keeps desktop HTML5 drag/drop unchanged.
  // -------------------------
  const kanbanEl = document.getElementById("kanban");
  let peActive = false;
  let peTaskId = "";
  let peGhost = null;
  let peSourceCard = null;
  let peStartX = 0;
  let peStartY = 0;
  let peOffsetX = 0;
  let peOffsetY = 0;
  let peCurrentZone = null;
  let peSuppressClick = false;

  function peClearHover() {{
    document.querySelectorAll(".tasks-dropzone.drop-hover").forEach(el => el.classList.remove("drop-hover"));
  }}

  function peSetHover(zone) {{
    if (peCurrentZone && peCurrentZone !== zone) {{
      peCurrentZone.classList.remove("drop-hover");
    }}
    peCurrentZone = zone;
    if (peCurrentZone) {{
      peCurrentZone.classList.add("drop-hover");
    }}
  }}

  function peRemoveGhost() {{
    if (peGhost && peGhost.parentNode) {{
      peGhost.parentNode.removeChild(peGhost);
    }}
    peGhost = null;
  }}

  function peCleanup() {{
    peActive = false;
    peTaskId = "";
    if (peSourceCard) {{
      peSourceCard.classList.remove("dragging");
    }}
    peSourceCard = null;
    peRemoveGhost();
    peClearHover();
    peCurrentZone = null;
  }}

  function peMaybeAutoScroll(clientX, clientY) {{
    // Horizontal scroll inside kanban (mobile)
    try {{
      if (kanbanEl) {{
        const r = kanbanEl.getBoundingClientRect();
        const edge = 44;
        const step = 14;
        if (clientX < r.left + edge) {{
          kanbanEl.scrollLeft -= step;
        }} else if (clientX > r.right - edge) {{
          kanbanEl.scrollLeft += step;
        }}
      }}
    }} catch (e) {{}}

    // Vertical page scroll near edges
    try {{
      const edgeY = 44;
      const stepY = 16;
      if (clientY < edgeY) {{
        window.scrollBy(0, -stepY);
      }} else if (clientY > (window.innerHeight - edgeY)) {{
        window.scrollBy(0, stepY);
      }}
    }} catch (e) {{}}
  }}

  function pePickZone(clientX, clientY) {{
    let el = null;
    try {{
      el = document.elementFromPoint(clientX, clientY);
    }} catch (e) {{
      el = null;
    }}
    if (!el) return null;
    return el.closest ? el.closest(".tasks-dropzone") : null;
  }}

  function peCreateGhost(card, clientX, clientY) {{
    const r = card.getBoundingClientRect();
    peOffsetX = clientX - r.left;
    peOffsetY = clientY - r.top;

    const g = card.cloneNode(true);
    g.classList.add("task-card-ghost");
    g.style.width = r.width + "px";
    g.style.height = r.height + "px";
    g.style.left = "0px";
    g.style.top = "0px";
    g.style.transform = "translate(" + (clientX - peOffsetX) + "px," + (clientY - peOffsetY) + "px)";
    document.body.appendChild(g);
    peGhost = g;
  }}

  function peMoveGhost(clientX, clientY) {{
    if (!peGhost) return;
    peGhost.style.transform = "translate(" + (clientX - peOffsetX) + "px," + (clientY - peOffsetY) + "px)";
  }}

  function peOnPointerDown(e) {{
    if (!e || (e.pointerType === "mouse")) return;

    const card = e.target && e.target.closest ? e.target.closest(".task-card") : null;
    if (!card) return;

    // Ignore if pressed on actions
    if (e.target.closest && e.target.closest(".task-card-actions")) return;

    const tid = card.getAttribute("data-task-id") || "";
    if (!tid) return;

    peStartX = e.clientX;
    peStartY = e.clientY;
    peTaskId = tid;
    peSourceCard = card;
    peActive = false;

    try {{
      card.setPointerCapture(e.pointerId);
    }} catch (err) {{}}
  }}

  function peOnPointerMove(e) {{
    if (!peSourceCard) return;
    if (!e || (e.pointerType === "mouse")) return;

    const dx = Math.abs(e.clientX - peStartX);
    const dy = Math.abs(e.clientY - peStartY);

    // Start drag after a small movement threshold
    if (!peActive) {{
      if (dx < 6 && dy < 6) return;
      peActive = true;
      peSourceCard.classList.add("dragging");
      peCreateGhost(peSourceCard, e.clientX, e.clientY);
    }}

    e.preventDefault();

    peMoveGhost(e.clientX, e.clientY);
    peMaybeAutoScroll(e.clientX, e.clientY);

    const zone = pePickZone(e.clientX, e.clientY);
    peSetHover(zone);
  }}

  async function peOnPointerUp(e) {{
    if (!peSourceCard) return;
    if (!e || (e.pointerType === "mouse")) return;

    if (!peActive) {{
      // Not a drag, allow normal click
      peCleanup();
      return;
    }}

    e.preventDefault();

    const zone = pePickZone(e.clientX, e.clientY);
    const newStatus = zone ? zone.getAttribute("data-drop-status") : "";
    const taskId = peTaskId;

    peSuppressClick = true;
    setTimeout(function() {{ peSuppressClick = false; }}, 400);

    peCleanup();

    if (!zone || !newStatus || !taskId) return;

    const ok = await moveTask(taskId, newStatus);
    if (!ok) return;

    window.location.reload();
  }}

  function peOnPointerCancel(e) {{
    if (!e || (e.pointerType === "mouse")) return;
    peCleanup();
  }}

  // Suppress "click" after a drag so we don't open the task view accidentally
  document.addEventListener("click", function(e) {{
    if (!peSuppressClick) return;
    e.preventDefault();
    e.stopPropagation();
  }}, true);

  document.addEventListener("pointerdown", peOnPointerDown, {{ passive: true }});
  document.addEventListener("pointermove", peOnPointerMove, {{ passive: false }});
  document.addEventListener("pointerup", peOnPointerUp, {{ passive: false }});
  document.addEventListener("pointercancel", peOnPointerCancel, {{ passive: true }});

  document.addEventListener("dragstart", onDragStart);
  document.addEventListener("dragend", onDragEnd);
  document.addEventListener("dragover", onDragOver);
  document.addEventListener("dragleave", onDragLeave);
  document.addEventListener("drop", onDrop);
}})();
</script>
"""
    return _apply_i18n(wrap_page(title="Tasks", active="tasks", body_html=body_html))


@tasks_bp.route("/view/<task_id>", strict_slashes=False)
@login_required
def tasks_view(task_id: str) -> str:
    tasks = _load_json_list(TASKS_FILE)
    stories = _load_json_list(STORIES_FILE)
    epics = _load_json_list(EPICS_FILE)

    t = _find(tasks, task_id)
    if not t:
        return redirect(url_for("tasks.tasks_board"))

    story_title_by_id, epic_title_by_id = _build_story_maps(stories, epics)

    epic_title = epic_title_by_id.get(_norm(t.get("epic_id")), "—") or "—"
    story_title = story_title_by_id.get(_norm(t.get("story_id")), "—") or "—"

    can_manage = _can_manage()
    edit_btn = (
        f'<a class="btn btn-primary" href="{escape(url_for("tasks.tasks_edit", task_id=task_id))}">Edit</a>'
        if can_manage
        else ""
    )

    body_html = f"""
<div class="page-container">
  <section class="page-section">
    <h1>Task</h1>
    <p class="subtitle">Read-only details.</p>

    <div class="page-card" style="padding:16px; border-radius:14px;">
      <div class="form-row"><strong>Title:</strong> {escape(_norm(t.get("title")) or "—")}</div>
      <div class="form-row"><strong>Status:</strong> {escape(_task_status_norm(_norm(t.get("status"))))}</div>
      <div class="form-row"><strong>Priority:</strong> {escape(str(_priority_norm(t.get("priority"))))}</div>
      <div class="form-row"><strong>Due Date:</strong> {escape(_norm(t.get("due_date")) or "—")}</div>
      <div class="form-row"><strong>Assigned To:</strong> {escape(_norm(t.get("assigned_to")) or "—")}</div>
      <div class="form-row"><strong>Program:</strong> {escape(epic_title)}</div>
      <div class="form-row"><strong>Action Item:</strong> {escape(story_title)}</div>
      <div class="form-row"><strong>Description:</strong><br>{escape(_norm(t.get("description")) or "—")}</div>
    </div>

    <div class="form-actions" style="margin-top:14px; display:flex; gap:8px; flex-wrap:wrap;">
      {edit_btn}
      <a class="btn" href="{escape(url_for('tasks.tasks_board'))}">Back to Tasks</a>
      <a class="btn" href="/action-items/board">Action Items</a>
      <a class="btn" href="/programs">Programs</a>
    </div>
  </section>
</div>
"""
    return _apply_i18n(wrap_page(title="View Task", active="tasks", body_html=body_html))


@tasks_bp.route("/edit/<task_id>", strict_slashes=False, methods=["GET", "POST"])
@login_required
def tasks_edit(task_id: str) -> str:
    if not _can_manage():
        abort(403)

    tasks = _load_json_list(TASKS_FILE)
    stories = _load_json_list(STORIES_FILE)
    epics = _load_json_list(EPICS_FILE)

    t = _find(tasks, task_id)
    if not t:
        return redirect(url_for("tasks.tasks_board"))

    csrf_token = generate_csrf()

    if request.method == "POST":
        _require_csrf_or_400(as_json=False)

        t["title"] = _norm(request.form.get("title"))
        t["description"] = _norm(request.form.get("description"))
        t["assigned_to"] = _norm(request.form.get("assigned_to"))
        t["due_date"] = _norm(request.form.get("due_date"))

        # Program / Action Item
        epic_id = _norm(request.form.get("epic_id"))
        story_id = _norm(request.form.get("story_id"))

        # infer epic from story if story chosen
        if story_id:
            s = _find(stories, story_id)
            if s:
                epic_id = epic_id or _norm(s.get("epic_id"))

        t["epic_id"] = epic_id
        t["story_id"] = story_id

        t["status"] = _task_status_norm(_norm(request.form.get("status")))
        t["priority"] = _priority_norm(_norm(request.form.get("priority")))
        t["updated_at"] = _now_z()

        _save_json_list(TASKS_FILE, tasks)
        _call_recalc_rollups(tasks, stories, epics)

        flash("Task saved ✅", "success")
        return redirect(url_for("tasks.tasks_view", task_id=task_id))

    # Options
    epic_options = ['<option value="">— Select program (optional) —</option>']
    cur_epic = _norm(t.get("epic_id"))
    for e in sorted(epics, key=lambda x: _norm(x.get("title")).lower()):
        eid = _norm(e.get("id"))
        title = _norm(e.get("title")) or "Untitled"
        sel = " selected" if cur_epic and cur_epic == eid else ""
        epic_options.append(f'<option value="{escape(eid)}"{sel}>{escape(title)}</option>')
    epic_options_html = "\n".join(epic_options)

    story_options = ['<option value="">— Select action item (optional) —</option>']
    cur_story = _norm(t.get("story_id"))
    story_source = stories
    if cur_epic:
        story_source = [s for s in stories if _norm(s.get("epic_id")) == cur_epic]
    for s in sorted(story_source, key=lambda x: _norm(x.get("title")).lower()):
        sid = _norm(s.get("id"))
        title = _norm(s.get("title")) or "Untitled"
        sel = " selected" if cur_story and cur_story == sid else ""
        story_options.append(f'<option value="{escape(sid)}"{sel}>{escape(title)}</option>')
    story_options_html = "\n".join(story_options)

    status_options = []
    cur_status = _task_status_norm(_norm(t.get("status")))
    for k, lbl in TASK_KANBAN:
        sel = " selected" if k == cur_status else ""
        status_options.append(f'<option value="{escape(k)}"{sel}>{escape(lbl)}</option>')
    status_options_html = "\n".join(status_options)

    pr_i = _priority_norm(t.get("priority"))
    priority_options = []
    for i in range(1, 6):
        sel = " selected" if i == pr_i else ""
        priority_options.append(f'<option value="{i}"{sel}>{i}</option>')
    priority_options_html = "\n".join(priority_options)

    body_html = f"""
<div class="page-container">
  <section class="page-section">
    <h1>Edit Task</h1>
    <p class="subtitle">Update task details.</p>

    <form method="post" class="form-card">
      <input type="hidden" name="csrf_token" value="{escape(csrf_token)}" />

      <div class="form-row">
        <label for="title">Title</label>
        <input id="title" name="title" value="{escape(_norm(t.get("title")))}" required />
      </div>

      <div class="form-row">
        <label for="description">Description (optional)</label>
        <textarea id="description" name="description" rows="4" style="width:100%; resize:vertical;">{escape(_norm(t.get("description")))}</textarea>
      </div>

      <div class="form-row">
        <label for="epic_id">Program (optional)</label>
        <select id="epic_id" name="epic_id">
          {epic_options_html}
        </select>
      </div>

      <div class="form-row">
        <label for="story_id">Action Item (optional)</label>
        <select id="story_id" name="story_id">
          {story_options_html}
        </select>
      </div>

      <div class="tasks-new-grid">
        <div class="form-row">
          <label for="status">Status</label>
          <select id="status" name="status">
            {status_options_html}
          </select>
        </div>

        <div class="form-row">
          <label for="priority">Priority (1-5)</label>
          <select id="priority" name="priority">
            {priority_options_html}
          </select>
        </div>

        <div class="form-row">
          <label for="assigned_to">Assigned To (optional)</label>
          <input id="assigned_to" name="assigned_to" value="{escape(_norm(t.get("assigned_to")))}" />
        </div>

        <div class="form-row">
          <label for="due_date">Due Date (optional)</label>
          <input id="due_date" name="due_date" value="{escape(_norm(t.get("due_date")))}" placeholder="YYYY-MM-DD" />
        </div>
      </div>

      <div class="form-actions" style="margin-top:12px;">
        <button class="btn btn-primary" type="submit">Save</button>
        <a class="btn" href="{escape(url_for('tasks.tasks_view', task_id=task_id))}">Cancel</a>
      </div>
    </form>
  </section>
</div>
"""
    return _apply_i18n(wrap_page(title="Edit Task", active="tasks", body_html=body_html))


@tasks_bp.route("/table", strict_slashes=False, methods=["GET", "POST"])
@login_required
def tasks_table() -> str:
    tasks = _load_json_list(TASKS_FILE)
    stories = _load_json_list(STORIES_FILE)
    epics = _load_json_list(EPICS_FILE)

    can_manage = _can_manage()
    csrf_token = generate_csrf() if can_manage else ""

    # -------------------------
    # Quick edit (POST) from table
    # -------------------------
    if request.method == "POST":
        if not can_manage:
            abort(403)

        _require_csrf_or_400(as_json=False)

        task_id = _norm(request.form.get("task_id"))
        new_status = _task_status_norm(_norm(request.form.get("status")))
        new_priority = _priority_norm(request.form.get("priority"))
        new_assigned = _norm(request.form.get("assigned_to"))
        new_due = _norm(request.form.get("due_date"))

        t = _find(tasks, task_id)
        if not t:
            flash("Task not found.", "error")
        else:
            t["status"] = new_status
            t["priority"] = new_priority
            t["assigned_to"] = new_assigned
            t["due_date"] = new_due
            t["updated_at"] = _now_z()

            _save_json_list(TASKS_FILE, tasks)
            _call_recalc_rollups(tasks, stories, epics)
            flash("Task updated ✅", "success")

        epic_filter = _norm(request.args.get("epic"))
        story_filter = _norm(request.args.get("story"))
        q = _norm(request.args.get("q"))
        return redirect(url_for("tasks.tasks_table", epic=epic_filter or None, story=story_filter or None, q=q or None))

    # -------------------------
    # Filters (GET)
    # -------------------------
    epic_filter = _norm(request.args.get("epic"))
    story_filter = _norm(request.args.get("story"))
    q = _norm(request.args.get("q"))

    display_tasks, story_title_by_id, epic_title_by_id = _filter_tasks(
        tasks=tasks,
        stories=stories,
        epics=epics,
        epic_filter=epic_filter,
        story_filter=story_filter,
        q=q,
    )

    # Sort table rows: status, priority, title
    def row_sort_key(t: Dict[str, Any]) -> Tuple[int, int, str, str]:
        status = _task_status_norm(_norm(t.get("status")))
        status_order = {k: i for i, (k, _) in enumerate(TASK_KANBAN)}
        pr_i = _priority_norm(t.get("priority"))
        return (status_order.get(status, 999), pr_i, _norm(t.get("title")).lower(), _norm(t.get("id")))

    display_tasks.sort(key=row_sort_key)

    epic_options_html, story_options_html = _build_filter_selects(
        stories=stories, epics=epics, epic_filter=epic_filter, story_filter=story_filter
    )
    q_html = escape(q)

    next_url = url_for("tasks.tasks_table", epic=epic_filter or None, story=story_filter or None, q=q or None)
    board_link = url_for("tasks.tasks_board", epic=epic_filter or None, story=story_filter or None, q=q or None)
    table_link = url_for("tasks.tasks_table", epic=epic_filter or None, story=story_filter or None, q=q or None)

    # Rows HTML (Action Items table style)
    rows_html_parts: List[str] = []
    for t in display_tasks:
        tid = _norm(t.get("id"))
        title = _norm(t.get("title")) or "Untitled"
        epic_title = epic_title_by_id.get(_norm(t.get("epic_id")), "—") or "—"
        story_title = story_title_by_id.get(_norm(t.get("story_id")), "—") or "—"
        status_key = _task_status_norm(_norm(t.get("status")))
        status_lbl = _status_label(status_key)
        pr_i = _priority_norm(t.get("priority"))
        assigned = _norm(t.get("assigned_to"))
        due = _norm(t.get("due_date"))
        updated = _norm(t.get("updated_at")) or _norm(t.get("created_at")) or "—"

        if can_manage:
            status_opts = []
            for k, lbl in TASK_KANBAN:
                sel = " selected" if k == status_key else ""
                status_opts.append(f'<option value="{escape(k)}"{sel}>{escape(lbl)}</option>')

            priority_opts = []
            for i in range(1, 6):
                sel = " selected" if i == pr_i else ""
                priority_opts.append(f'<option value="{i}"{sel}>{i}</option>')

            del_url = url_for("tasks.tasks_delete", task_id=tid)

            rows_html_parts.append(
                f"""
                <tr>
                  <td>
                    <strong><a href="{escape(url_for('tasks.tasks_view', task_id=tid))}">{escape(title)}</a></strong>
                    <div class="muted" style="font-size:.78rem; margin-top:2px;">{escape(tid)}</div>
                  </td>
                  <td>{escape(epic_title)}</td>
                  <td>{escape(story_title)}</td>
                  <td>
                    <form method="post" action="{escape(next_url)}" class="t-inline-form">
                      <input type="hidden" name="csrf_token" value="{escape(csrf_token)}" />
                      <input type="hidden" name="task_id" value="{escape(tid)}" />
                      <select name="status" class="t-mini">
                        {''.join(status_opts)}
                      </select>
                  </td>
                  <td>
                      <select name="priority" class="t-mini" style="width:80px;">
                        {''.join(priority_opts)}
                      </select>
                  </td>
                  <td>
                      <input name="assigned_to" value="{escape(assigned)}" class="t-mini" placeholder="—" />
                  </td>
                  <td>
                      <input name="due_date" value="{escape(due)}" class="t-mini" placeholder="YYYY-MM-DD" style="width:140px;" />
                  </td>
                  <td class="muted">{escape(updated)}</td>
                  <td class="ai-actions-cell">
                      <button class="btn btn-small" type="submit">Save</button>
                      · <a class="btn btn-small" href="{escape(url_for('tasks.tasks_edit', task_id=tid))}">Edit</a>
                      · <button class="btn btn-small"
                                type="submit"
                                formaction="{escape(del_url)}"
                                onclick="return confirm('Delete this task?')">Delete</button>
                      <input type="hidden" name="next" value="{escape(next_url)}" />
                    </form>
                  </td>
                </tr>
                """
            )
        else:
            rows_html_parts.append(
                f"""
                <tr>
                  <td>
                    <strong><a href="{escape(url_for('tasks.tasks_view', task_id=tid))}">{escape(title)}</a></strong>
                    <div class="muted" style="font-size:.78rem; margin-top:2px;">{escape(tid)}</div>
                  </td>
                  <td>{escape(epic_title)}</td>
                  <td>{escape(story_title)}</td>
                  <td><span class="ai-pill">{escape(status_lbl)}</span></td>
                  <td><span class="ai-pill">P{escape(str(pr_i))}</span></td>
                  <td>{escape(assigned) if assigned else "—"}</td>
                  <td>{escape(due) if due else "—"}</td>
                  <td class="muted">{escape(updated)}</td>
                  <td class="ai-actions-cell">—</td>
                </tr>
                """
            )

    table_rows_html = (
        "\n".join(rows_html_parts)
        if rows_html_parts
        else """
        <tr><td colspan="9" class="ai-empty-row muted" style="text-align:center; padding:14px;">No tasks found.</td></tr>
        """
    )

    new_task_html = _build_new_task_form_html(
        can_manage=can_manage,
        csrf_token=csrf_token,
        epics=epics,
        stories=stories,
        epic_filter=epic_filter,
        story_filter=story_filter,
    )

    body_html = f"""
<style>
  /* =========================================================
     Tasks – Table view: match Action Items table style (SCOPED)
     ========================================================= */

  .tasks-page .muted {{ color: var(--color-text-muted, #6b7280); }}
  body.dark-mode .tasks-page .muted {{ color: #9ca3af; }}
  .tasks-page .page-container {{ padding-top: 20px; }}

  .ai-toolbar {{
    display:flex;
    justify-content:space-between;
    gap:12px;
    flex-wrap:wrap;
    align-items:center;
    margin: 12px 0 14px;
  }}

  .ai-filters {{
    display:flex;
    gap:8px;
    flex-wrap:wrap;
    align-items:center;
  }}

  .ai-filters input,
  .ai-filters select {{
    padding:8px 10px;
    border-radius:10px;
    border:1px solid rgba(148,163,184,.6);
    background:#fff;
  }}

  .ai-filters input {{ min-width: 240px; }}

  body.dark-mode .ai-filters input,
  body.dark-mode .ai-filters select {{
    background:#020617;
    border-color: rgba(51,65,85,.9);
    color:#e5e7eb;
  }}

  .view-tabs {{
    display:inline-flex;
    border:1px solid rgba(148,163,184,.55);
    border-radius: 999px;
    overflow:hidden;
    background: rgba(255,255,255,.6);
  }}
  body.dark-mode .view-tabs {{
    background: rgba(2,6,23,.55);
    border-color: rgba(51,65,85,.85);
  }}
  .view-tabs a {{
    padding: 8px 12px;
    font-weight: 800;
    font-size: .85rem;
    text-decoration:none;
    color: inherit;
    opacity: .78;
  }}
  .view-tabs a.active {{
    opacity: 1;
    background: rgba(91,33,255,.12);
  }}
  body.dark-mode .view-tabs a.active {{
    background: rgba(91,33,255,.18);
  }}

  .tasks-new {{ display:block; margin: 10px 0 14px; }}
  .tasks-new > summary {{ list-style:none; cursor:pointer; display:inline-flex; align-items:center; gap:8px; }}
  .tasks-new > summary::-webkit-details-marker {{ display:none; }}
  .tasks-new-card {{ margin-top: 8px; }}

  .ai-pill {{
    display:inline-block;
    padding: 2px 10px;
    border-radius: 999px;
    border: 1px solid rgba(148,163,184,.6);
    font-size: 0.8rem;
    text-transform: capitalize;
    background: rgba(255,255,255,.7);
    white-space: nowrap;
  }}
  body.dark-mode .ai-pill {{
    background: rgba(2,6,23,.7);
    border-color: rgba(51,65,85,.9);
  }}

  .ai-actions-cell {{ text-align:right; white-space:nowrap; }}

  .ai-table {{
    width:100%;
    border-collapse:collapse;
  }}
  .ai-table th,
  .ai-table td {{
    padding: 10px 12px;
    border-bottom: 1px solid rgba(148,163,184,.35);
    vertical-align: top;
  }}
  .ai-table th {{
    text-transform:uppercase;
    font-size:.75rem;
    letter-spacing:.04em;
    color:#6b7280;
    text-align:left;
  }}
  body.dark-mode .ai-table th {{ color:#9ca3af; }}

  /* Inline edit controls */
  .t-inline-form {{
    display:flex;
    gap:8px;
    flex-wrap:wrap;
    justify-content:flex-end;
    align-items:center;
    margin:0;
  }}
  .t-mini {{
    padding:8px 10px;
    border-radius:10px;
    border:1px solid rgba(148,163,184,.6);
    background:#fff;
  }}
  body.dark-mode .t-mini {{
    background:#020617;
    border-color: rgba(51,65,85,.9);
    color:#e5e7eb;
  }}

  @media (max-width: 1100px) {{
    .entries-table-wrapper {{
      overflow-x: auto;
    }}
    .ai-table {{
      min-width: 1180px;
    }}
  }}
</style>

<div class="tasks-page">
  <div class="page-container">
    <section class="page-section">
      <h1>Tasks</h1>
      <p class="subtitle">Table view. Edit inline (Admin/Pastor).</p>

      <div class="ai-toolbar">
        <form class="ai-filters" method="get" action="{escape(url_for('tasks.tasks_table'))}">
          <select name="epic">{epic_options_html}</select>
          <select name="story">{story_options_html}</select>
          <input name="q" placeholder="Search tasks…" value="{q_html}" />
          <button class="btn btn-small" type="submit">Apply</button>
          <a class="btn btn-small" href="{escape(url_for('tasks.tasks_table'))}">Reset</a>
        </form>

        <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
          <div class="view-tabs" aria-label="View switch">
            <a href="{escape(board_link)}">Board</a>
            <a class="active" href="{escape(table_link)}">Table</a>
          </div>
          {new_task_html}
          <a class="btn" href="/action-items/board">Action Items</a>
          <a class="btn" href="/programs">Programs</a>
        </div>
      </div>

      <div class="entries-table-wrapper">
        <table class="ai-table">
          <thead>
            <tr>
              <th>Task</th>
              <th>Program</th>
              <th>Action Item</th>
              <th>Status</th>
              <th>Priority</th>
              <th>Assigned</th>
              <th>Due</th>
              <th>Updated</th>
              <th class="ai-actions-cell">Actions</th>
            </tr>
          </thead>
          <tbody>
            {table_rows_html}
          </tbody>
        </table>
      </div>

      <div class="muted" style="margin-top:10px; font-size:.9rem;">
        Tip: use filters/search to narrow down tasks fast.
      </div>
    </section>
  </div>
</div>
"""
    return _apply_i18n(wrap_page(title="Tasks (Table)", active="tasks", body_html=body_html))


@tasks_bp.route("/<task_id>/move", methods=["POST"])
@login_required
def tasks_move(task_id: str):
    if not _can_manage():
        return _json_err("Forbidden", 403)

    try:
        _require_csrf_or_400(as_json=True)
    except ValueError as e:
        return _json_err(str(e), 400)

    tasks = _load_json_list(TASKS_FILE)
    stories = _load_json_list(STORIES_FILE)
    epics = _load_json_list(EPICS_FILE)

    t = _find(tasks, task_id)
    if not t:
        return _json_err("Task not found", 404)

    payload: Dict[str, Any] = {}
    try:
        payload = request.get_json(silent=True) or {}
    except Exception:
        payload = {}

    if not payload:
        payload = {"status": _norm(request.form.get("status"))}

    new_status = _task_status_norm(_norm(payload.get("status")))
    valid = {k for k, _ in TASK_KANBAN}
    if new_status not in valid:
        return _json_err("Invalid status", 400)

    t["status"] = new_status
    t["updated_at"] = _now_z()
    _save_json_list(TASKS_FILE, tasks)

    _call_recalc_rollups(tasks, stories, epics)

    return _json_ok({"ok": True})


@tasks_bp.route("/<task_id>/delete", strict_slashes=False, methods=["POST"])
@login_required
def tasks_delete(task_id: str):
    if not _can_manage():
        abort(403)

    _require_csrf_or_400(as_json=False)

    tasks = [t for t in _load_json_list(TASKS_FILE) if _norm(t.get("id")) != _norm(task_id)]
    _save_json_list(TASKS_FILE, tasks)

    stories = _load_json_list(STORIES_FILE)
    epics = _load_json_list(EPICS_FILE)
    _call_recalc_rollups(tasks, stories, epics)

    flash("Task deleted ✅", "success")

    # allow next from form (preferred), fallback to args
    nxt = _safe_next(_norm(request.form.get("next")) or _norm(request.args.get("next")))
    if nxt:
        return redirect(nxt)

    return redirect(url_for("tasks.tasks_board"))