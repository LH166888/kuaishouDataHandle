"""Client-only license storage and gate. Never imports the issuer."""
from contextlib import closing
from datetime import date
from pathlib import Path
import sqlite3
import tkinter as tk
from tkinter import filedialog, messagebox

from ks_license import device_id, verify


class Store:
    def __init__(self, home, public, device, today=date.today):
        self.db = home / 'license.sqlite3'
        self.public, self.device, self.today = public, device, today

    def check(self, candidate=None):
        self.db.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.db, timeout=3)) as con, con:
            con.execute('BEGIN IMMEDIATE')
            con.execute('CREATE TABLE IF NOT EXISTS license (id INTEGER PRIMARY KEY CHECK(id=1), raw BLOB NOT NULL, last_day TEXT NOT NULL)')
            row = con.execute('SELECT raw,last_day FROM license WHERE id=1').fetchone()
            today = self.today()
            if row and today < date.fromisoformat(row[1]):
                raise ValueError('系统日期早于上次验证日期，请校准日期后重试。')
            if candidate is None and not row:
                raise ValueError('尚未授权。请将申请码发给管理员，然后导入授权文件。')
            raw = row[0] if candidate is None else candidate
            if not isinstance(raw,bytes) or not 0 < len(raw) <= 65536:
                raise ValueError('授权文件为空或超过 64 KB。')
            info = verify(raw,self.public,self.device)
            con.execute('INSERT OR REPLACE INTO license VALUES(1,?,?)',(raw,today.isoformat()))
            return info


def authorize(home):
    try:
        store = Store(home,Path(__file__).with_name('license_public.pem').read_bytes(),device_id())
    except Exception:
        messagebox.showerror('授权不可用','无法读取发行公钥或本机安装标识，请联系管理员确认安装版本。')
        return None
    try:
        return store.check()
    except (ValueError,OSError,sqlite3.Error) as e:
        reason = str(e)
    root = tk.Tk()
    root.title('快手小店数据助手 · 离线授权')
    root.configure(bg='#12283b',padx=24,pady=24)
    root.resizable(False,False)
    tk.Label(root,text='设备授权',bg='#12283b',fg='white',font=('Microsoft YaHei UI',18,'bold')).pack(anchor='w',pady=(0,16))
    card = tk.Frame(root,bg='white',padx=20,pady=20)
    card.pack()
    tk.Label(card,text='本机申请码  /  仅用于绑定当前 Windows 安装',bg='white',fg='#12283b',font=('Microsoft YaHei UI',11,'bold')).pack(anchor='w')
    code = tk.StringVar(value=store.device)
    tk.Entry(card,textvariable=code,state='readonly',width=66,readonlybackground='#eff4f7',font=('Consolas',10),relief='flat').pack(fill='x',pady=12,ipady=8)
    status = tk.StringVar(value=reason)
    tk.Label(card,textvariable=status,bg='white',fg='#98471b',wraplength=480,justify='left').pack(anchor='w',pady=(0,10))
    tk.Label(card,text='申请码由 Windows 安装标识摘要生成，不含账号或订单。\n本机离线校验，重装系统或换机可能需要重新签发。',bg='white',fg='#536c80',justify='left').pack(anchor='w',pady=6)
    result = None
    def copy():
        root.clipboard_clear()
        root.clipboard_append(store.device)
        status.set('已复制申请码。请发给管理员，不要发送密码。')
    def save():
        path = filedialog.asksaveasfilename(parent=root,initialfile='设备申请码.txt',defaultextension='.txt',filetypes=[('文本','*.txt')])
        if path:
            try:
                Path(path).write_text(store.device,encoding='utf8')
                status.set('申请码已保存。')
            except OSError:
                status.set('保存失败，请选择可写文件夹。')
    def load():
        nonlocal result
        path = filedialog.askopenfilename(parent=root,filetypes=[('授权文件','*.lic *.json *.license'),('全部文件','*.*')])
        if path:
            try:
                with open(path,'rb') as f:
                    result = store.check(f.read(65537))
            except (ValueError,OSError,sqlite3.Error) as e:
                status.set('导入失败：'+str(e)[:140])
                return
            root.destroy()
    for title,cmd in [('复制申请码',copy),('保存申请码',save),('导入授权文件',load)]:
        tk.Button(card,text=title,command=cmd,relief='flat',cursor='hand2',bg='#007b69' if cmd==load else '#eff4f7',fg='white' if cmd==load else '#12283b',padx=12,pady=8).pack(side='left',fill='x',expand=True,padx=3,pady=(10,0))
    root.mainloop()
    return result
