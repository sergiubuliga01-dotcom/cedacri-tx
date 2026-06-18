"""
Lightweight SQLite3 database layer.
Replaces SQLAlchemy for zero-dependency operation.
All queries return Row objects that support both dict and attribute access.
"""
import sqlite3
import os
import threading

_local = threading.local()

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "instance", "cedacri.db")


def get_db() -> sqlite3.Connection:
    """Return a thread-local SQLite connection with row factory."""
    if not hasattr(_local, "conn") or _local.conn is None:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        _local.conn = conn
    return _local.conn


def close_db():
    if hasattr(_local, "conn") and _local.conn:
        _local.conn.close()
        _local.conn = None


def query(sql: str, params=(), one=False):
    """Execute a SELECT and return Row(s)."""
    cur = get_db().execute(sql, params)
    rv = cur.fetchone() if one else cur.fetchall()
    return rv


def execute(sql: str, params=()) -> int:
    """Execute INSERT/UPDATE/DELETE and return lastrowid."""
    db = get_db()
    cur = db.execute(sql, params)
    db.commit()
    return cur.lastrowid


def executemany(sql: str, params_list):
    db = get_db()
    db.executemany(sql, params_list)
    db.commit()


# ── Schema ────────────────────────────────────────────────────────────────────

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'operator',
    full_name TEXT,
    department TEXT,
    is_active INTEGER DEFAULT 1,
    last_login TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reference TEXT UNIQUE NOT NULL,
    sender_account TEXT NOT NULL,
    sender_name TEXT NOT NULL,
    sender_bank TEXT,
    sender_country TEXT,
    receiver_account TEXT NOT NULL,
    receiver_name TEXT NOT NULL,
    receiver_bank TEXT,
    receiver_country TEXT,
    amount REAL NOT NULL,
    currency TEXT DEFAULT 'EUR',
    fee REAL DEFAULT 0,
    exchange_rate REAL DEFAULT 1.0,
    tx_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    priority TEXT DEFAULT 'NORMAL',
    description TEXT,
    reference_note TEXT,
    requires_approval INTEGER DEFAULT 0,
    approved_by_id INTEGER REFERENCES users(id),
    approved_at TEXT,
    rejection_reason TEXT,
    is_flagged INTEGER DEFAULT 0,
    flag_reason TEXT,
    is_reconciled INTEGER DEFAULT 0,
    reconciliation_ref TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now')),
    value_date TEXT,
    settled_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_tx_created ON transactions(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tx_status  ON transactions(status);
CREATE INDEX IF NOT EXISTS idx_tx_ref     ON transactions(reference);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id INTEGER NOT NULL REFERENCES transactions(id),
    user_id INTEGER REFERENCES users(id),
    action TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    comment TEXT,
    ip_address TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS transaction_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id INTEGER NOT NULL REFERENCES transactions(id),
    filename TEXT NOT NULL,
    file_type TEXT,
    file_size INTEGER,
    uploaded_by_id INTEGER REFERENCES users(id),
    uploaded_at TEXT DEFAULT (datetime('now')),
    description TEXT
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    category TEXT DEFAULT 'info',
    link TEXT,
    is_read INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS fraud_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id INTEGER NOT NULL REFERENCES transactions(id),
    alert_type TEXT NOT NULL,
    severity TEXT DEFAULT 'MEDIUM',
    description TEXT,
    is_resolved INTEGER DEFAULT 0,
    resolved_by_id INTEGER REFERENCES users(id),
    resolved_at TEXT,
    resolution_note TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS reconciliation_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_by_id INTEGER REFERENCES users(id),
    started_at TEXT DEFAULT (datetime('now')),
    completed_at TEXT,
    status TEXT DEFAULT 'RUNNING',
    total_checked INTEGER DEFAULT 0,
    matched INTEGER DEFAULT 0,
    mismatched INTEGER DEFAULT 0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS reconciliation_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES reconciliation_runs(id),
    transaction_id INTEGER REFERENCES transactions(id),
    status TEXT DEFAULT 'MISMATCH',
    issue_type TEXT,
    expected_value TEXT,
    actual_value TEXT,
    resolved INTEGER DEFAULT 0,
    resolved_by_id INTEGER REFERENCES users(id),
    resolved_at TEXT,
    notes TEXT
);
"""


def init_db():
    """Create all tables."""
    db = get_db()
    db.executescript(SCHEMA)
    db.commit()
