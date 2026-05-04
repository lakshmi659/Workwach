"""
Run this script to create your WorkWatch account and fix login.
Usage: python create_user.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ── Setup database ────────────────────────────────────────────────────────────
from database.db_manager import initialize_database, register_user, get_user_by_username
initialize_database()

# ── Fixed credentials ─────────────────────────────────────────────────────────
USERNAME   = "admin"
PASSWORD   = "admin123"
EMAIL      = "admin@workwatch.com"
FULL_NAME  = "Admin User"
DEPARTMENT = "IT"

# ── Hash password ─────────────────────────────────────────────────────────────
import bcrypt
hashed = bcrypt.hashpw(PASSWORD.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")

# ── Check if already exists ───────────────────────────────────────────────────
existing = get_user_by_username(USERNAME)
if existing:
    print(f"\n✅  User '{USERNAME}' already exists.")
else:
    result = register_user(USERNAME, EMAIL, hashed, FULL_NAME, DEPARTMENT)
    if result != -1:
        print(f"\n✅  User created successfully!")
    else:
        print(f"\n⚠️  Could not create user (may already exist).")

print(f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Your Login Credentials:
  Username : {USERNAME}
  Password : {PASSWORD}
━━━━━━━━━━━━━━━━━━━━━━━━━━━

Now run:  python main.py
Then login with the above credentials.
""")
