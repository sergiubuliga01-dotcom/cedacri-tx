"""Reconciliation routes."""
import random
from flask import Blueprint, render_template, redirect, url_for, flash, request, g
from app.auth import login_required
from app.db import query, execute
from app.helpers import log_audit, utcnow

reconciliation_bp = Blueprint("reconciliation", __name__, url_prefix="/reconciliation")

ISSUE_TYPES = ["AMOUNT_MISMATCH", "STATUS_MISMATCH", "MISSING_COUNTERPART",
               "DATE_DISCREPANCY", "FEE_MISMATCH"]


def _discrepancy(tx, issue):
    amt = tx["amount"]
    if issue == "AMOUNT_MISMATCH":
        delta = round(random.uniform(0.01, amt * 0.05), 2)
        return f"{amt:.2f} EUR", f"{amt+delta:.2f} EUR"
    if issue == "STATUS_MISMATCH":
        return "SETTLED", random.choice(["PROCESSING", "APPROVED"])
    if issue == "MISSING_COUNTERPART":
        return tx["reference"], "NOT_FOUND"
    if issue == "DATE_DISCREPANCY":
        return str(tx["value_date"] or tx["created_at"][:10]), "2024-01-01"
    if issue == "FEE_MISMATCH":
        fee = tx["fee"] or 0
        return f"{fee:.2f} EUR", f"{fee + random.uniform(1,50):.2f} EUR"
    return "expected", "actual"


@reconciliation_bp.route("/")
@login_required
def index():
    runs   = query("SELECT rr.*, u.username FROM reconciliation_runs rr "
                   "LEFT JOIN users u ON u.id=rr.run_by_id "
                   "ORDER BY rr.started_at DESC LIMIT 10")
    latest = runs[0] if runs else None
    items  = []
    if latest:
        items = query("""SELECT ri.*, t.reference FROM reconciliation_items ri
                         LEFT JOIN transactions t ON t.id=ri.transaction_id
                         WHERE ri.run_id=? AND ri.resolved=0""", (latest["id"],))
    return render_template("reconciliation/index.html",
                           runs=runs, latest=latest, items=items)


@reconciliation_bp.route("/run", methods=["POST"])
@login_required
def run_reconciliation():
    run_id = execute(
        "INSERT INTO reconciliation_runs (run_by_id, status, started_at) VALUES (?,?,?)",
        (g.current_user["id"], "RUNNING", utcnow())
    )
    txs = query("SELECT * FROM transactions WHERE status='SETTLED' LIMIT 60")
    total = len(txs)
    matched = mismatched = 0

    for tx in txs:
        if random.random() < 0.15:
            issue = random.choice(ISSUE_TYPES)
            exp, act = _discrepancy(tx, issue)
            execute(
                """INSERT INTO reconciliation_items
                   (run_id, transaction_id, status, issue_type, expected_value, actual_value)
                   VALUES (?,?,'MISMATCH',?,?,?)""",
                (run_id, tx["id"], issue, exp, act)
            )
            mismatched += 1
        else:
            matched += 1

    execute("""UPDATE reconciliation_runs SET status='COMPLETED', completed_at=?,
               total_checked=?, matched=?, mismatched=? WHERE id=?""",
            (utcnow(), total, matched, mismatched, run_id))

    flash(
        f"Reconciliation done: {matched} matched, {mismatched} mismatches out of {total}.",
        "success" if mismatched == 0 else "warning"
    )
    return redirect(url_for("reconciliation.index"))


@reconciliation_bp.route("/item/<int:item_id>/resolve", methods=["POST"])
@login_required
def resolve_item(item_id):
    item = query("SELECT * FROM reconciliation_items WHERE id=?", (item_id,), one=True)
    if not item:
        flash("Item not found.", "danger")
        return redirect(url_for("reconciliation.index"))
    notes = request.form.get("notes", "Manually resolved.").strip()
    now   = utcnow()
    execute("""UPDATE reconciliation_items SET resolved=1, resolved_by_id=?,
               resolved_at=?, notes=?, status='MANUAL_MATCH' WHERE id=?""",
            (g.current_user["id"], now, notes, item_id))
    if item["transaction_id"]:
        execute("UPDATE transactions SET is_reconciled=1, updated_at=? WHERE id=?",
                (now, item["transaction_id"]))
        log_audit(item["transaction_id"], "RECONCILED",
                  comment=f"Manual match: {notes}", user_id=g.current_user["id"])
    flash("Item resolved.", "success")
    return redirect(url_for("reconciliation.index"))
