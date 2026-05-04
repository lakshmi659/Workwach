"""
=============================================================================
WorkWatch: Employee Activity Monitoring System
File        : auth/register.py
Description : Provides the employee registration interface.
              Passwords are salted and hashed with bcrypt before being
              written to the database to ensure they are never stored
              in plain text.
=============================================================================
"""

import tkinter as tk
from tkinter import ttk, messagebox
import re
import logging
import os
import sys

# Make parent package importable when running standalone
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bcrypt
from config import PASSWORD_MIN_LENGTH, BCRYPT_ROUNDS
from database.db_manager import register_user, get_user_by_username, get_user_by_email

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------
def _is_valid_email(email: str) -> bool:
    """Basic RFC-5322-inspired email validator using a regular expression."""
    pattern = r"^[a-zA-Z0-9_.+\-]+@[a-zA-Z0-9\-]+\.[a-zA-Z0-9\-.]+$"
    return bool(re.match(pattern, email))


def _hash_password(plain: str) -> str:
    """Return a bcrypt hash string for the given plain-text password."""
    salt = bcrypt.gensalt(rounds=BCRYPT_ROUNDS)
    return bcrypt.hashpw(plain.encode("utf-8"), salt).decode("utf-8")


# ---------------------------------------------------------------------------
# Registration Window
# ---------------------------------------------------------------------------
class RegisterWindow:
    """
    Tkinter-based registration form.

    Layout
    ------
    The window is composed of a labelled frame containing six input
    fields (Full Name, Username, Email, Department, Password, Confirm
    Password) along with validation feedback labels and a Submit button.
    On success the window is destroyed and the optional `on_success`
    callback is invoked with the newly created user_id.
    """

    def __init__(self, master: tk.Tk | tk.Toplevel | None = None,
                 on_success=None):
        self._on_success = on_success

        # ── Root configuration ──────────────────────────────────────────
        self.root = tk.Toplevel(master) if master else tk.Tk()
        self.root.title("WorkWatch – Employee Registration")
        self.root.resizable(False, False)
        self.root.configure(bg="#1e1e2e")

        self._build_ui()
        self.root.grab_set()   # modal behaviour

    # ── UI Construction ──────────────────────────────────────────────────
    def _build_ui(self) -> None:
        FONT_TITLE  = ("Segoe UI", 16, "bold")
        FONT_LABEL  = ("Segoe UI", 10)
        FONT_ENTRY  = ("Segoe UI", 10)
        BG          = "#1e1e2e"
        FRAME_BG    = "#2a2a3d"
        FG          = "#cdd6f4"
        ACCENT      = "#89b4fa"
        BTN_BG      = "#89b4fa"
        BTN_FG      = "#1e1e2e"
        ERR_COLOR   = "#f38ba8"

        # ── Title ──────────────────────────────────────────────────────
        tk.Label(self.root, text="WorkWatch",
                 font=("Segoe UI", 22, "bold"),
                 bg=BG, fg=ACCENT).pack(pady=(20, 2))
        tk.Label(self.root, text="New Employee Registration",
                 font=FONT_LABEL, bg=BG, fg=FG).pack(pady=(0, 14))

        # ── Form frame ─────────────────────────────────────────────────
        frame = tk.Frame(self.root, bg=FRAME_BG, padx=30, pady=20)
        frame.pack(padx=40, pady=0)

        fields_config = [
            ("Full Name",        "full_name",  False),
            ("Username",         "username",   False),
            ("Email Address",    "email",      False),
            ("Department",       "department", False),
            ("Password",         "password",   True),
            ("Confirm Password", "confirm",    True),
        ]

        self._vars   = {}
        self._errors = {}

        for idx, (label_text, key, is_secret) in enumerate(fields_config):
            # Label
            tk.Label(frame, text=label_text, font=FONT_LABEL,
                     bg=FRAME_BG, fg=FG, anchor="w",
                     width=18).grid(row=idx*2, column=0,
                                    sticky="w", pady=(8, 0))

            # Entry variable + widget
            var = tk.StringVar()
            self._vars[key] = var
            entry = tk.Entry(frame, textvariable=var, font=FONT_ENTRY,
                             bg="#313244", fg=FG, insertbackground=FG,
                             relief="flat", bd=4, width=28,
                             show="•" if is_secret else "")
            entry.grid(row=idx*2, column=1, sticky="ew",
                       pady=(8, 0), padx=(10, 0))

            # Inline error label (hidden by default)
            err_lbl = tk.Label(frame, text="", font=("Segoe UI", 8),
                               bg=FRAME_BG, fg=ERR_COLOR, anchor="w")
            err_lbl.grid(row=idx*2+1, column=1, sticky="w", padx=(10, 0))
            self._errors[key] = err_lbl

        # ── Submit button ──────────────────────────────────────────────
        btn = tk.Button(self.root, text="Create Account",
                        font=("Segoe UI", 11, "bold"),
                        bg=BTN_BG, fg=BTN_FG, activebackground="#74c7ec",
                        relief="flat", bd=0, cursor="hand2",
                        padx=20, pady=8,
                        command=self._handle_submit)
        btn.pack(pady=20)

        # Already have an account link
        tk.Label(self.root,
                 text="Already registered?  Login →",
                 font=("Segoe UI", 9, "underline"),
                 bg=BG, fg=ACCENT, cursor="hand2").pack(pady=(0, 16))

    # ── Validation ───────────────────────────────────────────────────────
    def _clear_errors(self) -> None:
        for lbl in self._errors.values():
            lbl.config(text="")

    def _show_error(self, field: str, msg: str) -> None:
        self._errors[field].config(text=msg)

    def _validate(self) -> bool:
        """
        Validate all fields.  Returns True only when every field passes.
        Inline error messages are shown for each failing field.
        """
        self._clear_errors()
        valid = True
        v = {k: sv.get().strip() for k, sv in self._vars.items()}

        if not v["full_name"]:
            self._show_error("full_name", "Full name is required.")
            valid = False

        if len(v["username"]) < 3:
            self._show_error("username", "Username must be ≥ 3 characters.")
            valid = False
        elif get_user_by_username(v["username"]):
            self._show_error("username", "Username already taken.")
            valid = False

        if not _is_valid_email(v["email"]):
            self._show_error("email", "Enter a valid email address.")
            valid = False
        elif get_user_by_email(v["email"]):
            self._show_error("email", "Email already registered.")
            valid = False

        if len(v["password"]) < PASSWORD_MIN_LENGTH:
            self._show_error("password",
                             f"Password must be ≥ {PASSWORD_MIN_LENGTH} chars.")
            valid = False

        if v["password"] != v["confirm"]:
            self._show_error("confirm", "Passwords do not match.")
            valid = False

        return valid

    # ── Submit handler ───────────────────────────────────────────────────
    def _handle_submit(self) -> None:
        if not self._validate():
            return

        v = {k: sv.get().strip() for k, sv in self._vars.items()}
        hashed = _hash_password(v["password"])

        uid = register_user(
            username      = v["username"],
            email         = v["email"],
            password_hash = hashed,
            full_name     = v["full_name"],
            department    = v["department"],
        )

        if uid == -1:
            messagebox.showerror(
                "Registration Failed",
                "An account with that username or email already exists.",
                parent=self.root)
            return

        logger.info("Registered user_id=%d (%s)", uid, v["username"])
        messagebox.showinfo(
            "Registration Successful",
            f"Welcome, {v['full_name']}!\nYour account has been created.",
            parent=self.root)

        self.root.destroy()
        if self._on_success:
            self._on_success(uid)

    # ── Public API ───────────────────────────────────────────────────────
    def run(self) -> None:
        """Enter the Tk mainloop (use only when this is the root window)."""
        self.root.mainloop()


# ---------------------------------------------------------------------------
# Standalone entry-point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    from database.db_manager import initialize_database
    initialize_database()
    app = RegisterWindow()
    app.run()
