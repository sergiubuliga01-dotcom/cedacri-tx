"""Fraud & notification alert routes."""
from flask import Blueprint, render_template, redirect, url_for, flash, request, g
from app.auth import login_required
from app.db import query, execute
from app.helpers import utcnow

alerts_bp = Blueprint("alerts", __name__, url_prefix="/alerts")


@alerts_bp.route("/")
@login_required
def index():
    severity = request.args.get("severity", "")
    resolved = request.args.get("resolved", "false") == "true"

    where, params = ["is_resolved=?"], [1 if resolved else 0]
    if severity:
        where.append("severity=?"); params.append(severity)

    alerts = query(
        f"""SELECT fa.*, t.reference, t.amount, t.currency, t.sender_name
            FROM fraud_alerts fa LEFT JOIN transactions t ON t.id=fa.transaction_id
            WHERE {' AND '.join(where)} ORDER BY fa.created_at DESC""",
        params
    )
    stats = {
        "open":     query("SELECT COUNT(*) n FROM fraud_alerts WHERE is_resolved=0", one=True)["n"],
        "critical": query("SELECT COUNT(*) n FROM fraud_alerts WHERE severity='CRITICAL' AND is_resolved=0", one=True)["n"],
        "high":     query("SELECT COUNT(*) n FROM fraud_alerts WHERE severity='HIGH' AND is_resolved=0", one=True)["n"],
        "medium":   query("SELECT COUNT(*) n FROM fraud_alerts WHERE severity='MEDIUM' AND is_resolved=0", one=True)["n"],
    }
    return render_template("alerts/index.html",
                           alerts=alerts, stats=stats,
                           severity=severity, resolved=resolved)


@alerts_bp.route("/<int:alert_id>/resolve", methods=["POST"])
@login_required
def resolve(alert_id):
    note = request.form.get("note", "Reviewed and cleared.").strip()
    execute("""UPDATE fraud_alerts SET is_resolved=1, resolved_by_id=?,
               resolved_at=?, resolution_note=? WHERE id=?""",
            (g.current_user["id"], utcnow(), note, alert_id))
    flash("Alert resolved.", "success")
    return redirect(url_for("alerts.index"))


@alerts_bp.route("/notifications")
@login_required
def notifications():
    user_id = g.current_user["id"]
    notifs  = query(
        "SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 50",
        (user_id,)
    )
    execute("UPDATE notifications SET is_read=1 WHERE user_id=? AND is_read=0", (user_id,))
    return render_template("alerts/notifications.html", notifications=notifs)
