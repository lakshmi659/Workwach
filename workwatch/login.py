"""
=============================================================================
WorkWatch: Employee Activity Monitoring System
File        : auth/login.py
Description : Provides the employee login interface.
              Credentials are verified by comparing the submitted
              password against the stored bcrypt hash.  A successful
              login opens a new monitoring session in the database and
              transitions the application to the main dashboard.
=============================================================================
"""

import tkinter as tk
from tkinter import messagebox
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bcrypt
from database.db_manager import get_user_by_username, start_session

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Password verification helper
# ---------------------------------------------------------------------------
def _verify_password(plain: str, hashed: str) -> bool:
    """
    Compare a plain-text password against the stored bcrypt hash.
    Returns True if they match.
    """
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


# ---------------------------------------------------------------------------
# Login Window
# ---------------------------------------------------------------------------
class LoginWindow:
    """
    Tkinter-based login form.

    On successful authentication the window is destroyed and `on_success`
    is called with a dict containing ``user_id``, ``username``,
    ``full_name``, and the new ``session_id``.
    """

    def __init__(self, master: tk.Tk | tk.Toplevel | None = None,
                 on_success=None, on_register=None):
        self._on_success  = on_success
        self._on_register = on_register
        self._attempts    = 0          # track failed attempts for lock-out
        self._MAX_ATTEMPTS = 5

        self.root = tk.Toplevel(master) if master else tk.Tk()
        self.root.title("WorkWatch – Employee Login")
        self.root.resizable(False, False)
        self.root.configure(bg="#1e1e2e")
        self._build_ui()

    # ── UI Construction ──────────────────────────────────────────────────
    def _build_ui(self) -> None:
        BG       = "#1e1e2e"
        FRAME_BG = "#2a2a3d"
        FG       = "#cdd6f4"
        ACCENT   = "#89b4fa"
        BTN_BG   = "#89b4fa"
        BTN_FG   = "#1e1e2e"
        ERR_CLR  = "#f38ba8"

        # ── Logo / Title ────────────────────────────────────────────────
        tk.Label(self.root, text="WorkWatch",
                 font=("Segoe UI", 26, "bold"),
                 bg=BG, fg=ACCENT).pack(pady=(28, 2))
        tk.Label(self.root, text="Employee Login Portal",
                 font=("Segoe UI", 10),
                 bg=BG, fg=FG).pack(pady=(0, 16))

        # ── Form frame ──────────────────────────────────────────────────
        frame = tk.Frame(self.root, bg=FRAME_BG, padx=36, pady=26)
        frame.pack(padx=44, pady=0)

        # Username
        tk.Label(frame, text="Username", font=("Segoe UI", 10),
                 bg=FRAME_BG, fg=FG, anchor="w",
                 width=14).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self._username_var = tk.StringVar()
        self._username_entry = tk.Entry(
            frame, textvariable=self._username_var,
            font=("Segoe UI", 11), bg="#313244", fg=FG,
            insertbackground=FG, relief="flat", bd=4, width=24)
        self._username_entry.grid(row=0, column=1, sticky="ew",
                                  padx=(10, 0), pady=(0, 6))

        # Password
        tk.Label(frame, text="Password", font=("Segoe UI", 10),
                 bg=FRAME_BG, fg=FG, anchor="w",
                 width=14).grid(row=1, column=0, sticky="w", pady=(6, 0))
        self._password_var = tk.StringVar()
        self._password_entry = tk.Entry(
            frame, textvariable=self._password_var,
            font=("Segoe UI", 11), bg="#313244", fg=FG,
            insertbackground=FG, relief="flat", bd=4, width=24, show="•")
        self._password_entry.grid(row=1, column=1, sticky="ew",
                                  padx=(10, 0), pady=(6, 0))

        # Feedback label
        self._feedback = tk.Label(frame, text="", font=("Segoe UI", 9),
                                  bg=FRAME_BG, fg=ERR_CLR)
        self._feedback.grid(row=2, column=0, columnspan=2,
                            pady=(8, 0), sticky="w")

        # ── Login button ────────────────────────────────────────────────
        self._login_btn = tk.Button(
            self.root, text="Login",
            font=("Segoe UI", 12, "bold"),
            bg=BTN_BG, fg=BTN_FG,
            activebackground="#74c7ec",
            relief="flat", bd=0, cursor="hand2",
            padx=28, pady=8,
            command=self._handle_login)
        self._login_btn.pack(pady=18)

        # Bind Enter key for convenience
        self.root.bind("<Return>", lambda _e: self._handle_login())

        # ── Register link ────────────────────────────────────────────────
        reg_lbl = tk.Label(self.root,
                           text="New employee?  Register here →",
                           font=("Segoe UI", 9, "underline"),
                           bg=BG, fg=ACCENT, cursor="hand2")
        reg_lbl.pack(pady=(0, 20))
        reg_lbl.bind("<Button-1>", lambda _e: self._open_register())

        # Set initial focus
        self._username_entry.focus_set()

    # ── Login handler ────────────────────────────────────────────────────
    def _handle_login(self) -> None:
        """Validate credentials and open a new session on success."""
        username = self._username_var.get().strip()
        password = self._password_var.get()

        if not username or not password:
            self._feedback.config(text="Please enter both username and password.")
            return

        user_row = get_user_by_username(username)

        if not user_row or not _verify_password(password, user_row["password_hash"]):
            self._attempts += 1
            remaining = self._MAX_ATTEMPTS - self._attempts
            if remaining > 0:
                self._feedback.config(
                    text=f"Invalid credentials. {remaining} attempt(s) left.")
            else:
                self._feedback.config(text="Account temporarily locked. Try later.")
                self._login_btn.config(state="disabled")
            logger.warning("Failed login for username='%s' (attempt %d)",
                           username, self._attempts)
            return

        # ── Successful authentication ─────────────────────────────────
        session_id = start_session(user_row["user_id"])
        logger.info("User '%s' (id=%d) logged in.  session_id=%d",
                    username, user_row["user_id"], session_id)

        payload = {
            "user_id"   : user_row["user_id"],
            "username"  : user_row["username"],
            "full_name" : user_row["full_name"],
            "session_id": session_id,
        }

        self.root.destroy()
        if self._on_success:
            self._on_success(payload)

    # ── Open registration ─────────────────────────────────────────────
    def _open_register(self) -> None:
        if self._on_register:
            self._on_register()

    # ── Public API ───────────────────────────────────────────────────────
    def run(self) -> None:
        self.root.mainloop()


# ---------------------------------------------------------------------------
# Standalone entry-point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    from database.db_manager import initialize_database
    initialize_database()

    def on_login(info):
        print("Logged in:", info)

    app = LoginWindow(on_success=on_login)
    app.run()
