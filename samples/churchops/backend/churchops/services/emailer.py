# backend/churchops/services/emailer.py

from __future__ import annotations

import html
import os
import smtplib
from email.message import EmailMessage
from typing import List, Optional, Tuple


def _split_addrs(value: str) -> List[str]:
    """Split comma/semicolon-separated email addresses into a clean list."""
    parts: List[str] = []
    for chunk in (value or "").replace(";", ",").split(","):
        addr = chunk.strip()
        if addr:
            parts.append(addr)
    return parts


def _smtp_config() -> Tuple[str, int, str, str, str]:
    """
    Required env vars:
      CHURCHOPS_SMTP_HOST
      CHURCHOPS_SMTP_PORT   (default: 587)
      CHURCHOPS_SMTP_USER
      CHURCHOPS_SMTP_PASS

    Optional env vars:
      CHURCHOPS_EMAIL_FROM  (defaults to SMTP_USER)
    """
    host = (os.environ.get("CHURCHOPS_SMTP_HOST") or "").strip()
    port_str = (os.environ.get("CHURCHOPS_SMTP_PORT") or "587").strip()
    user = (os.environ.get("CHURCHOPS_SMTP_USER") or "").strip()
    pwd = os.environ.get("CHURCHOPS_SMTP_PASS") or ""
    from_addr = (os.environ.get("CHURCHOPS_EMAIL_FROM") or user).strip()

    missing = []
    if not host:
        missing.append("CHURCHOPS_SMTP_HOST")
    if not user:
        missing.append("CHURCHOPS_SMTP_USER")
    if not pwd:
        missing.append("CHURCHOPS_SMTP_PASS")

    if missing:
        raise RuntimeError("Email not configured; missing env vars: " + ", ".join(missing))

    try:
        port = int(port_str)
    except ValueError as exc:
        raise RuntimeError(f"Invalid CHURCHOPS_SMTP_PORT: {port_str}") from exc

    if not from_addr:
        from_addr = user

    return host, port, user, pwd, from_addr


def _send_email(
    *,
    to_addr: str,
    subject: str,
    body_text: str,
    body_html: Optional[str] = None,
    reply_to: Optional[str] = None,
    bcc_raw: str = "",
) -> None:
    host, port, user, pwd, from_addr = _smtp_config()

    to_addr = (to_addr or "").strip()
    if not to_addr:
        raise RuntimeError("Email send failed: missing to_addr")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_addr

    if reply_to:
        rt = reply_to.strip()
        if rt:
            msg["Reply-To"] = rt

    bcc_list = _split_addrs(bcc_raw)
    if bcc_list:
        msg["Bcc"] = ", ".join(bcc_list)

    # Always include plain-text
    msg.set_content(body_text)

    # Optional HTML alternative
    if body_html:
        msg.add_alternative(body_html, subtype="html")

    with smtplib.SMTP(host, port, timeout=25) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
        smtp.login(user, pwd)
        smtp.send_message(msg)


def send_demo_request_email(
    *,
    subject: str,
    body: str,
    reply_to: Optional[str] = None,
) -> None:
    """
    Sends an email notification for demo / early-access requests.

    Required env vars:
      CHURCHOPS_SMTP_HOST
      CHURCHOPS_SMTP_PORT
      CHURCHOPS_SMTP_USER
      CHURCHOPS_SMTP_PASS
      CHURCHOPS_DEMO_NOTIFY_TO

    Optional env vars:
      CHURCHOPS_EMAIL_FROM        (defaults to SMTP_USER)
      CHURCHOPS_DEMO_NOTIFY_BCC   (comma/semicolon-separated list)
    """
    to_addr = (os.environ.get("CHURCHOPS_DEMO_NOTIFY_TO") or "").strip()
    if not to_addr:
        raise RuntimeError("Email not configured; missing env vars: CHURCHOPS_DEMO_NOTIFY_TO")

    bcc_raw = (os.environ.get("CHURCHOPS_DEMO_NOTIFY_BCC") or "").strip()

    _send_email(
        to_addr=to_addr,
        subject=subject,
        body_text=body,
        body_html=None,
        reply_to=reply_to,
        bcc_raw=bcc_raw,
    )


def send_password_reset_email(
    *,
    to_addr: str,
    reset_url: str,
    tenant_slug: str | None = None,
    username: str | None = None,
) -> None:
    """
    Send a password reset email.

    SMTP env vars are the same as send_demo_request_email.

    Optional env vars:
      CHURCHOPS_EMAIL_FROM  (defaults to SMTP_USER)
    """
    t = (tenant_slug or "").strip()
    u = (username or "").strip()
    reset_url = (reset_url or "").strip()

    subject = "ChurchOps • Set your password"

    lines: List[str] = []
    lines.append("Use this link to set your password for your ChurchOps account.")
    if u:
        lines.append(f"Username: {u}")
    if t:
        lines.append(f"Tenant: {t}")
    lines.append("")
    lines.append("Use this link to set a new password:")
    lines.append(reset_url)
    lines.append("")
    lines.append("If you did not request this, you can ignore this email.")
    lines.append("This link will expire.")

    # HTML version (clickable button + fallback link)
    esc_url = html.escape(reset_url, quote=True)
    esc_user = html.escape(u) if u else ""
    esc_tenant = html.escape(t) if t else ""

    meta_bits: List[str] = []
    if esc_user:
        meta_bits.append(f"<div><b>Username:</b> {esc_user}</div>")
    if esc_tenant:
        meta_bits.append(f"<div><b>Tenant:</b> {esc_tenant}</div>")
    meta_html = "\n".join(meta_bits)

    body_html = f"""\
<!doctype html>
<html>
  <body style="margin:0;padding:0;background:#f6f7fb;font-family:Arial,Helvetica,sans-serif;">
    <div style="max-width:640px;margin:0 auto;padding:24px;">
      <div style="background:#ffffff;border:1px solid #e5e7eb;border-radius:16px;padding:22px;">
        <div style="font-weight:900;font-size:18px;margin-bottom:6px;">ChurchOps</div>
        <div style="color:#6b7280;font-size:14px;margin-bottom:16px;">Set your password</div>

        <div style="font-size:15px;line-height:1.5;color:#111827;margin-bottom:14px;">
          Use this link to set your password for your ChurchOps account.
        </div>

        {meta_html}

        <div style="margin:18px 0 16px;">
          <a href="{esc_url}"
             style="display:inline-block;background:#5b21ff;color:#ffffff;text-decoration:none;
                    padding:12px 16px;border-radius:12px;font-weight:800;">
            Set your password
          </a>
        </div>

        <div style="font-size:13px;line-height:1.5;color:#6b7280;margin-top:6px;">
          If the button doesn’t work, copy and paste this link into your browser:
        </div>
        <div style="word-break:break-all;margin-top:6px;font-size:13px;">
          <a href="{esc_url}" style="color:#2563eb;text-decoration:underline;">{esc_url}</a>
        </div>

        <div style="margin-top:18px;font-size:13px;color:#6b7280;line-height:1.5;">
          If you did not request this, you can ignore this email. This link will expire.
        </div>
      </div>
    </div>
  </body>
</html>
"""

    _send_email(
        to_addr=to_addr,
        subject=subject,
        body_text="\n".join(lines).strip() + "\n",
        body_html=body_html,
        reply_to=None,
        bcc_raw="",
    )