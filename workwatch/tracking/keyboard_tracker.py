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