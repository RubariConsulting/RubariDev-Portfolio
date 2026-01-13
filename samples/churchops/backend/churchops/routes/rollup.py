# backend/churchops/routes/rollup.py

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

# ------------------------------------------------------------
# Data files (JSON list-of-dicts)
# ------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]
TASKS_FILE = BASE_DIR / "tasks_data.json"
STORIES_FILE = BASE_DIR / "stories_data.json"
EPICS_FILE = BASE_DIR / "epics_data.json"


# ------------------------------------------------------------
# Helpers
# ------------------------------------------------------------

def _norm(v: Any) -> str:
    return (str(v) if v is not None else "").strip()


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
    try:
        with path.open("w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
    except Exception:
        # keep app running even if write fails
        pass


def _now_z() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


# ------------------------------------------------------------
# Status normalization (match your UI semantics)
# ------------------------------------------------------------

def task_status_norm(v: str) -> str:
    s = (v or "").strip().lower()
    if s in {"backlog", "todo", "in_progress", "blocked", "done"}:
        return s
    if s in {"open"}:
        return "todo"
    if s in {"in progress", "inprogress"}:
        return "in_progress"
    return "todo"


def story_status_norm(v: str) -> str:
    s = (v or "").strip().lower()
    if s in {"backlog", "active", "blocked", "done"}:
        return s
    if s in {"open"}:
        return "backlog"
    if s in {"in_progress", "in progress"}:
        return "active"
    if s in {"archived"}:
        return "backlog"
    return "backlog"


def epic_status_norm(v: str) -> str:
    # Keep epics flexible; normalize to a small set
    s = (v or "").strip().lower()
    if s in {"backlog", "active", "blocked", "done"}:
        return s
    if s in {"open"}:
        return "backlog"
    if s in {"in_progress", "in progress"}:
        return "active"
    return "backlog"


# ------------------------------------------------------------
# Rollup logic
# ------------------------------------------------------------

def _calc_story_from_tasks(tasks: List[Dict[str, Any]], story_id: str) -> Tuple[int, int, bool, str]:
    """
    Returns: (done_count, total_count, any_blocked, computed_story_status)
    DoD rules:
      - total == 0            -> backlog
      - done == total         -> done
      - any blocked           -> blocked
      - else                  -> active
    """
    total = 0
    done = 0
    any_blocked = False

    for t in tasks:
        if _norm(t.get("story_id")) != story_id:
            continue
        total += 1
        st = task_status_norm(_norm(t.get("status")))
        if st == "done":
            done += 1
        if st == "blocked":
            any_blocked = True

    if total == 0:
        computed = "backlog"
    elif done == total:
        computed = "done"
    elif any_blocked:
        computed = "blocked"
    else:
        computed = "active"

    return done, total, any_blocked, computed


def _calc_epic_from_stories(stories: List[Dict[str, Any]], epic_id: str) -> Tuple[int, int, bool, str]:
    """
    Returns: (done_count, total_count, any_blocked, computed_epic_status)
    Rule of thumb:
      - no stories            -> backlog
      - all stories done      -> done
      - any story blocked     -> blocked
      - else if any active    -> active
      - else                  -> backlog
    """
    total = 0
    done = 0
    any_blocked = False
    any_active = False

    for s in stories:
        if _norm(s.get("epic_id")) != epic_id:
            continue
        total += 1
        st = story_status_norm(_norm(s.get("status")))
        if st == "done":
            done += 1
        if st == "blocked":
            any_blocked = True
        if st == "active":
            any_active = True

    if total == 0:
        computed = "backlog"
    elif done == total:
        computed = "done"
    elif any_blocked:
        computed = "blocked"
    elif any_active:
        computed = "active"
    else:
        computed = "backlog"

    return done, total, any_blocked, computed


# ------------------------------------------------------------
# Public API (backward compatible)
# ------------------------------------------------------------

def recalc_rollups(
    tasks: List[Dict[str, Any]] | None = None,
    stories: List[Dict[str, Any]] | None = None,
    epics: List[Dict[str, Any]] | None = None,
) -> Tuple[bool, bool]:
    """
    Backward-compatible:
      - old code can call recalc_rollups() with no args
      - new/other code can call recalc_rollups(tasks, stories, epics)

    Returns (stories_changed, epics_changed)
    and persists JSON if the caller did not supply lists.
    """
    supplied = (tasks is not None) or (stories is not None) or (epics is not None)

    if tasks is None:
        tasks = _load_json_list(TASKS_FILE)
    if stories is None:
        stories = _load_json_list(STORIES_FILE)
    if epics is None:
        epics = _load_json_list(EPICS_FILE)

    # --- roll up stories from tasks ---
    stories_changed = False
    for s in stories:
        sid = _norm(s.get("id"))
        if not sid:
            continue

        _, _, _, computed = _calc_story_from_tasks(tasks, sid)
        current = story_status_norm(_norm(s.get("status")))

        if current != computed:
            s["status"] = computed
            s["updated_at"] = _now_z()
            stories_changed = True

        # keep progress fields handy (non-breaking extras)
        done_cnt, total_cnt, any_blocked, _ = _calc_story_from_tasks(tasks, sid)
        s["_tasks_done"] = done_cnt
        s["_tasks_total"] = total_cnt
        s["_tasks_blocked"] = bool(any_blocked)

    # --- roll up epics from stories ---
    epics_changed = False
    for e in epics:
        eid = _norm(e.get("id"))
        if not eid:
            continue

        done_cnt, total_cnt, any_blocked, computed = _calc_epic_from_stories(stories, eid)
        current = epic_status_norm(_norm(e.get("status")))

        if current != computed:
            e["status"] = computed
            e["updated_at"] = _now_z()
            epics_changed = True

        e["_stories_done"] = done_cnt
        e["_stories_total"] = total_cnt
        e["_stories_blocked"] = bool(any_blocked)

    # Persist if caller didn't supply their own lists (safe default)
    # Even if they did supply lists, persisting is still fine, but we avoid surprises.
    if not supplied:
        if stories_changed:
            _save_json_list(STORIES_FILE, stories)
        if epics_changed:
            _save_json_list(EPICS_FILE, epics)

    return stories_changed, epics_changed