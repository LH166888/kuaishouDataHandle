"""Offline checks: no merchant endpoint, credentials or order data."""
from io import BytesIO
from datetime import date
from unittest.mock import MagicMock, patch
import unittest
import openpyxl
import msoffcrypto
from playwright.sync_api import sync_playwright
import ks_web
from ks_report import summarize
from kuaishou_order_assistant import App


def noop(*args):
    pass


def sample():
    wb = openpyxl.Workbook()
    sheet = wb.active
    sheet.append(['商品ID', '订单状态', '成交数量', '渠道'])
    for i in range(23):
        sheet.append(['123', '交易成功', 2 if i < 6 else 1, '分销'])
    for row in [['123','交易关闭',100,'分销'], ['123','交易成功',100,'自销'],
                ['999','交易成功',100,'分销'], ['555','交易关闭',5,'分销']]:
        sheet.append(row)
    plain, encrypted = BytesIO(), BytesIO()
    wb.save(plain)
    plain.seek(0)
    msoffcrypto.OfficeFile(plain).encrypt('demo-only',encrypted)
    path = MagicMock()
    path.open.return_value = BytesIO(encrypted.getvalue())
    return path


class Offline(unittest.TestCase):
    def test_window(self):
        window = App()
        try:
            window.withdraw()
            window.update()
            window.busy(True)
            self.assertEqual(window.start.cget('state'),'disabled')
            window.busy(False)
            window.mode.set('live')
            window.change_mode()
            self.assertTrue(window.item.winfo_manager())
            from pathlib import Path
            with patch('os.startfile',side_effect=OSError('no handler')) as opened:
                window.events.put(('saved',Path('fixture.xlsx')))
                window.poll()
                opened.assert_called_once()
                window.events.put(('result',('123','A',29,23)))
                window.poll()
                self.assertEqual(window.total,29)
                self.assertEqual(window.open_file.cget('state'),'normal')
            window.mode.set('demo')
            window.change_mode()
            self.assertIsNone(window.report)
        finally:
            window.destroy()

    def test_report(self):
        for item, expected in [('123',(29,23)),('555',(0,0))]:
            self.assertEqual(summarize(sample(),item,lambda *_:'demo-only',noop),expected)
        print('统计：23 行交易成功，共 29 件；全部关闭为 0 件。')

    def test_bad_password(self):
        ask = MagicMock(return_value='wrong')
        with self.assertRaises(ValueError):
            summarize(sample(),'123',ask,noop)
        self.assertEqual(ask.call_count,3)

    def test_stores(self):
        args = ('123',['A','B','C','D'],None,noop,noop,noop)
        with patch.object(ks_web,'sync_playwright'), patch.object(ks_web,'query') as query, patch.object(ks_web,'export',return_value='report') as export:
            query.side_effect = [False,True]
            self.assertEqual(ks_web.run(*args),('B','report'))
            self.assertEqual([call.args[2] for call in query.call_args_list],['A','B'])
            query.reset_mock()
            query.side_effect = [False]*4
            self.assertEqual(ks_web.run(*args),(None,None))
            self.assertEqual(query.call_count,4)
            query.side_effect = InterruptedError
            with self.assertRaises(InterruptedError):
                ks_web.run(*args)
            self.assertEqual(export.call_count,1)
        print('店铺：第二家命中即停；四家均无数据不导出；人工取消不导出。')

    def test_edge_local_page(self):
        period = ks_web.dates()
        self.assertEqual((date.fromisoformat(period[1])-date.fromisoformat(period[0])).days,179)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel='msedge',headless=True)
            try:
                context = browser.new_context(offline=True)
                page = context.new_page()
                page.set_default_timeout(2000)
                page.set_content('''<header><span id="store">A</span></header>
                    <button onclick="document.querySelector('#store').textContent='B'">B</button>
                    <button>订单查询</button><input placeholder="商品名称/ID" id="sku">
                    <select aria-label="订单状态"><option>待付款</option><option>全部</option></select>
                    <select aria-label="渠道"><option>自销</option><option>分销</option></select>
                    <input placeholder="开始日期"><input placeholder="结束日期">
                    <button onclick="document.querySelector('tbody').innerHTML='<tr><td>'+document.querySelector('#sku').value+'</td></tr>'">查询</button>
                    <table><tbody></tbody></table>''')
                self.assertTrue(ks_web.query(page,'123','B',period,self.fail,noop))
                self.assertEqual(page.locator('#store').inner_text(),'B')
                self.assertEqual(page.locator('select').evaluate_all('els=>els.map(e=>e.value)'),['全部','分销'])
                self.assertEqual(page.locator('input').evaluate_all('els=>els.map(e=>e.value)'),['123',*period])
            finally:
                browser.close()
        print('本地 Edge 模拟页：店铺切换、商品 ID、全部状态、分销和 180 天日期正确。')


    def test_demo_cases(self):
        from ks_demo import run_demo, PASSWORD, SHOPS
        from tempfile import gettempdir
        from pathlib import Path
        root = Path(gettempdir())
        before = set(root.glob('ks-demo-*'))
        cases = [(SHOPS[0],29,23),(SHOPS[1],56,3),(SHOPS[2],128,2),None,
                 (SHOPS[0],0,0),'查询超时','限频',(SHOPS[0],6,1),'未知弹窗','缺失或重复表头']
        for i,expected in enumerate(cases,1):
            item = str(100000+i)
            with self.subTest(item=item):
                ask = MagicMock(side_effect=['wrong',PASSWORD] if i==8 else [PASSWORD])
                logs = []
                def run():
                    return run_demo(item,ask,noop,logs.append,headless=True)
                if isinstance(expected,str):
                    with self.assertRaisesRegex(ValueError,expected):
                        run()
                else:
                    self.assertEqual(run(),expected)
                if i in (4,6,7,9):
                    ask.assert_not_called()
                if i==8:
                    self.assertEqual(ask.call_count,2)
                self.assertEqual(set(root.glob('ks-demo-*'))-before,set())
                print(item,'OK',flush=True)
        with self.assertRaises(InterruptedError):
            run_demo('100001',MagicMock(side_effect=InterruptedError),noop,noop,headless=True)
        self.assertEqual(set(root.glob('ks-demo-*'))-before,set())


if __name__ == '__main__':
    unittest.main(verbosity=2)
