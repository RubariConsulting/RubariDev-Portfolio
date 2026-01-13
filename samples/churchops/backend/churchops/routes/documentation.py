# backend/churchops/routes/documentation.py

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from flask import (
    Blueprint,
    abort,
    redirect,
    request,
    url_for,
    current_app,
    session,
    g,
    jsonify,
)
from flask_login import current_user, login_required
from flask_wtf.csrf import generate_csrf
from markupsafe import escape

# Optional Markdown rendering (safe)
try:
    import markdown2  # type: ignore
except Exception:  # pragma: no cover
    markdown2 = None  # type: ignore

_MD_RENDERER: Any = None

from churchops.layout import wrap_page

documentation_bp = Blueprint("documentation", __name__)

BASE_DIR = Path(__file__).resolve().parents[1]

# Legacy (global) fallback – keep, but tenant-first
LEGACY_DOCS_FILE = BASE_DIR / "docs_data.json"
LEGACY_SPACES_FILE = BASE_DIR / "docs_spaces.json"


# -----------------------------
# i18n (EN/FR) — lightweight, local to this module
# -----------------------------
_I18N = {
    "en": {
        "docs.h1": "Documentation",
        "docs.subtitle": "Church knowledge base (policies, SOPs, runbooks). Spaces are admin-managed and hierarchical.",
        "docs.new_doc": "+ New Doc",
        "docs.manage_spaces": "Manage Spaces",
        "docs.search_ph": "Search documentation…",
        "docs.filter_space_aria": "Filter by space",
        "docs.all_spaces": "All spaces",
        "docs.filter": "Filter",
        "docs.reset": "Reset",
        "docs.spaces_label": "Spaces",
        "docs.details_label": "Details",
        "docs.preview_label": "Preview",
        "docs.preview_hint": "Select a document on the left to see key details here.",
        "docs.docs_count_label": "docs",
        "docs.total": "total",
        "docs.updated_by_label": "By",
        "docs.open": "Open",
        "docs.on_this_page": "On this page",
        "docs.no_headings": "No headings found.",
        "docs.badge_inherited": "Inherited",
        "docs.badge_published": "Published",
        "docs.badge_draft": "Draft",
        "docs.new_sop": "+ SOP",
        "docs.new_runbook": "+ Runbook",
        "docs.new_policy": "+ Policy",
        "docs.none_yet": "No documentation pages yet.",
        "docs.untitled": "Untitled",
        "docs.updated": "Updated",
        "docs.space": "Space",
        "docs.visibility": "Visibility",
        "docs.visible_all": "Visible to all",
        "docs.dept_only": "Dept only",
        "docs.none": "none",
        "docs.edit": "Edit",
        "docs.delete": "Delete",
        "docs.back": "Back",
        "docs.back_to_docs": "Back to Docs",
        "docs.delete_confirm": "Delete this doc?",
        "docs.badge_all": "All",
        "docs.badge_dept": "Dept",
        "doc.h1_new": "New Documentation",
        "doc.subtitle_new": "Create a new doc page.",
        "doc.h1_edit": "Edit Documentation",
        "doc.title": "Title",
        "doc.space": "Space",
        "doc.visibility_mode": "Visibility",
        "doc.vis_inherit": "Inherit from space (default)",
        "doc.vis_all": "Visible to all",
        "doc.vis_depts": "Restricted to departments",
        "doc.allowed_depts": "Allowed departments (comma-separated; only used if restricted)",
        "doc.allowed_depts_ph": "e.g. finance, ushering, media",
        "doc.content": "Content",
        "doc.write": "Write",
        "doc.preview": "Preview",
        "doc.content_ph": "Use simple markdown (headings, bullets).",
        "doc.create": "Create",
        "doc.save": "Save",
        "doc.cancel": "Cancel",
        "spaces.h1": "Manage Spaces",
        "spaces.subtitle": "Spaces are hierarchical. Rules can be inherited by child spaces.",
        "spaces.new_space": "+ New Space",
        "spaces.edit": "Edit",
        "spaces.delete": "Delete",
        "spaces.delete_confirm": "Delete this space? (Docs will remain but may become orphaned)",
        "spaces.no_spaces": "No spaces yet.",
        "spaces.rule_label": "Rule",
        "spaces.rule_all": "All",
        "spaces.rule_dept": "Dept",
        "spaces.rule_inherit": "Inherit",
        "spaces.allowed_label": "Allowed",
        "space.h1_new": "New Space",
        "space.h1_edit": "Edit Space",
        "space.name": "Name",
        "space.slug": "Slug (URL key)",
        "space.slug_ph": "auto-generated if blank",
        "space.parent": "Parent (optional)",
        "space.parent_none": "(no parent)",
        "space.visibility_rule": "Visibility rule",
        "space.rule_all_default": "Visible to all (default)",
        "space.rule_inherit_parent": "Inherit from parent",
        "space.rule_restrict_depts": "Restricted to departments",
        "space.allowed_depts": "Allowed departments (comma-separated; only used if restricted)",
        "space.allowed_depts_ph": "e.g. finance, ushering, media",
        # Space labels by slug (display-only)
        "space.slug.church": "Church",
        "space.slug.leadership": "Leadership",
        "space.slug.departments": "Departments",
        "space.slug.runbooks": "Runbooks",
        "space.slug.programs": "Programs",
        "space.slug.media": "Media",
    },
    "fr": {
        "docs.h1": "Documentation",
        "docs.subtitle": "Base de connaissances de l’église (politiques, procédures, runbooks). Les espaces sont gérés par l’admin et hiérarchiques.",
        "docs.new_doc": "+ Nouveau doc",
        "docs.manage_spaces": "Gérer les espaces",
        "docs.search_ph": "Rechercher dans la documentation…",
        "docs.filter_space_aria": "Filtrer par espace",
        "docs.all_spaces": "Tous les espaces",
        "docs.filter": "Filtrer",
        "docs.reset": "Réinitialiser",
        "docs.spaces_label": "Espaces",
        "docs.details_label": "Détails",
        "docs.preview_label": "Aperçu",
        "docs.preview_hint": "Sélectionnez un document à gauche pour voir les détails ici.",
        "docs.docs_count_label": "docs",
        "docs.total": "total",
        "docs.updated_by_label": "Par",
        "docs.open": "Ouvrir",
        "docs.on_this_page": "Sur cette page",
        "docs.no_headings": "Aucun titre trouvé.",
        "docs.badge_inherited": "Hérité",
        "docs.badge_published": "Publié",
        "docs.badge_draft": "Brouillon",
        "docs.new_sop": "+ SOP",
        "docs.new_runbook": "+ Runbook",
        "docs.new_policy": "+ Politique",
        "docs.none_yet": "Aucune page de documentation pour le moment.",
        "docs.untitled": "Sans titre",
        "docs.updated": "Mis à jour",
        "docs.space": "Espace",
        "docs.visibility": "Visibilité",
        "docs.visible_all": "Visible pour tous",
        "docs.dept_only": "Départements seulement",
        "docs.none": "aucun",
        "docs.edit": "Modifier",
        "docs.delete": "Supprimer",
        "docs.back": "Retour",
        "docs.back_to_docs": "Retour aux docs",
        "docs.delete_confirm": "Supprimer ce document ?",
        "docs.badge_all": "Tous",
        "docs.badge_dept": "Dépt",
        "doc.h1_new": "Nouvelle documentation",
        "doc.subtitle_new": "Créer une nouvelle page.",
        "doc.h1_edit": "Modifier la documentation",
        "doc.title": "Titre",
        "doc.space": "Espace",
        "doc.visibility_mode": "Visibilité",
        "doc.vis_inherit": "Hériter de l’espace (par défaut)",
        "doc.vis_all": "Visible pour tous",
        "doc.vis_depts": "Restreint aux départements",
        "doc.allowed_depts": "Départements autorisés (séparés par des virgules ; utilisé seulement si restreint)",
        "doc.allowed_depts_ph": "ex. finance, accueil, média",
        "doc.content": "Contenu",
        "doc.write": "Écrire",
        "doc.preview": "Aperçu",
        "doc.content_ph": "Utilisez du markdown simple (titres, puces).",
        "doc.create": "Créer",
        "doc.save": "Enregistrer",
        "doc.cancel": "Annuler",
        "spaces.h1": "Gérer les espaces",
        "spaces.subtitle": "Les espaces sont hiérarchiques. Les règles peuvent être héritées par les espaces enfants.",
        "spaces.new_space": "+ Nouvel espace",
        "spaces.edit": "Modifier",
        "spaces.delete": "Supprimer",
        "spaces.delete_confirm": "Supprimer cet espace ? (Les docs resteront mais peuvent devenir orphelins)",
        "spaces.no_spaces": "Aucun espace pour le moment.",
        "spaces.rule_label": "Règle",
        "spaces.rule_all": "Tous",
        "spaces.rule_dept": "Dépt",
        "spaces.rule_inherit": "Hériter",
        "spaces.allowed_label": "Autorisé",
        "space.h1_new": "Nouvel espace",
        "space.h1_edit": "Modifier l’espace",
        "space.name": "Nom",
        "space.slug": "Slug (clé URL)",
        "space.slug_ph": "généré automatiquement si vide",
        "space.parent": "Parent (optionnel)",
        "space.parent_none": "(aucun parent)",
        "space.visibility_rule": "Règle de visibilité",
        "space.rule_all_default": "Visible pour tous (par défaut)",
        "space.rule_inherit_parent": "Hériter du parent",
        "space.rule_restrict_depts": "Restreint aux départements",
        "space.allowed_depts": "Départements autorisés (séparés par des virgules ; utilisé seulement si restreint)",
        "space.allowed_depts_ph": "ex. finance, accueil, média",
        # Space labels by slug (display-only)
        "space.slug.church": "Église",
        "space.slug.leadership": "Direction",
        "space.slug.departments": "Départements",
        "space.slug.runbooks": "Runbooks",
        "space.slug.programs": "Programmes",
        "space.slug.media": "Média",
    },
}

_DEFAULT_SPACE_NAME_BY_SLUG_EN = {
    "church": "Church",
    "leadership": "Leadership",
    "departments": "Departments",
    "runbooks": "Runbooks",
    "programs": "Programs",
    "media": "Media",
}

_LAST_ID_MS: int = 0
_LAST_ID_SEQ: int = 0


def _get_lang() -> str:
    try:
        v = (session.get("lang") or "en").strip().lower()
        return v if v in ("en", "fr") else "en"
    except Exception:
        return "en"


def _t(key: str, default: Optional[str] = None) -> str:
    lang = _get_lang()
    v = _I18N.get(lang, {}).get(key)
    if v:
        return v
    v = _I18N.get("en", {}).get(key)
    if v:
        return v
    return default if default is not None else key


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


TENANT_DOCS_FILE = "docs_data.json"
TENANT_SPACES_FILE = "docs_spaces.json"


def _docs_file() -> Path:
    # Tenant-first
    return _tenant_file(TENANT_DOCS_FILE)


def _spaces_file() -> Path:
    # Tenant-first
    return _tenant_file(TENANT_SPACES_FILE)


# -----------------------------
# CSRF: exempt mutating routes (to avoid silent POST drops in prod)
# -----------------------------
def _csrf_exempt(view_func):
    """
    ChurchOps uses Flask-WTF CSRFProtect globally in prod.
    These admin-only JSON-backed routes are safe behind login+role checks,
    and exemptions prevent silent save failures when CSRF/session config differs.
    """
    try:
        from churchops import csrf as csrf_protect  # type: ignore

        return csrf_protect.exempt(view_func)
    except Exception:
        return view_func


# -----------------------------
# Helpers
# -----------------------------
def _norm(v: Any) -> str:
    return (str(v) if v is not None else "").strip()


def _now_z() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def _new_id(prefix: str) -> str:
    """
    Uniqueness-safe ID generator.
    Prevents collisions when multiple IDs are created in the same millisecond.
    """
    global _LAST_ID_MS, _LAST_ID_SEQ
    ms = int(datetime.utcnow().timestamp() * 1000)
    if ms == _LAST_ID_MS:
        _LAST_ID_SEQ += 1
    else:
        _LAST_ID_MS = ms
        _LAST_ID_SEQ = 0
    return f"{prefix}_{ms}" if _LAST_ID_SEQ == 0 else f"{prefix}_{ms}_{_LAST_ID_SEQ}"


def _current_role() -> str:
    try:
        return (getattr(current_user, "role", "") or "").lower().strip()
    except Exception:
        return ""


def _current_department_raw() -> str:
    try:
        return _norm(getattr(current_user, "department", "") or "")
    except Exception:
        return ""


def _dept_key(s: Any) -> str:
    v = _norm(s).lower()
    if not v:
        return ""
    v = v.replace("&", " and ")
    v = re.sub(r"department\b", "", v).strip()
    v = re.sub(r"[^a-z0-9]+", "-", v)
    v = re.sub(r"-{2,}", "-", v).strip("-")
    return v


def _user_department_keys() -> Set[str]:
    raw = _current_department_raw()
    if not raw:
        return set()

    keys: Set[str] = set()
    k = _dept_key(raw)
    if k:
        keys.add(k)

    if k and "-" in k:
        keys.add(k.split("-")[0].strip())

    keys.add(_norm(raw).lower())

    toks = [t for t in re.split(r"[^a-z0-9]+", _norm(raw).lower()) if t]
    if toks:
        keys.add("-".join(toks))
        keys.add(toks[0])

    return {x for x in keys if x}


def _current_department() -> str:
    keys = _user_department_keys()
    for k in keys:
        if "-" in k or k.isalnum():
            return k
    return next(iter(keys), "")


def _can_manage() -> bool:
    return _current_role() in {"admin", "pastor"}


def _is_super_reader() -> bool:
    return _can_manage()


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


def _csrf_input() -> str:
    try:
        token = generate_csrf()
        return f'<input type="hidden" name="csrf_token" value="{escape(token)}" />'
    except Exception:
        return ""


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _save_json(path: Path, data: Any) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        try:
            current_app.logger.exception(f"Failed to save JSON file: {path}")
        except Exception:
            pass


def _load_json_list_tenant_first(tenant_path: Path, legacy_path: Path) -> List[Dict[str, Any]]:
    data = _load_json(tenant_path, None)
    if isinstance(data, list):
        return data
    if tenant_path.exists():
        return []
    legacy = _load_json(legacy_path, [])
    return legacy if isinstance(legacy, list) else []


def _save_json_list(path: Path, rows: List[Dict[str, Any]]) -> None:
    _save_json(path, rows)


def _find(rows: List[Dict[str, Any]], row_id: str) -> Optional[Dict[str, Any]]:
    rid = _norm(row_id)
    for r in rows:
        if _norm(r.get("id")) == rid:
            return r
    return None


def _slugify(s: str) -> str:
    s = _norm(s).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    return s or "space"


def _normalize_allowed_departments(values: Any) -> List[str]:
    if not isinstance(values, list):
        return []
    out: List[str] = []
    seen: Set[str] = set()
    for x in values:
        k = _dept_key(x)
        if not k:
            continue
        if k in seen:
            continue
        seen.add(k)
        out.append(k)
    return out


def _parse_allowed_departments_csv(csv_text: str) -> List[str]:
    parts = [p.strip() for p in _norm(csv_text).split(",") if p.strip()]
    out: List[str] = []
    seen: Set[str] = set()
    for p in parts:
        k = _dept_key(p)
        if not k:
            continue
        if k in seen:
            continue
        seen.add(k)
        out.append(k)
    return out


def _repair_spaces_and_docs(
    spaces: List[Dict[str, Any]],
    docs: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], bool]:
    """
    Repairs known legacy/corrupt states:
      - duplicate space IDs (breaks indexing & rendering)
      - missing/legacy restrict_mode (from older 'rules' schema)
      - duplicate doc IDs (created within same ms)
      - legacy doc visibility_departments -> (visibility_mode='departments', allowed_departments=[...])
      - invalid doc space_id -> remap via doc['space'] slug
    """
    changed = False

    # ---- Spaces: normalize, de-dup by slug, fix IDs ----
    slug_to_id: Dict[str, str] = {}
    used_space_ids: Set[str] = set()
    id_alias: Dict[str, str] = {}
    spaces_clean: List[Dict[str, Any]] = []

    for raw in spaces:
        s = dict(raw or {})
        old_id = _norm(s.get("id"))
        slug = _norm(s.get("slug")).lower()
        name = _norm(s.get("name"))

        if not slug:
            slug = _slugify(name) if name else ""
            if slug:
                s["slug"] = slug
                changed = True

        # restrict_mode legacy normalization
        mode = (_norm(s.get("restrict_mode")).lower() or "").strip()
        if mode not in {"inherit", "all", "departments"}:
            # older schema used `rules` dict (often nulls). Default to all.
            mode = "all"
            s["restrict_mode"] = mode
            changed = True

        s["allowed_departments"] = _normalize_allowed_departments(s.get("allowed_departments"))

        if slug and slug in slug_to_id:
            # Merge into existing slug entry; also alias old_id to existing ID
            existing_id = slug_to_id[slug]
            if old_id and old_id != existing_id:
                id_alias[old_id] = existing_id
                changed = True

            # Merge some fields if missing in existing
            for i, existing in enumerate(spaces_clean):
                if _norm(existing.get("id")) == existing_id:
                    if not _norm(existing.get("name")) and name:
                        existing["name"] = name
                        changed = True
                    if not _norm(existing.get("description")) and _norm(s.get("description")):
                        existing["description"] = _norm(s.get("description"))
                        changed = True
                    # Prefer stricter setting if any
                    ex_mode = (_norm(existing.get("restrict_mode")).lower() or "all").strip()
                    if ex_mode != "departments" and mode == "departments":
                        existing["restrict_mode"] = "departments"
                        existing["allowed_departments"] = _normalize_allowed_departments(
                            s.get("allowed_departments")
                        )
                        changed = True
                    break
            continue

        # assign / validate unique ID
        proposed_id = old_id
        new_id = proposed_id
        if not new_id or new_id in used_space_ids:
            new_id = _new_id("space")
            changed = True

        s["id"] = new_id
        used_space_ids.add(new_id)

        if proposed_id and proposed_id != new_id:
            id_alias[proposed_id] = new_id
            changed = True

        if slug:
            slug_to_id[slug] = new_id

        # normalize parent_id later after aliases built
        spaces_clean.append(s)

    # Fix parent_id references using id_alias
    for s in spaces_clean:
        pid = _norm(s.get("parent_id"))
        if pid and pid in id_alias:
            s["parent_id"] = id_alias[pid]
            changed = True

        # if parent_id points to non-existent, detach
        pid2 = _norm(s.get("parent_id"))
        if pid2 and pid2 not in used_space_ids:
            s["parent_id"] = ""
            changed = True

    # ---- Docs: de-dup IDs, normalize visibility, fix space_id ----
    used_doc_ids: Set[str] = set()
    docs_clean: List[Dict[str, Any]] = []

    for raw in docs:
        d = dict(raw or {})
        old_did = _norm(d.get("id"))
        did = old_did

        if not did or did in used_doc_ids:
            did = _new_id("doc")
            d["id"] = did
            changed = True

        used_doc_ids.add(did)

        # space_id repair: prefer doc['space'] slug mapping
        doc_space_slug = _norm(d.get("space")).lower()
        sid = _norm(d.get("space_id"))

        desired_sid = ""
        if doc_space_slug and doc_space_slug in slug_to_id:
            desired_sid = slug_to_id[doc_space_slug]
        elif sid and sid in used_space_ids:
            desired_sid = sid
        else:
            # fallback: church if present, else any
            desired_sid = slug_to_id.get("church") or (next(iter(used_space_ids), ""))

        if _norm(d.get("space_id")) != _norm(desired_sid):
            d["space_id"] = desired_sid
            changed = True

        # visibility migration: support legacy visibility_departments
        vis_depts = d.get("visibility_departments")
        if isinstance(vis_depts, list) and vis_depts:
            d["visibility_mode"] = "departments"
            d["allowed_departments"] = _normalize_allowed_departments(vis_depts)
            d.pop("visibility_departments", None)
            changed = True

        # allow department_id fallback when mode=departments but allowed empty
        vm = (_norm(d.get("visibility_mode")).lower() or "inherit").strip()
        if vm not in {"inherit", "all", "departments"}:
            vm = "inherit"
            d["visibility_mode"] = vm
            changed = True

        allowed = d.get("allowed_departments") if isinstance(d.get("allowed_departments"), list) else []
        allowed_norm = _normalize_allowed_departments(allowed)

        if vm == "departments" and not allowed_norm:
            dep_id = _norm(d.get("department_id"))
            if dep_id:
                allowed_norm = _normalize_allowed_departments([dep_id])
                changed = True

        if vm != "departments":
            if allowed_norm:
                changed = True
            allowed_norm = []

        if allowed_norm != (d.get("allowed_departments") if isinstance(d.get("allowed_departments"), list) else []):
            d["allowed_departments"] = allowed_norm
            changed = True

        # ensure fields exist
        if "visibility_mode" not in d:
            d["visibility_mode"] = "inherit"
            changed = True
        if "allowed_departments" not in d:
            d["allowed_departments"] = []
            changed = True

        docs_clean.append(d)

    return spaces_clean, docs_clean, changed


def _load_spaces_docs(seed_docs: bool = False) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    spaces = _seed_spaces_if_empty(_load_json_list_tenant_first(_spaces_file(), LEGACY_SPACES_FILE))
    docs = _load_json_list_tenant_first(_docs_file(), LEGACY_DOCS_FILE)

    spaces, docs, repaired = _repair_spaces_and_docs(spaces, docs)
    if repaired and _can_manage():
        _save_json_list(_spaces_file(), spaces)
        _save_json_list(_docs_file(), docs)

    docs, spaces = _migrate_legacy_docs_to_spaces(docs, spaces)

    if seed_docs:
        docs = _seed_docs_if_empty(docs, spaces)

    return spaces, docs


# -----------------------------
# Spaces: tree + inheritance
# -----------------------------
def _seed_spaces_if_empty(spaces: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if spaces:
        return spaces

    who = _current_username()
    now = _now_z()

    roots = [
        {"name": "Church", "slug": "church"},
        {"name": "Leadership", "slug": "leadership"},
        {"name": "Departments", "slug": "departments"},
        {"name": "Runbooks", "slug": "runbooks"},
    ]

    rows: List[Dict[str, Any]] = []
    for r in roots:
        rows.append(
            {
                "id": _new_id("space"),
                "parent_id": "",
                "name": r["name"],
                "slug": r["slug"],
                "description": "",
                "restrict_mode": "all",
                "allowed_departments": [],
                "created_at": now,
                "updated_at": now,
                "created_by": who,
                "updated_by": who,
            }
        )

    _save_json_list(_spaces_file(), rows)
    return rows


def _spaces_index(spaces: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    idx: Dict[str, Dict[str, Any]] = {}
    for s in spaces:
        sid = _norm(s.get("id"))
        if sid:
            idx[sid] = s
    return idx


def _spaces_children_map(spaces: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    kids: Dict[str, List[str]] = {}
    for s in spaces:
        sid = _norm(s.get("id"))
        pid = _norm(s.get("parent_id"))
        kids.setdefault(pid, []).append(sid)
    return kids


def _descendants(space_id: str, children_map: Dict[str, List[str]]) -> Set[str]:
    root = _norm(space_id)
    if not root:
        return set()
    out: Set[str] = set()
    stack = [root]
    while stack:
        cur = stack.pop()
        if cur in out:
            continue
        out.add(cur)
        for ch in children_map.get(cur, []):
            if ch and ch not in out:
                stack.append(ch)
    return out


def _space_label(space: Dict[str, Any]) -> str:
    name = _norm(space.get("name"))
    slug = _norm(space.get("slug")).lower()

    # Display-only translation for known slugs (do not mutate stored data)
    if slug and slug in _DEFAULT_SPACE_NAME_BY_SLUG_EN:
        default_en = _DEFAULT_SPACE_NAME_BY_SLUG_EN.get(slug, "")
        if not name or name.strip().lower() == default_en.lower():
            translated = _t(f"space.slug.{slug}", None)
            if translated:
                return translated

    return name or "Space"

# -----------------------------
# Seed doc display translations (EN↔FR)
# -----------------------------
# NOTE: We only translate a small set of starter/seed pages for display when lang=fr.
# We do NOT mutate stored docs_data.json values; this is a read-time presentation layer.
_SEED_DOC_TITLE_FR: Dict[str, str] = {
    "welcome to churchops documentation": "Bienvenue dans la documentation ChurchOps",
    "church structure & leadership": "Structure et direction de l’église",
    "sunday service runbook": "Runbook du service du dimanche",
    "procedural manuals": "Manuels de procédures",
    "standard operating procedure": "Procédure opérationnelle standard",
}

_SEED_DOC_CONTENT_FR: Dict[str, str] = {
    "welcome to churchops documentation": (
        "## Objectif\n"
        "- Ceci est la base de connaissances de l’église.\n"
        "- Stockez les politiques, procédures et runbooks afin que rien ne se perde quand les rôles changent.\n\n"
        "## Comment l’utiliser\n"
        "- Les admins (et les pasteurs) créent et maintiennent les pages.\n"
        "- Les membres peuvent lire la documentation par défaut.\n"
    ),
    "church structure & leadership": (
        "## Structure de direction\n"
        "- Ajoutez ici la hiérarchie de leadership de l’église.\n\n"
        "## Prise de décision\n"
        "- Documentez qui décide quoi.\n"
        "- Documentez les étapes d’approbation pour les dépenses, les événements et les annonces.\n"
    ),
    "sunday service runbook": (
        "## Avant le service\n"
        "- Heures d’arrivée\n"
        "- Test son\n"
        "- Mise en place des huissiers\n\n"
        "## Pendant le service\n"
        "- Déroulement du service\n"
        "- Responsabilités\n\n"
        "## Après le service\n"
        "- Liste de vérification de clôture\n"
        "- Actions de suivi\n"
    ),
    "procedural manuals": "",
    "standard operating procedure": "Heure d’arrivée à l’église",
}

def _doc_title_for_display(title: str) -> str:
    t = _norm(title)
    if not t:
        return _t("docs.untitled", "Untitled")
    if _get_lang() != "fr":
        return t
    key = t.strip().lower()
    return _SEED_DOC_TITLE_FR.get(key, t)

def _doc_content_for_display(title: str, content: str) -> str:
    c = _norm(content)
    if _get_lang() != "fr":
        return c
    key = _norm(title).strip().lower()
    if key not in _SEED_DOC_CONTENT_FR:
        return c
    # Only override if the stored content looks like a seed/starter page (or is empty).
    if not c:
        return _SEED_DOC_CONTENT_FR.get(key, "")
    # If it still matches the known English starter content (or near enough), translate.
    # We keep this intentionally conservative to avoid rewriting customized pages.
    if key == "welcome to churchops documentation" and "## Purpose" in c:
        return _SEED_DOC_CONTENT_FR[key]
    if key == "church structure & leadership" and "## Leadership structure" in c:
        return _SEED_DOC_CONTENT_FR[key]
    if key == "sunday service runbook" and "## Before service" in c:
        return _SEED_DOC_CONTENT_FR[key]
    if key == "standard operating procedure" and c.lower().startswith("time to"):
        return _SEED_DOC_CONTENT_FR[key]
    return c

    # Display-only translation for known slugs (do not mutate stored data)
    if slug and slug in _DEFAULT_SPACE_NAME_BY_SLUG_EN:
        default_en = _DEFAULT_SPACE_NAME_BY_SLUG_EN.get(slug, "")
        if not name or name.strip().lower() == default_en.lower():
            translated = _t(f"space.slug.{slug}", None)
            if translated:
                return translated

    return name or "Space"


def _effective_space_acl(space_id: str, spaces_by_id: Dict[str, Dict[str, Any]]) -> Tuple[str, List[str]]:
    sid = _norm(space_id)
    visited = set()

    while sid and sid not in visited:
        visited.add(sid)
        s = spaces_by_id.get(sid)
        if not s:
            break

        mode = _norm(s.get("restrict_mode")).lower() or "inherit"
        allowed_list = _normalize_allowed_departments(s.get("allowed_departments"))

        if mode in {"all", "departments"}:
            if mode == "departments":
                return "departments", allowed_list
            return "all", []

        sid = _norm(s.get("parent_id"))

    return "all", []


# -----------------------------
# Docs: visibility + migration
# -----------------------------
def _migrate_legacy_docs_to_spaces(
    docs: List[Dict[str, Any]],
    spaces: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    spaces_by_slug: Dict[str, Dict[str, Any]] = {}
    for s in spaces:
        slug = _norm(s.get("slug")).lower()
        if slug:
            spaces_by_slug[slug] = s

    changed = False

    def ensure_space(slug: str, name: str, parent_id: str = "") -> str:
        nonlocal spaces, changed
        s = spaces_by_slug.get(slug)
        if s:
            return _norm(s.get("id"))
        if not _can_manage():
            return ""
        who = _current_username()
        now = _now_z()
        new_space = {
            "id": _new_id("space"),
            "parent_id": _norm(parent_id),
            "name": name,
            "slug": slug,
            "description": "",
            "restrict_mode": "all",
            "allowed_departments": [],
            "created_at": now,
            "updated_at": now,
            "created_by": who,
            "updated_by": who,
        }
        spaces.append(new_space)
        spaces_by_slug[slug] = new_space
        changed = True
        return _norm(new_space.get("id"))

    church_id = ensure_space("church", "Church")
    ensure_space("leadership", "Leadership")
    ensure_space("departments", "Departments")
    runbooks_id = ensure_space("runbooks", "Runbooks")
    ensure_space("programs", "Programs")

    def legacy_map_space(legacy: str) -> str:
        k = _norm(legacy).lower()
        if not k:
            return church_id
        if k in spaces_by_slug:
            return _norm(spaces_by_slug[k].get("id"))
        if k == "programs" and runbooks_id:
            return runbooks_id
        return ensure_space(k, k.title(), parent_id="")

    for d in docs:
        if "space_id" not in d or not _norm(d.get("space_id")):
            legacy = _norm(d.get("space"))
            sid = legacy_map_space(legacy)
            if sid:
                d["space_id"] = sid
                changed = True

        # legacy: visibility_departments -> departments
        vdeps = d.get("visibility_departments")
        if isinstance(vdeps, list) and vdeps:
            d["visibility_mode"] = "departments"
            d["allowed_departments"] = _normalize_allowed_departments(vdeps)
            d.pop("visibility_departments", None)
            changed = True

        if "visibility_mode" not in d:
            d["visibility_mode"] = "inherit"
            changed = True
        if "allowed_departments" not in d:
            d["allowed_departments"] = []
            changed = True

        new_allowed = _normalize_allowed_departments(d.get("allowed_departments"))
        if new_allowed != (d.get("allowed_departments") if isinstance(d.get("allowed_departments"), list) else []):
            d["allowed_departments"] = new_allowed
            changed = True

        vm = _norm(d.get("visibility_mode")).lower() or "inherit"
        if vm not in {"inherit", "all", "departments"}:
            vm = "inherit"
        if vm != d.get("visibility_mode"):
            d["visibility_mode"] = vm
            changed = True

    if changed and _can_manage():
        _save_json_list(_spaces_file(), spaces)
        _save_json_list(_docs_file(), docs)

    return docs, spaces


def _seed_docs_if_empty(docs: List[Dict[str, Any]], spaces: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if docs:
        return docs
    if not _can_manage():
        return docs

    def pick_slug(slug: str) -> str:
        for s in spaces:
            if _norm(s.get("slug")).lower() == slug:
                return _norm(s.get("id"))
        return _norm(spaces[0].get("id")) if spaces else ""

    church_sid = pick_slug("church")
    leadership_sid = pick_slug("leadership")
    runbooks_sid = pick_slug("runbooks")

    who = _current_username()
    now = _now_z()

    starter = [
        {
            "id": _new_id("doc"),
            "space_id": church_sid,
            "title": "Welcome to ChurchOps Documentation",
            "content": (
                "## Purpose\n"
                "- This is the church’s knowledge base.\n"
                "- Store policies, procedures, and runbooks so nothing is lost when roles change.\n\n"
                "## How to use\n"
                "- Admins (and Pastors) create and maintain pages.\n"
                "- Members can read documentation by default.\n"
            ),
            "created_at": now,
            "updated_at": now,
            "created_by": who,
            "updated_by": who,
            "is_published": True,
            "visibility_mode": "inherit",
            "allowed_departments": [],
        },
        {
            "id": _new_id("doc"),
            "space_id": leadership_sid,
            "title": "Church Structure & Leadership",
            "content": (
                "## Leadership structure\n"
                "- Add the church leadership hierarchy here.\n\n"
                "## Decision-making\n"
                "- Document who decides what.\n"
                "- Document approval steps for spending, events, and announcements.\n"
            ),
            "created_at": now,
            "updated_at": now,
            "created_by": who,
            "updated_by": who,
            "is_published": True,
            "visibility_mode": "inherit",
            "allowed_departments": [],
        },
        {
            "id": _new_id("doc"),
            "space_id": runbooks_sid,
            "title": "Sunday Service Runbook",
            "content": (
                "## Before service\n"
                "- Arrival times\n"
                "- Sound check\n"
                "- Ushering setup\n\n"
                "## During service\n"
                "- Service flow\n"
                "- Responsibilities\n\n"
                "## After service\n"
                "- Wrap-up checklist\n"
                "- Follow-up actions\n"
            ),
            "created_at": now,
            "updated_at": now,
            "created_by": who,
            "updated_by": who,
            "is_published": True,
            "visibility_mode": "inherit",
            "allowed_departments": [],
        },
    ]

    docs = starter + docs
    _save_json_list(_docs_file(), docs)
    return docs


def _render_content_block(text: str) -> str:
    s = _norm(text)
    if not s:
        return "<div class='muted'>—</div>"

    # Render Markdown (safe) when available; fallback to plain text.
    try:
        global _MD_RENDERER
    except Exception:
        _MD_RENDERER = None  # type: ignore

    if "markdown2" in globals() and globals().get("markdown2") is not None:
        try:
            if _MD_RENDERER is None:
                try:
                    _MD_RENDERER = markdown2.Markdown(  # type: ignore
                        extras=[
                            "fenced-code-blocks",
                            "tables",
                            "strike",
                            "task_list",
                            "cuddled-lists",
                            "break-on-newline",
                        ],
                        safe_mode="escape",
                    )
                except Exception:
                    _MD_RENDERER = False  # type: ignore

            if _MD_RENDERER:
                html = _MD_RENDERER.convert(s)  # type: ignore
                return f"<div class='doc-content markdown-body'>{html}</div>"
        except Exception:
            pass

    return f"<div class='doc-content' style='white-space:pre-wrap; line-height:1.55;'>{escape(s)}</div>"



def _effective_doc_acl(
    doc: Dict[str, Any],
    spaces_by_id: Dict[str, Dict[str, Any]],
) -> Tuple[str, List[str]]:
    mode = (_norm(doc.get("visibility_mode")).lower() or "inherit").strip()
    if mode not in {"inherit", "all", "departments"}:
        mode = "inherit"

    doc_allowed = _normalize_allowed_departments(doc.get("allowed_departments"))

    if mode in {"all", "departments"}:
        if mode == "departments":
            return "departments", doc_allowed
        return "all", []

    sid = _norm(doc.get("space_id"))
    return _effective_space_acl(sid, spaces_by_id)


def _can_view_doc(
    doc: Dict[str, Any],
    spaces_by_id: Dict[str, Dict[str, Any]],
) -> bool:
    if _is_super_reader():
        return True

    mode, allowed = _effective_doc_acl(doc, spaces_by_id)
    if mode == "all":
        return True

    user_keys = _user_department_keys()
    if not user_keys:
        return False

    allowed_keys = {_dept_key(x) for x in allowed if _dept_key(x)}
    return bool(user_keys.intersection(allowed_keys))


def _build_space_tree_options(
    spaces: List[Dict[str, Any]],
    selected_id: str = "",
    include_blank: bool = False,
) -> str:
    by_id = _spaces_index(spaces)
    kids = _spaces_children_map(spaces)

    def label_for(sid: str) -> str:
        s = by_id.get(sid) or {}
        return _space_label(s)

    def walk(parent_id: str, depth: int) -> List[str]:
        out: List[str] = []
        children = kids.get(parent_id, [])
        children_sorted = sorted(children, key=lambda x: label_for(x).lower())
        for cid in children_sorted:
            s = by_id.get(cid) or {}
            name = _space_label(s)
            prefix = "— " * depth
            sel = "selected" if _norm(cid) == _norm(selected_id) else ""
            out.append(f"<option value='{escape(cid)}' {sel}>{escape(prefix + name)}</option>")
            out.extend(walk(cid, depth + 1))
        return out

    options: List[str] = []
    if include_blank:
        sel = "selected" if not _norm(selected_id) else ""
        options.append(f"<option value='' {sel}>{escape(_t('space.parent_none'))}</option>")
    options.extend(walk("", 0))
    return "\n".join(options)


# -----------------------------
# ROUTES: Docs Home / View
# -----------------------------
@documentation_bp.route("/docs", strict_slashes=False)
@documentation_bp.route("/docs/", strict_slashes=False)
@login_required
def docs_home() -> str:
    spaces, docs = _load_spaces_docs(seed_docs=True)

    spaces_by_id = _spaces_index(spaces)
    kids = _spaces_children_map(spaces)

    space_id = _norm(request.args.get("space_id"))
    q = _norm(request.args.get("q")).lower()

    allowed_space_ids: Optional[Set[str]] = None
    if space_id:
        allowed_space_ids = _descendants(space_id, kids)

    visible_docs = [d for d in docs if _can_view_doc(d, spaces_by_id)]

    filtered = visible_docs[:]
    if allowed_space_ids is not None:
        filtered = [d for d in filtered if _norm(d.get("space_id")) in allowed_space_ids]

    if q:

        def _hay(d: Dict[str, Any]) -> str:
            sid = _norm(d.get("space_id"))
            sp = spaces_by_id.get(sid) or {}
            return " ".join(
                [
                    _norm(d.get("title")),
                    _norm(d.get("content")),
                    _space_label(sp),
                    _norm(sp.get("slug")),
                ]
            ).lower()

        filtered = [d for d in filtered if q in _hay(d)]

    def _sort_key(d: Dict[str, Any]):
        return (_norm(d.get("updated_at")) or "", _norm(d.get("title")).lower())

    filtered.sort(key=_sort_key, reverse=True)

    can_manage = _can_manage()
    space_options = _build_space_tree_options(spaces, selected_id=space_id, include_blank=False)

    new_btn = ""
    manage_spaces_btn = ""
    if can_manage:
        new_btn = f'<a class="btn btn-primary" href="{escape(url_for("documentation.docs_new", space_id=space_id))}">{escape(_t("docs.new_doc"))}</a>'
        manage_spaces_btn = f'<a class="btn" href="{escape(url_for("documentation.spaces_home"))}">{escape(_t("docs.manage_spaces"))}</a>'

    # Space visibility for navigation list
    user_keys = _user_department_keys()

    def _can_view_space(space_id_: str) -> bool:
        if _is_super_reader():
            return True
        mode, allowed = _effective_space_acl(space_id_, spaces_by_id)
        if mode == "all":
            return True
        if not allowed:
            return False
        return bool(user_keys.intersection({a.lower() for a in allowed}))

    # Visible spaces: show those the user can access (even if empty)
    visible_spaces = [s for s in spaces if _can_view_space(_norm(s.get("id")))]
    visible_space_ids = {_norm(s.get("id")) for s in visible_spaces}

    # Doc counts per space (direct) for badges; and subtree counts for tree display
    direct_counts: Dict[str, int] = {}
    for d in visible_docs:
        sid = _norm(d.get("space_id"))
        direct_counts[sid] = direct_counts.get(sid, 0) + 1

    def _subtree_count(sid: str) -> int:
        total = direct_counts.get(sid, 0)
        for child in kids.get(sid, []):
            total += _subtree_count(child)
        return total

    def _render_space_tree(parent_id: str, depth: int) -> List[str]:
        out: List[str] = []
        children = kids.get(parent_id, [])
        children_sorted = sorted(children, key=lambda x: (_space_label(spaces_by_id.get(x) or {}) or "").lower())
        for cid in children_sorted:
            if cid not in visible_space_ids:
                # Skip spaces the user can't view
                continue
            s = spaces_by_id.get(cid) or {}
            name = _space_label(s) or "Space"
            count = _subtree_count(cid)
            active = "active" if _norm(cid) == _norm(space_id) else ""
            indent = depth * 12
            out.append(
                f"""
<a class="space-item {active}" href="/docs?space_id={escape(cid)}" style="padding-left:{indent + 10}px;">
  <span>{escape(name)}</span>
  <span class="space-count">{count}</span>
</a>
""".strip()
            )
            out.extend(_render_space_tree(cid, depth + 1))
        return out

    # All spaces link
    all_active = "active" if not space_id else ""
    all_spaces_count = sum(direct_counts.values())
    spaces_sidebar = [
        f"""
<a class="space-item {all_active}" href="/docs">
  <span>{escape(_t("docs.all_spaces"))}</span>
  <span class="space-count">{all_spaces_count}</span>
</a>
""".strip()
    ]
    spaces_sidebar.extend(_render_space_tree("", 0))
    spaces_sidebar_html = "\n".join(spaces_sidebar)

    def _excerpt_for_doc(d: Dict[str, Any]) -> str:
        c = _doc_content_for_display(_norm(d.get("title")), _norm(d.get("content")))
        c = re.sub(r"\s+", " ", _norm(c)).strip()
        if len(c) > 180:
            c = c[:177].rstrip() + "…"
        return c or "—"

    # Doc rows
    doc_rows: List[str] = []
    for idx, d in enumerate(filtered):
        did = _norm(d.get("id"))
        title = _doc_title_for_display(_norm(d.get("title")))

        sid = _norm(d.get("space_id"))
        sp = spaces_by_id.get(sid) or {}
        sp_label = _space_label(sp) or "Space"

        updated_at = _norm(d.get("updated_at")) or "—"
        updated_by = _norm(d.get("updated_by")) or "—"

        is_pub = bool(d.get("is_published", True))

        # Effective visibility (resolved), plus whether doc is explicitly inherited
        doc_mode = (_norm(d.get("visibility_mode")).lower() or "inherit").strip()
        eff_mode, _eff_allowed = _effective_doc_acl(d, spaces_by_id)

        vis_badge = ""
        vis_text = ""
        if doc_mode == "inherit":
            vis_badge = f"<span class='badge inh'>{escape(_t('docs.badge_inherited'))}</span>"
            if eff_mode == "departments":
                vis_text = f"{escape(_t('docs.badge_inherited'))} → {escape(_t('docs.badge_dept'))}"
            else:
                vis_text = f"{escape(_t('docs.badge_inherited'))} → {escape(_t('docs.badge_all'))}"
        elif eff_mode == "departments":
            vis_badge = f"<span class='badge dept'>{escape(_t('docs.badge_dept'))}</span>"
            vis_text = escape(_t("docs.dept_only"))
        else:
            vis_badge = f"<span class='badge all'>{escape(_t('docs.badge_all'))}</span>"
            vis_text = escape(_t("docs.visible_all"))

        pub_badge = f"<span class='badge pub'>{escape(_t('docs.badge_published'))}</span>" if is_pub else f"<span class='badge inh'>{escape(_t('docs.badge_draft'))}</span>"

        excerpt = _excerpt_for_doc(d)
        active_cls = "active" if idx == 0 else ""

        doc_rows.append(
            f"""
<a class="doc-row {active_cls}" href="/docs/view/{escape(did)}"
   data-title="{escape(title)}"
   data-space="{escape(sp_label)}"
   data-vis="{vis_text}"
   data-updated="{escape(updated_at)}"
   data-by="{escape(updated_by)}">
  <div class="doc-title">{escape(title)}</div>
  <div class="doc-excerpt muted">{escape(excerpt)}</div>
  <div class="doc-meta">
    {pub_badge}
    {vis_badge}
    <span class="badge inh">{escape(sp_label)}</span>
  </div>
</a>
""".strip()
        )

    doc_rows_html = "\n".join(doc_rows) if doc_rows else f"<div class='muted' style='padding:10px;'>{escape(_t('docs.none_yet'))}</div>"
    q_val = escape(_norm(request.args.get("q")))

    # Header label for docs list panel
    docs_label = escape(_t("docs.h1"))
    if space_id and spaces_by_id.get(space_id):
        docs_label = escape(_space_label(spaces_by_id.get(space_id) or {}) or _t("docs.h1"))

    # Right panel quick templates
    templates_html = ""
    if can_manage:
        templates_html = f"""
<div style="display:flex; gap:8px; flex-wrap:wrap;">
  <a class="btn btn-small" href="/docs/new?template=sop">{escape(_t("docs.new_sop"))}</a>
  <a class="btn btn-small" href="/docs/new?template=runbook">{escape(_t("docs.new_runbook"))}</a>
  <a class="btn btn-small" href="/docs/new?template=policy">{escape(_t("docs.new_policy"))}</a>
</div>
""".strip()

    body_html = f"""
<style>
  .docs-shell{{
    display:grid;
    grid-template-columns: 280px 1fr 340px;
    gap:14px;
    align-items:start;
  }}
  @media (max-width: 1100px){{
    .docs-shell{{ grid-template-columns: 280px 1fr; }}
    .docs-right{{ display:none; }}
  }}
  @media (max-width: 860px){{
    .docs-shell{{ grid-template-columns: 1fr; }}
    .docs-left{{ order:2; }}
    .docs-mid{{ order:1; }}
  }}

  .docs-panel{{
    border:1px solid rgba(148,163,184,.28);
    border-radius:16px;
    background:#fff;
    overflow:hidden;
  }}
  body.dark-mode .docs-panel{{
    background:#05070b;
    border-color: rgba(51,65,85,.9);
  }}
  .docs-panel-hd{{
    padding:12px 14px;
    border-bottom:1px solid rgba(148,163,184,.22);
    display:flex; align-items:center; justify-content:space-between; gap:10px;
  }}
  body.dark-mode .docs-panel-hd{{ border-bottom-color: rgba(51,65,85,.7); }}
  .docs-panel-bd{{ padding:12px 14px; }}

  .docs-search{{
    display:flex; gap:10px; flex-wrap:wrap; align-items:center;
  }}
  .docs-search input, .docs-search select{{
    padding:10px 12px;
    border-radius:12px;
    border:1px solid rgba(148,163,184,.6);
    background:#fff;
  }}
  body.dark-mode .docs-search input, body.dark-mode .docs-search select{{
    background:#020617;
    border-color: rgba(51,65,85,.9);
    color:#e5e7eb;
  }}

  .space-list{{ display:flex; flex-direction:column; gap:6px; }}
  .space-item{{
    display:flex; justify-content:space-between; align-items:center; gap:10px;
    padding:10px 10px;
    border-radius:12px;
    text-decoration:none;
    border:1px solid transparent;
  }}
  .space-item:hover{{ background: rgba(148,163,184,.12); }}
  body.dark-mode .space-item:hover{{ background: rgba(148,163,184,.10); }}
  .space-item.active{{
    background: rgba(59,130,246,.10);
    border-color: rgba(59,130,246,.28);
  }}
  .space-count{{
    font-size:12px;
    padding:2px 8px;
    border-radius:999px;
    border:1px solid rgba(148,163,184,.35);
  }}

  .doc-list{{ display:flex; flex-direction:column; gap:10px; }}
  .doc-row{{
    display:block;
    padding:12px 12px;
    border:1px solid rgba(148,163,184,.28);
    border-radius:14px;
    text-decoration:none;
    transition: transform .08s ease, box-shadow .08s ease;
  }}
  .doc-row:hover{{
    transform: translateY(-1px);
    box-shadow: 0 10px 20px rgba(2,6,23,.08);
  }}
  .doc-row.active{{
    border-color: rgba(59,130,246,.40);
    background: rgba(59,130,246,.06);
  }}
  body.dark-mode .doc-row{{ border-color: rgba(51,65,85,.9); }}
  body.dark-mode .doc-row:hover{{ box-shadow:none; }}
  .doc-title{{ font-weight:800; margin:0 0 4px 0; }}
  .doc-excerpt{{ margin:0 0 8px 0; }}
  .doc-meta{{ display:flex; gap:8px; flex-wrap:wrap; align-items:center; }}

  .badge{{
    display:inline-flex; align-items:center;
    font-size:12px;
    padding:2px 8px;
    border-radius:999px;
    border:1px solid rgba(148,163,184,.35);
  }}
  .badge.pub{{ border-color: rgba(34,197,94,.35); background: rgba(34,197,94,.10); }}
  .badge.dept{{ border-color: rgba(245,158,11,.35); background: rgba(245,158,11,.10); }}
  .badge.all{{ border-color: rgba(59,130,246,.35); background: rgba(59,130,246,.10); }}
  .badge.inh{{ border-color: rgba(148,163,184,.35); background: rgba(148,163,184,.10); }}

  .docs-info-kv{{ display:grid; grid-template-columns: 110px 1fr; gap:8px; }}
  .docs-info-kv div{{ padding:2px 0; }}
</style>

<div class="page-container">
  <section class="page-section">

    <div style="display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; align-items:flex-start;">
      <div>
        <h1 style="margin:0;">{escape(_t("docs.h1"))}</h1>
        <p class="subtitle" style="margin:6px 0 0 0;">{escape(_t("docs.subtitle"))}</p>
      </div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;">
        {manage_spaces_btn}
        {new_btn}
      </div>
    </div>

    <div class="docs-panel" style="margin-top:12px;">
      <div class="docs-panel-bd">
        <form class="docs-search" method="get" action="/docs">
          <input name="q" placeholder="{escape(_t("docs.search_ph"))}" value="{q_val}" />
          <select name="space_id" aria-label="{escape(_t("docs.filter_space_aria"))}">
            <option value="">{escape(_t("docs.all_spaces"))}</option>
            {space_options}
          </select>
          <button class="btn btn-small" type="submit">{escape(_t("docs.filter"))}</button>
          <a class="btn btn-small" href="/docs">{escape(_t("docs.reset"))}</a>
        </form>
      </div>
    </div>

    <div class="docs-shell" style="margin-top:12px;">
      <aside class="docs-left docs-panel">
        <div class="docs-panel-hd">
          <strong>{escape(_t("docs.spaces_label"))}</strong>
          <span class="muted" style="font-size:12px;">{len(visible_spaces)} {escape(_t("docs.total"))}</span>
        </div>
        <div class="docs-panel-bd">
          <div class="space-list">
            {spaces_sidebar_html}
          </div>
        </div>
      </aside>

      <main class="docs-mid docs-panel" data-can-manage={"1" if can_manage else "0"}>
        <div class="docs-panel-hd">
          <strong>{docs_label}</strong>
          <span class="muted" style="font-size:12px;">{len(filtered)} {escape(_t("docs.docs_count_label"))}</span>
        </div>
        <div class="docs-panel-bd">
          <div class="doc-list" id="docList">
            {doc_rows_html}
          </div>
        </div>
      </main>

      <aside class="docs-right docs-panel">
        <div class="docs-panel-hd">
          <strong>{escape(_t("docs.details_label"))}</strong>
          <span class="muted" style="font-size:12px;">{escape(_t("docs.preview_label"))}</span>
        </div>
        <div class="docs-panel-bd" id="docInfo">
          <div class="muted" style="margin-bottom:10px;">
            {escape(_t("docs.preview_hint"))}
          </div>
          {templates_html}
        </div>
      </aside>
    </div>

    <script>
      (function(){{
        const list = document.getElementById("docList");
        const info = document.getElementById("docInfo");
        if(!list || !info) return;

        const canManage = (document.querySelector(".docs-mid")?.dataset?.canManage === "1");

        function setInfo(a){{
          const title = a.dataset.title || "";
          const space = a.dataset.space || "";
          const vis = a.dataset.vis || "";
          const updated = a.dataset.updated || "";
          const by = a.dataset.by || "";
          const href = a.getAttribute("href") || "#";
          const editHref = href.replace("/view/","/edit/");

          info.innerHTML = `
            <div style="font-weight:900; font-size:16px; margin-bottom:8px;">${{title}}</div>
            <div class="docs-info-kv">
              <div class="muted">{escape(_t("docs.space"))}</div><div>${{space}}</div>
              <div class="muted">{escape(_t("docs.visibility"))}</div><div>${{vis}}</div>
              <div class="muted">{escape(_t("docs.updated"))}</div><div>${{updated}}</div>
              <div class="muted">{escape(_t("docs.updated_by_label"))}</div><div>${{by}}</div>
            </div>
            <div style="margin-top:12px; display:flex; gap:8px; flex-wrap:wrap;">
              <a class="btn btn-small" href="${{href}}">{escape(_t("docs.open"))}</a>
              ${{canManage ? `<a class="btn btn-small" href="${{editHref}}">{escape(_t("docs.edit"))}</a>` : ``}}
            </div>
          `;
        }}

        function selectDoc(a){{
          list.querySelectorAll("a.doc-row").forEach(x => x.classList.remove("active"));
          a.classList.add("active");
          setInfo(a);
        }}

        list.addEventListener("click", function(e){{
          const a = e.target.closest("a.doc-row");
          if(!a) return;
          if(e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
          e.preventDefault();
          selectDoc(a);
        }});

        // Auto-select first doc
        const first = list.querySelector("a.doc-row");
        if(first) selectDoc(first);
      }})();
    </script>

  </section>
</div>
"""
    return wrap_page(title=_t("docs.h1"), active="docs", body_html=body_html)
@documentation_bp.route("/docs/view/<doc_id>", strict_slashes=False)
@login_required
def docs_view(doc_id: str) -> str:
    spaces, docs = _load_spaces_docs(seed_docs=False)

    spaces_by_id = _spaces_index(spaces)

    d = _find(docs, doc_id)
    if not d:
        return redirect("/docs")

    if not _can_view_doc(d, spaces_by_id):
        abort(403)

    did = _norm(d.get("id"))
    title = _doc_title_for_display(_norm(d.get("title")))

    sid = _norm(d.get("space_id"))
    sp = spaces_by_id.get(sid) or {}
    sp_label = _space_label(sp) or "Space"

    updated_at = _norm(d.get("updated_at")) or "—"
    updated_by = _norm(d.get("updated_by")) or "—"

    vis_mode, vis_allowed = _effective_doc_acl(d, spaces_by_id)
    if vis_mode == "departments":
        dept_txt = ", ".join(vis_allowed) if vis_allowed else _t("docs.none")
        vis_text = f"{_t('docs.dept_only')} ({dept_txt})"
    else:
        vis_text = _t("docs.visible_all")

    can_manage = _can_manage()

    edit_btn = ""
    delete_form = ""
    if can_manage:
        edit_btn = f'<a class="btn btn-primary" href="{escape(url_for("documentation.docs_edit", doc_id=did))}">{escape(_t("docs.edit"))}</a>'
        delete_form = f"""
<form method="post" action="{escape(url_for("documentation.docs_delete", doc_id=did))}" style="display:inline;">
  {_csrf_input()}
  <button class="btn" type="submit" onclick="return confirm('{escape(_t("docs.delete_confirm"))}')">{escape(_t("docs.delete"))}</button>
</form>
""".strip()

    content_html = _render_content_block(_doc_content_for_display(_norm(d.get("title")), _norm(d.get("content"))))

    body_html = f"""
<style>
  .doc-shell{{
    display:grid;
    grid-template-columns: 1fr 280px;
    gap:14px;
    align-items:start;
  }}
  @media (max-width: 980px){{ .doc-shell{{ grid-template-columns: 1fr; }} .doc-toc{{ display:none; }} }}

  .doc-body{{
    border:1px solid rgba(148,163,184,.28);
    border-radius:16px;
    background:#fff;
    padding:18px;
  }}
  body.dark-mode .doc-body{{ background:#05070b; border-color: rgba(51,65,85,.9); }}

  .doc-toc{{
    border:1px solid rgba(148,163,184,.28);
    border-radius:16px;
    background:#fff;
    overflow:hidden;
    position: sticky;
    top: 92px;
  }}
  body.dark-mode .doc-toc{{ background:#05070b; border-color: rgba(51,65,85,.9); }}

  .toc-hd{{ padding:12px 14px; border-bottom:1px solid rgba(148,163,184,.22); font-weight:800; }}
  body.dark-mode .toc-hd{{ border-bottom-color: rgba(51,65,85,.7); }}
  .toc-bd{{ padding:10px 14px; }}
  .toc-bd a{{ display:block; padding:6px 8px; border-radius:10px; text-decoration:none; }}
  .toc-bd a:hover{{ background: rgba(148,163,184,.12); }}

  /* Markdown styling */
  .markdown-body h1, .markdown-body h2, .markdown-body h3 {{
    margin-top: 18px;
    margin-bottom: 10px;
    font-weight: 900;
    letter-spacing: -0.01em;
  }}
  .markdown-body h2 {{ font-size: 18px; }}
  .markdown-body h3 {{ font-size: 15px; }}
  .markdown-body p {{ margin: 10px 0; line-height: 1.65; }}
  .markdown-body ul, .markdown-body ol {{ padding-left: 22px; margin: 10px 0; }}
  .markdown-body li {{ margin: 6px 0; }}
  .markdown-body blockquote {{
    margin: 12px 0;
    padding: 10px 12px;
    border-left: 4px solid rgba(59,130,246,.45);
    background: rgba(59,130,246,.06);
    border-radius: 12px;
  }}
  .markdown-body pre {{
    overflow:auto;
    padding: 12px;
    border-radius: 14px;
    border:1px solid rgba(148,163,184,.25);
    background: rgba(2,6,23,.04);
  }}
  body.dark-mode .markdown-body pre {{
    background: rgba(2,6,23,.55);
    border-color: rgba(51,65,85,.9);
  }}
  .markdown-body code {{
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
    font-size: 13px;
  }}
  .markdown-body table {{
    width:100%;
    border-collapse: collapse;
    margin: 12px 0;
    overflow:hidden;
    border-radius: 14px;
    border:1px solid rgba(148,163,184,.25);
  }}
  .markdown-body th, .markdown-body td {{
    padding: 10px 10px;
    border-bottom:1px solid rgba(148,163,184,.18);
    text-align:left;
    vertical-align: top;
  }}
  body.dark-mode .markdown-body table {{ border-color: rgba(51,65,85,.9); }}
  body.dark-mode .markdown-body th, body.dark-mode .markdown-body td {{ border-bottom-color: rgba(51,65,85,.7); }}
</style>

<div class="page-container">
  <section class="page-section">
    <div style="display:flex; justify-content:space-between; gap:10px; flex-wrap:wrap; align-items:flex-start;">
      <div>
        <h1 style="margin-bottom:4px;">{escape(title)}</h1>
        <div class="muted">
          {escape(_t("docs.space"))}: <strong>{escape(sp_label)}</strong>
          • {escape(_t("docs.visibility"))}: <strong>{escape(vis_text)}</strong>
          • {escape(_t("docs.updated"))}: {escape(updated_at)} • {escape(updated_by)}
        </div>
      </div>

      <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
        {edit_btn}
        {delete_form}
        <a class="btn" href="/docs">{escape(_t("docs.back"))}</a>
      </div>
    </div>

    <div class="doc-shell" style="margin-top:12px;">
      <div class="doc-body">
        <div id="docContent">
          {content_html}
        </div>
      </div>

      <aside class="doc-toc">
        <div class="toc-hd">{escape(_t("docs.on_this_page"))}</div>
        <nav class="toc-bd" id="tocNav"></nav>
      </aside>
    </div>

    <script>
      (function(){{
        const root = document.getElementById("docContent");
        const nav = document.getElementById("tocNav");
        if(!root || !nav) return;

        const hs = root.querySelectorAll("h2,h3");
        if(!hs.length){{
          nav.innerHTML = "<div class='muted' style='padding:6px 8px;'>{escape(_t("docs.no_headings"))}</div>";
          return;
        }}

        let html = "";
        hs.forEach(h => {{
          if(!h.id){{
            const txt = (h.textContent || "").toLowerCase();
            const base = txt.replace(/[^a-z0-9]+/g,"-").replace(/(^-|-$)/g,"") || ("h-"+Math.random().toString(16).slice(2));
            h.id = base;
          }}
          const indent = h.tagName === "H3" ? "style='margin-left:12px;'" : "";
          html += `<a ${{indent}} href="#${{h.id}}">${{h.textContent}}</a>`;
        }});
        nav.innerHTML = html;
      }})();
    </script>

  </section>
</div>
"""
    return wrap_page(title=f"Doc • {title}", active="docs", body_html=body_html)


@documentation_bp.route("/docs/preview", methods=["POST"], strict_slashes=False)
@_csrf_exempt
@login_required
def docs_preview() -> Any:
    # Editor live preview (admin-only)
    if not _can_manage():
        abort(403)

    title = _norm(request.form.get("title"))
    content = _norm(request.form.get("content"))
    html = _render_content_block(_doc_content_for_display(title, content))
    try:
        return jsonify({"html": html})
    except Exception:
        return {"html": html}
@documentation_bp.route("/docs/new", methods=["GET", "POST"], strict_slashes=False)
@_csrf_exempt
@login_required
def docs_new() -> str:
    if not _can_manage():
        abort(403)

    spaces, docs = _load_spaces_docs(seed_docs=False)

    space_id = _norm(request.args.get("space_id"))
    template = _norm(request.args.get("template")).lower()

    # Templates (v1)
    templates: Dict[str, Tuple[str, str]] = {
        "sop": (
            _t("docs.new_sop"),
            (
                "## Purpose\n"
                "- \n\n"
                "## Scope\n"
                "- \n\n"
                "## Roles & Responsibilities\n"
                "- \n\n"
                "## Steps\n"
                "1. \n"
                "2. \n\n"
                "## Checklist\n"
                "- [ ] \n"
                "- [ ] \n\n"
                "## Notes\n"
                "- \n"
            ),
        ),
        "runbook": (
            _t("docs.new_runbook"),
            (
                "## Summary\n"
                "- \n\n"
                "## Preconditions\n"
                "- \n\n"
                "## Procedure\n"
                "1. \n"
                "2. \n\n"
                "## Rollback\n"
                "- \n\n"
                "## Verification\n"
                "- \n\n"
                "## Escalation\n"
                "- \n"
            ),
        ),
        "policy": (
            _t("docs.new_policy"),
            (
                "## Policy Statement\n"
                "- \n\n"
                "## Definitions\n"
                "- \n\n"
                "## Requirements\n"
                "1. \n"
                "2. \n\n"
                "## Exceptions\n"
                "- \n\n"
                "## Review\n"
                "- Owner: \n"
                "- Review cadence: \n"
            ),
        ),
    }

    if request.method == "POST":
        title = _norm(request.form.get("title")) or "Untitled"
        content = _norm(request.form.get("content"))

        space_id_post = _norm(request.form.get("space_id"))
        if not space_id_post and spaces:
            space_id_post = _norm(spaces[0].get("id"))

        vis_mode = (_norm(request.form.get("visibility_mode")).lower() or "inherit").strip()
        if vis_mode not in {"inherit", "all", "departments"}:
            vis_mode = "inherit"

        allowed_departments = _parse_allowed_departments_csv(_norm(request.form.get("allowed_departments")))
        if vis_mode != "departments":
            allowed_departments = []

        who = _current_username()
        now = _now_z()

        doc = {
            "id": _new_id("doc"),
            "space_id": space_id_post,
            "title": title,
            "content": content,
            "visibility_mode": vis_mode,
            "allowed_departments": allowed_departments,
            "is_published": True,
            "created_at": now,
            "created_by": who,
            "updated_at": now,
            "updated_by": who,
        }
        docs.append(doc)
        _save_json_list(_docs_file(), docs)
        return redirect(url_for("documentation.docs_view", doc_id=_norm(doc.get("id"))))

    csrf_html = _csrf_input()
    space_options = _build_space_tree_options(spaces, selected_id=space_id, include_blank=False)

    initial_title = ""
    initial_content = ""
    if template in templates:
        initial_title, initial_content = templates[template]

    body_html = f"""
<style>
  .edit-shell {{
    display:grid;
    grid-template-columns: 1fr 1fr;
    gap:12px;
  }}
  @media (max-width: 980px){{ .edit-shell{{ grid-template-columns: 1fr; }} }}

  .edit-box {{
    border:1px solid rgba(148,163,184,.28);
    border-radius:16px;
    background:#fff;
    overflow:hidden;
  }}
  body.dark-mode .edit-box{{ background:#05070b; border-color: rgba(51,65,85,.9); }}

  .edit-hd {{
    padding:10px 12px;
    border-bottom:1px solid rgba(148,163,184,.22);
    font-weight:800;
    display:flex; justify-content:space-between; align-items:center; gap:10px;
  }}
  body.dark-mode .edit-hd{{ border-bottom-color: rgba(51,65,85,.7); }}

  textarea.doc-text {{
    width:100%;
    min-height: 56vh;
    padding:12px;
    border:0;
    outline:none;
    resize:vertical;
    background:transparent;
    color:inherit;
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
    line-height:1.5;
  }}

  /* Markdown styling (preview) */
  .markdown-body h1, .markdown-body h2, .markdown-body h3 {{
    margin-top: 18px;
    margin-bottom: 10px;
    font-weight: 900;
    letter-spacing: -0.01em;
  }}
  .markdown-body h2 {{ font-size: 18px; }}
  .markdown-body h3 {{ font-size: 15px; }}
  .markdown-body p {{ margin: 10px 0; line-height: 1.65; }}
  .markdown-body ul, .markdown-body ol {{ padding-left: 22px; margin: 10px 0; }}
  .markdown-body li {{ margin: 6px 0; }}
  .markdown-body pre {{
    overflow:auto;
    padding: 12px;
    border-radius: 14px;
    border:1px solid rgba(148,163,184,.25);
    background: rgba(2,6,23,.04);
  }}
  body.dark-mode .markdown-body pre {{
    background: rgba(2,6,23,.55);
    border-color: rgba(51,65,85,.9);
  }}
  .markdown-body code {{
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
    font-size: 13px;
  }}
  .markdown-body table {{
    width:100%;
    border-collapse: collapse;
    margin: 12px 0;
    overflow:hidden;
    border-radius: 14px;
    border:1px solid rgba(148,163,184,.25);
  }}
  .markdown-body th, .markdown-body td {{
    padding: 10px 10px;
    border-bottom:1px solid rgba(148,163,184,.18);
    text-align:left;
    vertical-align: top;
  }}
  body.dark-mode .markdown-body table {{ border-color: rgba(51,65,85,.9); }}
  body.dark-mode .markdown-body th, body.dark-mode .markdown-body td {{ border-bottom-color: rgba(51,65,85,.7); }}
</style>

<div class="page-container">
  <section class="page-section">
    <h1>{escape(_t("doc.h1_new"))}</h1>
    <p class="subtitle">{escape(_t("doc.subtitle_new"))}</p>

    <form method="post" class="form-card" id="docForm">
      {csrf_html}

      <div class="form-row">
        <label for="title">{escape(_t("doc.title"))}</label>
        <input id="title" name="title" value="{escape(initial_title)}" required />
      </div>

      <div class="form-row">
        <label for="space_id">{escape(_t("doc.space"))}</label>
        <select id="space_id" name="space_id" required>
          {space_options}
        </select>
      </div>

      <div class="form-row">
        <label for="visibility_mode">{escape(_t("doc.visibility_mode"))}</label>
        <select id="visibility_mode" name="visibility_mode">
          <option value="inherit" selected>{escape(_t("doc.vis_inherit"))}</option>
          <option value="all">{escape(_t("doc.vis_all"))}</option>
          <option value="departments">{escape(_t("doc.vis_depts"))}</option>
        </select>
      </div>

      <div class="form-row">
        <label for="allowed_departments">{escape(_t("doc.allowed_depts"))}</label>
        <input id="allowed_departments" name="allowed_departments" placeholder="{escape(_t("doc.allowed_depts_ph"))}" />
      </div>

      <div class="form-row">
        <label>{escape(_t("doc.content"))}</label>

        <div class="edit-shell" style="margin-top:6px;">
          <div class="edit-box">
            <div class="edit-hd">
              <span>{escape(_t("doc.write"))}</span>
              <span class="muted" style="font-size:12px;">Markdown</span>
            </div>
            <div style="padding:0;">
              <textarea class="doc-text" id="mdInput" name="content" placeholder="{escape(_t("doc.content_ph"))}">{escape(initial_content)}</textarea>
            </div>
          </div>

          <div class="edit-box">
            <div class="edit-hd">
              <span>{escape(_t("doc.preview"))}</span>
              <span class="muted" style="font-size:12px;">Live</span>
            </div>
            <div style="padding:12px;" id="mdPreview" class="markdown-body"></div>
          </div>
        </div>
      </div>

      <div class="form-actions">
        <button class="btn btn-primary" type="submit">{escape(_t("doc.create"))}</button>
        <a class="btn" href="/docs">{escape(_t("doc.cancel"))}</a>
      </div>
    </form>

    <script>
      (function(){{
        const ta = document.getElementById("mdInput");
        const pv = document.getElementById("mdPreview");
        const title = document.getElementById("title");
        if(!ta || !pv) return;

        let t = null;

        async function render(){{
          const params = new URLSearchParams();
          params.set("title", title ? title.value : "");
          params.set("content", ta.value || "");
          try {{
            const res = await fetch("/docs/preview", {{
              method: "POST",
              headers: {{ "Content-Type": "application/x-www-form-urlencoded" }},
              body: params.toString(),
              credentials: "same-origin"
            }});
            const data = await res.json();
            pv.innerHTML = data.html || "";
          }} catch (e) {{
            // Fallback: plain text
            const esc = (s) => (s||"").replace(/[&<>"']/g, m=>({{ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }}[m]));
            pv.innerHTML = "<div style='white-space:pre-wrap; line-height:1.55;'>" + esc(ta.value) + "</div>";
          }}
        }}

        function schedule(){{
          if(t) clearTimeout(t);
          t = setTimeout(render, 180);
        }}

        ta.addEventListener("input", schedule);
        if(title) title.addEventListener("input", schedule);
        render();
      }})();
    </script>

  </section>
</div>
"""
    return wrap_page(title=_t("doc.h1_new"), active="docs", body_html=body_html)
@documentation_bp.route("/docs/edit/<doc_id>", methods=["GET", "POST"], strict_slashes=False)
@_csrf_exempt
@login_required
def docs_edit(doc_id: str) -> str:
    if not _can_manage():
        abort(403)

    spaces, docs = _load_spaces_docs(seed_docs=False)

    d = _find(docs, doc_id)
    if not d:
        return redirect("/docs")

    if request.method == "POST":
        d["title"] = _norm(request.form.get("title")) or "Untitled"
        d["space_id"] = _norm(request.form.get("space_id")) or _norm(d.get("space_id"))
        d["content"] = _norm(request.form.get("content"))

        vis_mode = (_norm(request.form.get("visibility_mode")).lower() or "inherit").strip()
        if vis_mode not in {"inherit", "all", "departments"}:
            vis_mode = "inherit"

        allowed_departments = _parse_allowed_departments_csv(_norm(request.form.get("allowed_departments")))
        if vis_mode != "departments":
            allowed_departments = []

        d["visibility_mode"] = vis_mode
        d["allowed_departments"] = allowed_departments

        d["updated_at"] = _now_z()
        d["updated_by"] = _current_username()

        _save_json_list(_docs_file(), docs)
        return redirect(url_for("documentation.docs_view", doc_id=_norm(d.get("id"))))

    csrf_html = _csrf_input()
    space_options = _build_space_tree_options(spaces, selected_id=_norm(d.get("space_id")), include_blank=False)

    current_vis_mode = (_norm(d.get("visibility_mode")).lower() or "inherit").strip()
    if current_vis_mode not in {"inherit", "all", "departments"}:
        current_vis_mode = "inherit"

    allowed_csv = ", ".join(_normalize_allowed_departments(d.get("allowed_departments")))

    body_html = f"""
<style>
  .edit-shell {{
    display:grid;
    grid-template-columns: 1fr 1fr;
    gap:12px;
  }}
  @media (max-width: 980px){{ .edit-shell{{ grid-template-columns: 1fr; }} }}

  .edit-box {{
    border:1px solid rgba(148,163,184,.28);
    border-radius:16px;
    background:#fff;
    overflow:hidden;
  }}
  body.dark-mode .edit-box{{ background:#05070b; border-color: rgba(51,65,85,.9); }}

  .edit-hd {{
    padding:10px 12px;
    border-bottom:1px solid rgba(148,163,184,.22);
    font-weight:800;
    display:flex; justify-content:space-between; align-items:center; gap:10px;
  }}
  body.dark-mode .edit-hd{{ border-bottom-color: rgba(51,65,85,.7); }}

  textarea.doc-text {{
    width:100%;
    min-height: 56vh;
    padding:12px;
    border:0;
    outline:none;
    resize:vertical;
    background:transparent;
    color:inherit;
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
    line-height:1.5;
  }}

  /* Markdown styling (preview) */
  .markdown-body h1, .markdown-body h2, .markdown-body h3 {{
    margin-top: 18px;
    margin-bottom: 10px;
    font-weight: 900;
    letter-spacing: -0.01em;
  }}
  .markdown-body h2 {{ font-size: 18px; }}
  .markdown-body h3 {{ font-size: 15px; }}
  .markdown-body p {{ margin: 10px 0; line-height: 1.65; }}
  .markdown-body ul, .markdown-body ol {{ padding-left: 22px; margin: 10px 0; }}
  .markdown-body li {{ margin: 6px 0; }}
  .markdown-body pre {{
    overflow:auto;
    padding: 12px;
    border-radius: 14px;
    border:1px solid rgba(148,163,184,.25);
    background: rgba(2,6,23,.04);
  }}
  body.dark-mode .markdown-body pre {{
    background: rgba(2,6,23,.55);
    border-color: rgba(51,65,85,.9);
  }}
  .markdown-body code {{
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
    font-size: 13px;
  }}
  .markdown-body table {{
    width:100%;
    border-collapse: collapse;
    margin: 12px 0;
    overflow:hidden;
    border-radius: 14px;
    border:1px solid rgba(148,163,184,.25);
  }}
  .markdown-body th, .markdown-body td {{
    padding: 10px 10px;
    border-bottom:1px solid rgba(148,163,184,.18);
    text-align:left;
    vertical-align: top;
  }}
  body.dark-mode .markdown-body table {{ border-color: rgba(51,65,85,.9); }}
  body.dark-mode .markdown-body th, body.dark-mode .markdown-body td {{ border-bottom-color: rgba(51,65,85,.7); }}
</style>

<div class="page-container">
  <section class="page-section">
    <h1>{escape(_t("doc.h1_edit"))}</h1>

    <form method="post" class="form-card" id="docForm">
      {csrf_html}

      <div class="form-row">
        <label for="title">{escape(_t("doc.title"))}</label>
        <input id="title" name="title" value="{escape(_norm(d.get("title")))}" required />
      </div>

      <div class="form-row">
        <label for="space_id">{escape(_t("doc.space"))}</label>
        <select id="space_id" name="space_id" required>
          {space_options}
        </select>
      </div>

      <div class="form-row">
        <label for="visibility_mode">{escape(_t("doc.visibility_mode"))}</label>
        <select id="visibility_mode" name="visibility_mode">
          <option value="inherit" {"selected" if current_vis_mode=="inherit" else ""}>{escape(_t("doc.vis_inherit"))}</option>
          <option value="all" {"selected" if current_vis_mode=="all" else ""}>{escape(_t("doc.vis_all"))}</option>
          <option value="departments" {"selected" if current_vis_mode=="departments" else ""}>{escape(_t("doc.vis_depts"))}</option>
        </select>
      </div>

      <div class="form-row">
        <label for="allowed_departments">{escape(_t("doc.allowed_depts"))}</label>
        <input id="allowed_departments" name="allowed_departments" value="{escape(allowed_csv)}" placeholder="{escape(_t("doc.allowed_depts_ph"))}" />
      </div>

      <div class="form-row">
        <label>{escape(_t("doc.content"))}</label>

        <div class="edit-shell" style="margin-top:6px;">
          <div class="edit-box">
            <div class="edit-hd">
              <span>{escape(_t("doc.write"))}</span>
              <span class="muted" style="font-size:12px;">Markdown</span>
            </div>
            <div style="padding:0;">
              <textarea class="doc-text" id="mdInput" name="content" rows="12" style="width:100%; resize:vertical;">{escape(_norm(d.get("content")))}</textarea>
            </div>
          </div>

          <div class="edit-box">
            <div class="edit-hd">
              <span>{escape(_t("doc.preview"))}</span>
              <span class="muted" style="font-size:12px;">Live</span>
            </div>
            <div style="padding:12px;" id="mdPreview" class="markdown-body"></div>
          </div>
        </div>
      </div>

      <div class="form-actions">
        <button class="btn btn-primary" type="submit">{escape(_t("doc.save"))}</button>
        <a class="btn" href="{escape(url_for("documentation.docs_view", doc_id=_norm(d.get("id"))))}">{escape(_t("doc.cancel"))}</a>
      </div>
    </form>

    <script>
      (function(){{
        const ta = document.getElementById("mdInput");
        const pv = document.getElementById("mdPreview");
        const title = document.getElementById("title");
        if(!ta || !pv) return;

        let t = null;

        async function render(){{
          const params = new URLSearchParams();
          params.set("title", title ? title.value : "");
          params.set("content", ta.value || "");
          try {{
            const res = await fetch("/docs/preview", {{
              method: "POST",
              headers: {{ "Content-Type": "application/x-www-form-urlencoded" }},
              body: params.toString(),
              credentials: "same-origin"
            }});
            const data = await res.json();
            pv.innerHTML = data.html || "";
          }} catch (e) {{
            const esc = (s) => (s||"").replace(/[&<>"']/g, m=>({{ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }}[m]));
            pv.innerHTML = "<div style='white-space:pre-wrap; line-height:1.55;'>" + esc(ta.value) + "</div>";
          }}
        }}

        function schedule(){{
          if(t) clearTimeout(t);
          t = setTimeout(render, 180);
        }}

        ta.addEventListener("input", schedule);
        if(title) title.addEventListener("input", schedule);
        render();
      }})();
    </script>

  </section>
</div>
"""
    return wrap_page(title=_t("doc.h1_edit"), active="docs", body_html=body_html)
@documentation_bp.route("/docs/delete/<doc_id>", methods=["POST"], strict_slashes=False)
@_csrf_exempt
@login_required
def docs_delete(doc_id: str):
    if not _can_manage():
        abort(403)

    docs = _load_json_list_tenant_first(_docs_file(), LEGACY_DOCS_FILE)
    did = _norm(doc_id)
    docs = [d for d in docs if _norm(d.get("id")) != did]
    _save_json_list(_docs_file(), docs)
    return redirect("/docs")


# -----------------------------
# ROUTES: Manage Spaces
# -----------------------------
@documentation_bp.route("/docs/spaces", strict_slashes=False)
@login_required
def spaces_home() -> str:
    if not _can_manage():
        abort(403)

    spaces, _docs = _load_spaces_docs(seed_docs=False)
    by_id = _spaces_index(spaces)
    kids = _spaces_children_map(spaces)

    def render_node(sid: str, depth: int) -> str:
        s = by_id.get(sid) or {}
        name = _space_label(s)
        slug = _norm(s.get("slug"))
        mode = (_norm(s.get("restrict_mode")).lower() or "inherit").strip()
        if mode not in {"inherit", "all", "departments"}:
            mode = "inherit"

        allowed = _normalize_allowed_departments(s.get("allowed_departments"))
        allowed_txt = ", ".join(allowed)
        rule_txt = (
            _t("spaces.rule_all")
            if mode == "all"
            else (_t("spaces.rule_dept") if mode == "departments" else _t("spaces.rule_inherit"))
        )
        indent = "&nbsp;" * (depth * 4)

        edit_url = url_for("documentation.spaces_edit", space_id=_norm(s.get("id")))
        del_url = url_for("documentation.spaces_delete", space_id=_norm(s.get("id")))

        delete_btn = f"""
<form method="post" action="{escape(del_url)}" style="display:inline;">
  {_csrf_input()}
  <button class="btn btn-small" type="submit" onclick="return confirm('{escape(_t("spaces.delete_confirm"))}')">{escape(_t("spaces.delete"))}</button>
</form>
""".strip()

        row = f"""
<div class="space-row">
  <div class="space-left">
    <div class="space-name">{indent}<strong>{escape(name)}</strong> <span class="muted">({escape(slug)})</span></div>
    <div class="muted" style="font-size:12px;">{escape(_t("spaces.rule_label"))}: <strong>{escape(rule_txt)}</strong>{(" • " + escape(_t("spaces.allowed_label")) + ": " + escape(allowed_txt)) if mode=="departments" else ""}</div>
  </div>
  <div class="space-actions">
    <a class="btn btn-small" href="{escape(edit_url)}">{escape(_t("spaces.edit"))}</a>
    {delete_btn}
  </div>
</div>
""".strip()

        children = kids.get(sid, [])
        children_sorted = sorted(children, key=lambda x: _space_label(by_id.get(x) or {}).lower())
        child_html = "\n".join([render_node(cid, depth + 1) for cid in children_sorted])

        return row + ("\n" + child_html if child_html else "")

    roots = kids.get("", [])
    roots_sorted = sorted(roots, key=lambda x: _space_label(by_id.get(x) or {}).lower())
    tree_html = "\n".join([render_node(rid, 0) for rid in roots_sorted]) or f"<div class='muted'>{escape(_t('spaces.no_spaces'))}</div>"

    new_url = url_for("documentation.spaces_new")

    body_html = f"""
<style>
  .space-row {{
    display:flex;
    justify-content:space-between;
    gap:10px;
    align-items:flex-start;
    border: 1px solid rgba(148,163,184,.35);
    background: rgba(255,255,255,.88);
    border-radius: 14px;
    padding: 10px 12px;
    margin-bottom: 10px;
  }}
  body.dark-mode .space-row {{
    background: rgba(2,6,23,.88);
    border-color: rgba(51,65,85,.85);
  }}
  .space-actions {{
    display:flex;
    gap:8px;
    flex-wrap:wrap;
    justify-content:flex-end;
  }}
</style>

<div class="page-container">
  <section class="page-section">
    <div style="display:flex; justify-content:space-between; gap:10px; flex-wrap:wrap; align-items:flex-start;">
      <div>
        <h1>{escape(_t("spaces.h1"))}</h1>
        <p class="subtitle">{escape(_t("spaces.subtitle"))}</p>
      </div>
      <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
        <a class="btn" href="/docs">{escape(_t("docs.back_to_docs"))}</a>
        <a class="btn btn-primary" href="{escape(new_url)}">{escape(_t("spaces.new_space"))}</a>
      </div>
    </div>

    <div style="margin-top:12px;">
      {tree_html}
    </div>
  </section>
</div>
"""
    return wrap_page(title=_t("spaces.h1"), active="docs", body_html=body_html)


@documentation_bp.route("/docs/spaces/new", methods=["GET", "POST"], strict_slashes=False)
@_csrf_exempt
@login_required
def spaces_new() -> str:
    if not _can_manage():
        abort(403)

    spaces, _docs = _load_spaces_docs(seed_docs=False)

    if request.method == "POST":
        name = _norm(request.form.get("name")) or "Space"
        slug = _slugify(_norm(request.form.get("slug")) or name)
        parent_id = _norm(request.form.get("parent_id"))

        restrict_mode = (_norm(request.form.get("restrict_mode")).lower() or "all").strip()
        if restrict_mode not in {"inherit", "all", "departments"}:
            restrict_mode = "all"

        allowed_departments = _parse_allowed_departments_csv(_norm(request.form.get("allowed_departments")))
        if restrict_mode != "departments":
            allowed_departments = []

        existing_slugs = {(_norm(s.get("slug")).lower()) for s in spaces if _norm(s.get("slug"))}
        base_slug = slug
        i = 2
        while slug in existing_slugs:
            slug = f"{base_slug}-{i}"
            i += 1

        who = _current_username()
        now = _now_z()

        spaces.append(
            {
                "id": _new_id("space"),
                "parent_id": parent_id,
                "name": name,
                "slug": slug,
                "description": "",
                "restrict_mode": restrict_mode,
                "allowed_departments": allowed_departments,
                "created_at": now,
                "updated_at": now,
                "created_by": who,
                "updated_by": who,
            }
        )
        _save_json_list(_spaces_file(), spaces)
        return redirect(url_for("documentation.spaces_home"))

    csrf_html = _csrf_input()
    parent_options = _build_space_tree_options(spaces, selected_id=_norm(request.args.get("parent_id")), include_blank=True)

    body_html = f"""
<div class="page-container">
  <section class="page-section">
    <h1>{escape(_t("space.h1_new"))}</h1>

    <form method="post" class="form-card">
      {csrf_html}

      <div class="form-row">
        <label for="name">{escape(_t("space.name"))}</label>
        <input id="name" name="name" required />
      </div>

      <div class="form-row">
        <label for="slug">{escape(_t("space.slug"))}</label>
        <input id="slug" name="slug" placeholder="{escape(_t("space.slug_ph"))}" />
      </div>

      <div class="form-row">
        <label for="parent_id">{escape(_t("space.parent"))}</label>
        <select id="parent_id" name="parent_id">
          {parent_options}
        </select>
      </div>

      <div class="form-row">
        <label for="restrict_mode">{escape(_t("space.visibility_rule"))}</label>
        <select id="restrict_mode" name="restrict_mode">
          <option value="all" selected>{escape(_t("space.rule_all_default"))}</option>
          <option value="inherit">{escape(_t("space.rule_inherit_parent"))}</option>
          <option value="departments">{escape(_t("space.rule_restrict_depts"))}</option>
        </select>
      </div>

      <div class="form-row">
        <label for="allowed_departments">{escape(_t("space.allowed_depts"))}</label>
        <input id="allowed_departments" name="allowed_departments" placeholder="{escape(_t("space.allowed_depts_ph"))}" />
      </div>

      <div class="form-actions">
        <button class="btn btn-primary" type="submit">{escape(_t("doc.create"))}</button>
        <a class="btn" href="{escape(url_for("documentation.spaces_home"))}">{escape(_t("doc.cancel"))}</a>
      </div>
    </form>
  </section>
</div>
"""
    return wrap_page(title=_t("space.h1_new"), active="docs", body_html=body_html)


@documentation_bp.route("/docs/spaces/edit/<space_id>", methods=["GET", "POST"], strict_slashes=False)
@_csrf_exempt
@login_required
def spaces_edit(space_id: str) -> str:
    if not _can_manage():
        abort(403)

    spaces, _docs = _load_spaces_docs(seed_docs=False)
    s = _find(spaces, space_id)
    if not s:
        return redirect(url_for("documentation.spaces_home"))

    if request.method == "POST":
        s["name"] = _norm(request.form.get("name")) or "Space"
        slug = _slugify(_norm(request.form.get("slug")) or s["name"])

        existing_slugs = {
            (_norm(x.get("slug")).lower())
            for x in spaces
            if _norm(x.get("slug")) and _norm(x.get("id")) != _norm(s.get("id"))
        }
        base_slug = slug
        i = 2
        while slug in existing_slugs:
            slug = f"{base_slug}-{i}"
            i += 1
        s["slug"] = slug

        parent_id = _norm(request.form.get("parent_id"))
        if parent_id == _norm(s.get("id")):
            parent_id = _norm(s.get("parent_id"))
        s["parent_id"] = parent_id

        restrict_mode = (_norm(request.form.get("restrict_mode")).lower() or "all").strip()
        if restrict_mode not in {"inherit", "all", "departments"}:
            restrict_mode = "all"
        s["restrict_mode"] = restrict_mode

        allowed_departments = _parse_allowed_departments_csv(_norm(request.form.get("allowed_departments")))
        s["allowed_departments"] = allowed_departments if restrict_mode == "departments" else []

        s["updated_at"] = _now_z()
        s["updated_by"] = _current_username()

        _save_json_list(_spaces_file(), spaces)
        return redirect(url_for("documentation.spaces_home"))

    csrf_html = _csrf_input()
    parent_options = _build_space_tree_options(spaces, selected_id=_norm(s.get("parent_id")), include_blank=True)

    restrict_mode = (_norm(s.get("restrict_mode")).lower() or "all").strip()
    if restrict_mode not in {"inherit", "all", "departments"}:
        restrict_mode = "all"

    allowed_departments = _normalize_allowed_departments(s.get("allowed_departments"))
    allowed_csv = ", ".join(allowed_departments)

    body_html = f"""
<div class="page-container">
  <section class="page-section">
    <h1>{escape(_t("space.h1_edit"))}</h1>

    <form method="post" class="form-card">
      {csrf_html}

      <div class="form-row">
        <label for="name">{escape(_t("space.name"))}</label>
        <input id="name" name="name" value="{escape(_norm(s.get("name")))}" required />
      </div>

      <div class="form-row">
        <label for="slug">{escape(_t("space.slug"))}</label>
        <input id="slug" name="slug" value="{escape(_norm(s.get("slug")))}" />
      </div>

      <div class="form-row">
        <label for="parent_id">{escape(_t("space.parent"))}</label>
        <select id="parent_id" name="parent_id">
          {parent_options}
        </select>
      </div>

      <div class="form-row">
        <label for="restrict_mode">{escape(_t("space.visibility_rule"))}</label>
        <select id="restrict_mode" name="restrict_mode">
          <option value="all" {"selected" if restrict_mode=="all" else ""}>{escape(_t("space.rule_all_default"))}</option>
          <option value="inherit" {"selected" if restrict_mode=="inherit" else ""}>{escape(_t("space.rule_inherit_parent"))}</option>
          <option value="departments" {"selected" if restrict_mode=="departments" else ""}>{escape(_t("space.rule_restrict_depts"))}</option>
        </select>
      </div>

      <div class="form-row">
        <label for="allowed_departments">{escape(_t("space.allowed_depts"))}</label>
        <input id="allowed_departments" name="allowed_departments" value="{escape(allowed_csv)}" placeholder="{escape(_t("space.allowed_depts_ph"))}" />
      </div>

      <div class="form-actions">
        <button class="btn btn-primary" type="submit">{escape(_t("doc.save"))}</button>
        <a class="btn" href="{escape(url_for("documentation.spaces_home"))}">{escape(_t("doc.cancel"))}</a>
      </div>
    </form>
  </section>
</div>
"""
    return wrap_page(title=_t("space.h1_edit"), active="docs", body_html=body_html)


@documentation_bp.route("/docs/spaces/delete/<space_id>", methods=["POST"], strict_slashes=False)
@_csrf_exempt
@login_required
def spaces_delete(space_id: str):
    if not _can_manage():
        abort(403)

    spaces = _load_json_list_tenant_first(_spaces_file(), LEGACY_SPACES_FILE)
    spaces, _docs, repaired = _repair_spaces_and_docs(spaces, [])
    if repaired:
        _save_json_list(_spaces_file(), spaces)

    sid = _norm(space_id)

    by_id = _spaces_index(spaces)
    s = by_id.get(sid) or {}
    parent_id = _norm(s.get("parent_id"))

    for sp in spaces:
        if _norm(sp.get("parent_id")) == sid:
            sp["parent_id"] = parent_id

    spaces = [sp for sp in spaces if _norm(sp.get("id")) != sid]
    _save_json_list(_spaces_file(), spaces)

    return redirect(url_for("documentation.spaces_home"))
