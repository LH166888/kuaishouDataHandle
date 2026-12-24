from io import BytesIO
import re
import zipfile
import msoffcrypto
import openpyxl


def summarize(path, item, ask, check):
    with path.open('rb') as src, BytesIO() as clear:
        if zipfile.is_zipfile(src):
            book = src
        else:
            for attempt in range(3):
                password = ask(('密码不正确或格式不支持。' if attempt else '') + '请输入本次文件打开密码（不保存）', 'password')
                src.seek(0)
                clear.seek(0)
                clear.truncate()
                try:
                    office = msoffcrypto.OfficeFile(src)
                    office.load_key(password=password, verify_password=True)
                    office.decrypt(clear, verify_integrity=True)
                    book = clear
                    break
                except Exception:
                    if attempt == 2:
                        raise ValueError('无法打开加密文件，请核查密码及 XLSX 格式。') from None
                finally:
                    del password
        book.seek(0)
        wb = openpyxl.load_workbook(book, read_only=True, data_only=True)
        try:
            if len(wb.worksheets) != 1:
                raise ValueError('报表有多个工作表，需核对后再统计。')
            rows = wb.worksheets[0].iter_rows(values_only=True)
            for _ in range(10):
                names = [re.sub(r'\s+', '', str(x)).lower() for x in next(rows, ())]
                if '订单状态' in names and '成交数量' in names:
                    break
            def column(*keys):
                found = [i for i,n in enumerate(names) if n in keys]
                if len(found) != 1:
                    raise ValueError('缺失或重复表头：' + keys[0])
                return found[0]
            sku = column('商品id','商品编号')
            status = column('订单状态')
            qty = column('成交数量')
            channel = column('渠道','订单渠道') if {'渠道','订单渠道'} & set(names) else None
            if channel is None:
                ask('文件没有渠道列，请核实原报表仅导出分销订单。确认后继续，否则取消。')
            total = count = matched = 0
            for row in rows:
                check()
                if not any(x is not None for x in row):
                    continue
                if len(row) < len(names) or not re.fullmatch('[0-9]+',str(row[sku]).strip()):
                    raise ValueError('报表行缺失字段或商品 ID 格式异常。')
                if str(row[sku]).strip() != item:
                    continue
                if channel is not None:
                    if not row[channel]:
                        raise ValueError('有空白渠道，无法确认统计范围。')
                    if str(row[channel]).strip() != '分销':
                        continue
                matched += 1
                if not row[status]:
                    raise ValueError('订单状态缺失。')
                if str(row[status]).strip() == '交易成功':
                    n = str(row[qty]).strip()
                    if not re.fullmatch('[0-9]+(?:\\.0+)?', n):
                        raise ValueError('成交数量无效，未输出不完整结果。')
                    total += int(n.split('.')[0])
                    count += 1
            if not matched:
                raise ValueError('文件没有该商品的分销记录，请核对报表，未按零件处理。')
            return total, count
        finally:
            wb.close()
