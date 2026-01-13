from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from flask import Blueprint, current_app, g, session, abort, make_response, redirect, request, url_for, flash
from flask_login import current_user, login_required
from flask_wtf.csrf import generate_csrf, validate_csrf
from markupsafe import escape

from churchops.layout import wrap_page

action_items_bp = Blueprint("action_items", __name__)

BASE_DIR = Path(__file__).resolve().parents[1]
STORIES_FILE = BASE_DIR / "stories_data.json"   # keep as-is
EPICS_FILE = BASE_DIR / "epics_data.json"       # keep as-is
TASKS_FILE = BASE_DIR / "tasks_data.json"       # keep as-is

# -----------------------------
# Multi-tenancy data file resolution
# -----------------------------
# Action Items (Stories), Epics, and Tasks are stored per-tenant under:
#   backend/instance/tenants/<tenant_slug>/
# If no tenant is active, we fall back to the legacy single-tenant files in backend/churchops/.

LEGACY_STORIES_FILE = STORIES_FILE
LEGACY_EPICS_FILE = EPICS_FILE
LEGACY_TASKS_FILE = TASKS_FILE

TENANT_DATA_FILENAMES = {"stories_data.json", "epics_data.json", "tasks_data.json"}

def _norm_tenant(v: Any) -> str:
    return (str(v) if v is not None else "").strip()

def _active_tenant_slug() -> str | None:
    """Best-effort tenant slug resolver used by routes."""
    # Prefer Flask 'g' if your middleware sets it
    try:
        slug = _norm_tenant(getattr(g, "tenant_slug", None))
        if slug:
            return slug
    except Exception:
        pass

    # Some code may store a tenant object/dict on g.tenant
    try:
        t = getattr(g, "tenant", None)
        if isinstance(t, str):
            slug = _norm_tenant(t)
            if slug:
                return slug
        if isinstance(t, dict):
            for k in ("slug", "id", "name"):
                slug = _norm_tenant(t.get(k))
                if slug:
                    return slug
        if t is not None:
            for k in ("slug", "id", "name"):
                slug = _norm_tenant(getattr(t, k, None))
                if slug:
                    return slug
    except Exception:
        pass

    # Session-based tenant (admin tenant switch often stores it here)
    try:
        for k in ("tenant_slug", "active_tenant", "active_tenant_slug", "tenant", "tenant_id"):
            slug = _norm_tenant(session.get(k))
            if slug:
                return slug
    except Exception:
        pass

    # As a last resort, check current_user if it carries tenant info
    try:
        slug = _norm_tenant(getattr(current_user, "tenant_slug", None))
        if slug:
            return slug
        t = getattr(current_user, "tenant", None)
        if isinstance(t, str):
            slug = _norm_tenant(t)
            if slug:
                return slug
        if isinstance(t, dict):
            slug = _norm_tenant(t.get("slug") or t.get("id") or t.get("name"))
            if slug:
                return slug
        if t is not None:
            slug = _norm_tenant(getattr(t, "slug", None) or getattr(t, "id", None) or getattr(t, "name", None))
            if slug:
                return slug
    except Exception:
        pass

    return None

def _tenant_root_dir() -> Path:
    # Prefer Flask instance_path when available; fall back to repo-relative backend/instance.
    try:
        ip = Path(current_app.instance_path)
        return ip / "tenants"
    except Exception:
        backend_dir = BASE_DIR.parent  # .../backend
        return backend_dir / "instance" / "tenants"

def _tenant_data_path(legacy_path: Path) -> Path:
    """Resolve a legacy data path to the active tenant path when a tenant is active."""
    slug = _active_tenant_slug()
    if not slug:
        return legacy_path

    # Only tenant-scope our known JSON data files (avoid accidental redirects).
    if legacy_path.name not in TENANT_DATA_FILENAMES:
        return legacy_path

    tdir = _tenant_root_dir() / slug
    return tdir / legacy_path.name

def _ensure_parent_dir(p: Path) -> None:
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

# Action Items Kanban (formerly Stories)


# -----------------------------
# i18n (English / French)
# -----------------------------

def _lang() -> str:
    """Return active UI language. Defaults to 'en'."""
    try:
        v = session.get("lang") or session.get("language") or session.get("locale")
        if isinstance(v, str) and v.strip():
            code = v.strip().lower()
            if code.startswith("fr"):
                return "fr"
    except Exception:
        pass

    # Allow explicit override via querystring (useful for testing)
    try:
        v2 = request.args.get("lang")
        if v2:
            code2 = str(v2).strip().lower()
            if code2.startswith("fr"):
                return "fr"
    except Exception:
        pass

    return "en"


_I18N_EN_FR: dict[str, str] = {
    # Global / navigation-ish
    "Action Items": "Actions",
    "Action Item": "Action",
    "Back to Action Items": "Retour aux actions",
    "Open Action Items board": "Ouvrir le tableau des actions",
    "Open board": "Ouvrir le tableau",

    # Board controls
    "Search action items…": "Rechercher des actions…",
    "Apply": "Appliquer",
    "Reset": "Réinitialiser",
    "Table view": "Vue tableau",
    "Board view": "Vue tableau Kanban",
    "All programs": "Tous les programmes",
    "Program": "Programme",
    "Programs": "Programmes",
    "Select program…": "Sélectionner un programme…",

    # Status / columns
    "Backlog": "À faire",
    "Active": "En cours",
    "In progress": "En cours",
    "Blocked": "Bloqué",
    "Done": "Terminé",
    "Completed": "Terminé",

    # Lists / empty states / tips
    "No action items": "Aucune action",
    "No programs": "Aucun programme",
    "Tip:": "Astuce :",
    "Drag a card to move it between columns.": "Faites glisser une carte pour la déplacer entre les colonnes.",
    "Click a card to view details.": "Cliquez sur une carte pour voir les détails.",
    'Click "+ New Action Item" to add your first one.': 'Cliquez sur "+ Nouvelle action" pour en ajouter une.',

    # Forms
    "+ New Action Item": "+ Nouvelle action",
    "Create action item": "Créer une action",
    "Create an action item under a program.": "Créer une action sous un programme.",
    "Edit Action Item": "Modifier l'action",
    "Read-only details.": "Détails en lecture seule.",
    "Title": "Titre",
    "Owner": "Responsable",
    "Status": "Statut",
    "Start Status": "Statut initial",
    "Actions": "Actions",
    "View": "Voir",
    "Edit": "Modifier",
    "Delete": "Supprimer",
    "Create": "Créer",
    "Save": "Enregistrer",
    "Cancel": "Annuler",
}


def _apply_i18n(html: str) -> str:
    """Translate UI strings in server-rendered HTML when French is active.

    IMPORTANT: do NOT translate URLs (href/src/action) or inline <script> blocks,
    otherwise routes like /action-items/view/... will break.
    """
    if not html:
        return html
    if _lang() != "fr":
        return html

    out = html

    # 1) Protect <script> blocks entirely (no translation inside JS).
    script_store: Dict[str, str] = {}
    script_i = 0

    def _stash_script(m: re.Match) -> str:
        nonlocal script_i
        token = f"__SCRIPT_{script_i}__"
        script_store[token] = m.group(0)
        script_i += 1
        return token

    out = re.sub(r"<script\b[^>]*>.*?</script>", _stash_script, out, flags=re.IGNORECASE | re.DOTALL)

    # 2) Protect URL-bearing attributes so path segments are never translated.
    url_store: Dict[str, str] = {}
    url_i = 0

    def _stash_attr(m: re.Match) -> str:
        nonlocal url_i
        attr = m.group(1)
        quote = m.group(2)
        val = m.group(3)
        token = f"__URL_{url_i}__"
        url_store[token] = val
        url_i += 1
        return f"{attr}={quote}{token}{quote}"

    out = re.sub(r"\b(href|src|action)\s*=\s*([\"'])([^\"']*)\2", _stash_attr, out, flags=re.IGNORECASE)
    # Also stash unquoted href/src/action (rare, but can happen and must not be translated)
    def _stash_attr_unquoted(m: re.Match) -> str:
        nonlocal url_i
        attr = m.group(1)
        val = m.group(2)
        token = f"__URL_{url_i}__"
        url_store[token] = val
        url_i += 1
        return f"{attr}={token}"

    out = re.sub(r"\b(href|src|action)\s*=\s*([^\s>\"']+)", _stash_attr_unquoted, out, flags=re.IGNORECASE)

    # Stash quoted absolute/relative paths inside JS / inline handlers e.g. "/action-items/View/..."
    def _stash_path_literal(m: re.Match) -> str:
        nonlocal url_i
        quote = m.group(1)
        val = m.group(2)
        token = f"__URL_{url_i}__"
        url_store[token] = val
        url_i += 1
        return f"{quote}{token}{quote}"

    out = re.sub(r"([\"'])(/[^\"']*)\1", _stash_path_literal, out)


    # 3) Apply translations on the remaining HTML (longest phrases first).
    for en in sorted(_I18N_EN_FR.keys(), key=len, reverse=True):
        fr = _I18N_EN_FR.get(en)
        if not fr:
            continue
        pat = re.compile(re.escape(en), re.IGNORECASE)
        out = pat.sub(fr, out)

    # 4) Restore URL attributes.
    for token, val in url_store.items():
        out = out.replace(token, val)

    # 5) Restore <script> blocks.
    for token, block in script_store.items():
        out = out.replace(token, block)

    return out


def _current_role() -> str:
    """Return the current user's role as lowercase (admin/pastor/viewer)."""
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


def _can_manage() -> bool:
    return _current_role() in {"admin", "pastor"}


# -----------------------------
# Helpers: load / save JSON
# -----------------------------
def _load_json_list(path: Path) -> List[Dict[str, Any]]:
    """Return [] when file missing/corrupt. Tenant-aware for our JSON data files."""
    resolved = _tenant_data_path(path)
    if resolved != path:
        _ensure_parent_dir(resolved)

    if not resolved.exists():
        return []
    try:
        with resolved.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []

def _save_json_list(path: Path, rows: List[Dict[str, Any]]) -> None:
    """Write JSON list. Tenant-aware for our JSON data files."""
    resolved = _tenant_data_path(path)
    if resolved != path:
        _ensure_parent_dir(resolved)

    try:
        _ensure_parent_dir(resolved)
        with resolved.open("w", encoding="utf-8") as f:
            json.dump(rows, f, indent=2)
    except Exception:
        # Silent by design: avoid breaking request flows on IO errors.
        return

def _now_z() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def _new_id(prefix: str) -> str:
    return f"{prefix}_{int(datetime.utcnow().timestamp() * 1000)}"


def _norm(s: Any) -> str:
    return (str(s) if s is not None else "").strip()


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
    Accepts paths like "/action-items/board?x=1". Rejects "//evil.com", "http://...", etc.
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
# Status normalization + DoD rollup
# -----------------------------
ACTION_KANBAN = [
    ("backlog", "Backlog"),
    ("active", "Active"),
    ("blocked", "Blocked"),
    ("done", "Done"),
]

def _action_status_norm(v: str) -> str:
    s = (v or "").strip().lower()
    valid = {k for k, _ in ACTION_KANBAN}
    if s in valid:
        return s

    # legacy compat
    if s in {"open"}:
        return "backlog"
    if s in {"in_progress"}:
        return "active"
    if s in {"archived"}:
        return "backlog"

    return "backlog"


def _task_status_norm(v: str) -> str:
    s = (v or "").strip().lower()
    if s in {"backlog", "todo", "in_progress", "blocked", "done"}:
        return s
    if s in {"open"}:
        return "todo"
    return "todo"


def _calc_action_task_progress(tasks: List[Dict[str, Any]], story_id: str) -> Tuple[int, int, bool]:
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


def _rollup_action_status_from_tasks(tasks: List[Dict[str, Any]], story_id: str) -> str:
    done, total, any_blocked = _calc_action_task_progress(tasks, story_id)
    if total == 0:
        return "backlog"
    if done == total:
        return "done"
    if any_blocked:
        return "blocked"
    return "active"


def _apply_action_rollups(actions: List[Dict[str, Any]], tasks: List[Dict[str, Any]]) -> bool:
    changed = False
    for s in actions:
        sid = _norm(s.get("id"))
        if not sid:
            continue

        current = _action_status_norm(_norm(s.get("status")))
        computed = _rollup_action_status_from_tasks(tasks, sid)

        if current != computed:
            s["status"] = computed
            s["updated_at"] = _now_z()
            changed = True

    return changed


def _tasks_for_action(tasks: List[Dict[str, Any]], story_id: str) -> List[Dict[str, Any]]:
    sid = _norm(story_id)
    out = [t for t in tasks if _norm(t.get("story_id")) == sid]

    def sk(t: Dict[str, Any]) -> Tuple[int, str, str, str]:
        st = _task_status_norm(_norm(t.get("status")))
        st_rank = {"blocked": 0, "in_progress": 1, "todo": 2, "backlog": 3, "done": 9}.get(st, 8)
        due = _norm(t.get("due_date"))
        return (st_rank, due or "9999-99-99", _norm(t.get("title")).lower(), _norm(t.get("id")))

    out.sort(key=sk)
    return out


# -----------------------------
# Kanban grouping: swimlanes by program
# -----------------------------
def _group_by_program(
    actions: List[Dict[str, Any]],
    program_title_by_id: Dict[str, str],
) -> Dict[str, List[Dict[str, Any]]]:
    lanes: Dict[str, List[Dict[str, Any]]] = {}
    for s in actions:
        epic_id = _norm(s.get("epic_id"))
        title = program_title_by_id.get(epic_id, "") or "No Program"
        lanes.setdefault(title, []).append(s)

    def action_sort_key(x: Dict[str, Any]) -> Tuple[str, str]:
        return (_norm(x.get("title")).lower(), _norm(x.get("id")))

    for k in lanes:
        lanes[k].sort(key=action_sort_key)

    return dict(sorted(lanes.items(), key=lambda kv: kv[0].lower()))


# -----------------------------
# ROUTES
# IMPORTANT: this blueprint is registered with url_prefix="/action-items"
# so routes here must NOT include "/action-items" again.
# -----------------------------
@action_items_bp.route("", strict_slashes=False)
@action_items_bp.route("/", strict_slashes=False)
@action_items_bp.route("/board", strict_slashes=False)
@action_items_bp.route("/kanban", strict_slashes=False)
@login_required
def action_items_kanban() -> str:
    actions = _load_json_list(STORIES_FILE)
    programs = _load_json_list(EPICS_FILE)
    tasks = _load_json_list(TASKS_FILE)

    program_title_by_id = {_norm(e.get("id")): (_norm(e.get("title")) or "Untitled Program") for e in programs}

    # Auto-rollup from tasks (DoD)
    if _apply_action_rollups(actions, tasks):
        _save_json_list(STORIES_FILE, actions)

    program_filter = _norm(request.args.get("epic"))
    q = _norm(request.args.get("q")).lower()

    filtered: List[Dict[str, Any]] = []
    for s in actions:
        if program_filter and _norm(s.get("epic_id")) != program_filter:
            continue

        if q:
            hay = " ".join(
                [
                    _norm(s.get("title")),
                    _norm(s.get("description")),
                    _norm(s.get("department")),
                    _norm(s.get("owner")),
                    _norm(s.get("status")),
                    program_title_by_id.get(_norm(s.get("epic_id")), ""),
                ]
            ).lower()
            if q not in hay:
                continue

        s2 = dict(s)
        s2["status"] = _action_status_norm(_norm(s.get("status")))
        filtered.append(s2)

    can_manage = _can_manage()
    csrf_token = generate_csrf() if can_manage else ""

    # Filters
    program_filter_options = ['<option value="">All programs</option>']
    for e in sorted(programs, key=lambda x: _norm(x.get("title")).lower()):
        eid = _norm(e.get("id"))
        title = _norm(e.get("title")) or "Untitled"
        sel = " selected" if program_filter and program_filter == eid else ""
        program_filter_options.append(f'<option value="{escape(eid)}"{sel}>{escape(title)}</option>')
    program_filter_options_html = "\n".join(program_filter_options)

    q_html = escape(_norm(request.args.get("q")))

    # Precompute progress per action item
    progress_by_action: Dict[str, Tuple[int, int, bool]] = {}
    for s in filtered:
        sid = _norm(s.get("id"))
        progress_by_action[sid] = _calc_action_task_progress(tasks, sid)

    # Build columns: within each column, group into lanes by Program
    columns_html_parts: List[str] = []
    for status_key, status_label in ACTION_KANBAN:
        col_actions = [a for a in filtered if _action_status_norm(_norm(a.get("status"))) == status_key]
        lanes = _group_by_program(col_actions, program_title_by_id)

        if not lanes:
            lanes_html = '<div class="ai-lane-empty muted">No action items</div>'
        else:
            lane_blocks: List[str] = []
            for program_title, lane_actions in lanes.items():
                cards: List[str] = []
                for s in lane_actions:
                    sid = _norm(s.get("id"))
                    title = _norm(s.get("title")) or "Untitled"
                    dept = _norm(s.get("department"))
                    owner = _norm(s.get("owner"))
                    epic_id = _norm(s.get("epic_id"))

                    done_cnt, total_cnt, any_blocked = progress_by_action.get(sid, (0, 0, False))
                    prog = f"{done_cnt}/{total_cnt}"

                    meta_bits = []
                    if dept:
                        meta_bits.append(escape(dept))
                    if owner:
                        meta_bits.append(escape(owner))
                    meta_html = " · ".join(meta_bits) if meta_bits else "—"

                    block_badge = ""
                    if any_blocked and total_cnt > done_cnt:
                        block_badge = '<span class="ai-badge ai-badge-warn">Blocked</span>'

                    view_url = url_for("action_items.action_items_view", action_id=sid)
                    tasks_url = url_for("tasks.tasks_board", epic=epic_id or None, story=sid)

                    # Task preview INSIDE card
                    linked_tasks = _tasks_for_action(tasks, sid)
                    preview_items = []
                    for t in linked_tasks[:3]:
                        t_title = _norm(t.get("title")) or "Untitled task"
                        t_due = _norm(t.get("due_date"))
                        t_due_txt = f" (due {t_due})" if t_due else ""
                        preview_items.append(f"<li>{escape(t_title)}{escape(t_due_txt)}</li>")
                    preview_html = ""
                    if linked_tasks:
                        extra = ""
                        if len(linked_tasks) > 3:
                            extra = f"<li class='muted'>+{len(linked_tasks)-3} more…</li>"
                        preview_html = f"""
                          <div class="ai-task-preview">
                            <div class="muted" style="font-size:.82rem; font-weight:800; margin-top:8px;">Tasks</div>
                            <ul class="ai-task-list">
                              {''.join(preview_items)}{extra}
                            </ul>
                          </div>
                        """

                    # Delete (POST + CSRF): stop click bubbling to card
                    delete_btn = ""
                    if can_manage:
                        del_url = url_for("action_items.action_items_delete", action_id=sid)
                        next_url = url_for(
                            "action_items.action_items_kanban",
                            epic=program_filter or None,
                            q=_norm(request.args.get("q")) or None,
                        )
                        delete_btn = f"""
                          <form method="post"
                                action="{escape(del_url)}"
                                style="margin:0;"
                                onsubmit="event.stopPropagation(); return confirm('Delete this action item?');">
                            <input type="hidden" name="csrf_token" value="{escape(csrf_token)}" />
                            <input type="hidden" name="next" value="{escape(next_url)}" />
                            <button class="ai-card-x" type="submit" title="Delete" aria-label="Delete">×</button>
                          </form>
                        """

                    # Edit (inside card)
                    edit_btn = ""
                    if can_manage:
                        edit_url = url_for("action_items.action_items_edit", action_id=sid)
                        edit_btn = f"""
                          <a class="ai-card-edit" href="{escape(edit_url)}"
                             onclick="event.stopPropagation();"
                             title="Edit" aria-label="Edit">✎</a>
                        """

                    # Tasks link badge (inside card; stopPropagation)
                    tasks_link_badge = f"""
                      <a class="ai-badge ai-badge-link"
                         href="{escape(tasks_url)}"
                         onclick="event.stopPropagation();">Open Tasks</a>
                    """

                    cards.append(
                        f"""
                        <div class="ai-card ai-story-card"
                             draggable="{str(can_manage).lower()}"
                             data-story-id="{escape(sid)}"
                             tabindex="0"
                             role="button"
                             onclick="window.location.href='{escape(view_url)}'">
                          {delete_btn}
                          {edit_btn}
                          <div class="ai-card-top">
                            <div class="ai-card-title">{escape(title)}</div>
                            <div class="ai-card-badges">
                              <span class="ai-badge">Tasks: {escape(prog)}</span>
                              {block_badge}
                              {tasks_link_badge}
                            </div>
                          </div>
                          <div class="ai-card-meta muted">{meta_html}</div>
                          <div class="ai-card-meta"><span class="muted">Program:</span> {escape(program_title)}</div>
                          {preview_html}
                        </div>
                        """
                    )

                cards_html = "\n".join(cards)

                lane_blocks.append(
                    f"""
                    <div class="ai-swimlane">
                      <div class="ai-swimlane-title">{escape(program_title)}</div>
                      <div class="ai-swimlane-cards">
                        {cards_html}
                      </div>
                    </div>
                    """
                )

            lanes_html = "\n".join(lane_blocks)

        count_in_col = len(col_actions)

        columns_html_parts.append(
            f"""
            <section class="ai-col" data-status="{escape(status_key)}">
              <header class="ai-col-head">
                <div class="ai-col-title">{escape(status_label)}</div>
                <div class="ai-col-count">{count_in_col}</div>
              </header>
              <div class="ai-dropzone" data-drop-status="{escape(status_key)}">
                {lanes_html}
              </div>
            </section>
            """
        )

    columns_html = "\n".join(columns_html_parts)

    new_btn = ""
    if can_manage:
        if program_filter:
            new_btn = f'<a class="btn btn-primary" href="{escape(url_for("action_items.action_items_new", epic=program_filter))}">+ New Action Item</a>'
        else:
            new_btn = f'<a class="btn btn-primary" href="{escape(url_for("action_items.action_items_new"))}">+ New Action Item</a>'

    body_html = f"""
<style>
  .action-items-page .muted {{ color: var(--color-text-muted, #6b7280); }}
  body.dark-mode .action-items-page .muted {{ color: #9ca3af; }}

  .action-items-page .page-container {{ padding-top: 20px; }}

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

  .ai-board {{
    display:grid;
    grid-template-columns: repeat(4, minmax(300px, 1fr));
    gap:14px;
    align-items:start;
    width:100%;
  }}

  @media (max-width: 1200px) {{
    .ai-board {{
      display:flex;
      gap:14px;
      overflow-x:auto;
      padding-bottom: 10px;
      scroll-snap-type: x proximity;
    }}
    .ai-col {{
      min-width: 340px;
      flex: 0 0 auto;
      scroll-snap-align: start;
    }}
  }}

  .ai-col {{
    border: 1px solid rgba(148,163,184,.35);
    border-radius: 14px;
    background: rgba(255,255,255,.55);
    backdrop-filter: blur(6px);
    padding: 10px;
  }}

  body.dark-mode .ai-col {{
    background: rgba(2,6,23,.55);
    border-color: rgba(51,65,85,.65);
  }}

  .ai-col-head {{
    display:flex;
    align-items:center;
    justify-content:space-between;
    gap:10px;
    padding: 6px 6px 10px;
  }}

  .ai-col-title {{ font-weight: 900; font-size: .95rem; }}

  .ai-col-count {{
    font-size: .78rem;
    padding: 2px 10px;
    border-radius: 999px;
    border: 1px solid rgba(148,163,184,.55);
    background: rgba(255,255,255,.7);
  }}

  body.dark-mode .ai-col-count {{
    background: rgba(2,6,23,.7);
    border-color: rgba(51,65,85,.9);
  }}

  .ai-dropzone {{
    display:flex;
    flex-direction:column;
    gap:10px;
    padding: 6px;
    min-height: 140px;
    border-radius: 12px;
  }}

  .ai-dropzone.ai-drop-hover {{
    outline: 2px dashed rgba(91,33,255,.55);
    outline-offset: 2px;
  }}

  .ai-lane-empty {{
    padding: 10px;
    border-radius: 12px;
    border: 1px dashed rgba(148,163,184,.55);
    text-align:center;
  }}

  body.dark-mode .ai-lane-empty {{
    border-color: rgba(51,65,85,.9);
  }}

  .ai-swimlane {{
    border: 1px solid rgba(148,163,184,.25);
    border-radius: 12px;
    padding: 10px;
    background: rgba(255,255,255,.35);
  }}

  body.dark-mode .ai-swimlane {{
    background: rgba(2,6,23,.35);
    border-color: rgba(51,65,85,.55);
  }}

  .ai-swimlane-title {{
    font-weight: 900;
    font-size: .88rem;
    margin-bottom: 10px;
  }}

  .ai-swimlane-cards {{
    display:flex;
    flex-direction:column;
    gap:10px;
  }}

  .ai-card {{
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
    animation: aiCardIn 240ms ease-out both;
    overflow: hidden; /* prevent badge/link spill */
  }}

  .ai-card-x {{
    position:absolute;
    top:10px;
    right:10px;
    width:26px;
    height:26px;
    border-radius:999px;
    display:flex;
    align-items:center;
    justify-content:center;
    text-decoration:none;
    font-size:18px;
    line-height:1;
    border: 1px solid rgba(148,163,184,.6);
    background: rgba(255,255,255,.85);
    color: #111827;
    cursor:pointer;
    z-index: 2;
  }}
  .ai-card-x:hover {{
    border-color: rgba(239,68,68,.6);
    box-shadow: 0 10px 22px rgba(15,23,42,.10);
    transform: translateY(-1px);
  }}
  body.dark-mode .ai-card-x {{
    background: rgba(2,6,23,.75);
    border-color: rgba(51,65,85,.9);
    color:#e5e7eb;
  }}

  .ai-card-edit {{
    position:absolute;
    top:10px;
    right:44px;
    width:26px;
    height:26px;
    border-radius:999px;
    display:flex;
    align-items:center;
    justify-content:center;
    text-decoration:none;
    font-size:14px;
    line-height:1;
    border: 1px solid rgba(148,163,184,.6);
    background: rgba(255,255,255,.85);
    color: #111827;
    z-index: 2;
  }}
  .ai-card-edit:hover {{
    border-color: rgba(79,70,229,.45);
    box-shadow: 0 10px 22px rgba(15,23,42,.10);
    transform: translateY(-1px);
  }}
  body.dark-mode .ai-card-edit {{
    background: rgba(2,6,23,.75);
    border-color: rgba(51,65,85,.9);
    color:#e5e7eb;
  }}

  @keyframes aiCardIn {{
    from {{ opacity: 0; transform: translateY(6px); }}
    to   {{ opacity: 1; transform: translateY(0); }}
  }}

  body.dark-mode .ai-card {{
    background: rgba(2,6,23,.88);
    border-color: rgba(51,65,85,.85);
  }}

  .ai-card:hover {{
    transform: translateY(-3px);
    box-shadow: 0 14px 34px rgba(15,23,42,.12);
    border-color: rgba(79, 70, 229, 0.45);
  }}

  .ai-card:focus {{
    outline: none;
    box-shadow: 0 0 0 3px rgba(91, 33, 255, 0.22), 0 14px 34px rgba(15,23,42,.12);
    border-color: rgba(91, 33, 255, 0.45);
  }}

  .ai-card.ai-dragging {{
    opacity: .55;
    transform: scale(.99);
  }}


  .ai-card.ai-touch-dragging {{
    opacity: .55;
    transform: scale(.99);
  }}

  .ai-touch-ghost {{
    position: fixed;
    left: 0;
    top: 0;
    z-index: 9999;
    pointer-events: none;
    margin: 0 !important;
    transform: translate3d(0,0,0);
  }}

  .ai-dropzone.ai-touch-hover {{
    outline: 2px dashed rgba(91,33,255,.55);
    outline-offset: 2px;
  }}
  /* KEEP badges/link INSIDE card */
  .ai-card-top {{
    display:flex;
    align-items:flex-start;
    justify-content:space-between;
    gap:10px;
  }}

  .ai-card-title {{
    font-weight: 900;
    font-size: 1rem;
    line-height: 1.2;
    padding-right: 56px; /* room for edit + delete */
    flex: 1 1 auto;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }}

  .ai-card-meta {{ margin-top: 6px; }}

  .ai-card-badges {{
    display:flex;
    gap:8px;
    flex-wrap:wrap;
    justify-content:flex-end;
    flex: 0 0 auto;
    max-width: 60%;
  }}

  .ai-badge {{
    font-size: .75rem;
    padding: 2px 10px;
    border-radius: 999px;
    border: 1px solid rgba(148,163,184,.55);
    background: rgba(255,255,255,.7);
    white-space: nowrap;
  }}

  body.dark-mode .ai-badge {{
    background: rgba(2,6,23,.7);
    border-color: rgba(51,65,85,.9);
  }}

  .ai-badge-warn {{
    border-color: rgba(245,158,11,.55);
  }}

  .ai-badge-link {{
    text-decoration:none;
    font-weight: 800;
  }}
  .ai-badge-link:hover {{
    text-decoration: underline;
  }}

  .ai-task-preview {{
    margin-top: 8px;
    padding-top: 8px;
    border-top: 1px dashed rgba(148,163,184,.45);
  }}
  body.dark-mode .ai-task-preview {{
    border-top-color: rgba(51,65,85,.75);
  }}
  .ai-task-list {{
    margin: 6px 0 0;
    padding-left: 18px;
  }}
  .ai-task-list li {{
    margin: 2px 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }}

  @media (prefers-reduced-motion: reduce) {{
    .ai-card, .ai-col {{
      transition: none !important;
      animation: none !important;
    }}
  }}
</style>

<div class="action-items-page">
  <div class="page-container">
    <section class="page-section">
      <h1>Action Items</h1>
      <p class="subtitle"></p>

      <div class="ai-toolbar">
        <form class="ai-filters" method="get" action="{escape(url_for('action_items.action_items_kanban'))}">
          <select name="epic">{program_filter_options_html}</select>
          <input name="q" placeholder="Search action items…" value="{q_html}" />
          <button class="btn btn-small" type="submit">Apply</button>
          <a class="btn btn-small" href="{escape(url_for('action_items.action_items_kanban'))}">Reset</a>
        </form>

        <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
          {new_btn}
          <a class="btn" href="{escape(url_for('action_items.action_items_list'))}">Table view</a>
          <a class="btn" href="/tasks">Tasks</a>
          <a class="btn" href="/programs">Programs</a>
        </div>
      </div>

      <div class="ai-board" id="ai-board">
        {columns_html}
      </div>

      <div class="muted" style="margin-top:10px; font-size:.9rem;">
        DoD rule: an Action Item becomes <strong>Done</strong> only when <strong>all its tasks are Done</strong>.
      </div>
    </section>
  </div>
</div>

<script>
(function() {{
  const canManage = {str(can_manage).lower()};
  if (!canManage) return;

  const csrfToken = "{escape(csrf_token)}";

  async function moveAction(actionId, newStatus) {{
    const url = `{url_for("action_items.action_items_move", action_id="__ID__")}`.replace("__ID__", encodeURIComponent(actionId));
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
    const card = e.target.closest(".ai-story-card");
    if (!card) return;

    if (e.target && (e.target.closest && (e.target.closest(".ai-card-x") || e.target.closest(".ai-card-edit") || e.target.closest(".ai-badge-link")))) {{
      e.preventDefault();
      return;
    }}

    card.classList.add("ai-dragging");
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", card.getAttribute("data-story-id") || "");
  }}

  function onDragEnd(e) {{
    const card = e.target.closest(".ai-story-card");
    if (card) card.classList.remove("ai-dragging");
    document.querySelectorAll(".ai-drop-hover").forEach(el => el.classList.remove("ai-drop-hover"));
  }}

  function onDragOver(e) {{
    const zone = e.target.closest(".ai-dropzone");
    if (!zone) return;
    e.preventDefault();
    zone.classList.add("ai-drop-hover");
  }}

  function onDragLeave(e) {{
    const zone = e.target.closest(".ai-dropzone");
    if (!zone) return;
    zone.classList.remove("ai-drop-hover");
  }}

  async function onDrop(e) {{
    const zone = e.target.closest(".ai-dropzone");
    if (!zone) return;
    e.preventDefault();
    zone.classList.remove("ai-drop-hover");

    const newStatus = zone.getAttribute("data-drop-status");
    const actionId = e.dataTransfer.getData("text/plain");
    if (!actionId || !newStatus) return;

    const ok = await moveAction(actionId, newStatus);
    if (!ok) return;

    window.location.reload();
  }}


  // -----------------------------
  // Mobile drag & drop (touch/pointer)
  // iOS Safari does not reliably support HTML5 drag/drop.
  // Adds pointer-based dragging that mirrors desktop behavior.
  // -----------------------------
  const _aiIsCoarse = (() => {{
    try {{ return window.matchMedia && window.matchMedia("(pointer: coarse)").matches; }} catch (e) {{ return false; }}
  }})();
  const _aiSupportsPointer = typeof window.PointerEvent !== "undefined";
  const _aiEnableTouchDnD = (_aiSupportsPointer && _aiIsCoarse) || ("ontouchstart" in window);

  let _aiTouch = {{
    active: false,
    started: false,
    pointerId: null,
    storyId: "",
    startX: 0,
    startY: 0,
    lastX: 0,
    lastY: 0,
    ghost: null,
    sourceCard: null,
    longPressTimer: null,
    suppressClickOnce: false,
    hoveredZone: null
  }};

  function _aiIsInteractiveTarget(el) {{
    if (!el || !el.closest) return false;
    return !!(
      el.closest(".ai-card-x") ||
      el.closest(".ai-card-edit") ||
      el.closest(".ai-badge-link") ||
      el.closest("a") ||
      el.closest("button") ||
      el.closest("input") ||
      el.closest("select") ||
      el.closest("textarea")
    );
  }}

  function _aiClearTouchHover() {{
    document.querySelectorAll(".ai-dropzone.ai-touch-hover").forEach(z => z.classList.remove("ai-touch-hover"));
    _aiTouch.hoveredZone = null;
  }}

  function _aiSetTouchHover(zone) {{
    _aiClearTouchHover();
    if (zone) {{
      zone.classList.add("ai-touch-hover");
      _aiTouch.hoveredZone = zone;
    }}
  }}

  function _aiMakeGhost(card) {{
    const rect = card.getBoundingClientRect();
    const ghost = card.cloneNode(true);
    ghost.classList.add("ai-touch-ghost");
    ghost.style.width = rect.width + "px";
    ghost.style.height = rect.height + "px";
    ghost.style.transform = `translate3d(${{rect.left}}px, ${{rect.top}}px, 0)`;
    ghost.style.opacity = "0.95";
    ghost.style.boxShadow = "0 14px 34px rgba(15,23,42,.12)";
    document.body.appendChild(ghost);
    return ghost;
  }}

  function _aiMoveGhost(x, y) {{
    if (!_aiTouch.ghost) return;
    const g = _aiTouch.ghost;
    const r = g.getBoundingClientRect();
    const gx = x - r.width / 2;
    const gy = y - r.height / 2;
    g.style.transform = `translate3d(${{gx}}px, ${{gy}}px, 0)`;
  }}

  function _aiAutoScroll(x, y) {{
    const board = document.getElementById("ai-board");
    if (board) {{
      const r = board.getBoundingClientRect();
      const edge = 40;
      if (x < r.left + edge) board.scrollLeft -= 18;
      if (x > r.right - edge) board.scrollLeft += 18;
    }}
    const vEdge = 60;
    if (y < vEdge) window.scrollBy(0, -16);
    if (y > window.innerHeight - vEdge) window.scrollBy(0, 16);
  }}

  function _aiPickZone(clientX, clientY) {{
    const el = document.elementFromPoint(clientX, clientY);
    if (!el) return null;
    return el.closest ? el.closest(".ai-dropzone") : null;
  }}

  function _aiTouchCleanup() {{
    if (_aiTouch.longPressTimer) {{
      clearTimeout(_aiTouch.longPressTimer);
      _aiTouch.longPressTimer = null;
    }}
    if (_aiTouch.sourceCard) {{
      _aiTouch.sourceCard.classList.remove("ai-touch-dragging");
    }}
    if (_aiTouch.ghost && _aiTouch.ghost.parentNode) {{
      _aiTouch.ghost.parentNode.removeChild(_aiTouch.ghost);
    }}
    _aiTouch.active = false;
    _aiTouch.started = false;
    _aiTouch.pointerId = null;
    _aiTouch.storyId = "";
    _aiTouch.ghost = null;
    _aiTouch.sourceCard = null;
    _aiClearTouchHover();
    document.body.style.removeProperty("overflow");
    document.body.style.removeProperty("touch-action");
    document.body.style.removeProperty("overscroll-behavior");
  }}

  function _aiTouchStartDrag() {{
    if (_aiTouch.started) return;
    const card = _aiTouch.sourceCard;
    if (!card) return;
    _aiTouch.started = true;
    _aiTouch.suppressClickOnce = true;

    card.classList.add("ai-touch-dragging");
    _aiTouch.ghost = _aiMakeGhost(card);

    document.body.style.overflow = "hidden";
    document.body.style.touchAction = "none";
    document.body.style.overscrollBehavior = "none";
  }}

  async function _aiFinishDrop() {{
    const zone = _aiTouch.hoveredZone;
    const newStatus = zone ? (zone.getAttribute("data-drop-status") || "") : "";
    const actionId = _aiTouch.storyId;
    if (!actionId || !newStatus) return;

    const ok = await moveAction(actionId, newStatus);
    if (!ok) return;
    window.location.reload();
  }}

  function _aiOnPointerDown(e) {{
    if (!_aiEnableTouchDnD) return;
    if (!e) return;
    if (e.pointerType && e.pointerType !== "touch" && e.pointerType !== "pen") return;

    const card = e.target && e.target.closest ? e.target.closest(".ai-story-card") : null;
    if (!card) return;
    if (_aiIsInteractiveTarget(e.target)) return;

    const storyId = card.getAttribute("data-story-id") || "";
    if (!storyId) return;

    _aiTouch.active = true;
    _aiTouch.started = false;
    _aiTouch.pointerId = e.pointerId;
    _aiTouch.storyId = storyId;
    _aiTouch.sourceCard = card;
    _aiTouch.startX = e.clientX;
    _aiTouch.startY = e.clientY;
    _aiTouch.lastX = e.clientX;
    _aiTouch.lastY = e.clientY;

    _aiTouch.longPressTimer = setTimeout(() => {{
      if (_aiTouch.active) _aiTouchStartDrag();
    }}, 180);

    try {{ card.setPointerCapture(e.pointerId); }} catch (err) {{}}

    e.preventDefault();
  }}

  function _aiOnPointerMove(e) {{
    if (!_aiEnableTouchDnD) return;
    if (!_aiTouch.active) return;
    if (_aiTouch.pointerId !== null && e.pointerId !== _aiTouch.pointerId) return;

    _aiTouch.lastX = e.clientX;
    _aiTouch.lastY = e.clientY;

    const dx = Math.abs(e.clientX - _aiTouch.startX);
    const dy = Math.abs(e.clientY - _aiTouch.startY);

    if (!_aiTouch.started) {{
      if (dx > 8 || dy > 8) {{
        _aiTouchStartDrag();
      }} else {{
        return;
      }}
    }}

    _aiMoveGhost(e.clientX, e.clientY);
    _aiAutoScroll(e.clientX, e.clientY);

    const zone = _aiPickZone(e.clientX, e.clientY);
    _aiSetTouchHover(zone);

    e.preventDefault();
  }}

  async function _aiOnPointerUp(e) {{
    if (!_aiEnableTouchDnD) return;
    if (!_aiTouch.active) return;
    if (_aiTouch.pointerId !== null && e.pointerId !== _aiTouch.pointerId) return;

    if (_aiTouch.longPressTimer) {{
      clearTimeout(_aiTouch.longPressTimer);
      _aiTouch.longPressTimer = null;
    }}

    if (_aiTouch.started) {{
      await _aiFinishDrop();
      _aiTouchCleanup();
      e.preventDefault();
      return;
    }}

    _aiTouchCleanup();
  }}

  function _aiOnPointerCancel() {{
    if (!_aiEnableTouchDnD) return;
    if (!_aiTouch.active) return;
    _aiTouchCleanup();
  }}

  // swallow the "click" that fires after touch dragging (prevents accidental navigation)
  document.addEventListener("click", function(ev) {{
    if (!_aiTouch || !_aiTouch.suppressClickOnce) return;
    _aiTouch.suppressClickOnce = false;
    ev.preventDefault();
    ev.stopPropagation();
  }}, true);

  document.addEventListener("pointerdown", _aiOnPointerDown, {{ passive: false }});
  document.addEventListener("pointermove", _aiOnPointerMove, {{ passive: false }});
  document.addEventListener("pointerup", _aiOnPointerUp, {{ passive: false }});
  document.addEventListener("pointercancel", _aiOnPointerCancel, {{ passive: false }});

  document.addEventListener("dragstart", onDragStart);
  document.addEventListener("dragend", onDragEnd);
  document.addEventListener("dragover", onDragOver);
  document.addEventListener("dragleave", onDragLeave);
  document.addEventListener("drop", onDrop);
}})();
</script>
"""
    html = wrap_page(title="Action Items", active="action_items", body_html=body_html)

    return _apply_i18n(html)

@action_items_bp.route("/<action_id>/move", methods=["POST"])
@login_required
def action_items_move(action_id: str):
    if not _can_manage():
        return _json_err("Forbidden", 403)

    try:
        _require_csrf_or_400(as_json=True)
    except ValueError as e:
        return _json_err(str(e), 400)

    try:
        payload = request.get_json(silent=True) or {}
    except Exception:
        payload = {}

    new_status = _action_status_norm(_norm(payload.get("status")))

    valid = {k for k, _ in ACTION_KANBAN}
    if new_status not in valid:
        return _json_err("Invalid status", 400)

    actions = _load_json_list(STORIES_FILE)
    tasks = _load_json_list(TASKS_FILE)

    s = _find(actions, action_id)
    if not s:
        return _json_err("Action item not found", 404)

    computed = _rollup_action_status_from_tasks(tasks, action_id)
    done_cnt, total_cnt, _ = _calc_action_task_progress(tasks, action_id)

    if new_status == "done" and computed != "done":
        return _json_err(
            f"Cannot mark Done: tasks are {done_cnt}/{total_cnt} done.",
            409,
        )

    s["status"] = new_status
    s["updated_at"] = _now_z()
    _save_json_list(STORIES_FILE, actions)

    return _json_ok({"ok": True})


@action_items_bp.route("/list", strict_slashes=False)
@login_required
def action_items_list() -> str:
    actions = _load_json_list(STORIES_FILE)
    programs = _load_json_list(EPICS_FILE)
    tasks = _load_json_list(TASKS_FILE)

    program_filter = _norm(request.args.get("epic"))
    q = _norm(request.args.get("q")).lower()

    status_raw = _norm(request.args.get("status"))
    status = _action_status_norm(status_raw) if status_raw else ""

    program_title_by_id = {_norm(e.get("id")): _norm(e.get("title")) for e in programs}

    filtered: List[Dict[str, Any]] = []
    for s in actions:
        sid = _norm(s.get("id"))
        if not sid:
            continue

        s_status = _action_status_norm(_norm(s.get("status")))

        if program_filter and _norm(s.get("epic_id")) != program_filter:
            continue
        if status_raw and s_status != status:
            continue

        if q:
            hay = " ".join(
                [
                    _norm(s.get("title")),
                    _norm(s.get("description")),
                    _norm(s.get("department")),
                    _norm(s.get("owner")),
                    s_status,
                    program_title_by_id.get(_norm(s.get("epic_id")), ""),
                ]
            ).lower()
            if q not in hay:
                continue

        done_cnt, total_cnt, any_blocked = _calc_action_task_progress(tasks, sid)
        filtered.append({**s, "status": s_status, "_prog": f"{done_cnt}/{total_cnt}", "_blk": any_blocked})

    def sort_key(s: Dict[str, Any]):
        order = {"active": 0, "backlog": 1, "blocked": 2, "done": 3}
        prog_t = program_title_by_id.get(_norm(s.get("epic_id")), "—").lower()
        return (order.get(_norm(s.get("status")), 9), prog_t, _norm(s.get("title")).lower())

    filtered.sort(key=sort_key)

    can_manage = _can_manage()
    csrf_token = generate_csrf() if can_manage else ""

    rows_html_parts: List[str] = []
    for s in filtered:
        sid = _norm(s.get("id"))
        title = _norm(s.get("title"))
        dept = _norm(s.get("department"))
        owner = _norm(s.get("owner"))
        st = _norm(s.get("status")) or "backlog"
        epic_id = _norm(s.get("epic_id"))
        program_title = program_title_by_id.get(epic_id, "—")
        prog = _norm(s.get("_prog")) or "0/0"

        actions_html = f'<a href="{escape(url_for("action_items.action_items_view", action_id=sid))}">View</a>'
        if can_manage:
            actions_html += f' · <a href="{escape(url_for("action_items.action_items_edit", action_id=sid))}">Edit</a>'
            del_url = url_for("action_items.action_items_delete", action_id=sid)
            next_url = url_for(
                "action_items.action_items_list",
                epic=program_filter or None,
                status=status_raw or None,
                q=_norm(request.args.get("q")) or None,
            )
            actions_html += f"""
              · <form method="post" action="{escape(del_url)}" style="display:inline; margin:0;"
                      onsubmit="return confirm('Delete this action item?');">
                  <input type="hidden" name="csrf_token" value="{escape(csrf_token)}" />
                  <input type="hidden" name="next" value="{escape(next_url)}" />
                  <button type="submit" class="linklike">Delete</button>
                </form>
            """

        rows_html_parts.append(
            f"""
            <tr>
              <td><strong>{escape(title)}</strong></td>
              <td>{escape(program_title)}</td>
              <td>{escape(dept) if dept else "—"}</td>
              <td>{escape(owner) if owner else "—"}</td>
              <td><span class="ai-pill">{escape(st)}</span></td>
              <td><span class="ai-pill">Tasks {escape(prog)}</span></td>
              <td class="ai-actions-cell">{actions_html}</td>
            </tr>
            """
        )

    table_rows_html = (
        "\n".join(rows_html_parts)
        if rows_html_parts
        else """
        <tr><td colspan="7" class="ai-empty-row muted" style="text-align:center; padding:14px;">No action items found.</td></tr>
        """
    )

    program_options = ['<option value="">All programs</option>']
    for e in sorted(programs, key=lambda x: _norm(x.get("title")).lower()):
        eid = _norm(e.get("id"))
        title = _norm(e.get("title"))
        sel = " selected" if program_filter and program_filter == eid else ""
        program_options.append(f'<option value="{escape(eid)}"{sel}>{escape(title)}</option>')
    program_options_html = "\n".join(program_options)

    status_options = ['<option value="">All</option>']
    for key, label in ACTION_KANBAN:
        sel = " selected" if status_raw and status == key else ""
        status_options.append(f'<option value="{key}"{sel}>{escape(label)}</option>')
    status_options_html = "\n".join(status_options)

    q_html = escape(_norm(request.args.get("q")))

    new_btn = ""
    if can_manage:
        new_btn = f'<a class="btn btn-primary" href="{escape(url_for("action_items.action_items_new"))}">New Action Item</a>'

    body_html = f"""
<style>
  .action-items-page .muted {{ color: var(--color-text-muted, #6b7280); }}
  body.dark-mode .action-items-page .muted {{ color: #9ca3af; }}

  .action-items-page .page-container {{ padding-top: 20px; }}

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

  .linklike {{
    background: none;
    border: none;
    padding: 0;
    margin: 0;
    color: inherit;
    text-decoration: underline;
    cursor: pointer;
    font: inherit;
  }}
</style>

<div class="action-items-page">
  <div class="page-container">
    <section class="page-section">
      <h1>Action Items</h1>
      <p class="subtitle">Table view. Use Kanban for workflow.</p>

      <div class="ai-toolbar">
        <form class="ai-filters" method="get" action="{escape(url_for('action_items.action_items_list'))}">
          <select name="epic">{program_options_html}</select>
          <select name="status">{status_options_html}</select>
          <input name="q" placeholder="Search action items…" value="{q_html}" />
          <button class="btn btn-small" type="submit">Apply</button>
          <a class="btn btn-small" href="{escape(url_for('action_items.action_items_list'))}">Reset</a>
        </form>

        <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
          {new_btn}
          <a class="btn" href="{escape(url_for('action_items.action_items_kanban'))}">Kanban view</a>
          <a class="btn" href="/tasks">Tasks</a>
          <a class="btn" href="/programs">Programs</a>
        </div>
      </div>

      <div class="entries-table-wrapper">
        <table class="ai-table">
          <thead>
            <tr>
              <th>Action Item</th>
              <th>Program</th>
              <th>Department</th>
              <th>Owner</th>
              <th>Status</th>
              <th>Progress</th>
              <th class="ai-actions-cell">Actions</th>
            </tr>
          </thead>
          <tbody>
            {table_rows_html}
          </tbody>
        </table>
      </div>
    </section>
  </div>
</div>
"""
    html = wrap_page(title="Action Items (Table)", active="action_items", body_html=body_html)

    return _apply_i18n(html)

@action_items_bp.route("/new", methods=["GET", "POST"])
@login_required
def action_items_new() -> str:
    if not _can_manage():
        abort(403)

    programs = _load_json_list(EPICS_FILE)
    actions = _load_json_list(STORIES_FILE)

    program_prefill = _norm(request.args.get("epic"))

    csrf_token = generate_csrf()

    if request.method == "POST":
        _require_csrf_or_400(as_json=False)

        epic_id = _norm(request.form.get("epic_id"))
        title = _norm(request.form.get("title"))
        description = _norm(request.form.get("description"))
        department = _norm(request.form.get("department"))
        owner = _norm(request.form.get("owner"))
        status = _action_status_norm(_norm(request.form.get("status")) or "backlog")

        if title and epic_id:
            actions.append(
                {
                    "id": _new_id("story"),
                    "epic_id": epic_id,
                    "title": title,
                    "description": description,
                    "department": department,
                    "owner": owner,
                    "status": status,
                    "created_at": _now_z(),
                    "updated_at": _now_z(),
                }
            )
            _save_json_list(STORIES_FILE, actions)
            flash("Action item created ✅", "success")
            return redirect(url_for("action_items.action_items_kanban", epic=epic_id))

        flash("Please provide Title and Program.", "error")
        return redirect(url_for("action_items.action_items_new", epic=program_prefill or None))

    program_options = ['<option value="">Select program…</option>']
    for e in sorted(programs, key=lambda x: _norm(x.get("title")).lower()):
        eid = _norm(e.get("id"))
        title = _norm(e.get("title"))
        sel = " selected" if program_prefill and program_prefill == eid else ""
        program_options.append(f'<option value="{escape(eid)}"{sel}>{escape(title)}</option>')
    program_options_html = "\n".join(program_options)

    status_options = []
    for k, label in ACTION_KANBAN:
        sel = " selected" if k == "backlog" else ""
        status_options.append(f'<option value="{k}"{sel}>{escape(label)}</option>')
    status_options_html = "\n".join(status_options)

    body_html = f"""
<div class="page-container">
  <section class="page-section">
    <h1>New Action Item</h1>
    <p class="subtitle">Create an action item under a program.</p>

    <form method="post" class="form-card">
      <input type="hidden" name="csrf_token" value="{escape(csrf_token)}" />
      <div class="form-row">
        <label for="epic_id">Program</label>
        <select id="epic_id" name="epic_id" required>
          {program_options_html}
        </select>
      </div>

      <div class="form-row">
        <label for="title">Title</label>
        <input id="title" name="title" required />
      </div>

      <div class="form-row">
        <label for="description">Description (optional)</label>
        <textarea id="description" name="description" rows="4" style="width:100%; resize:vertical;"></textarea>
      </div>

      <div class="form-row">
        <label for="department">Department (optional)</label>
        <input id="department" name="department" />
      </div>

      <div class="form-row">
        <label for="owner">Owner (optional)</label>
        <input id="owner" name="owner" />
      </div>

      <div class="form-row">
        <label for="status">Start Status</label>
        <select id="status" name="status">
          {status_options_html}
        </select>
      </div>

      <div class="form-actions">
        <button class="btn btn-primary" type="submit">Create</button>
        <a class="btn" href="{escape(url_for('action_items.action_items_kanban'))}">Cancel</a>
      </div>
    </form>
  </section>
</div>
"""
    html = wrap_page(title="New Action Item", active="action_items", body_html=body_html)

    return _apply_i18n(html)

@action_items_bp.route("/view/<action_id>", strict_slashes=False)
@login_required
def action_items_view(action_id: str) -> str:
    actions = _load_json_list(STORIES_FILE)
    programs = _load_json_list(EPICS_FILE)
    tasks = _load_json_list(TASKS_FILE)

    s = _find(actions, action_id)
    if not s:
        return redirect(url_for("action_items.action_items_kanban"))

    program_title = "—"
    epic_id = _norm(s.get("epic_id"))
    for e in programs:
        if _norm(e.get("id")) == epic_id:
            program_title = _norm(e.get("title")) or "—"
            break

    st = _action_status_norm(_norm(s.get("status")))
    done_cnt, total_cnt, any_blocked = _calc_action_task_progress(tasks, _norm(s.get("id")))
    prog = f"{done_cnt}/{total_cnt}"

    can_manage = _can_manage()
    edit_btn = (
        f'<a class="btn btn-primary" href="{escape(url_for("action_items.action_items_edit", action_id=action_id))}">Edit</a>'
        if can_manage
        else ""
    )

    body_html = f"""
<div class="page-container">
  <section class="page-section">
    <h1>Action Item</h1>
    <p class="subtitle">Read-only details.</p>

    <div class="page-card" style="padding:16px; border-radius:14px;">
      <div class="form-row"><strong>Title:</strong> {escape(_norm(s.get("title")))}</div>
      <div class="form-row"><strong>Program:</strong> {escape(program_title)}</div>
      <div class="form-row"><strong>Status:</strong> {escape(st)}</div>
      <div class="form-row"><strong>Progress:</strong> Tasks {escape(prog)} {"(blocked present)" if any_blocked else ""}</div>
      <div class="form-row"><strong>Department:</strong> {escape(_norm(s.get("department"))) or "—"}</div>
      <div class="form-row"><strong>Owner:</strong> {escape(_norm(s.get("owner"))) or "—"}</div>
      <div class="form-row"><strong>Description:</strong><br>{escape(_norm(s.get("description"))) or "—"}</div>
    </div>

    <div class="form-actions" style="margin-top:14px; display:flex; gap:8px; flex-wrap:wrap;">
      {edit_btn}
      <a class="btn" href="/tasks?epic={escape(epic_id)}&story={escape(_norm(action_id))}">Open Tasks (filtered)</a>
      <a class="btn" href="{escape(url_for('action_items.action_items_kanban', epic=epic_id))}">Back to Action Items</a>
      <a class="btn" href="/programs">Programs</a>
    </div>
  </section>
</div>
"""
    html = wrap_page(title="View Action Item", active="action_items", body_html=body_html)

    return _apply_i18n(html)

@action_items_bp.route("/edit/<action_id>", methods=["GET", "POST"])
@login_required
def action_items_edit(action_id: str) -> str:
    if not _can_manage():
        abort(403)

    actions = _load_json_list(STORIES_FILE)
    programs = _load_json_list(EPICS_FILE)
    tasks = _load_json_list(TASKS_FILE)

    s = _find(actions, action_id)
    if not s:
        return redirect(url_for("action_items.action_items_kanban"))

    csrf_token = generate_csrf()

    if request.method == "POST":
        _require_csrf_or_400(as_json=False)

        epic_id = _norm(request.form.get("epic_id"))
        s["epic_id"] = epic_id
        s["title"] = _norm(request.form.get("title"))
        s["description"] = _norm(request.form.get("description"))
        s["department"] = _norm(request.form.get("department"))
        s["owner"] = _norm(request.form.get("owner"))

        status = _action_status_norm(_norm(request.form.get("status")) or "backlog")
        computed = _rollup_action_status_from_tasks(tasks, action_id)
        if status == "done" and computed != "done":
            status = computed

        s["status"] = status
        s["updated_at"] = _now_z()
        _save_json_list(STORIES_FILE, actions)
        flash("Action item saved ✅", "success")
        return redirect(url_for("action_items.action_items_view", action_id=action_id))

    cur_epic = _norm(s.get("epic_id"))
    program_options: List[str] = ['<option value="">Select program…</option>']

    found_cur = False
    for e in sorted(programs, key=lambda x: _norm(x.get("title")).lower()):
        eid = _norm(e.get("id"))
        title = _norm(e.get("title"))
        sel = " selected" if cur_epic and cur_epic == eid else ""
        if sel:
            found_cur = True
        program_options.append(f'<option value="{escape(eid)}"{sel}>{escape(title)}</option>')

    if cur_epic and not found_cur:
        program_options.insert(
            1,
            f'<option value="{escape(cur_epic)}" selected>Current Program (missing): {escape(cur_epic)}</option>',
        )

    program_options_html = "\n".join(program_options)

    cur = _action_status_norm(_norm(s.get("status")) or "backlog")
    status_options = []
    for k, label in ACTION_KANBAN:
        sel = " selected" if k == cur else ""
        status_options.append(f'<option value="{k}"{sel}>{escape(label)}</option>')
    status_options_html = "\n".join(status_options)

    body_html = f"""
<div class="page-container">
  <section class="page-section">
    <h1>Edit Action Item</h1>
    <p class="subtitle">DoD enforced: cannot set Done unless all tasks are done.</p>

    <form method="post" class="form-card">
      <input type="hidden" name="csrf_token" value="{escape(csrf_token)}" />
      <div class="form-row">
        <label for="epic_id">Program</label>
        <select id="epic_id" name="epic_id" required>
          {program_options_html}
        </select>
      </div>

      <div class="form-row">
        <label for="title">Title</label>
        <input id="title" name="title" value="{escape(_norm(s.get("title")))}" required />
      </div>

      <div class="form-row">
        <label for="description">Description (optional)</label>
        <textarea id="description" name="description" rows="4" style="width:100%; resize:vertical;">{escape(_norm(s.get("description")))}</textarea>
      </div>

      <div class="form-row">
        <label for="department">Department (optional)</label>
        <input id="department" name="department" value="{escape(_norm(s.get("department")))}" />
      </div>

      <div class="form-row">
        <label for="owner">Owner (optional)</label>
        <input id="owner" name="owner" value="{escape(_norm(s.get("owner")))}" />
      </div>

      <div class="form-row">
        <label for="status">Status</label>
        <select id="status" name="status">
          {status_options_html}
        </select>
      </div>

      <div class="form-actions">
        <button class="btn btn-primary" type="submit">Save</button>
        <a class="btn" href="{escape(url_for('action_items.action_items_view', action_id=action_id))}">Cancel</a>
      </div>
    </form>
  </section>
</div>
"""
    html = wrap_page(title="Edit Action Item", active="action_items", body_html=body_html)

    return _apply_i18n(html)

@action_items_bp.route("/delete/<action_id>", methods=["POST"])
@login_required
def action_items_delete(action_id: str):
    if not _can_manage():
        abort(403)

    _require_csrf_or_400(as_json=False)

    actions = [s for s in _load_json_list(STORIES_FILE) if _norm(s.get("id")) != _norm(action_id)]
    _save_json_list(STORIES_FILE, actions)
    flash("Action item deleted ✅", "success")

    nxt = _safe_next(_norm(request.form.get("next")) or _norm(request.args.get("next")))
    if nxt:
        return redirect(nxt)

    return redirect(url_for("action_items.action_items_kanban"))
