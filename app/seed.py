"""Seed demo data using stdlib only (no Faker dependency)."""
import random
import string
from datetime import datetime, timezone, timedelta
from app.db import get_db, init_db, execute, query
from app.auth import _hash_password
from app.helpers import utcnow

# ── Sample data pools ─────────────────────────────────────────────────────────
FIRST_NAMES = ["Alessandro","Maria","Jean-Pierre","Elena","Stefan","Mihai","Sophie",
               "Klaus","Anastasia","Marco","Ingrid","Luca","Petra","Carlos","Fatima"]
LAST_NAMES  = ["Romano","Kovacs","Dupont","Müller","Ionescu","Schneider","Laurent",
               "Fischer","Popescu","Bianchi","García","Fernández","Ricci","Meyer","Popa"]
COMPANIES   = ["Acme Corp","Beta Technologies","Gamma Solutions","Delta Finance",
               "Epsilon Trading","Zeta Holdings","Eta Investments","Theta Capital",
               "Iota Services","Kappa Bank","Lambda Industries","Mu Consulting",
               "Nu Healthcare","Xi Logistics","Omicron Tech"]
BANKS       = ["Deutsche Bank","BNP Paribas","UniCredit","Santander","ING Group",
               "Barclays","Société Générale","BPER Banca","Raiffeisen","Moldindconbank"]
COUNTRIES   = ["DE","FR","IT","ES","NL","RO","MD","AT","BE","PL"]
TX_TYPES    = ["SEPA","SWIFT","CARD","INSTANT","INTERNAL"]
CURRENCIES  = ["EUR","EUR","EUR","EUR","USD","GBP","CHF"]
STATUSES    = ["PENDING","PROCESSING","SETTLED","SETTLED","SETTLED","REJECTED","FLAGGED"]
PRIORITIES  = ["LOW","NORMAL","NORMAL","NORMAL","HIGH","URGENT"]
REJECT_REASONS = [
    "Insufficient funds","AML compliance check failed",
    "Invalid beneficiary IBAN","Duplicate transaction detected","Sanction list match",
]

def _rand_name():
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"

def _rand_entity():
    return random.choice(COMPANIES) if random.random() > 0.4 else _rand_name()

def _rand_iban():
    cc = random.choice(["DE","FR","GB","IT","ES","NL","RO"])
    digits = "".join(random.choices(string.digits, k=16))
    return f"{cc}{digits}"

def _rand_ref():
    year = datetime.now(timezone.utc).year
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
    return f"TXN-{year}-{suffix}"

def _ts(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")

def _rand_amount():
    return round(random.choices(
        [random.uniform(100,5000), random.uniform(5000,50000), random.uniform(50001,500000)],
        weights=[65,25,10]
    )[0], 2)


def seed():
    init_db()
    db = get_db()

    # ── Users ──────────────────────────────────────────────────────────────
    users_data = [
        ("Buliga Sergiu",    "admin@cedacri.com",    "12345",  "admin",    "Buliga Sergiu",   "IT Operations"),
        ("Bularga Eduard", "operator@cedacri.com", "12345",     "operator", "Bularga Eduard",        "Back Office"),
        ("Bordea Valentin", "approver@cedacri.com", "12345",    "approver", "Bordea Valentin",  "Risk & Compliance"),
    ]
    for uname, email, pwd, role, fname, dept in users_data:
        exists = db.execute("SELECT id FROM users WHERE username=?", (uname,)).fetchone()
        if not exists:
            db.execute(
                "INSERT INTO users (username,email,password_hash,role,full_name,department,created_at) VALUES (?,?,?,?,?,?,?)",
                (uname, email, _hash_password(pwd), role, fname, dept, utcnow())
            )
    db.commit()

    users = db.execute("SELECT id, role FROM users").fetchall()
    user_ids    = [u["id"] for u in users]
    approver_id = next(u["id"] for u in users if u["role"] in ("admin","approver"))

    # ── Transactions ───────────────────────────────────────────────────────
    existing = db.execute("SELECT COUNT(*) n FROM transactions").fetchone()["n"]
    if existing >= 200:
        print("  ℹ️  Transactions already seeded, skipping.")
        return

    now = datetime.now(timezone.utc)

    for _ in range(250):
        days_ago   = random.randint(0, 60)
        hours_ago  = random.randint(0, 23)
        created_at = _ts(now - timedelta(days=days_ago, hours=hours_ago, minutes=random.randint(0,59)))
        amount     = _rand_amount()
        tx_type    = random.choice(TX_TYPES)
        currency   = random.choice(CURRENCIES)
        status     = random.choice(STATUSES)
        priority   = random.choice(PRIORITIES)
        needs_appr = 1 if amount >= 50_000 else 0
        is_flagged = 0
        flag_reason= None
        rejection_reason = None

        if status == "REJECTED":
            rejection_reason = random.choice(REJECT_REASONS)

        # Occasionally flag large-amount even if settled
        if amount >= 100_000:
            is_flagged  = 1
            flag_reason = "LARGE_AMOUNT"
            if status not in ("SETTLED","REJECTED"):
                status = "FLAGGED"

        ref = _rand_ref()
        cur = db.execute(
            """INSERT INTO transactions
               (reference, sender_account, sender_name, sender_bank, sender_country,
                receiver_account, receiver_name, receiver_bank, receiver_country,
                amount, currency, fee, tx_type, status, priority,
                description, reference_note, requires_approval,
                is_flagged, flag_reason, rejection_reason,
                created_at, updated_at, is_reconciled)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (ref,
             _rand_iban(), _rand_entity(), random.choice(BANKS), random.choice(COUNTRIES),
             _rand_iban(), _rand_entity(), random.choice(BANKS), random.choice(COUNTRIES),
             amount, currency, round(amount * random.uniform(0.001,0.005), 2),
             tx_type, status, priority,
             f"Payment ref {ref[:8]}" if random.random() > 0.5 else None,
             f"INV-{random.randint(1000,9999)}" if random.random() > 0.6 else None,
             needs_appr, is_flagged, flag_reason, rejection_reason,
             created_at, created_at,
             1 if status == "SETTLED" and random.random() > 0.3 else 0)
        )
        tx_id = cur.lastrowid

        # Audit log
        db.execute(
            """INSERT INTO audit_logs (transaction_id, user_id, action, new_value, ip_address, created_at)
               VALUES (?,?,?,?,?,?)""",
            (tx_id, random.choice(user_ids), "CREATED",
             f"Amount={amount} {currency}, Type={tx_type}",
             f"10.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}",
             created_at)
        )
        if status in ("SETTLED","REJECTED","APPROVED"):
            db.execute(
                """INSERT INTO audit_logs (transaction_id, user_id, action, old_value, new_value, comment, created_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (tx_id, approver_id, status, "PENDING", status,
                 rejection_reason or "Processed.",
                 _ts((now - timedelta(days=days_ago, hours=hours_ago)) + timedelta(minutes=30)))
            )

        # Fraud alert for flagged
        if is_flagged:
            db.execute(
                """INSERT INTO fraud_alerts (transaction_id, alert_type, severity, description, created_at, is_resolved)
                   VALUES (?,?,?,?,?,?)""",
                (tx_id, flag_reason or "LARGE_AMOUNT",
                 "HIGH" if amount >= 200_000 else "MEDIUM",
                 f"Automated detection: {flag_reason or 'LARGE_AMOUNT'} — {amount:,.2f} {currency}",
                 created_at, 1 if random.random() > 0.6 else 0)
            )

    db.commit()

    # ── Notifications ──────────────────────────────────────────────────────
    msgs = [
        ("Approval Required","Transaction requires your approval.","warning"),
        ("Fraud Alert","Suspicious activity detected.","danger"),
        ("Reconciliation Complete","Last run: 94.2% match rate.","success"),
        ("System Notice","Maintenance window Sunday 02:00 UTC.","info"),
    ]
    for uid in user_ids:
        for title, msg, cat in random.choices(msgs, k=random.randint(3,6)):
            db.execute(
                "INSERT INTO notifications (user_id,title,message,category,is_read,created_at) VALUES (?,?,?,?,?,?)",
                (uid, title, msg, cat, 0 if random.random() > 0.4 else 1, utcnow())
            )
    db.commit()
    print("  ✅ 250 transactions, audit logs, alerts & notifications seeded.")
    print("  🔑 Login: admin/admin123  |  operator/op123  |  approver/app123")
