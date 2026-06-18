"""Shared utility functions."""
import random
import string
from datetime import datetime, timezone
from flask import request, g
from app.db import execute, query


def generate_reference() -> str:
    year = datetime.now(timezone.utc).year
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
    return f"TXN-{year}-{suffix}"


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def log_audit(transaction_id: int, action: str,
              old_value: str = None, new_value: str = None,
              comment: str = None, user_id: int = None) -> None:
    execute(
        """INSERT INTO audit_logs
           (transaction_id, user_id, action, old_value, new_value, comment, ip_address, created_at)
           VALUES (?,?,?,?,?,?,?,?)""",
        (transaction_id, user_id, action, old_value, new_value, comment,
         request.remote_addr if request else "0.0.0.0", utcnow())
    )


def notify_user(user_id: int, title: str, message: str,
                category: str = "info", link: str = None) -> None:
    execute(
        """INSERT INTO notifications (user_id, title, message, category, link, created_at)
           VALUES (?,?,?,?,?,?)""",
        (user_id, title, message, category, link, utcnow())
    )


def format_currency(amount, currency="EUR") -> str:
    try:
        return f"{float(amount):,.2f} {currency}"
    except (TypeError, ValueError):
        return f"0.00 {currency}"


def paginate(items: list, page: int, per_page: int) -> dict:
    total = len(items)
    pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(page, pages))
    start = (page - 1) * per_page
    end = start + per_page
    return {
        "items": items[start:end],
        "total": total,
        "page": page,
        "pages": pages,
        "per_page": per_page,
        "has_prev": page > 1,
        "has_next": page < pages,
        "prev_num": page - 1,
        "next_num": page + 1,
    }


def status_color(status: str) -> str:
    return {
        "PENDING": "amber",
        "PROCESSING": "blue",
        "APPROVED": "cyan",
        "SETTLED": "green",
        "REJECTED": "red",
        "FLAGGED": "orange",
    }.get(status, "gray")


def tx_icon(tx_type: str) -> str:
    return {"SEPA": "🏦", "SWIFT": "🌐", "CARD": "💳",
            "INSTANT": "⚡", "INTERNAL": "🔄"}.get(tx_type, "💰")
