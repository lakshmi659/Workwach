import tkinter as tk
from tkinter import messagebox
import re, logging, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bcrypt
from config import PASSWORD_MIN_LENGTH, BCRYPT_ROUNDS
from database.db_manager import register_user, get_user_by_username, get_user_by_email
logger = logging.getLogger(__name__)

def _is_valid_email(e): return bool(re.match(r"^[a-zA-Z0-9_.+\-]+@[a-zA-Z0-9\-]+\.[a-zA-Z0-9\-.]+$", e))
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
        messagebox.showinfo("Success",f"Welcome {v['full_name']}! Account created.",parent=self.root)
        self.root.destroy()
        if self._on_success: self._on_success(uid)

    def run(self): self.root.mainloop()