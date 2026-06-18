"""
Cedacri International – Transaction Management Platform
Application factory – standalone Flask, no ORM dependencies.
"""
import os
import secrets
from flask import Flask, g

from app.db import init_db
from app.auth import inject_user


def create_app() -> Flask:
    app = Flask(__name__, instance_relative_config=True)

    # ── Config ────────────────────────────────────────────────────────────
    app.secret_key = os.environ.get("SECRET_KEY", "cedacri-dev-secret-CHANGE-in-prod-2024!")
    app.config["APPROVAL_THRESHOLD"] = float(os.environ.get("APPROVAL_THRESHOLD", "50000"))
    app.config["FRAUD_LARGE_AMOUNT"] = float(os.environ.get("FRAUD_LARGE_AMOUNT", "100000"))
    app.config["FRAUD_VELOCITY_WINDOW"] = int(os.environ.get("FRAUD_VELOCITY_WINDOW", "60"))
    app.config["FRAUD_VELOCITY_COUNT"] = int(os.environ.get("FRAUD_VELOCITY_COUNT", "5"))
    app.config["ITEMS_PER_PAGE"] = 20

    os.makedirs(app.instance_path, exist_ok=True)

    # ── Database setup ────────────────────────────────────────────────────
    with app.app_context():
        init_db()

    # ── Before-request hooks ──────────────────────────────────────────────
    app.before_request(inject_user)

    # ── CSRF token helper (simple double-submit pattern) ──────────────────
    @app.before_request
    def csrf_protect():
        from flask import request, abort, session
        if request.method == "POST":
            token = session.get("csrf_token")
            form_token = request.form.get("csrf_token")
            if not token or token != form_token:
                abort(403)

    @app.before_request
    def ensure_csrf_token():
        from flask import session
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)

    # ── Template globals ──────────────────────────────────────────────────
    @app.context_processor
    def inject_globals():
        from flask import session
        from app.helpers import tx_icon, status_color
        return {
            "current_user": g.get("current_user"),
            "unread_notifications": g.get("unread_notifications", 0),
            "csrf_token": lambda: session.get("csrf_token", ""),
            "app_name": "CedacriTX",
            "company": "Cedacri International",
            "tx_icon": tx_icon,
            "status_color": status_color,
        }

    # ── Register blueprints ───────────────────────────────────────────────
    from app.routes.auth       import auth_bp
    from app.routes.dashboard  import dashboard_bp
    from app.routes.transactions import transactions_bp
    from app.routes.approvals  import approvals_bp
    from app.routes.reconciliation import reconciliation_bp
    from app.routes.reports    import reports_bp
    from app.routes.alerts     import alerts_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(transactions_bp)
    app.register_blueprint(approvals_bp)
    app.register_blueprint(reconciliation_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(alerts_bp)

    return app
