"""Isolated XLSX tests; no desktop or external viewer required."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import msoffcrypto
import openpyxl

from ks_report import summarize


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / '123.xlsx'
        self.directory = self.path.parent / '明文报表'
        self.ask = Mock(return_value='test-only')
        self.saved = Mock()

    def sample(self, header=None, encrypted=False):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(['订单明细'])
        ws.append(header or ['商品ID', '订单状态', '成交数量', '渠道', '备注'])
        ws.append(['123', '交易成功', 3, '分销', '=1+1'])
        ws.append(['123', '交易关闭', 99, '分销'])
        ws.append(['456', '交易成功', 99, '分销'])
        with BytesIO() as buf:
            wb.save(buf)
            data = buf.getvalue()
            if encrypted:
                buf.seek(0)
                with self.path.open('wb') as out:
                    msoffcrypto.OfficeFile(buf).encrypt('test-only', out)
            else:
                self.path.write_bytes(data)
        return data

    def calculate(self):
        return summarize(self.path, '123', self.ask, lambda: None, on_clear=self.saved)

    def test_missing_fields(self):
        for missing in ['成交数量', '订单状态', '商品ID']:
            with self.subTest(field=missing):
                self.sample([s for s in ['商品ID','订单状态','成交数量','渠道'] if s != missing])
                with self.assertRaisesRegex(ValueError, '(?i)' + missing):
                    summarize(self.path, '123', self.ask, lambda: None)

    def test_complete_copy_unique_and_unchanged_source(self):
        data = self.sample(encrypted=True)
        original = self.path.read_bytes()
        for _ in range(2):
            self.assertEqual(self.calculate(), (3, 1))
        files = [call.args[0] for call in self.saved.call_args_list]
        self.assertEqual(len(set(files)), 2)
        for dest in files:
            self.assertEqual(dest.parent, self.directory)
            self.assertEqual(dest.suffix, '.xlsx')
            self.assertEqual(dest.read_bytes(), data)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.ask.call_count, 2)

    def test_plain_source_and_no_callback(self):
        data = self.sample()
        self.assertEqual(summarize(self.path, '123', self.ask, lambda: None), (3, 1))
        self.assertFalse(self.directory.exists())
        self.assertEqual(self.calculate(), (3, 1))
        self.assertEqual(self.saved.call_args.args[0].read_bytes(), data)
        self.ask.assert_not_called()

    def test_directory_failure_nonfatal(self):
        self.sample(encrypted=True)
        self.directory.write_text('occupied')
        self.assertEqual(self.calculate(), (3, 1))
        self.saved.assert_called_once_with(None)

    def test_partial_write_nonfatal(self):
        self.sample()
        with patch('ks_report.copyfileobj', side_effect=OSError('disk full')):
            self.assertEqual(self.calculate(), (3, 1))
        self.saved.assert_called_once_with(None)
        self.assertFalse(list(self.directory.iterdir()))

    def test_wrong_password_no_copy(self):
        self.sample(encrypted=True)
        self.ask.return_value = 'wrong'
        with self.assertRaisesRegex(ValueError, '密码'):
            self.calculate()
        self.assertEqual(self.ask.call_count, 3)
        self.saved.assert_not_called()
        self.assertFalse(self.directory.exists())

    def test_readable_bad_schema_still_saved(self):
        data = self.sample(['商品ID','订单状态','其他','渠道'], encrypted=True)
        with self.assertRaisesRegex(ValueError, '成交数量'):
            self.calculate()
        self.assertEqual(self.saved.call_args.args[0].read_bytes(), data)


if __name__ == '__main__':
    unittest.main()
