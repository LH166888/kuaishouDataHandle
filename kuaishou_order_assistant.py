"""快手小店单商品核算助手。仅在本机运行。"""
import json
import os
import queue
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, simpledialog, filedialog
from tkinter.scrolledtext import ScrolledText

from ks_report import summarize
from ks_web import run, dates

HOME = Path(os.environ['LOCALAPPDATA']) / 'KuaishouDataHandle'
CONFIG = HOME / 'shops.json'


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('快手小店  /  实际成交核算 · 联调版')
        self.geometry('730x640')
        self.stop = threading.Event()
        self.events = queue.Queue()
        box = ttk.Frame(self, padding=22)
        box.pack(fill='both', expand=True)
        ttk.Label(box, text='单商品成交核算', font=('Microsoft YaHei UI', 17, 'bold')).pack(anchor='w')
        ttk.Label(box, text='近 180 天（含今天）  /  分销  /  全部订单  ·  仅汇总交易成功的成交数量').pack(anchor='w', pady=8)
        ttk.Label(box, text='商品 ID').pack(anchor='w')
        self.item = ttk.Entry(box, font=('Consolas', 14))
        self.item.pack(fill='x', pady=5)
        ttk.Label(box, text='店铺全名 · 每行一个，按行查询；增删、调序直接编辑，行首 # 表示停用').pack(anchor='w', pady=5)
        self.shops = ScrolledText(box, height=5, font=('Microsoft YaHei UI', 10))
        self.shops.pack(fill='x')
        if CONFIG.exists():
            try:
                self.shops.insert('1.0', json.loads(CONFIG.read_text(encoding='utf-8'))['shops'])
            except (ValueError, OSError, KeyError, TypeError):
                messagebox.showwarning('配置读取失败','请重新填写店铺。')
        bar = ttk.Frame(box)
        bar.pack(fill='x', pady=14)
        self.start = ttk.Button(bar, text='打开 Edge 并查询', command=self.begin)
        self.local = ttk.Button(bar, text='核算已下载的报表', command=lambda:self.begin(True))
        self.cancel = ttk.Button(bar, text='终止任务', command=self.abort, state='disabled')
        for button in (self.start, self.local, self.cancel):
            button.pack(side='left', padx=(0,10))
        self.out = tk.StringVar(value='等待输入商品 ID')
        ttk.Label(box, textvariable=self.out, font=('Microsoft YaHei UI', 12, 'bold'), foreground='#105c74', wraplength=650).pack(anchor='w',pady=8)
        self.log = ScrolledText(box, height=9, state='disabled', wrap='word')
        self.log.pack(fill='both',expand=True)
        ttk.Label(box,text='仅处理订单 XLSX；不会写入统计表。关闭窗口将结束当前任务。').pack(anchor='w',pady=6)
        self.protocol('WM_DELETE_WINDOW',self.close)
        self.after(120,self.poll)

    def close(self):
        self.stop.set()
        self.destroy()

    def abort(self):
        self.stop.set()
        self.out.set('正在停止，等待当前页面操作结束…')

    def begin(self, local=False):
        item = self.item.get().strip()
        text = self.shops.get('1.0','end-1c')
        stores = [x.strip() for x in text.splitlines() if x.strip() and not x.strip().startswith('#')]
        if not re.fullmatch('[0-9]{1,40}',item):
            return messagebox.showwarning('商品 ID','请输入一个纯数字商品 ID。')
        if not local and (not stores or len(set(stores)) != len(stores)):
            return messagebox.showwarning('店铺','请填写至少一个启用的店铺，店名不要重复。')
        path = None
        if local:
            filename = filedialog.askopenfilename(filetypes=[('快手订单报表','*.xlsx')])
            if not filename or not messagebox.askokcancel('确认报表范围',f'请确认是目标店铺的分销报表、全部状态，覆盖 {dates()[0]} 至 {dates()[1]}。本地模式不会重新查询网页或校验日期。'):
                return
            path = Path(filename)
        else:
            try:
                (HOME/'reports').mkdir(parents=True,exist_ok=True)
                CONFIG.write_text(json.dumps({'shops':text},ensure_ascii=False),encoding='utf-8')
            except OSError as e:
                return messagebox.showerror('无法保存设置',str(e))
        self.stop.clear()
        self.busy(True)
        self.out.set('执行中 · '+item)
        threading.Thread(target=self.task,args=(item,stores,path),daemon=True).start()

    def busy(self, on):
        for widget in (self.start,self.local,self.shops,self.item):
            widget.configure(state='disabled' if on else 'normal')
        self.cancel.configure(state='normal' if on else 'disabled')

    def check(self):
        if self.stop.is_set():
            raise InterruptedError

    def ask(self, message, kind='confirm'):
        self.check()
        answer = queue.Queue()
        self.events.put(('ask',(kind,message,answer)))
        try:
            value = answer.get(timeout=900)
        except queue.Empty:
            raise ValueError('等待人工处理超过 15 分钟。')
        self.check()
        if value is None or (kind=='confirm' and not value):
            raise InterruptedError
        return value

    def task(self,item,stores,path):
        def log(text):
            self.events.put(('log',text))
        try:
            shop = '本地报表'
            if path is None:
                shop,path = run(item,stores,HOME/'reports',self.ask,self.check,log)
                self.check()
                if not shop:
                    self.events.put(('notice',f'{item}：已查完 {len(stores)} 家店铺，最近 180 天没有匹配的分销订单。'))
                    return
            log('正在核算：'+str(path))
            total,count = summarize(path,item,self.ask,self.check)
            self.check()
            self.events.put(('result',f'实际成交 {total} 件  ·  交易成功 {count} 行\n{shop}  /  商品 {item}'))
        except InterruptedError:
            self.events.put(('result','已取消，不再执行后续操作。'))
        except Exception as e:
            self.events.put(('notice','任务停止：'+str(e)[:220]))

    def poll(self):
        try:
            kind,data = self.events.get_nowait()
        except queue.Empty:
            self.after(120,self.poll)
            return
        if kind=='ask':
            mode,text,reply = data
            fn = {'confirm':messagebox.askokcancel,'decision':messagebox.askyesnocancel,'password':simpledialog.askstring}[mode]
            options = {'show':'*'} if mode=='password' else {}
            reply.put(None if self.stop.is_set() else fn('需要人工确认',text,parent=self,**options))
        else:
            self.log.configure(state='normal')
            self.log.insert('end',data+'\n')
            self.log.see('end')
            self.log.configure(state='disabled')
            if kind!='log':
                self.busy(False)
                self.out.set(data)
                if kind=='notice':
                    messagebox.showwarning('查询提示',data,parent=self)
        self.after(120,self.poll)


if __name__=='__main__':
    App().mainloop()
