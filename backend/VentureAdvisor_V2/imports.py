import csv
import hashlib
import io
import json
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime
from decimal import Decimal, InvalidOperation
from .errors import V2Error
from .schemas import ObservationInput

MAX_BYTES, MAX_ROWS = 5 * 1024 * 1024, 5000
COLUMNS = ("kind", "value", "unit", "period", "source_ref", "customer_ref", "cohort", "notes")


def fingerprint(row):
    # Stable identity across manual, note and file evidence for the same measurement.
    keys = ("source_ref", "kind", "period", "unit", "cohort") if row.get("source_ref") else COLUMNS
    identity = {key: row.get(key) for key in keys}
    return hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def parse_table(data, filename):
    if len(data) > MAX_BYTES:
        raise V2Error("file_too_large", "Tệp tối đa 5 MB.", 413)
    if filename.lower().endswith(".csv"):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise V2Error("file_encoding", "CSV phải dùng UTF-8.") from None
        try:
            dialect = csv.Sniffer().sniff(text[:8000], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        iterator = csv.reader(io.StringIO(text), dialect)
    elif filename.lower().endswith(".xlsx"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                infos = archive.infolist()
                if len(infos) > 3000 or sum(i.file_size for i in infos) > 40 * \
                        1024 * 1024 or any("vbaproject" in i.filename.lower() or "macrosheets" in i.filename.lower() for i in infos):
                    raise V2Error("unsafe_workbook", "Workbook quá lớn hoặc có macro; hãy xuất bảng values-only.")
            from openpyxl import load_workbook
            workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
            sheet = workbook.active
            if sheet is None:
                workbook.close()
                raise V2Error("empty_file", "Workbook không có trang dữ liệu.")

            def cells():
                try:
                    for row in sheet.iter_rows():
                        if any(c.data_type == "f" for c in row):
                            raise V2Error("formula_not_allowed",
                                          "XLSX có công thức. Xuất values-only trước khi nhập.")
                        yield [c.value.isoformat() if isinstance(c.value, datetime) else c.value for c in row]
                finally:
                    workbook.close()
            iterator = cells()
        except V2Error:
            raise
        except ImportError:
            raise V2Error("xlsx_unavailable", "Backend cần openpyxl để nhập XLSX.", 503) from None
        except (zipfile.BadZipFile, KeyError, ValueError, OSError, ET.ParseError):
            raise V2Error("invalid_workbook", "Không đọc được tệp XLSX.") from None
    else:
        raise V2Error("file_type", "Chỉ nhận CSV hoặc XLSX.")
    rows = []
    try:
        headers = [str(c or "").strip() for c in next(iterator)]
        if not headers or len(headers) > 60 or any(not h for h in headers) or len(set(headers)) != len(headers):
            raise V2Error("columns", "Tên cột không được trống, phải duy nhất, tối đa 60 cột.")
        for number, row in enumerate(iterator, 2):
            if number > MAX_ROWS + 1:
                raise V2Error("too_many_rows", "Tối đa 5.000 dòng dữ liệu.", 413)
            values = [str(c).strip() if c is not None else "" for c in row]
            if any(len(c) > 6000 for c in values):
                raise V2Error("cell_too_long", f"Dòng {number} có ô quá dài.")
            if any(values):
                rows.append({"row_number": number, "cells": dict(zip(headers, values)),
                            "column_error": len(values) > len(headers)})
    except StopIteration:
        raise V2Error("empty_file", "Tệp không có dữ liệu.") from None
    except csv.Error:
        raise V2Error("invalid_csv", "CSV có dòng hoặc ô không hợp lệ.") from None
    except (zipfile.BadZipFile, KeyError, ValueError, OSError, ET.ParseError):
        raise V2Error("invalid_workbook", "Không đọc được tệp XLSX.") from None
    if not rows:
        raise V2Error("empty_file", "Tệp không có dòng dữ liệu.")
    return headers, rows


def normalize_rows(rows, mapping, source_type):
    if not set(mapping) <= set(COLUMNS) or not {"kind", "value", "unit", "period"} <= set(mapping):
        raise V2Error("mapping_required", "Cần map ít nhất loại bằng chứng, giá trị, đơn vị và kỳ.")
    output, seen = [], {}
    for row in rows:
        try:
            if row.get("column_error"):
                raise ValueError("too many columns")
            candidate = {key: row["cells"].get(column, "") for key, column in mapping.items()}
            raw_value = candidate["value"].replace(" ", "")
            # Explicit decimal format; no guessing Vietnamese thousands separators.
            candidate["value"] = float(Decimal(raw_value))
            candidate["source_type"] = source_type
            for nullable in ("customer_ref", "cohort"):
                if candidate.get(nullable) == "":
                    candidate[nullable] = None
            value = ObservationInput.model_validate(candidate).model_dump()
            key = fingerprint(value)
            duplicate = key in seen
            if duplicate and seen[key]["value"] != value["value"]:
                output.append({"row_number": row["row_number"], "candidate": None, "fingerprint": key,
                               "duplicate": False, "errors": ["Cùng nguồn nhưng có số liệu khác; cần sửa có lịch sử."]})
                continue
            seen[key] = value
            output.append({"row_number": row["row_number"], "candidate": value,
                          "fingerprint": key, "duplicate": duplicate, "errors": []})
        except (ValueError, InvalidOperation):
            output.append({"row_number": row["row_number"], "candidate": None, "duplicate": False,
                           "errors": ["Kiểm tra loại bằng chứng, số (thập phân dùng dấu chấm), kỳ và đơn vị."]})
    return output


def safe_csv(rows):
    stream = io.StringIO()
    writer = csv.writer(stream)
    for row in rows:
        safe_row = []
        for v in row:
            text = str(v)
            if text.startswith(("\t", "\r")) or text.lstrip().startswith(("=", "+", "-", "@")):
                safe_row.append("'" + text)
            else:
                safe_row.append(v)
        writer.writerow(safe_row)
    return stream.getvalue()
