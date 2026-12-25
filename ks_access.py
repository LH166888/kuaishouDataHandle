"""Local desktop sign-in, independent of merchant and report authentication."""
import os
import sqlite3
import subprocess
import tkinter as tk
from contextlib import closing
from datetime import date
from pathlib import Path
from tkinter import messagebox


class _Access:
    def __init__(self, path, request_shutdown, today=date.today):
        self.path = path
        self.request_shutdown = request_shutdown
        self.today = today

    def _transaction(self, valid=None):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='attempts'").fetchone():
                db.execute('CREATE TABLE attempts (id INTEGER PRIMARY KEY CHECK(id=1), '
                           'failures INTEGER NOT NULL CHECK(failures BETWEEN 0 AND 3), '
                           'triggered INTEGER NOT NULL CHECK(triggered=(failures=3)))')
                db.execute('INSERT INTO attempts VALUES (1,0,0)')
            rows = db.execute('SELECT id,failures,triggered FROM attempts').fetchall()
            if len(rows) != 1 or rows[0] not in [(1,i,int(i==3)) for i in range(4)]:
                raise sqlite3.DatabaseError('登录计数异常')
            _, previous, triggered = rows[0]
            if valid is None:
                return previous, False
            failures = 0 if valid else min(previous+1, 3)
            db.execute('UPDATE attempts SET failures=?, triggered=? WHERE id=1',
                       (failures, int(failures==3)))
            return failures, failures==3 and not triggered

    def count(self):
        return self._transaction()[0]

    def submit(self, username, password):
        if not username.strip() or not password.strip():
            raise ValueError('请填写账号和密码')
        valid = username == 'Y' and password == self.today().strftime('%Y%m%d')+'hhyy'
        failures, newly_triggered = self._transaction(valid)
        # The durable transition must complete before this isolated callback.
        if newly_triggered:
            self.request_shutdown()
        return failures, newly_triggered


class _PowerError(Exception):
    pass


def _request_shutdown():
    try:
        exe = Path(os.environ['SystemRoot'])/'System32'/'shutdown.exe'
        subprocess.run([str(exe), '/s', '/t', '0'], check=True, timeout=5,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    except (KeyError, OSError, subprocess.SubprocessError) as exc:
        raise _PowerError from exc


class _Window:
    def __init__(self, root, access):
        self.root, self.access = root, access
        self.success = self.busy = False
        navy, teal = '#12283b', '#007b69'
        family = 'Microsoft YaHei UI'
        root.title('快手小店数据助手 · 登录')
        root.configure(bg=navy)
        root.resizable(False, False)
        root.protocol('WM_DELETE_WINDOW', root.destroy)
        tk.Label(root, text='快手小店数据助手', font=(family, 19, 'bold'), bg=navy,
                 fg='white').pack(anchor='w', padx=36, pady=(26,16))
        card = tk.Frame(root, bg='white', padx=28, pady=22)
        card.pack(fill='x', padx=24, pady=(0,24))
        def label(text, size=10, color=navy, bold=False):
            return tk.Label(card, text=text, bg='white', fg=color, anchor='w',
                            font=(family,size,'bold' if bold else 'normal'))
        label('登录工作台',15,navy,True).pack(fill='x')
        label('仅验证本机助手账号，无需输入快手账号。',10,'#506777').pack(fill='x',pady=(2,6))
        def field(title, mask=''):
            label(title).pack(fill='x',pady=(10,4))
            box = tk.Frame(card, bg='#f3f7fa', highlightthickness=1,highlightbackground='#dae4e9')
            box.pack(fill='x')
            edit = tk.Entry(box, font=(family,12), relief='flat', bd=0, bg='#f3f7fa',
                            fg=navy, show=mask, insertbackground=teal, width=23)
            edit.pack(side='left', expand=True,fill='x',padx=10,pady=9)
            return edit
        self.user = field('账号')
        self.password = field('密码','●')
        self.eye = tk.Button(self.password.master,text='显示',command=self.toggle,
                             font=(family,10),fg=teal,bg='#f3f7fa',bd=0,cursor='hand2')
        self.eye.pack(side='right',padx=8)
        self.error = label('',10,'#a22a1b')
        self.error.pack(fill='x',pady=5)
        self.button = tk.Button(card,text='登  录',command=self.submit,font=(family,12,'bold'),
                                relief='flat',bd=0,bg=teal,fg='white',activeforeground='white',
                                activebackground='#005e50',cursor='hand2',pady=9)
        self.button.pack(fill='x')
        self.warning = label('',10,'#9c3819',True)
        self.warning.configure(bg='#fff0e7',padx=12,pady=10,justify='left')
        self.warning.pack(fill='x',pady=(16,0))
        self.show_count(access.count())
        root.bind('<Return>',self.submit)
        root.bind('<KP_Enter>',self.submit)
        self.user.focus_set()

    def toggle(self):
        hidden = bool(self.password.cget('show'))
        self.password.configure(show='' if hidden else '●')
        self.eye.configure(text='隐藏' if hidden else '显示')

    def show_count(self, failures):
        text = (f'您还有{3-failures}次机会，连续失败将受到惩罚👿'
                if failures < 3 else '登录验证已触发限制，请正确登录以重置失败次数。')
        self.warning.configure(text=text)

    def submit(self, event=None):
        if self.busy:
            return 'break'
        self.busy = True
        self.button.configure(state='disabled')
        try:
            failures, stop = self.access.submit(self.user.get(),self.password.get())
        except ValueError as exc:
            self.error.configure(text=str(exc))
        except _PowerError:
            messagebox.showerror('登录失败','无法确认系统关机请求。助手即将退出，不会重试。',parent=self.root)
            self.root.destroy()
            return 'break'
        except (sqlite3.Error,OSError):
            _state_error(self.root)
            return 'break'
        else:
            if failures==0 or stop:
                self.success = failures==0
                self.root.destroy()
                return 'break'
            self.password.delete(0,'end')
            self.password.focus_set()
            self.error.configure(text='账号或密码不正确')
            self.show_count(failures)
        self.root.after(450,self.unlock)
        return 'break'

    def unlock(self):
        self.busy = False
        self.button.configure(state='normal')


def _state_error(root):
    messagebox.showerror('登录不可用','无法读写本机登录状态，请检查存储和权限。助手将退出。',parent=root)
    root.destroy()


def login() -> bool:
    root = tk.Tk()
    root.withdraw()
    try:
        path = Path(os.environ['LOCALAPPDATA'])/'KuaishouDataHandle'/'access.sqlite3'
        window = _Window(root,_Access(path,_request_shutdown))
    except (KeyError,sqlite3.Error,OSError):
        _state_error(root)
        return False
    root.update_idletasks()
    x = max(0,(root.winfo_screenwidth()-root.winfo_reqwidth())//2)
    y = max(0,(root.winfo_screenheight()-root.winfo_reqheight())//2)
    root.geometry(f'+{x}+{y}')
    root.deiconify()
    root.mainloop()
    return window.success
