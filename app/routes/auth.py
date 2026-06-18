"""Authentication routes."""
from datetime import datetime, timezone
from flask import Blueprint, render_template, redirect, url_for, flash, request, session, g
from app.db import query, execute
from app.auth import check_password, _hash_password

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if g.get("current_user"):
        return redirect(url_for("dashboard.index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = query("SELECT * FROM users WHERE username=? AND is_active=1",
                     (username,), one=True)
        if user and check_password(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session.permanent = bool(request.form.get("remember"))
            # Regenerate CSRF
            import secrets
            session["csrf_token"] = secrets.token_hex(32)
            execute("UPDATE users SET last_login=? WHERE id=?",
                    (datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), user["id"]))
            flash(f"Welcome back, {user['full_name'] or user['username']}!", "success")
            next_page = request.args.get("next")
            return redirect(next_page or url_for("dashboard.index"))

        flash("Invalid username or password.", "danger")

    return render_template("auth/login.html")


@auth_bp.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
