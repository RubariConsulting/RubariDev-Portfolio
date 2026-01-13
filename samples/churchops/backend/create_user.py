# backend/create_user.py

from __future__ import annotations

import argparse
import secrets
import string
from getpass import getpass

from churchops import create_app
from models import db
from churchops.auth import create_user


ALLOWED_ROLES = ("admin", "pastor", "hod", "minister", "viewer")


def _gen_password(length: int = 16) -> str:
    # Strong password: letters + digits + safe symbols
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*_-+=?"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def _prompt_nonempty(prompt: str) -> str:
    return input(prompt).strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a ChurchOps user")
    parser.add_argument("--demo", action="store_true", help="Create a safe demo user (non-admin).")
    parser.add_argument("--username", help="Username to create (e.g. admin, pastor, demo)")
    parser.add_argument("--role", choices=ALLOWED_ROLES, help=f"Role: {', '.join(ALLOWED_ROLES)}")
    parser.add_argument("--department", default="", help="Department (required for hod; optional for minister/viewer)")
    parser.add_argument(
        "--url",
        default="https://getchurchops.com/login",
        help="Login URL to show after creation (default: prod URL)",
    )
    parser.add_argument("--force-password", action="store_true", help="Prompt for password even in --demo mode")
    args = parser.parse_args()

    # Create app + push context so SQLAlchemy queries work
    app = create_app()

    with app.app_context():
        # Ensure tables exist (keeps your current behaviour)
        db.create_all()

        print("Create a ChurchOps user")

        # -------- DEMO MODE (safe defaults) --------
        if args.demo:
            username = (args.username or "demo").strip()
            role = (args.role or "viewer").strip().lower()

            if role not in ("viewer", "minister"):
                print("DEMO users must be 'viewer' or 'minister' (never admin/pastor/hod).")
                return

            # auto-generate unless user explicitly wants to type it
            if args.force_password:
                password = getpass("Password: ")
                confirm = getpass("Confirm password: ")
                if not password:
                    print("Password is required.")
                    return
                if password != confirm:
                    print("Passwords do not match.")
                    return
            else:
                password = _gen_password()

            department = (args.department or "").strip()

            try:
                user = create_user(username, password, role=role, department=department)
            except ValueError as ex:
                print(str(ex))
                return

            print(f"\n✅ DEMO user '{user.username}' created with role '{user.role}'.")
            print(f"Login URL: {args.url}")
            print(f"Username: {username}")
            print(f"Password: {password}")
            print("\nTip: Change/reset demo password anytime by re-running with --demo --force-password.")
            return

        # -------- NORMAL MODE --------
        username = (args.username or _prompt_nonempty("Username (e.g. admin or pastor): ")).strip()
        if not username:
            print("Username is required.")
            return

        role = (
            args.role
            or (input("Role [admin/pastor/hod/minister/viewer] (default=pastor): ").strip().lower() or "pastor")
        )
        if role not in ALLOWED_ROLES:
            print(f"Role must be one of: {', '.join(ALLOWED_ROLES)}")
            return

        department = (args.department or "").strip()
        if role == "hod" and not department:
            department = input("Department (required for HOD): ").strip()
            if not department:
                print("Department is required for HOD.")
                return

        password = getpass("Password: ")
        confirm = getpass("Confirm password: ")
        if not password:
            print("Password is required.")
            return
        if password != confirm:
            print("Passwords do not match.")
            return

        try:
            user = create_user(username, password, role=role, department=department)
        except ValueError as ex:
            print(str(ex))
            return

        print(f"\n✅ User '{user.username}' created with role '{user.role}'.")
        print(f"Login URL: {args.url}")


if __name__ == "__main__":
    main()