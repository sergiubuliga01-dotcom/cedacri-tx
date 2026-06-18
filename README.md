# CedacriTX — Transaction Management Platform
> MVP · Cedacri International · Banking Outsourcing

## Stack

| Layer      | Technology |
|------------|-----------|
| Backend    | Python 3.10+ · Flask 3.x |
| Database   | SQLite3 (stdlib) → PostgreSQL-ready |
| Auth       | PBKDF2 password hashing · Session-based · CSRF double-submit |
| Frontend   | HTML5 · Tailwind CSS (CDN) · Vanilla JS · Chart.js 4 |
| Export     | openpyxl (Excel) · ReportLab (PDF) |
| **Zero extra deps** | No SQLAlchemy, no Flask-Login, no Flask-WTF needed |

## Quick Start

```bash
# 1. Clone & enter
cd transaction-platform

# 2. Verify Python ≥ 3.10
python3 --version

# 3. Verify required packages (pre-installed on most systems)
python3 -c "import flask, openpyxl, reportlab; print('OK')"

# 4. Run (auto-seeds 250 demo transactions on first launch)
python3 run.py

# 5. Open browser
http://localhost:5000
```

That's it — no pip install, no virtualenv, no migrations needed for SQLite.

## Demo Credentials

| Role     | Username   | Password  | Access |
|----------|------------|-----------|--------|
| Admin    | `admin`    | `admin123` | Full access |
| Operator | `operator` | `op123`    | Create & view |
| Approver | `approver` | `app123`   | Approve & reject |

## Re-seed data

```bash
python3 run.py seed
```

## Features

| Module | Features |
|--------|----------|
| **Dashboard** | KPI cards · 14-day line chart · type distribution donut · recent tx table · fraud banner |
| **Transactions** | Paginated list · 7 filter fields · sort · detail page · timeline flow · audit trail |
| **Approvals** | Queue for txn ≥ €50k · approve with comment · reject with mandatory reason · flagged review |
| **Reconciliation** | Simulated run · mismatch detection (5 issue types) · manual resolution |
| **Reports** | Date/type/status filters · bar charts · Excel export · PDF export (landscape, styled) |
| **Fraud & Alerts** | 3 rules (large amount, high velocity, duplicate) · severity levels · resolve workflow |
| **Notifications** | In-app bell · unread badge · mark-all-read |
| **Auth** | Login/logout · CSRF protection · role-based access · session security |

## Project Structure

```
transaction-platform/
├── run.py                    # Entry point & seed command
├── app/
│   ├── __init__.py           # App factory
│   ├── db.py                 # SQLite3 layer + schema
│   ├── auth.py               # Session auth + decorators
│   ├── helpers.py            # Shared utilities
│   ├── fraud.py              # Fraud detection engine
│   ├── seed.py               # Demo data generator
│   ├── routes/
│   │   ├── auth.py
│   │   ├── dashboard.py
│   │   ├── transactions.py
│   │   ├── approvals.py
│   │   ├── reconciliation.py
│   │   ├── reports.py
│   │   └── alerts.py
│   └── templates/
│       ├── base.html         # Master layout (sidebar + navbar)
│       ├── auth/login.html
│       ├── dashboard/index.html
│       ├── transactions/{list,detail,create,approvals}.html
│       ├── reconciliation/index.html
│       ├── reports/index.html
│       └── alerts/{index,notifications}.html
└── instance/
    └── cedacri.db            # SQLite database (auto-created)
```

## Migrate to PostgreSQL

Replace the `DB_PATH` / `get_db()` in `app/db.py` with psycopg2:
```python
import psycopg2
conn = psycopg2.connect(os.environ["DATABASE_URL"])
```
The SQL schema in `db.py` uses standard SQL99 — compatible with PostgreSQL with minor type adjustments.

## Security Notes (Production)

- [ ] Set `SECRET_KEY` as environment variable
- [ ] Use PostgreSQL with connection pooling
- [ ] Add `Secure` + `HttpOnly` + `SameSite=Strict` cookie flags
- [ ] Rate limiting on `/auth/login`
- [ ] Run behind Gunicorn + Nginx with TLS
- [ ] Replace simulation with real file upload handling
- [ ] Add structured logging / SIEM integration
