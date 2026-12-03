import io
import unittest
from openpyxl import Workbook
from backend.VentureAdvisor_V2.imports import parse_table, normalize_rows, safe_csv
from backend.VentureAdvisor_V2.errors import V2Error

MAPPING = {k: k for k in ("kind", "value", "unit", "period", "source_ref")}


class Imports(unittest.TestCase):
    def test_vietnamese_csv_mapping_and_duplicate(self):
        headers, rows = parse_table(
            'kind,value,unit,period,source_ref\ninquiry,3,người,2026-12-01,a\ninquiry,3,người,2026-12-01,a'.encode(), 'results.csv')
        preview = normalize_rows(rows, MAPPING, 'csv')
        self.assertEqual(preview[0]["candidate"]["unit"], 'người')
        self.assertTrue(preview[1]["duplicate"])

    def test_extra_columns_are_row_error(self):
        _, rows = parse_table(
            b'kind,value,unit,period,source_ref\ninquiry,3,people,2026-12-01,a,unexpected', 'x.csv')
        self.assertTrue(normalize_rows(rows, MAPPING, 'csv')[0]["errors"])

    def test_missing_mapping_not_guessed(self):
        with self.assertRaises(V2Error):
            normalize_rows([], {"value": "money"}, 'csv')

    def test_ambiguous_thousands_is_error(self):
        _, rows = parse_table(b'kind;value;unit;period;source_ref\npayment;1,000;VND;week;a', 'x.csv')
        self.assertTrue(normalize_rows(rows, MAPPING, 'csv')[0]["errors"])

    def test_xlsx_values_only(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(['kind', 'value', 'unit', 'period', 'source_ref'])
        sheet.append(['inquiry', 2, 'người', '2026-12-01', 'b'])
        file = io.BytesIO()
        workbook.save(file)
        _, rows = parse_table(file.getvalue(), 'x.xlsx')
        self.assertEqual(normalize_rows(rows, MAPPING, 'xlsx')[0]["candidate"]["value"], 2)

    def test_xlsx_formula_rejected(self):
        workbook = Workbook()
        workbook.active.append(['kind', 'value'])
        workbook.active.append(['payment', '=1+1'])
        file = io.BytesIO()
        workbook.save(file)
        with self.assertRaises(V2Error):
            parse_table(file.getvalue(), 'x.xlsx')

    def test_invalid_zip_and_type_and_size(self):
        for body, name in ((b'bad', 'x.xlsx'), (b'bad', 'x.xlsm'), (b'x'*(5*1024*1024+1), 'x.csv')):
            with self.subTest(name=name), self.assertRaises(V2Error):
                parse_table(body, name)

    def test_export_formula_injection(self):
        data = safe_csv([['=HYPERLINK("bad")', '+1', '-2', '@bad', '\tcmd', 'plain']])
        self.assertIn("'=HYPERLINK", data)
        self.assertIn("'@bad", data)
        self.assertIn("'\tcmd", data)

    def test_empty_header_rejected(self):
        with self.assertRaises(V2Error) as error:
            parse_table(b'kind,,unit,period\ninquiry,1,ng,2026-12-01', 'x.csv')
        self.assertEqual(error.exception.code, 'columns')
