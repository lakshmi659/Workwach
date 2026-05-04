"""
=============================================================================
WorkWatch: Employee Activity Monitoring System
File        : database/db_manager.py
Description : Manages all SQLite database interactions using a single
              connection pool pattern.  Provides helper methods for every
              domain (users, mouse events, keyboard events, eye events,
              dizziness alerts) so that other modules never write raw SQL.
=============================================================================
"""

import sqlite3
import logging
import os
from datetime import datetime

# Bring the database path in from the central config
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from config import DATABASE_PATH

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helper – raw connection factory
# ---------------------------------------------------------------------------
def _get_connection() -> sqlite3.Connection:
    """
    Return a new SQLite connection with WAL journal mode for better
    concurrent read performance.
    """
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row          # columns accessible by name
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


# ---------------------------------------------------------------------------
# Schema Initialisation
# ---------------------------------------------------------------------------
def initialize_database() -> None:
    """
    Create all required tables if they do not yet exist.
    Called once at application start-up.
    """
    ddl_statements = [
        # ── Users ──────────────────────────────────────────────────────────
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id     INTEGER PRIMARY KEY AUTOINCREMENT,
            username    TEXT    NOT NULL UNIQUE,
            email       TEXT    NOT NULL UNIQUE,
            password_hash TEXT  NOT NULL,
            full_name   TEXT,
            department  TEXT,
            created_at  TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
            is_active   INTEGER NOT NULL DEFAULT 1
        )
        """,

        # ── Sessions ───────────────────────────────────────────────────────
        """
        CREATE TABLE IF NOT EXISTS sessions (
            session_id  INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(user_id),
            login_time  TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
            logout_time TEXT,
            duration_seconds INTEGER
        )
        """,

        # ── Mouse Events ──────────────────────────────────────────────────
        """
        CREATE TABLE IF NOT EXISTS mouse_events (
            event_id    INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(user_id),
            session_id  INTEGER REFERENCES sessions(session_id),
            event_time  TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
            pos_x       REAL,
            pos_y       REAL,
            event_type  TEXT,       -- 'move', 'click_left', 'click_right', 'scroll'
            delta_distance REAL     -- pixels moved since last sample
        )
        """,

        # ── Keyboard Events ───────────────────────────────────────────────
        """
        CREATE TABLE IF NOT EXISTS keyboard_events (
            event_id    INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(user_id),
            session_id  INTEGER REFERENCES sessions(session_id),
            event_time  TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
            key_category TEXT,      -- 'alphanumeric', 'special', 'modifier'
            is_press    INTEGER     -- 1 = key_down, 0 = key_up
        )
        """,

        # ── Eye / Iris Events ─────────────────────────────────────────────
        """
        CREATE TABLE IF NOT EXISTS eye_events (
            event_id    INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(user_id),
            session_id  INTEGER REFERENCES sessions(session_id),
            event_time  TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
            left_ear    REAL,       -- Eye Aspect Ratio – left eye
            right_ear   REAL,       -- Eye Aspect Ratio – right eye
            avg_ear     REAL,
            blink_detected INTEGER, -- 1 if blink in this frame
            iris_x      REAL,       -- normalised horizontal gaze estimate
            iris_y      REAL        -- normalised vertical gaze estimate
        )
        """,

        # ── Dizziness / Fatigue Alerts ────────────────────────────────────
        """
        CREATE TABLE IF NOT EXISTS dizziness_alerts (
            alert_id    INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(user_id),
            session_id  INTEGER REFERENCES sessions(session_id),
            alert_time  TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
            alert_type  TEXT,       -- 'PERCLOS', 'HEAD_TILT', 'STARE'
            severity    TEXT,       -- 'LOW', 'MEDIUM', 'HIGH'
            details     TEXT
        )
        """
    ]

    with _get_connection() as conn:
        for stmt in ddl_statements:
            conn.execute(stmt)
        conn.commit()

    logger.info("Database schema verified / created at: %s", DATABASE_PATH)


# ---------------------------------------------------------------------------
# User Operations
# ---------------------------------------------------------------------------
def register_user(username: str, email: str, password_hash: str,
                  full_name: str = "", department: str = "") -> int:
    """
    Insert a new user record.  Returns the new user_id, or -1 on conflict.
    """
    sql = """
        INSERT INTO users (username, email, password_hash, full_name, department)
        VALUES (?, ?, ?, ?, ?)
    """
    try:
        with _get_connection() as conn:
            cursor = conn.execute(sql, (username, email, password_hash,
                                        full_name, department))
            conn.commit()
            logger.info("New user registered: %s (id=%d)", username, cursor.lastrowid)
            return cursor.lastrowid
    except sqlite3.IntegrityError:
        logger.warning("Registration conflict for username/email: %s / %s",
                       username, email)
        return -1


def get_user_by_username(username: str) -> sqlite3.Row | None:
    """Return a user row dict for the given username, or None."""
    sql = "SELECT * FROM users WHERE username = ? AND is_active = 1"
    with _get_connection() as conn:
        return conn.execute(sql, (username,)).fetchone()


def get_user_by_email(email: str) -> sqlite3.Row | None:
    """Return a user row dict for the given email, or None."""
    sql = "SELECT * FROM users WHERE email = ? AND is_active = 1"
    with _get_connection() as conn:
        return conn.execute(sql, (email,)).fetchone()


# ---------------------------------------------------------------------------
# Session Operations
# ---------------------------------------------------------------------------
def start_session(user_id: int) -> int:
    """Open a new session; return session_id."""
    sql = "INSERT INTO sessions (user_id) VALUES (?)"
    with _get_connection() as conn:
        cursor = conn.execute(sql, (user_id,))
        conn.commit()
        return cursor.lastrowid


def end_session(session_id: int) -> None:
    """Record logout time and compute duration in seconds."""
    sql = """
        UPDATE sessions
        SET    logout_time = datetime('now','localtime'),
               duration_seconds = (
                   CAST((julianday('now','localtime') -
                         julianday(login_time)) * 86400 AS INTEGER)
               )
        WHERE  session_id = ?
    """
    with _get_connection() as conn:
        conn.execute(sql, (session_id,))
        conn.commit()


# ---------------------------------------------------------------------------
# Mouse Event Logging
# ---------------------------------------------------------------------------
def log_mouse_event(user_id: int, session_id: int, pos_x: float, pos_y: float,
                    event_type: str, delta: float = 0.0) -> None:
    sql = """
        INSERT INTO mouse_events
            (user_id, session_id, pos_x, pos_y, event_type, delta_distance)
        VALUES (?, ?, ?, ?, ?, ?)
    """
    with _get_connection() as conn:
        conn.execute(sql, (user_id, session_id, pos_x, pos_y, event_type, delta))
        conn.commit()


# ---------------------------------------------------------------------------
# Keyboard Event Logging
# ---------------------------------------------------------------------------
def log_keyboard_event(user_id: int, session_id: int,
                       key_category: str, is_press: bool) -> None:
    sql = """
        INSERT INTO keyboard_events
            (user_id, session_id, key_category, is_press)
        VALUES (?, ?, ?, ?)
    """
    with _get_connection() as conn:
        conn.execute(sql, (user_id, session_id, key_category, int(is_press)))
        conn.commit()


# ---------------------------------------------------------------------------
# Eye Event Logging
# ---------------------------------------------------------------------------
def log_eye_event(user_id: int, session_id: int,
                  left_ear: float, right_ear: float,
                  blink_detected: bool,
                  iris_x: float = 0.0, iris_y: float = 0.0) -> None:
    avg_ear = (left_ear + right_ear) / 2
    sql = """
        INSERT INTO eye_events
            (user_id, session_id, left_ear, right_ear, avg_ear,
             blink_detected, iris_x, iris_y)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    with _get_connection() as conn:
        conn.execute(sql, (user_id, session_id, left_ear, right_ear,
                           avg_ear, int(blink_detected), iris_x, iris_y))
        conn.commit()


# ---------------------------------------------------------------------------
# Dizziness Alert Logging
# ---------------------------------------------------------------------------
def log_dizziness_alert(user_id: int, session_id: int,
                        alert_type: str, severity: str,
                        details: str = "") -> None:
    sql = """
        INSERT INTO dizziness_alerts
            (user_id, session_id, alert_type, severity, details)
        VALUES (?, ?, ?, ?, ?)
    """
    with _get_connection() as conn:
        conn.execute(sql, (user_id, session_id, alert_type, severity, details))
        conn.commit()
    logger.warning("Dizziness alert [%s / %s] for user_id=%d: %s",
                   alert_type, severity, user_id, details)


# ---------------------------------------------------------------------------
# Reporting Queries
# ---------------------------------------------------------------------------
def get_session_summary(user_id: int, limit: int = 10) -> list:
    """Return the N most recent sessions with basic statistics for a user."""
    sql = """
        SELECT  s.session_id,
                s.login_time,
                s.logout_time,
                s.duration_seconds,
                COUNT(DISTINCT me.event_id)  AS mouse_events,
                COUNT(DISTINCT ke.event_id)  AS key_events,
                COUNT(DISTINCT da.alert_id)  AS dizziness_alerts
        FROM    sessions s
        LEFT JOIN mouse_events    me ON me.session_id = s.session_id
        LEFT JOIN keyboard_events ke ON ke.session_id = s.session_id
        LEFT JOIN dizziness_alerts da ON da.session_id = s.session_id
        WHERE   s.user_id = ?
        GROUP   BY s.session_id
        ORDER   BY s.login_time DESC
        LIMIT   ?
    """
    with _get_connection() as conn:
        return [dict(row) for row in conn.execute(sql, (user_id, limit))]
