"""
Fixes login by deleting and re-creating the admin account
with a freshly hashed password using the current environment.
Run: python resetpass.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bcrypt
from database.db_manager import initialize_database, _get_connection

initialize_database()

USERNAME   = "admin"
PASSWORD   = "admin123"
EMAIL      = "admin@workwatch.com"
FULL_NAME  = "Admin User"
DEPARTMENT = "IT"

# Fresh hash using THIS environment's bcrypt
hashed = bcrypt.hashpw(PASSWORD.encode("utf-8"),
                       bcrypt.gensalt(rounds=12)).decode("utf-8")

conn = _get_connection()

# Remove old account if exists
conn.execute("DELETE FROM users WHERE username = ?", (USERNAME,))

# Insert fresh account
conn.execute(
    "INSERT INTO users (username, email, password_hash, full_name, department) "
    "VALUES (?, ?, ?, ?, ?)",
    (USERNAME, EMAIL, hashed, FULL_NAME, DEPARTMENT)
)
conn.commit()

print(f"""
✅  Account reset successfully!

━━━━━━━━━━━━━━━━━━━━━━━━━
  Username : {USERNAME}
  Password : {PASSWORD}
━━━━━━━━━━━━━━━━━━━━━━━━━

Now run: python main.py
Login with the above credentials.
""")
