"""Offline visual rehearsal. No merchant URL or account profile."""
import base64
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
import msoffcrypto
import openpyxl
from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
from ks_web import dates, switch, filters
from ks_report import summarize

SHOPS = ['测试店铺 '+name for name in 'ABC']
SCENARIOS = {
    '100001': ('首店命中 · 29 件', 0, [2]*6+[1]*17),
    '100002': ('第二店命中 · 56 件', 1, [20,30,6]),
    '100003': ('第三店命中 · 128 件', 2, [80,48]),
    '100004': ('全部无记录', -1, []),
    '100005': ('仅有关闭订单 · 0 件', 0, []),
    '100006': ('查询超时', 0, []),
    '100007': ('导出限频', 0, [1]),
    '100008': ('密码重试 · 先故意输错一次', 0, [6]),
    '100009': ('未知弹窗', 0, []),
    '100010': ('报表缺少成交数量', 0, [1]),
}
PASSWORD = 'demo-only'


def workbook(item, quantities):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = '模拟分销订单'
    sheet.append(['商品ID','订单状态','渠道','成交数量' if item!='100010' else '其他'])
    for quantity in quantities:
        sheet.append([item,'交易成功','分销',quantity])
    sheet.append([item,'交易关闭','分销',99])
    with BytesIO() as src, BytesIO() as out:
        book.save(src)
        src.seek(0)
        msoffcrypto.OfficeFile(src).encrypt(PASSWORD,out)
        return base64.b64encode(out.getvalue()).decode('ascii')


def run_demo(item,ask,check,log,*,headless=False):
    if item not in SCENARIOS:
        raise ValueError('请选择列表中的模拟商品 ID。')
    _,index,quantities = SCENARIOS[item]
    start,end = dates()
    with TemporaryDirectory(prefix='ks-demo-') as folder, sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge',headless=headless,timeout=15000)
        try:
            ctx = browser.new_context(offline=True,accept_downloads=True,service_workers='block')
            page = ctx.new_page()
            page.set_default_timeout(3500)
            page.set_content(Path(__file__).with_name('demo.html').read_text(encoding='utf8'))
            page.evaluate('d=>window.setup(d)',dict(item=item,index=index,count=len(quantities),start=start,end=end,delay=15 if headless else 750))
            def pause(ms=750):
                check()
                if not headless:
                    for _ in range(ms//100):
                        page.wait_for_timeout(100)
                        check()
            notice = page.locator('#notice')
            for number,shop in enumerate(SHOPS,1):
                check()
                log(f'{number}/3  {shop} · 分销 · {start} 至 {end}')
                switch(page,shop)
                pause(500)
                filters(page,item,start,end)
                pause()
                page.locator('#query').click()
                deadline = monotonic() + (1 if headless else 5)
                while monotonic()<deadline:
                    check()
                    state = notice.get_attribute('data-state')
                    if state != 'loading':
                        break
                    page.wait_for_timeout(100)
                else:
                    raise ValueError('查询超时，已停止。请检查页面后重试，不按无订单处理。')
                pause()
                if state=='hit':
                    log(shop+' 命中，停止查店。')
                    break
                if state!='empty':
                    raise ValueError(notice.inner_text()+'，请检查页面后重新开始。')
                log(shop+' 无记录。')
            else:
                return None
            page.locator('#export').click()
            pause()
            if notice.get_attribute('data-state')!='choose':
                raise ValueError(notice.inner_text()+' 未重复提交。')
            page.locator('#standard').click()
            log('生成加密标准报表…')
            page.evaluate('x=>window.ready(x)',workbook(item,quantities))
            pause()
            with page.expect_download(timeout=5000) as download:
                page.locator('#download').click()
            path = Path(folder)/'sample.xlsx'
            download.value.save_as(path)
            log('模拟下载完成，准备读取临时报表。')
            pause(1000)
        except BrowserTimeout as e:
            raise ValueError('模拟页面操作超时，已停止。请重新打开演示。') from e
        finally:
            browser.close()
        def prompt(text,kind='confirm'):
            check()
            hint = '可先输错一次，再输入正确密码。\n' if item=='100008' else ''
            return ask(f'仅供模拟 · 测试密码：{PASSWORD}\n{hint}{text}',kind)
        total,count = summarize(path,item,prompt,check)
        check()
        return shop,total,count
