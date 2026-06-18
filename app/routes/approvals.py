"""Approval workflow routes."""
from flask import Blueprint, render_template, redirect, url_for, flash, request, g, abort
from app.auth import login_required, approver_required
from app.db import query, execute
from app.helpers import log_audit, utcnow

approvals_bp = Blueprint("approvals", __name__, url_prefix="/approvals")


@approvals_bp.route("/")
@login_required
@approver_required
def index():
    pending    = query("SELECT * FROM transactions WHERE requires_approval=1 AND status='PENDING' ORDER BY amount DESC")
    processing = query("SELECT * FROM transactions WHERE requires_approval=1 AND status='PROCESSING' ORDER BY amount DESC")
    flagged    = query("SELECT * FROM transactions WHERE status='FLAGGED' ORDER BY created_at DESC")
    return render_template("transactions/approvals.html",
                           pending=pending, processing=processing, flagged=flagged)


@approvals_bp.route("/<int:tx_id>/approve", methods=["POST"])
@login_required
@approver_required
def approve(tx_id):
    tx = query("SELECT * FROM transactions WHERE id=?", (tx_id,), one=True)
    if not tx:
        abort(404)
    if tx["status"] not in ("PENDING", "PROCESSING", "FLAGGED"):
        flash("Transaction cannot be approved in its current state.", "warning")
        return redirect(url_for("transactions.detail", tx_id=tx_id))

    comment  = request.form.get("comment", "Approved by reviewer.").strip()
    old_status = tx["status"]
    now      = utcnow()
    user_id  = g.current_user["id"]

    execute("""UPDATE transactions SET status='SETTLED', approved_by_id=?,
               approved_at=?, settled_at=?, updated_at=? WHERE id=?""",
            (user_id, now, now, now, tx_id))

    log_audit(tx_id, "APPROVED", old_value=old_status, new_value="APPROVED",
              comment=comment, user_id=user_id)
    log_audit(tx_id, "SETTLED", old_value="APPROVED", new_value="SETTLED", user_id=user_id)

    flash(f"Transaction approved and settled.", "success")
    return redirect(url_for("approvals.index"))


@approvals_bp.route("/<int:tx_id>/reject", methods=["POST"])
@login_required
@approver_required
def reject(tx_id):
    tx = query("SELECT * FROM transactions WHERE id=?", (tx_id,), one=True)
    if not tx:
        abort(404)
    reason = request.form.get("reason", "").strip()
    if not reason:
        flash("Rejection reason is required.", "danger")
        return redirect(url_for("transactions.detail", tx_id=tx_id))

    old_status = tx["status"]
    now = utcnow()
    execute("""UPDATE transactions SET status='REJECTED', rejection_reason=?, updated_at=? WHERE id=?""",
            (reason, now, tx_id))
    log_audit(tx_id, "REJECTED", old_value=old_status, new_value="REJECTED",
              comment=reason, user_id=g.current_user["id"])

    flash("Transaction rejected.", "warning")
    return redirect(url_for("approvals.index"))
