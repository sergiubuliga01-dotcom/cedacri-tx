"""
Session-based authentication.
Replaces Flask-Login with a pure stdlib + Flask implementation.
"""
import hashlib
import os
import hmac
from functools import wraps
from flask import session, redirect, url_for, flash, g, request
from app.db import query


def _hash_password(password: str) -> str:
    salt = os.urandom(16).hex()
    hashed = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260_000).hex()
    return f"{salt}${hashed}"


def check_password(stored_hash: str, password: str) -> bool:
    try:
        salt, hashed = stored_hash.split("$", 1)
        expected = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260_000).hex()
        return hmac.compare_digest(hashed, expected)
    except Exception:
        return False


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return query("SELECT * FROM users WHERE id=? AND is_active=1", (user_id,), one=True)


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("auth.login", next=request.url))
        return f(*args, **kwargs)
    return decorated


def approver_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user or user["role"] not in ("admin", "approver"):
            flash("You do not have permission to perform this action.", "danger")
            return redirect(url_for("dashboard.index"))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user or user["role"] != "admin":
            flash("Admin access required.", "danger")
            return redirect(url_for("dashboard.index"))
        return f(*args, **kwargs)
    return decorated


def inject_user():
    """Before-request hook: attach current_user to g."""
    g.current_user = get_current_user()
    if g.current_user:
        unread = query(
            "SELECT COUNT(*) as n FROM notifications WHERE user_id=? AND is_read=0",
            (g.current_user["id"],), one=True
        )
        g.unread_notifications = unread["n"] if unread else 0
    else:
        g.unread_notifications = 0
