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