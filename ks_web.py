import re
import time
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright, Error


def dates():
    today = datetime.now(timezone(timedelta(hours=8))).date()
    return str(today-timedelta(days=179)), str(today)


def first(page, text):
    return page.get_by_text(text, exact=True).locator('visible=true').first


def visible(page, text):
    return page.get_by_text(text, exact=True).filter(visible=True).first


def field(page, label):
    rx = re.compile(re.escape(label).replace('/', '[/]') + r'\s*[:：]?$')
    loc = page.get_by_label(rx).or_(page.get_by_placeholder(rx)).filter(visible=True)
    if loc.count() == 1:
        return loc
    return page.get_by_text(rx).filter(visible=True).first.locator('xpath=ancestor::*[.//input][1]').locator('input:visible').first


def select(page, label, value):
    loc = field(page,label)
    if loc.evaluate('e=>e.tagName') == 'SELECT':
        loc.select_option(label=value)
    elif loc.input_value() != value:
        loc.click()
        page.get_by_text(value,exact=True).filter(visible=True).last.click()


def switch(page, shop):
    current = page.locator('header:visible,[class*=shopName]:visible,[class*=shop-name]:visible').get_by_text(shop,exact=True)
    if not current.count():
        if not visible(page,shop).is_visible():
            visible(page,'切换店铺').click()
        visible(page,shop).click()
        current.first.wait_for(timeout=7000)
    if not visible(page,'订单查询').is_visible():
        visible(page,'订单').click()
    visible(page,'订单查询').click()
    field(page,'商品名称/ID').wait_for(timeout=6000)


def filters(page, item, start, end):
    reset = visible(page,'重置')
    if reset.is_visible():
        reset.click()
    field(page,'商品名称/ID').fill(item)
    select(page,'订单状态','全部')
    select(page,'渠道','分销')
    inputs = page.locator('input:visible').evaluate_all('els=>els.map(e=>e.value).join(" ")')
    if start not in inputs or end not in inputs:
        for name, date, h in [('开始',start,'00:00:00'),('结束',end,'23:59:59')]:
            datebox = page.get_by_placeholder(re.compile(name+'(日期|时间)')).filter(visible=True)
            datebox.fill(date+' '+h if '时间' in datebox.get_attribute('placeholder') else date)
            datebox.press('Enter')
    values = page.locator('input:visible').evaluate_all('els=>els.map(e=>e.value).join(" ")')
    if start not in values or end not in values or field(page,'商品名称/ID').input_value() != item:
        raise ValueError('日期或商品条件需确认')


def query(page, item, shop, period, ask, check):
    try:
        switch(page,shop)
    except Error:
        ask(f'请在浏览器切换到【{shop}】，进入订单查询并关闭遮挡弹窗，然后继续。')
    check()
    start,end = period
    manual = False
    try:
        filters(page,item,start,end)
    except (Error,ValueError):
        manual = True
        ask(f'部分条件无法自动定位，请在【{shop}】设置以下条件，暂不点击查询：\n商品 {item}，全部订单，分销\n{start} 00:00:00 至 {end} 23:59:59，清空其他限制。')
    check()
    rows = page.locator('table tbody tr:visible,[class*=order-card]:visible').filter(has_text=re.compile(r'(?<!\d)'+item+r'(?!\d)'))
    empty = page.get_by_text(re.compile('^(暂无数据|暂无订单|没有相关数据|未查询到相关订单|暂无符合条件的订单)$')).filter(visible=True)
    pending = page.locator('[aria-busy=true]:visible,.ant-spin-spinning:visible,.el-loading-mask:visible')
    try:
        old_empty = empty.count()
        old_rows = rows.count()
        visible(page,'查询').click()
        loading = False
        for _ in range(32):
            check()
            page.wait_for_timeout(300)
            if pending.count():
                loading = True
                continue
            if not manual and not page.locator('[role=dialog]:visible').count():
                if rows.count() and not empty.count() and (loading or not old_rows):
                    return True
                if empty.count() and not rows.count() and (loading or not old_empty):
                    return False
    except Error:
        pass
    return ask(f'无法可靠识别本次结果。请检查【{shop}】已完成查询，商品 {item}，全部状态、分销、{start} 至 {end}。\n确认有订单选“是”，明确无订单选“否”。异常、未加载或不确定请取消。','decision')


def export(ctx,page,item,shop,period,folder,ask,check,log):
    start,end = period
    received = []
    def watch(tab):
        tab.on('download',received.append)
    for tab in ctx.pages:
        watch(tab)
    ctx.on('page',watch)
    try:
        visible(page,'导出数据').click()
        visible(page,'标准报表').click()
    except Error:
        ask('请手动打开「导出数据」，选择标准报表，先不要提交。')
    check()
    ask(f'请核对【{shop}】的导出面板：\n商品 {item}，渠道分销，订单状态全部\n{start} 至 {end}，标准报表。\n条件正确才继续提交一次；如提示频率限制请等待或取消。')
    check()
    try:
        page.get_by_role('button',name=re.compile('^(生成报表|确认导出|确定导出|提交导出)$')).filter(visible=True).click(timeout=2500)
    except Error:
        ask('未能确认提交状态。请检查导出记录，确定未提交时才手动提交一次；按页面提示完成验证。')
    log('等待导出记录，请勿重复提交。')
    page.wait_for_timeout(1400)
    tab = ctx.pages[-1]
    if not received and visible(tab,'查看已导出报表').is_visible():
        visible(tab,'查看已导出报表').click()
    for i in range(40):
        check()
        if received:
            break
        tab = ctx.pages[-1]
        tab.wait_for_timeout(500)
        if tab.get_by_text(re.compile('发送文件提取码|短信验证|操作频繁|分钟以上')).filter(visible=True).count():
            break
        cards = tab.get_by_text(re.compile(r'(?<!\d)'+item+r'(?!\d)')).filter(visible=True).locator('xpath=ancestor::*[.//*[normalize-space(text())="下载报表"]][1]')
        if cards.count() == 1 and all(x in cards.inner_text() for x in (start,end,'分销')) and cards.locator('button,a').filter(has_text='下载报表').count()==1:
            ask('找到相同条件的报表，请核对店铺和生成时间确为本次任务，继续后点击下载。')
            check()
            visible(cards,'下载报表').click()
            tab.wait_for_timeout(1200)
            break
    if not received:
        ask('请在浏览器核对本次报表，按需完成“发送文件提取码”、验证与下载。看到下载已开始再点继续。不要重复导出。')
    for _ in range(40):
        check()
        ctx.pages[-1].wait_for_timeout(250)
        if received:
            break
    if len(received)!=1:
        raise ValueError('没有捕获到唯一下载，已停止。可用本地报表核算。')
    dl = received[0]
    if not dl.suggested_filename.lower().endswith('.xlsx'):
        raise ValueError('下载文件不是支持的 XLSX 格式。')
    target = folder / f'{item}-{datetime.now():%Y%m%d-%H%M%S-%f}.xlsx'
    import threading
    expired = threading.Event()
    timer = threading.Timer(120,expired.set)
    timer.start()
    try:
        dl.save_as(target)
    finally:
        timer.cancel()
    check()
    if expired.is_set():
        log('下载耗时超过两分钟，已完成。')
    return target


def run(item,shops,folder,ask,check,log):
    period = dates()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge',headless=False)
        try:
            ctx = browser.new_context(accept_downloads=True,no_viewport=True)
            ctx.set_default_timeout(3500)
            tab = ctx.new_page()
            tab.goto('https://s.kwaixiaodian.com/',wait_until='domcontentloaded',timeout=30000)
            ask('请在新开的 Edge 中完成快手小店登录，进入商家后台，确认后继续。')
            for shop in shops:
                check()
                log(f'查询 {shop} · {period[0]} 至 {period[1]}')
                if query(ctx.pages[-1],item,shop,period,ask,check):
                    check()
                    log('命中 '+shop+'，停止搜索其他店铺。')
                    path = export(ctx,ctx.pages[-1],item,shop,period,folder,ask,check,log)
                    return shop,path
                log(shop+'：无符合条件的订单')
            return None,None
        finally:
            browser.close()
