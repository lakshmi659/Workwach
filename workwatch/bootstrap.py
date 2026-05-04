import os

files = {}

files["config.py"] = '''
import os
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, "data", "workwatch.db")
LOG_DIR = os.path.join(BASE_DIR, "logs")
REPORT_DIR = os.path.join(BASE_DIR, "reports")
for _dir in (os.path.dirname(DATABASE_PATH), LOG_DIR, REPORT_DIR):
    os.makedirs(_dir, exist_ok=True)
PASSWORD_MIN_LENGTH = 6
BCRYPT_ROUNDS = 12
MOUSE_SAMPLE_INTERVAL = 5
MOUSE_IDLE_THRESHOLD = 10
KPM_WINDOW_SECONDS = 60
CAMERA_INDEX = 0
CAMERA_FPS = 10
EAR_BLINK_THRESHOLD = 0.22
EAR_CONSEC_FRAMES = 3
PERCLOS_THRESHOLD = 0.80
PERCLOS_WINDOW_SECONDS = 60
HEAD_TILT_ANGLE_THRESHOLD = 20.0
STARE_DURATION_THRESHOLD = 8.0
INACTIVITY_TIMEOUT = 300
'''.strip()

files["main.py"] = '''
import logging, os, sys
LOG_FILE = os.path.join(os.path.dirname(__file__), "logs", "workwatch.log")
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
logging.basicConfig(level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s - %(message)s",
    handlers=[logging.FileHandler(LOG_FILE, encoding="utf-8"),
              logging.StreamHandler(sys.stdout)])
logger = logging.getLogger(__name__)
from database.db_manager import initialize_database
from auth.login import LoginWindow
from auth.register import RegisterWindow
from dashboard.dashboard import Dashboard

class WorkWatchApp:
    def __init__(self):
        initialize_database()
        self._show_login()
    def _show_login(self):
        LoginWindow(on_success=self._on_login_success,
                    on_register=self._show_register).run()
    def _show_register(self):
        RegisterWindow(on_success=lambda _uid: self._show_login()).run()
    def _on_login_success(self, user_info):
        Dashboard(user_info=user_info, on_logout=self._show_login).run()

if __name__ == "__main__":
    WorkWatchApp()
'''.strip()

files["database/__init__.py"] = ""

files["database/db_manager.py"] = '''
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
            created_at TEXT NOT NULL DEFAULT (datetime(\'now\',\'localtime\')),
            is_active INTEGER NOT NULL DEFAULT 1)""",
        """CREATE TABLE IF NOT EXISTS sessions (
            session_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(user_id),
            login_time TEXT NOT NULL DEFAULT (datetime(\'now\',\'localtime\')),
            logout_time TEXT, duration_seconds INTEGER)""",
        """CREATE TABLE IF NOT EXISTS mouse_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, session_id INTEGER,
            event_time TEXT NOT NULL DEFAULT (datetime(\'now\',\'localtime\')),
            pos_x REAL, pos_y REAL, event_type TEXT, delta_distance REAL)""",
        """CREATE TABLE IF NOT EXISTS keyboard_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, session_id INTEGER,
            event_time TEXT NOT NULL DEFAULT (datetime(\'now\',\'localtime\')),
            key_category TEXT, is_press INTEGER)""",
        """CREATE TABLE IF NOT EXISTS eye_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, session_id INTEGER,
            event_time TEXT NOT NULL DEFAULT (datetime(\'now\',\'localtime\')),
            left_ear REAL, right_ear REAL, avg_ear REAL,
            blink_detected INTEGER, iris_x REAL, iris_y REAL)""",
        """CREATE TABLE IF NOT EXISTS dizziness_alerts (
            alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, session_id INTEGER,
            alert_time TEXT NOT NULL DEFAULT (datetime(\'now\',\'localtime\')),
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
        conn.execute("""UPDATE sessions SET logout_time=datetime(\'now\',\'localtime\'),
            duration_seconds=(CAST((julianday(\'now\',\'localtime\')-julianday(login_time))*86400 AS INTEGER))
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
'''.strip()

files["auth/__init__.py"] = ""

files["auth/register.py"] = '''
import tkinter as tk
from tkinter import messagebox
import re, logging, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bcrypt
from config import PASSWORD_MIN_LENGTH, BCRYPT_ROUNDS
from database.db_manager import register_user, get_user_by_username, get_user_by_email
logger = logging.getLogger(__name__)

def _is_valid_email(e): return bool(re.match(r"^[a-zA-Z0-9_.+\\-]+@[a-zA-Z0-9\\-]+\\.[a-zA-Z0-9\\-.]+$", e))
def _hash_password(p):
    return bcrypt.hashpw(p.encode("utf-8"), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("utf-8")

class RegisterWindow:
    def __init__(self, master=None, on_success=None):
        self._on_success = on_success
        self.root = tk.Toplevel(master) if master else tk.Tk()
        self.root.title("WorkWatch - Register")
        self.root.configure(bg="#1e1e2e")
        self.root.resizable(False, False)
        self._build_ui()
        self.root.grab_set()

    def _build_ui(self):
        BG="#1e1e2e"; FBG="#2a2a3d"; FG="#cdd6f4"; ACC="#89b4fa"; ERR="#f38ba8"
        tk.Label(self.root,text="WorkWatch",font=("Segoe UI",22,"bold"),bg=BG,fg=ACC).pack(pady=(20,2))
        tk.Label(self.root,text="New Employee Registration",font=("Segoe UI",10),bg=BG,fg=FG).pack(pady=(0,14))
        frame=tk.Frame(self.root,bg=FBG,padx=30,pady=20); frame.pack(padx=40)
        fields=[("Full Name","full_name",False),("Username","username",False),
                ("Email","email",False),("Department","department",False),
                ("Password","password",True),("Confirm Password","confirm",True)]
        self._vars={}; self._errors={}
        for i,(lbl,key,secret) in enumerate(fields):
            tk.Label(frame,text=lbl,font=("Segoe UI",10),bg=FBG,fg=FG,anchor="w",width=18).grid(row=i*2,column=0,sticky="w",pady=(8,0))
            v=tk.StringVar(); self._vars[key]=v
            tk.Entry(frame,textvariable=v,font=("Segoe UI",10),bg="#313244",fg=FG,
                     insertbackground=FG,relief="flat",bd=4,width=28,
                     show="*" if secret else "").grid(row=i*2,column=1,sticky="ew",pady=(8,0),padx=(10,0))
            e=tk.Label(frame,text="",font=("Segoe UI",8),bg=FBG,fg=ERR,anchor="w")
            e.grid(row=i*2+1,column=1,sticky="w",padx=(10,0)); self._errors[key]=e
        tk.Button(self.root,text="Create Account",font=("Segoe UI",11,"bold"),
                  bg=ACC,fg="#1e1e2e",relief="flat",bd=0,cursor="hand2",
                  padx=20,pady=8,command=self._submit).pack(pady=20)
        tk.Label(self.root,text="Already registered? Login ->",font=("Segoe UI",9,"underline"),
                 bg=BG,fg=ACC,cursor="hand2").pack(pady=(0,16))

    def _submit(self):
        for l in self._errors.values(): l.config(text="")
        v={k:sv.get().strip() for k,sv in self._vars.items()}; ok=True
        if not v["full_name"]: self._errors["full_name"].config(text="Required."); ok=False
        if len(v["username"])<3: self._errors["username"].config(text="Min 3 chars."); ok=False
        elif get_user_by_username(v["username"]): self._errors["username"].config(text="Taken."); ok=False
        if not _is_valid_email(v["email"]): self._errors["email"].config(text="Invalid email."); ok=False
        elif get_user_by_email(v["email"]): self._errors["email"].config(text="Already used."); ok=False
        if len(v["password"])<PASSWORD_MIN_LENGTH: self._errors["password"].config(text=f"Min {PASSWORD_MIN_LENGTH} chars."); ok=False
        if v["password"]!=v["confirm"]: self._errors["confirm"].config(text="No match."); ok=False
        if not ok: return
        uid=register_user(v["username"],v["email"],_hash_password(v["password"]),v["full_name"],v["department"])
        if uid==-1: messagebox.showerror("Error","Username or email already exists.",parent=self.root); return
        messagebox.showinfo("Success",f"Welcome {v[\'full_name\']}! Account created.",parent=self.root)
        self.root.destroy()
        if self._on_success: self._on_success(uid)

    def run(self): self.root.mainloop()
'''.strip()

files["auth/login.py"] = '''
import tkinter as tk
from tkinter import messagebox
import logging, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bcrypt
from database.db_manager import get_user_by_username, start_session
logger = logging.getLogger(__name__)

def _verify(plain, hashed):
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))

class LoginWindow:
    def __init__(self, master=None, on_success=None, on_register=None):
        self._on_success=on_success; self._on_register=on_register; self._attempts=0
        self.root=tk.Toplevel(master) if master else tk.Tk()
        self.root.title("WorkWatch - Login")
        self.root.configure(bg="#1e1e2e"); self.root.resizable(False,False)
        self._build_ui()

    def _build_ui(self):
        BG="#1e1e2e"; FBG="#2a2a3d"; FG="#cdd6f4"; ACC="#89b4fa"; ERR="#f38ba8"
        tk.Label(self.root,text="WorkWatch",font=("Segoe UI",26,"bold"),bg=BG,fg=ACC).pack(pady=(28,2))
        tk.Label(self.root,text="Employee Login Portal",font=("Segoe UI",10),bg=BG,fg=FG).pack(pady=(0,16))
        frame=tk.Frame(self.root,bg=FBG,padx=36,pady=26); frame.pack(padx=44)
        tk.Label(frame,text="Username",font=("Segoe UI",10),bg=FBG,fg=FG,anchor="w",width=12).grid(row=0,column=0,sticky="w",pady=(0,6))
        self._uv=tk.StringVar()
        self._ue=tk.Entry(frame,textvariable=self._uv,font=("Segoe UI",11),bg="#313244",fg=FG,insertbackground=FG,relief="flat",bd=4,width=22)
        self._ue.grid(row=0,column=1,sticky="ew",padx=(10,0),pady=(0,6))
        tk.Label(frame,text="Password",font=("Segoe UI",10),bg=FBG,fg=FG,anchor="w",width=12).grid(row=1,column=0,sticky="w",pady=(6,0))
        self._pv=tk.StringVar()
        tk.Entry(frame,textvariable=self._pv,font=("Segoe UI",11),bg="#313244",fg=FG,insertbackground=FG,relief="flat",bd=4,width=22,show="*").grid(row=1,column=1,sticky="ew",padx=(10,0),pady=(6,0))
        self._fb=tk.Label(frame,text="",font=("Segoe UI",9),bg=FBG,fg=ERR)
        self._fb.grid(row=2,column=0,columnspan=2,pady=(8,0),sticky="w")
        self._btn=tk.Button(self.root,text="Login",font=("Segoe UI",12,"bold"),bg=ACC,fg="#1e1e2e",
                            activebackground="#74c7ec",relief="flat",bd=0,cursor="hand2",
                            padx=28,pady=8,command=self._login)
        self._btn.pack(pady=18)
        self.root.bind("<Return>", lambda e: self._login())
        reg=tk.Label(self.root,text="New employee? Register here ->",font=("Segoe UI",9,"underline"),bg=BG,fg=ACC,cursor="hand2")
        reg.pack(pady=(0,20)); reg.bind("<Button-1>",lambda e: self._on_register() if self._on_register else None)
        self._ue.focus_set()

    def _login(self):
        u=self._uv.get().strip(); p=self._pv.get()
        if not u or not p: self._fb.config(text="Enter username and password."); return
        row=get_user_by_username(u)
        if not row or not _verify(p, row["password_hash"]):
            self._attempts+=1; rem=5-self._attempts
            self._fb.config(text=f"Invalid credentials. {rem} attempt(s) left." if rem>0 else "Locked.")
            if rem<=0: self._btn.config(state="disabled")
            return
        sid=start_session(row["user_id"])
        payload={"user_id":row["user_id"],"username":row["username"],"full_name":row["full_name"],"session_id":sid}
        self.root.destroy()
        if self._on_success: self._on_success(payload)

    def run(self): self.root.mainloop()
'''.strip()

files["tracking/__init__.py"] = ""

files["tracking/mouse_tracker.py"] = '''
import math, time, threading, logging, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pynput import mouse as pm
from config import MOUSE_SAMPLE_INTERVAL, MOUSE_IDLE_THRESHOLD, INACTIVITY_TIMEOUT
from database.db_manager import log_mouse_event
logger = logging.getLogger(__name__)

class MouseTracker:
    def __init__(self, user_id, session_id):
        self._uid=user_id; self._sid=session_id
        self._cur=(0,0); self._last=(0,0)
        self._dist=0.0; self._clicks=0; self._scrolls=0
        self._last_move=time.time(); self._running=False; self._lock=threading.Lock()

    def start(self):
        self._running=True
        self._listener=pm.Listener(on_move=self._mv,on_click=self._cl,on_scroll=self._sc)
        self._listener.daemon=True; self._listener.start()
        threading.Thread(target=self._loop,daemon=True).start()

    def stop(self): self._running=False; self._listener.stop()

    @property
    def idle_seconds(self): return time.time()-self._last_move
    @property
    def summary(self): return {"total_distance_px":round(self._dist,1),"click_count":self._clicks,"scroll_count":self._scrolls,"idle_seconds":round(self.idle_seconds,1)}

    def _mv(self,x,y):
        with self._lock: self._cur=(x,y); self._last_move=time.time()
    def _cl(self,x,y,btn,pressed):
        if pressed:
            with self._lock: self._clicks+=1
            log_mouse_event(self._uid,self._sid,x,y,"click",0.0)
    def _sc(self,x,y,dx,dy):
        with self._lock: self._scrolls+=1
        log_mouse_event(self._uid,self._sid,x,y,"scroll",0.0)
    def _loop(self):
        while self._running:
            time.sleep(MOUSE_SAMPLE_INTERVAL)
            with self._lock: c=self._cur; l=self._last
            d=math.hypot(c[0]-l[0],c[1]-l[1])
            if d>=MOUSE_IDLE_THRESHOLD:
                self._dist+=d
                log_mouse_event(self._uid,self._sid,c[0],c[1],"move",round(d,2))
            with self._lock: self._last=c
'''.strip()

files["tracking/keyboard_tracker.py"] = '''
import time, threading, collections, logging, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pynput import keyboard as pk
from config import KPM_WINDOW_SECONDS
from database.db_manager import log_keyboard_event
logger = logging.getLogger(__name__)

def _cat(key):
    try:
        n=key.name.lower()
        if n in {"shift","shift_l","shift_r","ctrl","ctrl_l","ctrl_r","alt","alt_l","alt_r","cmd","caps_lock"}: return "modifier"
        if n in {"f1","f2","f3","f4","f5","f6","f7","f8","f9","f10","f11","f12","up","down","left","right","home","end"}: return "function"
        return "special"
    except AttributeError:
        try:
            if key.char and (key.char.isalpha() or key.char.isdigit()): return "alphanumeric"
        except: pass
        return "special"

class KeyboardTracker:
    def __init__(self, user_id, session_id):
        self._uid=user_id; self._sid=session_id
        self._total=0; self._cats=collections.defaultdict(int)
        self._ts=collections.deque(); self._last=time.time()
        self._running=False; self._lock=threading.Lock()

    def start(self):
        self._running=True
        self._listener=pk.Listener(on_press=self._press,on_release=self._rel)
        self._listener.daemon=True; self._listener.start()

    def stop(self): self._running=False; self._listener.stop()

    @property
    def kpm(self):
        now=time.time(); cut=now-KPM_WINDOW_SECONDS
        with self._lock:
            while self._ts and self._ts[0]<cut: self._ts.popleft()
            c=len(self._ts)
        return round(c/(KPM_WINDOW_SECONDS/60),1)

    @property
    def idle_seconds(self): return time.time()-self._last
    @property
    def summary(self): return {"total_presses":self._total,"kpm":self.kpm,"category_counts":dict(self._cats),"idle_seconds":round(self.idle_seconds,1)}

    def _press(self,key):
        cat=_cat(key); now=time.time()
        with self._lock: self._total+=1; self._cats[cat]+=1; self._ts.append(now); self._last=now
        log_keyboard_event(self._uid,self._sid,cat,True)

    def _rel(self,key):
        log_keyboard_event(self._uid,self._sid,_cat(key),False)
'''.strip()

files["tracking/eye_tracker.py"] = '''
import time, threading, logging, math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import cv2, mediapipe as mp, numpy as np
from config import CAMERA_INDEX,CAMERA_FPS,EAR_BLINK_THRESHOLD,EAR_CONSEC_FRAMES
from database.db_manager import log_eye_event
logger = logging.getLogger(__name__)

L_IDX=[33,160,158,133,153,144]; R_IDX=[362,385,387,263,373,380]
LI_IDX=[468,469,470,471]; RI_IDX=[473,474,475,476]

def _eu(a,b): return math.hypot(a[0]-b[0],a[1]-b[1])
def _ear(lms,idx,w,h):
    def p(i): lm=lms[i]; return (lm.x*w,lm.y*h)
    p1,p2,p3,p4,p5,p6=(p(i) for i in idx)
    h2=_eu(p1,p4); return ((_eu(p2,p6)+_eu(p3,p5))/(2*h2)) if h2>0 else 0.0
def _iris(lms,idx,w,h):
    return (sum(lms[i].x*w for i in idx)/len(idx), sum(lms[i].y*h for i in idx)/len(idx))

class EyeTracker:
    def __init__(self,user_id,session_id,show_feed=False):
        self._uid=user_id; self._sid=session_id; self._show=show_feed
        self._fm=mp.solutions.face_mesh.FaceMesh(max_num_faces=1,refine_landmarks=True,
            min_detection_confidence=0.5,min_tracking_confidence=0.5)
        self._bc=0; self._blinks=0; self._last_blink=time.time()
        self._le=0.0; self._re=0.0; self._iris=(0.5,0.5)
        self._running=False; self._lock=threading.Lock()

    def start(self):
        self._running=True
        threading.Thread(target=self._loop,daemon=True,name="EyeTracker").start()

    def stop(self): self._running=False

    @property
    def latest_ear(self):
        with self._lock: return (self._le+self._re)/2
    @property
    def seconds_since_blink(self): return time.time()-self._last_blink
    @property
    def total_blinks(self): return self._blinks
    @property
    def summary(self): return {"total_blinks":self._blinks,"seconds_since_blink":round(self.seconds_since_blink,1),"avg_ear":round(self.latest_ear,4),"iris_pos":self._iris}

    def _loop(self):
        cap=cv2.VideoCapture(CAMERA_INDEX)
        if not cap.isOpened(): logger.error("Cannot open camera %d",CAMERA_INDEX); self._running=False; return
        inv=1.0/CAMERA_FPS
        while self._running:
            t0=time.time(); ret,frame=cap.read()
            if not ret: time.sleep(0.5); continue
            h,w=frame.shape[:2]; rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
            res=self._fm.process(rgb)
            le=re=0.0; ix=iy=0.5; blink=False
            if res.multi_face_landmarks:
                lms=res.multi_face_landmarks[0].landmark
                le=_ear(lms,L_IDX,w,h); re=_ear(lms,R_IDX,w,h); avg=(le+re)/2
                if avg<EAR_BLINK_THRESHOLD: self._bc+=1
                else:
                    if self._bc>=EAR_CONSEC_FRAMES: blink=True; self._blinks+=1; self._last_blink=time.time()
                    self._bc=0
                try:
                    lc=_iris(lms,LI_IDX,w,h); rc=_iris(lms,RI_IDX,w,h)
                    ix=((lc[0]+rc[0])/2)/w; iy=((lc[1]+rc[1])/2)/h
                except: pass
            with self._lock: self._le=le; self._re=re; self._iris=(round(ix,4),round(iy,4))
            log_eye_event(self._uid,self._sid,le,re,blink,ix,iy)
            sl=inv-(time.time()-t0)
            if sl>0: time.sleep(sl)
        cap.release()
'''.strip()

files["tracking/dizziness_detector.py"] = '''
import time, math, threading, logging, collections, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import cv2, mediapipe as mp, numpy as np
from config import (CAMERA_INDEX,CAMERA_FPS,PERCLOS_THRESHOLD,PERCLOS_WINDOW_SECONDS,
    HEAD_TILT_ANGLE_THRESHOLD,STARE_DURATION_THRESHOLD,EAR_BLINK_THRESHOLD)
from database.db_manager import log_dizziness_alert
logger=logging.getLogger(__name__)

class DizzinessDetector:
    def __init__(self,user_id,session_id,eye_tracker,alert_callback=None):
        self._uid=user_id; self._sid=session_id; self._et=eye_tracker; self._cb=alert_callback
        self._pw=collections.deque(); self._perclos=0.0; self._tilt=0.0
        self._cool={}; self._COOL=30.0; self._running=False
        self._fm=mp.solutions.face_mesh.FaceMesh(max_num_faces=1,refine_landmarks=False,
            min_detection_confidence=0.5,min_tracking_confidence=0.5)

    def start(self):
        self._running=True
        threading.Thread(target=self._loop,daemon=True,name="Dizziness").start()

    def stop(self): self._running=False

    @property
    def perclos(self): return round(self._perclos,3)
    @property
    def head_tilt_degrees(self): return round(self._tilt,1)

    def _loop(self):
        cap=cv2.VideoCapture(CAMERA_INDEX)
        if not cap.isOpened(): return
        inv=1.0/CAMERA_FPS
        while self._running:
            t0=time.time(); ret,frame=cap.read()
            if not ret: time.sleep(0.5); continue
            h,w=frame.shape[:2]; rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
            now=time.time(); ear=self._et.latest_ear
            self._pw.append((now,int(ear<EAR_BLINK_THRESHOLD)))
            cut=now-PERCLOS_WINDOW_SECONDS
            while self._pw and self._pw[0][0]<cut: self._pw.popleft()
            if self._pw: self._perclos=sum(v for _,v in self._pw)/len(self._pw)
            self._check_perclos()
            res=self._fm.process(rgb)
            if res.multi_face_landmarks:
                lms=res.multi_face_landmarks[0].landmark
                def pt(i): lm=lms[i]; return [lm.x*w,lm.y*h]
                n=pt(1); c=pt(152); dx=n[0]-c[0]; dy=n[1]-c[1]
                self._tilt=math.degrees(math.atan2(dx,-dy))
                self._check_tilt()
            self._check_stare()
            sl=inv-(time.time()-t0)
            if sl>0: time.sleep(sl)
        cap.release()

    def _check_perclos(self):
        if self._perclos>=PERCLOS_THRESHOLD:
            sev="HIGH" if self._perclos>=0.9 else "MEDIUM"
            self._alert("PERCLOS",sev,f"PERCLOS={self._perclos:.1%}")
    def _check_tilt(self):
        if abs(self._tilt)>=HEAD_TILT_ANGLE_THRESHOLD:
            self._alert("HEAD_TILT","MEDIUM",f"Head roll={self._tilt:.1f}deg")
    def _check_stare(self):
        s=self._et.seconds_since_blink
        if s>=STARE_DURATION_THRESHOLD:
            self._alert("STARE","LOW",f"No blink for {s:.1f}s")
    def _alert(self,atype,sev,details):
        now=time.time()
        if now-self._cool.get(atype,0)<self._COOL: return
        self._cool[atype]=now
        log_dizziness_alert(self._uid,self._sid,atype,sev,details)
        if self._cb:
            try: self._cb(atype,sev,details)
            except: pass
'''.strip()

files["dashboard/__init__.py"] = ""

files["dashboard/dashboard.py"] = '''
import tkinter as tk
from tkinter import ttk
import logging, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from database.db_manager import end_session, get_session_summary
from tracking.mouse_tracker import MouseTracker
from tracking.keyboard_tracker import KeyboardTracker
from tracking.eye_tracker import EyeTracker
from tracking.dizziness_detector import DizzinessDetector
logger=logging.getLogger(__name__)

P={"bg":"#1e1e2e","sf":"#2a2a3d","ov":"#313244","tx":"#cdd6f4","sub":"#a6adc8",
   "bl":"#89b4fa","gr":"#a6e3a1","ye":"#f9e2af","re":"#f38ba8","la":"#b4befe","pe":"#fab387"}

class MetricCard(tk.Frame):
    def __init__(self,parent,title,unit="",accent=None,**kw):
        super().__init__(parent,bg=P["sf"],padx=16,pady=12,**kw)
        accent=accent or P["bl"]
        tk.Label(self,text=title.upper(),font=("Segoe UI",8,"bold"),bg=P["sf"],fg=P["sub"]).pack(anchor="w")
        self._v=tk.StringVar(value="—")
        tk.Label(self,textvariable=self._v,font=("Segoe UI",22,"bold"),bg=P["sf"],fg=accent).pack(anchor="w")
        if unit: tk.Label(self,text=unit,font=("Segoe UI",8),bg=P["sf"],fg=P["sub"]).pack(anchor="w")
    def set(self,v): self._v.set(str(v))

class Dashboard:
    def __init__(self,user_info,on_logout=None):
        self._info=user_info; self._ol=on_logout
        self._uid=user_info["user_id"]; self._sid=user_info["session_id"]
        self._mt=MouseTracker(self._uid,self._sid)
        self._kt=KeyboardTracker(self._uid,self._sid)
        self._et=EyeTracker(self._uid,self._sid)
        self._dd=DizzinessDetector(self._uid,self._sid,self._et,self._on_alert)
        self.root=tk.Tk()
        self.root.title(f"WorkWatch - {user_info[\'full_name\']}")
        self.root.configure(bg=P["bg"]); self.root.minsize(820,560)
        self.root.protocol("WM_DELETE_WINDOW",self._logout)
        self._build(); self._start(); self._tick()

    def _build(self):
        hdr=tk.Frame(self.root,bg=P["sf"],pady=12); hdr.pack(fill="x")
        tk.Label(hdr,text="WorkWatch",font=("Segoe UI",18,"bold"),bg=P["sf"],fg=P["bl"]).pack(side="left",padx=20)
        tk.Label(hdr,text=f"  {self._info[\'full_name\']}  |  Session #{self._sid}",font=("Segoe UI",10),bg=P["sf"],fg=P["sub"]).pack(side="left")
        tk.Button(hdr,text="Logout",font=("Segoe UI",9,"bold"),bg=P["re"],fg="#1e1e2e",
                  relief="flat",bd=0,padx=14,pady=4,cursor="hand2",command=self._logout).pack(side="right",padx=20)
        self._ab=tk.Label(self.root,text="",font=("Segoe UI",10,"bold"),bg=P["re"],fg="#1e1e2e",pady=6)
        self._sv=tk.StringVar(value="Monitoring active...")
        tk.Label(self.root,textvariable=self._sv,font=("Segoe UI",9),bg=P["bg"],fg=P["gr"]).pack(anchor="w",padx=20)
        cf=tk.Frame(self.root,bg=P["bg"]); cf.pack(fill="both",expand=True,padx=20,pady=12)
        for c in range(4): cf.columnconfigure(c,weight=1,uniform="c")
        tk.Label(cf,text="MOUSE",font=("Segoe UI",9,"bold"),bg=P["bg"],fg=P["sub"]).grid(row=0,column=0,columnspan=2,sticky="w",pady=(4,2))
        self._cd=MetricCard(cf,"Distance","px",P["bl"]); self._cd.grid(row=1,column=0,sticky="nsew",padx=(0,4),pady=4)
        self._cc=MetricCard(cf,"Clicks","",P["la"]); self._cc.grid(row=1,column=1,sticky="nsew",padx=(0,4),pady=4)
        tk.Label(cf,text="KEYBOARD",font=("Segoe UI",9,"bold"),bg=P["bg"],fg=P["sub"]).grid(row=0,column=2,columnspan=2,sticky="w",pady=(4,2))
        self._ck=MetricCard(cf,"KPM","keys/min",P["gr"]); self._ck.grid(row=1,column=2,sticky="nsew",padx=(0,4),pady=4)
        self._cp=MetricCard(cf,"Total Keys","",P["pe"]); self._cp.grid(row=1,column=3,sticky="nsew",padx=(0,4),pady=4)
        tk.Label(cf,text="EYE TRACKING",font=("Segoe UI",9,"bold"),bg=P["bg"],fg=P["sub"]).grid(row=2,column=0,columnspan=2,sticky="w",pady=(12,2))
        self._ce=MetricCard(cf,"Avg EAR","",P["ye"]); self._ce.grid(row=3,column=0,sticky="nsew",padx=(0,4),pady=4)
        self._cb=MetricCard(cf,"Blinks","",P["bl"]); self._cb.grid(row=3,column=1,sticky="nsew",padx=(0,4),pady=4)
        tk.Label(cf,text="FATIGUE / DIZZINESS",font=("Segoe UI",9,"bold"),bg=P["bg"],fg=P["sub"]).grid(row=2,column=2,columnspan=2,sticky="w",pady=(12,2))
        self._cpc=MetricCard(cf,"PERCLOS","%",P["re"]); self._cpc.grid(row=3,column=2,sticky="nsew",padx=(0,4),pady=4)
        self._ct=MetricCard(cf,"Head Tilt","deg",P["pe"]); self._ct.grid(row=3,column=3,sticky="nsew",padx=(0,4),pady=4)
        hf=tk.LabelFrame(self.root,text="Recent Sessions",font=("Segoe UI",9,"bold"),bg=P["bg"],fg=P["sub"],bd=1,relief="solid")
        hf.pack(fill="x",padx=20,pady=(8,16))
        cols=("session_id","login_time","duration_seconds","mouse_events","key_events","dizziness_alerts")
        self._tree=ttk.Treeview(hf,columns=cols,show="headings",height=4)
        for col,hdr2,w in zip(cols,["Session","Login Time","Duration(s)","Mouse","Keys","Alerts"],[60,160,100,80,70,60]):
            self._tree.heading(col,text=hdr2); self._tree.column(col,width=w,anchor="center")
        self._tree.pack(fill="x",padx=8,pady=8)
        s=ttk.Style(); s.theme_use("clam")
        s.configure("Treeview",background=P["sf"],foreground=P["tx"],fieldbackground=P["sf"],rowheight=22)
        s.configure("Treeview.Heading",background=P["ov"],foreground=P["sub"],font=("Segoe UI",9,"bold"))
        for row in get_session_summary(self._uid,5):
            self._tree.insert("","end",values=(row["session_id"],row["login_time"],row["duration_seconds"] or "-",row["mouse_events"],row["key_events"],row["dizziness_alerts"]))

    def _start(self): self._mt.start(); self._kt.start(); self._et.start(); self._dd.start()
    def _stop(self): self._mt.stop(); self._kt.stop(); self._et.stop(); self._dd.stop()

    def _tick(self):
        ms=self._mt.summary; ks=self._kt.summary; es=self._et.summary
        self._cd.set(int(ms["total_distance_px"])); self._cc.set(ms["click_count"])
        self._ck.set(ks["kpm"]); self._cp.set(ks["total_presses"])
        self._ce.set(f"{es[\'avg_ear\']:.3f}"); self._cb.set(es["total_blinks"])
        self._cpc.set(f"{self._dd.perclos*100:.1f}"); self._ct.set(f"{self._dd.head_tilt_degrees:.1f}")
        idle=max(ms["idle_seconds"],ks["idle_seconds"])
        self._sv.set(f"Monitoring active  •  Idle: {int(idle//60)}m {int(idle%60)}s  •  KPM: {ks[\'kpm\']}  •  EAR: {es[\'avg_ear\']:.3f}")
        self.root.after(1000,self._tick)

    def _on_alert(self,atype,sev,msg):
        self.root.after(0,lambda: self._show_banner(f"[{sev}] {atype} - {msg}"))
    def _show_banner(self,msg):
        self._ab.config(text=f"  {msg}"); self._ab.pack(fill="x",padx=20,pady=(0,8))
        self.root.after(8000,lambda: self._ab.pack_forget())

    def _logout(self):
        self._stop(); end_session(self._sid); self.root.destroy()
        if self._ol: self._ol()

    def run(self): self.root.mainloop()
'''.strip()

# ── Write all files ──────────────────────────────────────────────────────────
base = os.path.dirname(os.path.abspath(__file__))
created = []

for rel_path, content in files.items():
    full_path = os.path.join(base, rel_path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    with open(full_path, "w", encoding="utf-8") as f:
        f.write(content)
    created.append(rel_path)

print(f"\n✅  Created {len(created)} files:")
for p in created:
    print(f"   {p}")
print("\nNow run:  python main.py\n")