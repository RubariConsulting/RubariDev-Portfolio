# backend/churchops/routes/marketing.py

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import os
import re
import time
from typing import Dict, List

from flask import (
    Blueprint,
    render_template,
    request,
    flash,
    redirect,
    url_for,
    current_app,
    session,
)
from flask_login import current_user

from churchops.i18n import SUPPORTED as I18N_SUPPORTED
from churchops.models import DemoRequest, db
from churchops.services.emailer import send_demo_request_email


HERE = Path(__file__).resolve()
PROJECT_ROOT = HERE.parents[3]
FRONTEND_DIR = PROJECT_ROOT / "frontend" / "marketing"

marketing_bp = Blueprint(
    "marketing",
    __name__,
    template_folder=str(FRONTEND_DIR / "templates"),
    static_folder=str(FRONTEND_DIR / "static"),
    static_url_path="/static/marketing",
)

# -----------------------------
# Language helpers (marketing)
# -----------------------------


def _norm_lang(v: str) -> str:
    """
    Normalize lang codes:
      - 'fr-CA' / 'fr_CA' -> 'fr'
      - 'en-US' -> 'en'
      - unknown/empty -> 'en'
    """
    raw = (v or "").strip().lower()
    if not raw:
        return "en"
    raw = raw.replace("_", "-")
    base = raw.split("-")[0].strip()
    return base if base in I18N_SUPPORTED else "en"


def _safe_next_path(nxt: str | None) -> str:
    """
    Only allow relative paths for redirects to avoid open-redirect issues.
    """
    n = (nxt or "").strip()
    if not n:
        return "/"
    if not n.startswith("/"):
        return "/"
    return n


@marketing_bp.get("/set-lang/<code>")
def set_lang(code: str):
    """
    Sets session['lang'] and redirects back.
    NOTE: This avoids conflicting with the app-level /lang/<code> route.
    Templates can link to: /set-lang/fr?next=/features
    """
    session["lang"] = _norm_lang(code)
    nxt = request.args.get("next")
    return redirect(_safe_next_path(nxt))


@marketing_bp.app_template_global()
def marketing_lang_url(code: str, next_url: str | None = None) -> str:
    """
    Template helper (optional): {{ marketing_lang_url('fr') }}
    """
    nxt = next_url
    if not nxt:
        try:
            nxt = (request.full_path or request.path or "/").strip()
            if nxt.endswith("?"):
                nxt = nxt[:-1]
        except Exception:
            nxt = "/"
    return url_for("marketing.set_lang", code=_norm_lang(code), next=_safe_next_path(nxt))


# -----------------------------
# Lightweight rate limiting
# -----------------------------
# NOTE: In-memory limiter (good for now; protects against casual abuse/bots).
# If you later run multiple gunicorn workers, consider Redis-based limiting.
_RATE_IP: Dict[str, List[float]] = {}
_RATE_EMAIL: Dict[str, List[float]] = {}

RL_WINDOW_SECONDS = 10 * 60   # 10 minutes
RL_MAX_PER_IP = 5            # max 5 posts per IP per window
RL_MAX_PER_EMAIL = 3         # max 3 posts per email per window


def _cleanup_rate_bucket(bucket: Dict[str, List[float]], cutoff: float) -> None:
    dead_keys = []
    for k, ts_list in bucket.items():
        newer = [t for t in ts_list if t >= cutoff]
        if newer:
            bucket[k] = newer
        else:
            dead_keys.append(k)
    for k in dead_keys:
        bucket.pop(k, None)


def _rate_limit_check(ip: str, email: str) -> bool:
    """
    Returns True if allowed, False if rate-limited.
    """
    now = time.time()
    cutoff = now - RL_WINDOW_SECONDS

    _cleanup_rate_bucket(_RATE_IP, cutoff)
    _cleanup_rate_bucket(_RATE_EMAIL, cutoff)

    ip_key = (ip or "").strip() or "unknown"
    email_key = (email or "").strip().lower() or "unknown"

    ip_hits = _RATE_IP.get(ip_key, [])
    email_hits = _RATE_EMAIL.get(email_key, [])

    if len(ip_hits) >= RL_MAX_PER_IP:
        return False
    if email_key != "unknown" and len(email_hits) >= RL_MAX_PER_EMAIL:
        return False

    ip_hits.append(now)
    _RATE_IP[ip_key] = ip_hits

    if email_key != "unknown":
        email_hits.append(now)
        _RATE_EMAIL[email_key] = email_hits

    return True


def _looks_like_url_or_email(text: str) -> bool:
    t = (text or "").strip().lower()
    if not t:
        return False
    if "@" in t:
        return True
    if t.startswith(("http://", "https://", "www.")):
        return True
    # crude domain-ish patterns (avoid blocking "St. Mary’s" by NOT keying off dots alone)
    if re.search(r"\b[a-z0-9-]+\.(com|org|net|ca|io|ng|uk|us)\b", t):
        return True
    return False


def _demo_booking_url() -> str:
    """
    Optional demo booking link (Calendly, Google appointment schedule, etc.)
    Set env var: CHURCHOPS_DEMO_BOOKING_URL
    """
    return (os.environ.get("CHURCHOPS_DEMO_BOOKING_URL", "") or "").strip()


@marketing_bp.get("/")
def home():
    if current_user.is_authenticated:
        return redirect("/app")
    return render_template("marketing/home.html")


@marketing_bp.get("/features")
def features():
    return render_template("marketing/features.html")


@marketing_bp.get("/pricing")
def pricing():
    return render_template("marketing/pricing.html")


@marketing_bp.get("/about")
def about():
    return render_template("marketing/about.html")


@marketing_bp.get("/book-demo")
def book_demo():
    url = _demo_booking_url()
    if url:
        return redirect(url)
    flash("Demo booking link is not set yet. Please email sales@rubariconsulting.com and we’ll schedule you.", "error")
    return redirect(url_for("marketing.contact"))


@marketing_bp.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "GET":
        return render_template("marketing/contact.html")

    # ---- POST ----
    church = (request.form.get("church") or "").strip()
    name = (request.form.get("name") or "").strip()
    role = (request.form.get("role") or "").strip()
    email = (request.form.get("email") or "").strip()
    phone = (request.form.get("phone") or "").strip()
    size = (request.form.get("size") or "").strip()
    message = (request.form.get("message") or "").strip()

    # Rate limiting (before any work)
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()
    if not _rate_limit_check(ip=ip, email=email):
        flash("You’ve recently submitted a request. Please try again in a few minutes.", "error")
        return render_template("marketing/contact.html"), 429

    # Required fields (match updated form)
    if not church or not name or not role or not email:
        flash("Please complete all required fields (church name, your name, role, and email).", "error")
        return render_template("marketing/contact.html"), 400

    # Basic sanity limits
    if len(church) > 160:
        flash("Church name is too long. Please shorten it and try again.", "error")
        return render_template("marketing/contact.html"), 400

    if _looks_like_url_or_email(church):
        flash("Please enter your church name (not a website or email).", "error")
        return render_template("marketing/contact.html"), 400

    if len(name) > 120:
        name = name[:120]

    if len(role) > 120:
        role = role[:120]

    if len(email) > 254:
        flash("Email looks invalid. Please check and try again.", "error")
        return render_template("marketing/contact.html"), 400

    if len(phone) > 40:
        phone = phone[:40]

    if len(size) > 40:
        size = size[:40]

    if len(message) > 2000:
        message = message[:2000]

    # De-dupe: same email + church within 30 minutes
    recent_cutoff = datetime.utcnow() - timedelta(minutes=30)

    existing = (
        DemoRequest.query.filter(
            DemoRequest.email == email,
            DemoRequest.church == church,
            DemoRequest.created_at >= recent_cutoff,
        )
        .order_by(DemoRequest.created_at.desc())
        .first()
    )

    phone_line = f"Phone: {phone}\n" if phone else ""

    # Store size safely without requiring DB schema changes:
    # - if your DemoRequest model has a `size` column later, you can wire it in.
    size_line = f"Approximate Church Size: {size}\n" if size else ""

    def _merge_message(existing_message: str | None) -> str | None:
        combined = (message or "").strip()
        prefix = (phone_line + size_line).strip()

        if not combined and existing_message:
            combined = existing_message.strip()

        if prefix and combined and prefix not in combined:
            return (prefix + "\n\n" + combined).strip()
        if prefix and not combined:
            return prefix.strip()

        if combined and size_line and "Approximate Church Size:" not in combined:
            # keep legacy behavior if size_line exists but prefix logic didn't apply
            return (size_line + "\n" + combined).strip()

        return combined or None

    if existing:
        existing.role = role or existing.role
        existing.message = _merge_message(existing.message)
        db.session.commit()
        return redirect(url_for("marketing.contact", sent="1"))

    demo = DemoRequest(
        name=name,
        email=email,
        church=church,
        role=role,
        message=_merge_message(None),
        user_agent=(request.headers.get("User-Agent") or "")[:255],
    )

    db.session.add(demo)
    db.session.commit()

    # Email notification
    subject = "New ChurchOps Early Access Request"
    body = (
        "New early access request received:\n\n"
        f"Church Name: {church}\n"
        f"Your Name: {name}\n"
        f"Role: {role}\n"
        f"Email: {email}\n"
        f"{phone_line}"
        f"{size_line}"
        "\n"
        "Notes:\n"
        f"{message}\n"
    ).strip() + "\n"

    try:
        # Polish: set Reply-To to the requester so you can reply directly from your inbox
        send_demo_request_email(subject=subject, body=body, reply_to=email)
    except Exception as e:
        current_app.logger.exception("Early access email failed: %s", e)

    return redirect(url_for("marketing.contact", sent="1"))


@marketing_bp.get("/site")
def site_public():
    return render_template("marketing/home.html")


@marketing_bp.route("/product")
def product():
    return render_template("marketing/product.html")


@marketing_bp.route("/company")
def company():
    return render_template("marketing/company.html")


@marketing_bp.route("/terms")
def terms():
    return render_template("marketing/terms.html")


@marketing_bp.route("/privacy")
def privacy():
    return render_template("marketing/privacy.html")