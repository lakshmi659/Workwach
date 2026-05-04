import sqlite3, logging, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from config import DATABASE_PATH
logger = logging.getLogger(__name__)

def _get_connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def initialize_database():
    stmts = [
        """CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE, email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL, full_name TEXT, department TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            is_active INTEGER NOT NULL DEFAULT 1)""",
        """CREATE TABLE IF NOT EXISTS sessions (
            session_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(user_id),
            login_time TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            logout_time TEXT, duration_seconds INTEGER)""",
        """CREATE TABLE IF NOT EXISTS mouse_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, session_id INTEGER,
            event_time TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            pos_x REAL, pos_y REAL, event_type TEXT, delta_distance REAL)""",
        """CREATE TABLE IF NOT EXISTS keyboard_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, session_id INTEGER,
            event_time TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            key_category TEXT, is_press INTEGER)""",
        """CREATE TABLE IF NOT EXISTS eye_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, session_id INTEGER,
            event_time TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            left_ear REAL, right_ear REAL, avg_ear REAL,
            blink_detected INTEGER, iris_x REAL, iris_y REAL)""",
        """CREATE TABLE IF NOT EXISTS dizziness_alerts (
            alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, session_id INTEGER,
            alert_time TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            alert_type TEXT, severity TEXT, details TEXT)"""
    ]
    with _get_connection() as conn:
        for s in stmts: conn.execute(s)
        conn.commit()
    logger.info("Database ready: %s", DATABASE_PATH)

def register_user(username, email, password_hash, full_name="", department=""):
    try:
        with _get_connection() as conn:
            cur = conn.execute(
                "INSERT INTO users (username,email,password_hash,full_name,department) VALUES (?,?,?,?,?)",
                (username, email, password_hash, full_name, department))
            conn.commit(); return cur.lastrowid
    except sqlite3.IntegrityError: return -1

def get_user_by_username(username):
    with _get_connection() as conn:
        return conn.execute("SELECT * FROM users WHERE username=? AND is_active=1",(username,)).fetchone()

def get_user_by_email(email):
    with _get_connection() as conn:
        return conn.execute("SELECT * FROM users WHERE email=? AND is_active=1",(email,)).fetchone()

def start_session(user_id):
    with _get_connection() as conn:
        cur = conn.execute("INSERT INTO sessions (user_id) VALUES (?)",(user_id,))
        conn.commit(); return cur.lastrowid

def end_session(session_id):
    with _get_connection() as conn:
        conn.execute("""UPDATE sessions SET logout_time=datetime('now','localtime'),
            duration_seconds=(CAST((julianday('now','localtime')-julianday(login_time))*86400 AS INTEGER))
            WHERE session_id=?""",(session_id,))
        conn.commit()

def log_mouse_event(user_id, session_id, pos_x, pos_y, event_type, delta=0.0):
    with _get_connection() as conn:
        conn.execute("INSERT INTO mouse_events (user_id,session_id,pos_x,pos_y,event_type,delta_distance) VALUES (?,?,?,?,?,?)",
            (user_id,session_id,pos_x,pos_y,event_type,delta)); conn.commit()

def log_keyboard_event(user_id, session_id, key_category, is_press):
    with _get_connection() as conn:
        conn.execute("INSERT INTO keyboard_events (user_id,session_id,key_category,is_press) VALUES (?,?,?,?)",
            (user_id,session_id,key_category,int(is_press))); conn.commit()

def log_eye_event(user_id, session_id, left_ear, right_ear, blink_detected, iris_x=0.0, iris_y=0.0):
    avg = (left_ear+right_ear)/2
    with _get_connection() as conn:
        conn.execute("INSERT INTO eye_events (user_id,session_id,left_ear,right_ear,avg_ear,blink_detected,iris_x,iris_y) VALUES (?,?,?,?,?,?,?,?)",
            (user_id,session_id,left_ear,right_ear,avg,int(blink_detected),iris_x,iris_y)); conn.commit()

def log_dizziness_alert(user_id, session_id, alert_type, severity, details=""):
    with _get_connection() as conn:
        conn.execute("INSERT INTO dizziness_alerts (user_id,session_id,alert_type,severity,details) VALUES (?,?,?,?,?)",
            (user_id,session_id,alert_type,severity,details)); conn.commit()

def get_session_summary(user_id, limit=10):
    sql = """SELECT s.session_id,s.login_time,s.logout_time,s.duration_seconds,
        COUNT(DISTINCT me.event_id) AS mouse_events,
        COUNT(DISTINCT ke.event_id) AS key_events,
        COUNT(DISTINCT da.alert_id) AS dizziness_alerts
        FROM sessions s
        LEFT JOIN mouse_events me ON me.session_id=s.session_id
        LEFT JOIN keyboard_events ke ON ke.session_id=s.session_id
        LEFT JOIN dizziness_alerts da ON da.session_id=s.session_id
        WHERE s.user_id=? GROUP BY s.session_id ORDER BY s.login_time DESC LIMIT ?"""
    with _get_connection() as conn:
        return [dict(r) for r in conn.execute(sql,(user_id,limit))]