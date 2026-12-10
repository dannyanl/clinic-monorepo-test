import csv
import io

from openpyxl import Workbook


def _safe_spreadsheet_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\\t", "\\r")):
        return "'" + value
    return value


def to_csv(headers: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for row in rows:
        w.writerow([_safe_spreadsheet_cell(value) for value in row])
    return buf.getvalue().encode("utf-8")


def to_xlsx(headers: list[str], rows: list[list], sheet_name: str = "data") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]
    ws.append(headers)
    for row in rows:
        ws.append([_safe_spreadsheet_cell(value) for value in row])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
