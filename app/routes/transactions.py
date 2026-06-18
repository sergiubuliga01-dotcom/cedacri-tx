"""Transaction list, detail, create routes."""
import random
from datetime import datetime, timezone
from flask import (Blueprint, render_template, redirect, url_for,
                   flash, request, g, abort)
from app.auth import login_required
from app.db import query, execute
from app.helpers import generate_reference, log_audit, notify_user, paginate, utcnow, tx_icon, status_color
from app.fraud import run_fraud_checks, persist_alerts

transactions_bp = Blueprint("transactions", __name__, url_prefix="/transactions")

TX_TYPES    = ["SEPA", "SWIFT", "CARD", "INSTANT", "INTERNAL"]
TX_STATUSES = ["PENDING", "PROCESSING", "APPROVED", "SETTLED", "REJECTED", "FLAGGED"]
CURRENCIES  = ["EUR", "USD", "GBP", "CHF", "RON"]


def _build_query(args):
    """Build dynamic WHERE clause from filter args."""
    conditions, params = ["1=1"], []

    if q := args.get("q", "").strip():
        conditions.append("""(reference LIKE ? OR sender_account LIKE ? OR
                              receiver_account LIKE ? OR sender_name LIKE ? OR receiver_name LIKE ?)""")
        like = f"%{q}%"
        params.extend([like, like, like, like, like])

    for col in ("tx_type", "status", "currency"):
        if v := args.get(col):
            conditions.append(f"{col}=?")
            params.append(v)

    if v := args.get("amount_min"):
        try: conditions.append("amount>=?"); params.append(float(v))
        except ValueError: pass
    if v := args.get("amount_max"):
        try: conditions.append("amount<=?"); params.append(float(v))
        except ValueError: pass
    if v := args.get("date_from"):
        conditions.append("created_at>=?"); params.append(v)
    if v := args.get("date_to"):
        conditions.append("created_at<=?"); params.append(v + " 23:59:59")

    sort_map = {
        "created_at_desc": "created_at DESC",
        "created_at_asc":  "created_at ASC",
        "amount_desc":     "amount DESC",
        "amount_asc":      "amount ASC",
        "reference_asc":   "reference ASC",
    }
    order = sort_map.get(args.get("sort", "created_at_desc"), "created_at DESC")
    return " AND ".join(conditions), params, order


@transactions_bp.route("/")
@login_required
def list_transactions():
    page = request.args.get("page", 1, type=int)
    where, params, order = _build_query(request.args)
    rows = query(f"SELECT * FROM transactions WHERE {where} ORDER BY {order}", params)
    pag  = paginate(rows, page, per_page=20)
    return render_template("transactions/list.html",
                           transactions=pag["items"],
                           pagination=pag,
                           args=request.args,
                           tx_types=TX_TYPES,
                           tx_statuses=TX_STATUSES,
                           status_color=status_color,
                           tx_icon=tx_icon)


@transactions_bp.route("/<int:tx_id>")
@login_required
def detail(tx_id):
    tx = query("SELECT * FROM transactions WHERE id=?", (tx_id,), one=True)
    if not tx:
        abort(404)
    audit_logs = query("SELECT al.*, u.username, u.full_name FROM audit_logs al "
                       "LEFT JOIN users u ON u.id=al.user_id "
                       "WHERE al.transaction_id=? ORDER BY al.created_at DESC", (tx_id,))
    documents  = query("SELECT td.*, u.username FROM transaction_documents td "
                       "LEFT JOIN users u ON u.id=td.uploaded_by_id "
                       "WHERE td.transaction_id=? ORDER BY td.uploaded_at DESC", (tx_id,))
    fraud_alerts = query("SELECT * FROM fraud_alerts WHERE transaction_id=? ORDER BY created_at DESC", (tx_id,))

    STATUS_STEPS  = ["PENDING", "PROCESSING", "APPROVED", "SETTLED"]
    current_step  = STATUS_STEPS.index(tx["status"]) if tx["status"] in STATUS_STEPS else -1

    return render_template("transactions/detail.html",
                           tx=tx, audit_logs=audit_logs, documents=documents,
                           fraud_alerts=fraud_alerts,
                           status_steps=STATUS_STEPS, current_step=current_step,
                           status_color=status_color, tx_icon=tx_icon)


@transactions_bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    if request.method == "POST":
        try:
            amount = float(request.form["amount"])
            if amount <= 0:
                raise ValueError
        except (KeyError, ValueError):
            flash("Please enter a valid positive amount.", "danger")
            return render_template("transactions/create.html", tx_types=TX_TYPES, currencies=CURRENCIES)

        user = g.current_user
        threshold = 50_000
        ref  = generate_reference()
        tx_type   = request.form.get("tx_type", "SEPA")
        currency  = request.form.get("currency", "EUR")
        needs_approval = 1 if amount >= threshold else 0

        tx_id = execute(
            """INSERT INTO transactions
               (reference, sender_account, sender_name, sender_bank, sender_country,
                receiver_account, receiver_name, receiver_bank, receiver_country,
                amount, currency, tx_type, priority, description, reference_note,
                status, requires_approval, fee, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'PENDING',?,?,?,?)""",
            (ref,
             request.form.get("sender_account","").strip(),
             request.form.get("sender_name","").strip(),
             request.form.get("sender_bank","").strip(),
             request.form.get("sender_country","").strip()[:2],
             request.form.get("receiver_account","").strip(),
             request.form.get("receiver_name","").strip(),
             request.form.get("receiver_bank","").strip(),
             request.form.get("receiver_country","").strip()[:2],
             amount, currency, tx_type,
             request.form.get("priority","NORMAL"),
             request.form.get("description","").strip(),
             request.form.get("reference_note","").strip(),
             needs_approval,
             round(amount * 0.002, 2),
             utcnow(), utcnow())
        )

        log_audit(tx_id, "CREATED",
                  new_value=f"Amount={amount} {currency}, Type={tx_type}",
                  user_id=user["id"])

        # Fraud checks
        sender = request.form.get("sender_account", "").strip()
        receiver = request.form.get("receiver_account", "").strip()
        alerts = run_fraud_checks(tx_id, sender, amount, currency, receiver)
        persist_alerts(tx_id, alerts)

        # Notify approvers
        if needs_approval:
            approvers = query("SELECT id FROM users WHERE role IN ('admin','approver') AND is_active=1")
            for ap in approvers:
                notify_user(ap["id"], "Approval Required",
                            f"Transaction {ref} ({amount:,.2f} EUR) requires your approval.",
                            category="warning",
                            link=url_for("transactions.detail", tx_id=tx_id))

        flash(f"Transaction {ref} created successfully.", "success")
        return redirect(url_for("transactions.detail", tx_id=tx_id))

    return render_template("transactions/create.html", tx_types=TX_TYPES, currencies=CURRENCIES)


@transactions_bp.route("/<int:tx_id>/add-document", methods=["POST"])
@login_required
def add_document(tx_id):
    tx = query("SELECT id FROM transactions WHERE id=?", (tx_id,), one=True)
    if not tx:
        abort(404)
    filename = request.form.get("filename", "document.pdf").strip()
    file_ext = filename.rsplit(".", 1)[-1].upper() if "." in filename else "PDF"
    execute(
        """INSERT INTO transaction_documents
           (transaction_id, filename, file_type, file_size, uploaded_by_id, description, uploaded_at)
           VALUES (?,?,?,?,?,?,?)""",
        (tx_id, filename, file_ext, random.randint(50_000, 5_000_000),
         g.current_user["id"], request.form.get("description", ""), utcnow())
    )
    log_audit(tx_id, "DOCUMENT_ADDED", new_value=filename, user_id=g.current_user["id"])
    flash(f"Document '{filename}' attached.", "success")
    return redirect(url_for("transactions.detail", tx_id=tx_id))
