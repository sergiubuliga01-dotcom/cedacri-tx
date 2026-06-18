"""Rule-based fraud detection engine."""
from datetime import datetime, timezone, timedelta
from app.db import query, execute
from app.helpers import utcnow


def run_fraud_checks(tx_id: int, sender_account: str,
                     amount: float, currency: str,
                     receiver_account: str) -> list[dict]:
    """Return list of {type, severity, description} alert dicts."""
    alerts = []

    # Rule 1 – Large amount
    if amount >= 100_000:
        alerts.append({
            "type": "LARGE_AMOUNT",
            "severity": "HIGH",
            "desc": (f"Amount {amount:,.2f} {currency} exceeds the large-amount "
                     f"threshold of 100,000 EUR."),
        })

    # Rule 2 – High velocity (same sender, last 60 min)
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=60)).strftime("%Y-%m-%d %H:%M:%S")
    row = query(
        "SELECT COUNT(*) as n FROM transactions WHERE sender_account=? AND created_at>=? AND id!=?",
        (sender_account, cutoff, tx_id), one=True
    )
    if row and row["n"] >= 5:
        alerts.append({
            "type": "HIGH_VELOCITY",
            "severity": "CRITICAL",
            "desc": (f"Account {sender_account} has made {row['n']+1} transactions "
                     f"in the last 60 minutes."),
        })

    # Rule 3 – Duplicate (same sender+receiver+amount, last 10 min)
    dup_cutoff = (datetime.now(timezone.utc) - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
    dup = query(
        """SELECT reference FROM transactions
           WHERE sender_account=? AND receiver_account=? AND amount=?
             AND created_at>=? AND id!=?
           LIMIT 1""",
        (sender_account, receiver_account, amount, dup_cutoff, tx_id), one=True
    )
    if dup:
        alerts.append({
            "type": "DUPLICATE",
            "severity": "HIGH",
            "desc": f"Possible duplicate of transaction {dup['reference']}.",
        })

    return alerts


def persist_alerts(tx_id: int, alerts: list[dict]) -> bool:
    """Save alerts to DB and return True if any were created."""
    for a in alerts:
        execute(
            """INSERT INTO fraud_alerts
               (transaction_id, alert_type, severity, description, created_at)
               VALUES (?,?,?,?,?)""",
            (tx_id, a["type"], a["severity"], a["desc"], utcnow())
        )
    if alerts:
        execute(
            "UPDATE transactions SET is_flagged=1, flag_reason=?, status='FLAGGED' WHERE id=? AND status NOT IN ('REJECTED','SETTLED')",
            ("; ".join(a["type"] for a in alerts), tx_id)
        )
        return True
    return False
