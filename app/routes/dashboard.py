"""Dashboard – KPIs and charts."""
from datetime import datetime, timezone, timedelta
from flask import Blueprint, render_template
from app.auth import login_required
from app.db import query

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
@dashboard_bp.route("/dashboard")
@login_required
def index():
    now = datetime.now(timezone.utc)

    def ts(dt): return dt.strftime("%Y-%m-%d %H:%M:%S")

    today = ts(now.replace(hour=0, minute=0, second=0, microsecond=0))
    week  = ts(now - timedelta(days=now.weekday(), hours=now.hour,
                               minutes=now.minute, seconds=now.second))
    month = ts(now.replace(day=1, hour=0, minute=0, second=0, microsecond=0))

    def cv(since):
        r = query("SELECT COUNT(*) c, COALESCE(SUM(amount),0) v FROM transactions WHERE created_at>=?",
                  (since,), one=True)
        return {"count": r["c"], "total": r["v"]}

    total   = query("SELECT COUNT(*) n FROM transactions", one=True)["n"] or 1
    settled = query("SELECT COUNT(*) n FROM transactions WHERE status='SETTLED'", one=True)["n"]
    rejected= query("SELECT COUNT(*) n FROM transactions WHERE status='REJECTED'", one=True)["n"]
    pending = query("SELECT COUNT(*) n FROM transactions WHERE status='PENDING'", one=True)["n"]
    flagged = query("SELECT COUNT(*) n FROM transactions WHERE status='FLAGGED'", one=True)["n"]

    # Chart – daily 14 days
    labels, counts, volumes = [], [], []
    for i in range(13, -1, -1):
        d   = now - timedelta(days=i)
        d0  = ts(d.replace(hour=0, minute=0, second=0, microsecond=0))
        d1  = ts((d + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0))
        row = query("SELECT COUNT(*) c, COALESCE(SUM(amount),0) v FROM transactions WHERE created_at>=? AND created_at<?",
                    (d0, d1), one=True)
        labels.append(d.strftime("%d %b"))
        counts.append(row["c"])
        volumes.append(round(row["v"], 2))

    # Chart – by type
    type_rows = query("SELECT tx_type, COUNT(*) n FROM transactions GROUP BY tx_type")
    chart_types = {
        "labels": [r["tx_type"] for r in type_rows],
        "data":   [r["n"] for r in type_rows],
    }

    recent_tx = query(
        "SELECT * FROM transactions ORDER BY created_at DESC LIMIT 10"
    )
    open_alerts = query("SELECT COUNT(*) n FROM fraud_alerts WHERE is_resolved=0", one=True)["n"]

    return render_template("dashboard/index.html",
        kpis={
            "today": cv(today), "week": cv(week), "month": cv(month),
            "success_rate": round(settled / total * 100, 1),
            "error_rate":   round(rejected / total * 100, 1),
            "pending": pending, "flagged": flagged,
        },
        chart_daily={"labels": labels, "counts": counts, "volumes": volumes},
        chart_types=chart_types,
        recent_tx=recent_tx,
        open_alerts=open_alerts,
    )
