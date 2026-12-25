"""Operator-only Tk issuer. Never include this entry point in the client build."""
import base64
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from uuid import uuid4

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization as pem
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from ks_license import PRODUCT, SCHEMA, validate, canonical, verify


def public_pem(key):
    return key.public_key().public_bytes(pem.Encoding.PEM, pem.PublicFormat.SubjectPublicKeyInfo)


def encrypted_pem(key, password):
    if len(password.strip()) < 12 or len(password.encode()) > 1023:
        raise ValueError('请设置至少 12 个字符、最多 1023 字节的独立口令。')
    return key.private_bytes(pem.Encoding.PEM, pem.PrivateFormat.PKCS8,
                             pem.BestAvailableEncryption(password.encode()))


def unlock(data, password):
    try:
        if not data.startswith(b'-----BEGIN ENCRYPTED PRIVATE KEY-----'):
            raise ValueError
        key = pem.load_pem_private_key(data, password.encode())
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError
        return key
    except (ValueError, TypeError, UnsupportedAlgorithm):
        raise ValueError('无法解锁，请确认口令和加密 Ed25519 私钥。') from None


def issue(key, customer, device, expires_on=None) -> bytes:
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError('请选择 Ed25519 私钥。')
    if type(expires_on) is date:
        expires_on = expires_on.isoformat()
    payload = dict(schema=SCHEMA, product=PRODUCT, license_id=str(uuid4()), customer=customer,
                   device_id=device, issued_at=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                   expires_on=expires_on)
    validate(payload, device)
    signature = base64.b64encode(key.sign(canonical(payload))).decode('ascii')
    raw = canonical(dict(payload, signature=signature))
    verify(raw, public_pem(key), device)
    return raw


def write_new(path, data, *, private=False):
    path = Path(path).resolve()
    if private and any((p/'.git').exists() for p in path.parents):
        raise ValueError('私钥不能保存到 Git 仓库，请选择受保护的独立目录。')
    try:
        with path.open('xb') as out:
            out.write(data)
    except FileExistsError:
        raise ValueError('文件已存在，为避免覆盖请换用新文件名。') from None


class Issuer:
    def __init__(self, root):
        self.root = root
        root.title('快手小店数据助手 · 离线签发管理（管理员专用）')
        root.configure(bg='#eff4f7')
        root.option_add('*Font', '{Microsoft YaHei UI} 10')
        tk.Label(root, text='离线授权签发  /  管理员专用', font=('Microsoft YaHei UI',15,'bold'),
                 bg='#12283b', fg='white', anchor='w', padx=24, pady=16).pack(fill='x')
        box = tk.Frame(root, bg='white', padx=20, pady=18)
        box.pack(padx=20, pady=18, fill='both', expand=True)
        box.columnconfigure(1,weight=1)
        self.keyfile = tk.StringVar()
        self.forever = tk.BooleanVar()
        def action(title, callback, row, col, span=1):
            ttk.Button(box,text=title,command=lambda:self.invoke(callback)).grid(row=row,column=col,columnspan=span,sticky='ew',padx=3,pady=8,ipady=4)
        def field(title,row,**kw):
            tk.Label(box,text=title,bg='white',fg='#12283b').grid(row=row,column=0,sticky='w',padx=4)
            entry = ttk.Entry(box,width=59,**kw)
            entry.grid(row=row,column=1,columnspan=2,sticky='ew',padx=4,pady=6,ipady=4)
            return entry
        tk.Label(box,text='仅首次使用时初始化。私钥和口令分开安全备份，勿上传或放进安装包。\n客户端必须内置该私钥对应的公钥。更换密钥后，旧客户端无法验证新授权。',
                 justify='left',fg='#985318',bg='#fff4df',padx=10,pady=10).grid(row=0,column=0,columnspan=3,sticky='ew')
        action('初始化加密私钥',self.initialize,1,0)
        action('选择已有私钥',self.choose,1,1)
        action('导出客户端公钥',self.export,1,2)
        field('当前私钥',2,textvariable=self.keyfile,state='readonly')
        self.customer = field('用户姓名 / 编号',3)
        self.device = field('机器码（64 位）',4)
        self.end = field('到期日（含当天）',5)
        self.end.insert(0,(date.today()+timedelta(days=6)).isoformat())
        ttk.Checkbutton(box,text='永久有效（无法即时远程撤销）',variable=self.forever,
                        command=lambda:self.end.configure(state='disabled' if self.forever.get() else 'normal')).grid(row=6,column=1,columnspan=2,sticky='w')
        action('签发并保存 .lic 授权文件',self.sign,7,0,3)
        tk.Label(box,text='仅将 .lic 发给用户，签发工具和私钥不要外发。',fg='#007b69',bg='white').grid(row=8,column=0,columnspan=3)

    def invoke(self,callback):
        try:
            callback()
        except (OSError,ValueError) as exc:
            messagebox.showerror('操作未完成',str(exc),parent=self.root)

    def password(self,prompt):
        return simpledialog.askstring('管理员私钥口令',prompt,show='●',parent=self.root)

    def destination(self,name):
        return filedialog.asksaveasfilename(parent=self.root,initialdir=str(Path.home()),
            initialfile=name,defaultextension=Path(name).suffix,confirmoverwrite=False)

    def initialize(self):
        if not messagebox.askokcancel('首次初始化','仅在尚无生产私钥时生成。已有私钥请取消并选择已有文件。\n请使用受保护的仓库外目录，并将加密私钥和口令分开备份。',parent=self.root):
            return
        path = self.destination('issuer-private.pem')
        if not path:
            return
        password = self.password('设置独立口令，至少 12 个字符，遗失不能找回。')
        if password is None:
            return
        repeat = self.password('再次输入以确认。')
        if repeat is None:
            return
        if password != repeat:
            raise ValueError('两次输入不一致，未生成私钥。')
        write_new(path,encrypted_pem(Ed25519PrivateKey.generate(),password),private=True)
        self.keyfile.set(path)
        messagebox.showinfo('已保存加密私钥','请立即备份私钥及口令。下一步点击“导出客户端公钥”，只将公钥交给客户端构建人员。',parent=self.root)

    def choose(self):
        path = filedialog.askopenfilename(parent=self.root,filetypes=[('加密私钥','*.pem')])
        if path:
            self.keyfile.set(path)

    def load(self):
        if not self.keyfile.get():
            raise ValueError('请先选择已有私钥或初始化。')
        with Path(self.keyfile.get()).open('rb') as f:
            data = f.read(16385)
        if len(data)>16384:
            raise ValueError('私钥文件过大。')
        password = self.password('输入口令以解锁本次操作，不保存口令。')
        return unlock(data,password) if password is not None else None

    def export(self):
        key = self.load()
        if key is not None:
            path = self.destination('license_public.pem')
            if path:
                write_new(path,public_pem(key))
                messagebox.showinfo('导出成功','仅将此公钥绑定到客户端并重新构建，不要复制私钥。',parent=self.root)

    def sign(self):
        key = self.load()
        if key is None:
            return
        end = None if self.forever.get() else self.end.get().strip()
        device = self.device.get().strip()
        raw = issue(key,self.customer.get().strip(),device,end)
        path = self.destination(f'license-{device[:12]}.lic')
        if path:
            write_new(path,raw)
            messagebox.showinfo('已签发',f'有效期：{end or "永久"}。仅向对应用户发送此 .lic 文件。',parent=self.root)


if __name__=='__main__':
    root = tk.Tk()
    Issuer(root)
    root.mainloop()
