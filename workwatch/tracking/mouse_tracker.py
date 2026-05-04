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