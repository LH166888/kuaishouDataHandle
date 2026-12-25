"""单商品订单核算工作台。"""
import json
import os
import queue
import re
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import ttk, messagebox, simpledialog, filedialog
from tkinter.scrolledtext import ScrolledText

from ks_access import login
from ks_demo import SCENARIOS, run_demo
from ks_report import summarize
from ks_web import run, dates

HOME = Path(os.environ['LOCALAPPDATA']) / 'KuaishouDataHandle'
CONFIG = HOME / 'shops.json'
NAVY, TEAL, PAPER, MUTED = '#12283b', '#007b69', '#eff4f7', '#536c80'
FONT = 'Microsoft YaHei UI'


def label(parent, text, size=10, color=NAVY, bold=False, **kw):
    return tk.Label(parent, text=text, fg=color, bg=parent['bg'], anchor='w',
                    font=(FONT,size,'bold' if bold else 'normal'), **kw)


def button(parent, text, action, primary=False):
    return tk.Button(parent,text=text,command=action,bg=TEAL if primary else '#eaf2f4',
                     fg='white' if primary else NAVY,activebackground='#c8e9df',
                     disabledforeground='#90a4ae',cursor='hand2',font=(FONT,10,'bold'),
                     relief='flat',bd=0,padx=12,pady=8)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('快手小店数据助手  /  单商品核算')
        self.configure(bg=PAPER)
        self.minsize(890,610)
        self.geometry('990x685')
        self.stop = threading.Event()
        self.events = queue.Queue()
        self.running = False
        self.report = self.total = None
        self.mode = tk.StringVar(value='demo')
        top = tk.Frame(self,bg=NAVY,padx=26,pady=16)
        top.pack(fill='x')
        label(top,'快手小店数据助手',16,'white',True).pack(side='left')
        label(top,'单商品核算    /    近 180 天    ·    分销    ·    全部状态',10,'#b7d2dc').pack(side='right')
        body = tk.Frame(self,bg=PAPER)
        body.pack(fill='both',expand=True,padx=22,pady=20)
        body.columnconfigure(0,weight=4,uniform='cols')
        body.columnconfigure(1,weight=5,uniform='cols')
        body.rowconfigure(1,weight=1)
        left = tk.Frame(body,bg='white',padx=20,pady=17)
        left.grid(row=0,column=0,rowspan=2,sticky='nsew',padx=(0,16))
        label(left,'查询设置',14,NAVY,True).pack(fill='x')
        self.modes = tk.Frame(left,bg='#eaf2f4')
        self.modes.pack(fill='x',pady=14)
        for name,value in [('离线模拟','demo'),('正式环境','live')]:
            tk.Radiobutton(self.modes,text=name,value=value,variable=self.mode,command=self.change_mode,
                           indicatoron=False,selectcolor='#b9e8dc',activebackground='#d4eee7',bg='#eaf2f4',
                           relief='flat',offrelief='flat',bd=0,pady=9,fg=NAVY,font=(FONT,10,'bold'),
                           cursor='hand2').pack(side='left',expand=True,fill='x')
        self.demo = tk.Frame(left,bg='white')
        label(self.demo,'测试商品与场景',10,MUTED).pack(fill='x')
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('TCombobox',padding=7,arrowsize=14,bordercolor='#d9e6eb')
        self.case = ttk.Combobox(self.demo,state='readonly',font=(FONT,10),width=24,
            values=[f'{k}   {v[0]}' for k,v in SCENARIOS.items()])
        self.case.current(1)
        self.case.pack(fill='x',pady=(6,16))
        hint = tk.Frame(self.demo,bg='#e3f6ef',padx=15,pady=14)
        hint.pack(fill='x')
        label(hint,'演示密码    demo-only',12,TEAL,True).pack(fill='x')
        label(hint,'测试店铺 A   →   B   →   C\n使用虚构订单，不连接商家后台。\n核算结束后自动清理临时报表。',10,'#31695e',justify='left').pack(fill='x',pady=(8,0))
        self.live = tk.Frame(left,bg='white')
        label(self.live,'商品 ID',10,MUTED).pack(fill='x')
        self.item = tk.Entry(self.live,font=('Consolas',14),bg=PAPER,bd=7,relief='flat')
        self.item.pack(fill='x',pady=(4,9))
        label(self.live,'店铺全名  /  按行查询，行首 # 停用',10,MUTED).pack(fill='x')
        self.shops = ScrolledText(self.live,height=4,width=22,font=(FONT,10),bg=PAPER,relief='flat',padx=6,pady=4)
        self.shops.pack(fill='x',pady=5)
        if CONFIG.exists():
            try:
                self.shops.insert('1.0',json.loads(CONFIG.read_text(encoding='utf-8'))['shops'])
            except (OSError,ValueError,TypeError,KeyError):
                messagebox.showwarning('配置读取失败','请重新填写店铺。',parent=self)
        label(self.live,'正式下载后自动打开完整明文副本。\n副本永久保留，不受助手登录保护。',9,'#98471b',justify='left').pack(fill='x',pady=4)
        self.local = button(self.live,'核算已下载的报表',lambda:self.begin(True))
        self.local.pack(fill='x',pady=5)
        actions = tk.Frame(left,bg='white')
        actions.pack(side='bottom',fill='x',pady=(10,0))
        self.start = button(actions,'开始自动演示',self.begin,True)
        self.start.pack(side='left',fill='x',expand=True)
        self.cancel = button(actions,'终止',self.abort)
        self.cancel.pack(side='right',padx=(8,0))
        result = tk.Frame(body,bg='white',padx=20,pady=15)
        result.grid(row=0,column=1,sticky='ew')
        self.title_label = label(result,'',11,MUTED,True)
        self.title_label.pack(fill='x')
        self.number = label(result,'—',32,TEAL,True)
        self.number.pack(fill='x')
        self.out = tk.StringVar()
        label(result,'',10,MUTED,textvariable=self.out,wraplength=415,justify='left').pack(fill='x')
        tools = tk.Frame(result,bg='white')
        tools.pack(fill='x',pady=(13,0))
        self.copy = button(tools,'复制数量',self.copy_total)
        self.open_file = button(tools,'打开报表',self.open_report)
        self.folder = button(tools,'打开文件夹',lambda:self.open_report(True))
        for widget in (self.copy,self.open_file,self.folder):
            widget.pack(side='left',padx=(0,7))
        trace = tk.Frame(body,bg='white',padx=18,pady=15)
        trace.grid(row=1,column=1,sticky='nsew',pady=(15,0))
        label(trace,'执行进度',12,NAVY,True).pack(fill='x')
        steps = tk.Frame(trace,bg='white')
        steps.pack(fill='x',pady=10)
        self.steps = []
        for text in ['01  查询','02  导出','03  核算','04  完成']:
            badge = label(steps,text,9,MUTED,True)
            badge.configure(anchor='center',pady=7)
            badge.pack(side='left',expand=True,fill='x',padx=2)
            self.steps.append(badge)
        self.log = ScrolledText(trace,width=36,height=6,wrap='word',state='disabled',bg='#f5f8fa',fg=NAVY,
                                relief='flat',padx=10,pady=8,font=(FONT,10),spacing3=5)
        self.log.pack(fill='both',expand=True)
        self.busy(False)
        self.change_mode()
        self.protocol('WM_DELETE_WINDOW',self.close)
        self.after(80,self.poll)

    def stage(self,n):
        for i,b in enumerate(self.steps,1):
            b.configure(bg=TEAL if n==i else '#def4ed' if i<n else PAPER,
                        fg='white' if n==i else TEAL if i<n else MUTED)

    def reset(self):
        self.report = self.total = None
        self.number.configure(text='—')
        for w in self.copy,self.open_file,self.folder:
            w.configure(state='disabled')
        self.log.configure(state='normal')
        self.log.delete('1.0','end')
        self.log.configure(state='disabled')
        self.stage(0)

    def change_mode(self):
        self.reset()
        demo = self.mode.get()=='demo'
        (self.live if demo else self.demo).pack_forget()
        (self.demo if demo else self.live).pack(fill='x')
        self.start.configure(text='开始自动演示' if demo else '打开 Edge 并查询')
        self.title_label.configure(text='模拟成交数量   /   测试数据' if demo else '实际成交数量   /   正式环境')
        self.out.set('选择一个模拟场景后开始演示' if demo else '输入商品 ID 或选择本地订单报表')

    def copy_total(self):
        if self.total is not None:
            self.clipboard_clear()
            self.clipboard_append(str(self.total))
            self.note('已复制成交数量。')

    def open_report(self,folder=False):
        if self.report:
            try:
                os.startfile(str(self.report.parent if folder else self.report))
            except OSError:
                self.note('打开失败，请检查默认表格应用或文件位置：'+str(self.report))

    def close(self):
        self.stop.set()
        self.destroy()

    def abort(self):
        self.stop.set()
        self.out.set('正在停止，等待当前操作结束…')

    def busy(self,on):
        self.running = on
        self.case.configure(state='disabled' if on else 'readonly')
        for w in (self.start,self.local,self.shops,self.item,*self.modes.winfo_children()):
            w.configure(state='disabled' if on else 'normal')
        self.cancel.configure(state='normal' if on else 'disabled')

    def begin(self,local=False):
        if self.running:
            return
        demo = self.mode.get()=='demo'
        item = self.case.get().split()[0] if demo else self.item.get().strip()
        path,stores = None,[]
        if not re.fullmatch('[0-9]{1,40}',item):
            return messagebox.showwarning('商品 ID','请输入一个纯数字商品 ID。')
        if not demo and local:
            filename = filedialog.askopenfilename(filetypes=[('订单报表','*.xlsx')])
            if not filename or not messagebox.askokcancel('确认报表范围',f'请确认是目标店铺的分销报表、全部状态，覆盖 {dates()[0]} 至 {dates()[1]}。本地模式不会校验日期。'):
                return
            path = Path(filename)
        elif not demo:
            text = self.shops.get('1.0','end-1c')
            stores = [x.strip() for x in text.splitlines() if x.strip() and not x.strip().startswith('#')]
            if not stores or len(stores)!=len(set(stores)):
                return messagebox.showwarning('店铺','请至少启用一家店铺，店名不要重复。')
            try:
                (HOME/'reports').mkdir(parents=True,exist_ok=True)
                CONFIG.write_text(json.dumps({'shops':text},ensure_ascii=False),encoding='utf8')
            except OSError as e:
                return messagebox.showerror('无法保存配置',str(e))
        self.reset()
        self.stop.clear()
        self.busy(True)
        self.stage(3 if path else 1)
        self.out.set('正在处理商品 '+item)
        threading.Thread(target=self.task,args=(item,stores,path,demo),daemon=True).start()

    def check(self):
        if self.stop.is_set():
            raise InterruptedError

    def ask(self,message,kind='confirm'):
        self.check()
        answer = queue.Queue()
        self.events.put(('ask',(kind,message,answer)))
        try:
            value = answer.get(timeout=900)
        except queue.Empty:
            raise ValueError('人工处理超时。')
        self.check()
        if value is None or (kind=='confirm' and not value):
            raise InterruptedError
        return value

    def task(self,item,stores,path,demo):
        def log(text):
            self.events.put(('log',text))
        try:
            if demo:
                result = run_demo(item,self.ask,self.check,log)
            else:
                online = path is None
                shop = '本地报表'
                if online:
                    shop,path = run(item,stores,HOME/'reports',self.ask,self.check,log)
                    self.check()
                result = None
                if shop:
                    log('正在核算：'+str(path))
                    saved = lambda p:self.events.put(('saved',p))
                    total,count = summarize(path,item,self.ask,self.check,on_clear=saved if online else None)
                    result = shop,total,count
            self.check()
            if result is None:
                self.events.put(('empty',f'{item} · 已查完所有启用店铺，未匹配到分销订单。'))
            else:
                self.events.put(('result',(item,*result)))
        except InterruptedError:
            self.events.put(('cancel','已终止，不再执行后续操作。'))
        except Exception as e:
            self.events.put(('notice','任务停止：'+str(e)[:200]))

    def note(self,text):
        self.log.configure(state='normal')
        self.log.insert('end',f'{datetime.now():%H:%M:%S}   {text}\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    def poll(self):
        try:
            kind,data = self.events.get_nowait()
        except queue.Empty:
            self.after(80,self.poll)
            return
        if kind=='ask':
            mode,text,reply = data
            if mode=='password':
                self.stage(3)
            fn = {'confirm':messagebox.askokcancel,'decision':messagebox.askyesnocancel,'password':simpledialog.askstring}[mode]
            options = {'show':'*'} if mode=='password' else {}
            reply.put(None if self.stop.is_set() else fn('报表密码' if mode=='password' else '需要人工确认',text,parent=self,**options))
        elif kind=='log':
            self.note(data)
            if '命中' in data or '生成加密' in data:
                self.stage(2)
            if '正在核算' in data or '下载完成' in data:
                self.stage(3)
        elif kind=='saved':
            if data is None:
                self.note('明文副本保存失败，请检查磁盘空间与目录权限。核算继续。')
            else:
                self.report = data
                self.note('已永久保存明文副本：'+str(data))
                self.open_file.configure(state='normal')
                self.folder.configure(state='normal')
                if not self.stop.is_set():
                    self.open_report()
        else:
            self.busy(False)
            if kind=='result':
                item,shop,self.total,count = data
                self.number.configure(text=f'{self.total:,} 件')
                self.copy.configure(state='normal')
                data = f'{shop}   /   商品 {item}   /   交易成功 {count} 行'
                self.stage(4)
            elif kind=='empty':
                self.stage(0)
            self.note(data)
            self.out.set(data[:70])
            if kind in ('notice','empty'):
                messagebox.showwarning('查询提示',data,parent=self)
        self.after(80,self.poll)


def main():
    from ks_gate import authorize
    if not login():
        return
    license_info = authorize(HOME)
    if not license_info:
        return
    app = App()
    app.license_info = license_info
    expiry = license_info['expires_on'] or '永久'
    app.title(f"快手小店数据助手  /  {license_info['customer']}  ·  授权至 {expiry}")
    app.mainloop()


if __name__=='__main__':
    main()
