"""
Cedacri International – Transaction Management Platform
Entry point.

Usage:
    python run.py           → start dev server (auto-seeds on first run)
    python run.py seed      → seed/reseed demo data
    python run.py prod      → start production-mode server
"""
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(__file__))

from app import create_app

app = create_app()


def seed():
    with app.app_context():
        from app.seed import seed as do_seed
        print("🌱 Seeding database…")
        do_seed()
        print("🎉 Done!")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else ""

    if arg == "seed":
        seed()
    else:
        # Auto-seed if DB is empty
        with app.app_context():
            from app.db import query
            count = query("SELECT COUNT(*) n FROM transactions", one=True)["n"]
            if count == 0:
                print("🌱 First run – seeding demo data…")
                from app.seed import seed as do_seed
                do_seed()

        debug = arg != "prod"
        print("\n🚀 CedacriTX starting on http://localhost:5000")
        print("   Credentials: admin/admin123 | operator/op123 | approver/app123\n")
        app.run(debug=debug, host="0.0.0.0", port=5000)
