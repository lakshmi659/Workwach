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