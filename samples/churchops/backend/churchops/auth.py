# backend/churchops/auth.py

from __future__ import annotations

from flask_login import LoginManager
from ..models import db, User  # our SQLAlchemy User model
from churchops.config import DB_PATH
import sqlite3
from werkzeug.security import generate_password_hash


ALLOWED_ROLES = ("admin", "pastor", "hod", "minister", "viewer")

login_manager = LoginManager()
login_manager.login_view = "auth.login"


@login_manager.user_loader
def load_user(user_id: str):
    """
    Flask-Login user loader: given a user ID stored in the session,
    return the corresponding User object from the database.
    """
    try:
        # our User.id is an Integer primary key
        return User.query.get(int(user_id))
    except (ValueError, TypeError):
        return None


def create_user(username: str, password: str, role: str = "pastor", department: str | None = None):
    if not username:
        raise ValueError("Username is required")

    existing = User.query.filter_by(username=username).first()
    if existing:
        raise ValueError(f"User '{username}' already exists")

    user = User(
        username=username,
        password_hash=generate_password_hash(password),
        role=role,
        department=department or "",
    )

    db.session.add(user)
    db.session.commit()
    return user
    return row
