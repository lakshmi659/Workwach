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