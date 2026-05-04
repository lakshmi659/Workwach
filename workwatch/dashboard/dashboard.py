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
        self.root.title(f"WorkWatch - {user_info['full_name']}")
        self.root.configure(bg=P["bg"]); self.root.minsize(820,560)
        self.root.protocol("WM_DELETE_WINDOW",self._logout)
        self._build(); self._start(); self._tick()

    def _build(self):
        hdr=tk.Frame(self.root,bg=P["sf"],pady=12); hdr.pack(fill="x")
        tk.Label(hdr,text="WorkWatch",font=("Segoe UI",18,"bold"),bg=P["sf"],fg=P["bl"]).pack(side="left",padx=20)
        tk.Label(hdr,text=f"  {self._info['full_name']}  |  Session #{self._sid}",font=("Segoe UI",10),bg=P["sf"],fg=P["sub"]).pack(side="left")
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
        self._ce.set(f"{es['avg_ear']:.3f}"); self._cb.set(es["total_blinks"])
        self._cpc.set(f"{self._dd.perclos*100:.1f}"); self._ct.set(f"{self._dd.head_tilt_degrees:.1f}")
        idle=max(ms["idle_seconds"],ks["idle_seconds"])
        self._sv.set(f"Monitoring active  •  Idle: {int(idle//60)}m {int(idle%60)}s  •  KPM: {ks['kpm']}  •  EAR: {es['avg_ear']:.3f}")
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