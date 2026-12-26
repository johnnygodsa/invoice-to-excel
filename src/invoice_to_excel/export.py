"""Write the results as an Excel workbook and, optionally, CSV files."""

import csv
import datetime as dt
from copy import copy
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import Invoice

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
MONEY = "#,##0.00"
HEADER_FILL = PatternFill("solid", fgColor="1F2A44")
REVIEW_FILL = PatternFill("solid", fgColor="FFF2CC")

# (title, column width, number format)
INVOICE_COLUMNS = [("File", 24, None), ("Vendor", 24, None), ("Invoice no.", 14, None),
                   ("Date", 12, "yyyy-mm-dd"), ("Currency", 10, None), ("Subtotal", 12, MONEY),
                   ("Tax", 11, MONEY), ("Total", 12, MONEY), ("Status", 10, None),
                   ("Read by", 10, None)]  # fmt: skip
LINE_COLUMNS = [("File", 24, None), ("Vendor", 24, None), ("Invoice no.", 14, None),
                ("Line", 7, None), ("Description", 30, None), ("Qty", 8, "General"),
                ("Unit price", 12, MONEY), ("Amount", 12, MONEY)]  # fmt: skip
REVIEW_COLUMNS = [("File", 24, None), ("Field", 18, None), ("Reason", 70, None)]


def tables(invoices: list[Invoice]) -> dict[str, tuple[list, list[list]]]:
    read = [i for i in invoices if i.read_by]
    return {
        "Invoices": (
            INVOICE_COLUMNS,
            [
                [
                    i.file,
                    i.vendor,
                    i.number,
                    i.date,
                    i.currency,
                    i.subtotal,
                    i.tax,
                    i.total,
                    i.status,
                    i.read_by,
                ]
                for i in read
            ],  # fmt: skip
        ),
        "Line items": (
            LINE_COLUMNS,
            [
                [
                    i.file,
                    i.vendor,
                    i.number,
                    n,
                    line.description,
                    line.quantity,
                    line.unit_price,
                    line.amount,
                ]
                for i in read
                for n, line in enumerate(i.lines, 1)
            ],  # fmt: skip
        ),
        "Needs review": (
            REVIEW_COLUMNS,
            [[i.file, issue.field, issue.reason] for i in invoices for issue in i.issues],
        ),
    }


def write_xlsx(invoices: list[Invoice], path: Path) -> None:
    book = Workbook()
    book.remove(book.active)
    for title, (columns, rows) in tables(invoices).items():
        sheet = book.create_sheet(title)
        _header(sheet, 1, [name for name, _, _ in columns])
        for r, row in enumerate(rows, 2):
            for c, (value, (name, _, number_format)) in enumerate(
                zip(row, columns, strict=True), 1
            ):
                cell = sheet.cell(r, c)
                _put(cell, value)
                if number_format:
                    cell.number_format = number_format
                if name == "Reason":
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                if "REVIEW" in row and name == "Status":
                    cell.fill = REVIEW_FILL
        for c, (_, width, _) in enumerate(columns, 1):
            sheet.column_dimensions[get_column_letter(c)].width = width
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{len(rows) + 1}"
    _summary(book.create_sheet("Summary"), [i for i in invoices if i.read_by])
    _use_calibri(book)
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)


def _summary(sheet, invoices: list[Invoice]) -> None:
    last = max(len(invoices) + 1, 2)

    def column(letter: str) -> str:
        return f"Invoices!${letter}$2:${letter}${last}"

    vendor, currency, total, status = (column(x) for x in "BEHI")
    counts = [
        ("Invoices read", f"=COUNTA({column('A')})"),
        ("OK", f'=COUNTIF({status},"OK")'),
        ("Need review", f'=COUNTIF({status},"REVIEW")'),
        ("Review items", "=COUNTA('Needs review'!$A:$A)-1"),
    ]
    for r, (label, formula) in enumerate(counts, 1):
        sheet.cell(r, 1, label).font = Font(bold=True)
        sheet.cell(r, 2, formula)

    top = len(counts) + 2
    _header(sheet, top, ["Vendor", "Currency", "Invoices", "OK", "OK subtotal", "OK tax",
                         "OK total", "Under review total"])  # fmt: skip
    groups = sorted({(i.vendor or "", i.currency or "") for i in invoices})
    # One "All vendors" row per currency: amounts in different currencies are never added.
    groups += [(None, code) for code in sorted({code for _, code in groups})]
    for r, (name, code) in enumerate(groups, top + 1):
        _put(sheet.cell(r, 1), "All vendors" if name is None else name)
        _put(sheet.cell(r, 2), code)
        where = f'{currency},$B{r}&""'
        if name is not None:
            where += f",{vendor},$A{r}"
        ok = f'{where},{status},"OK"'
        formulas = [
            f"=COUNTIFS({where})",
            f"=COUNTIFS({ok})",
            f"=SUMIFS({column('F')},{ok})",
            f"=SUMIFS({column('G')},{ok})",
            f"=SUMIFS({total},{ok})",
            f'=SUMIFS({total},{where},{status},"REVIEW")',
        ]
        for c, formula in enumerate(formulas, 3):
            sheet.cell(r, c, formula).number_format = MONEY if c > 4 else "0"
            if name is None:
                sheet.cell(r, c).font = Font(bold=True)
    for c, width in enumerate([26, 10, 10, 8, 14, 12, 14, 19], 1):
        sheet.column_dimensions[get_column_letter(c)].width = width


def _use_calibri(book: Workbook) -> None:
    """The default theme font turns into a serif face on some Excel locales."""
    for sheet in book:
        for row in sheet.iter_rows():
            for cell in row:
                font = copy(cell.font)
                font.name, font.scheme = "Calibri", None
                cell.font = font


def _header(sheet, row: int, titles: list[str]) -> None:
    for c, title in enumerate(titles, 1):
        cell = sheet.cell(row, c, title)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL


def _put(cell: Cell, value) -> None:
    """Text from a PDF is always stored as text, never as a formula."""
    if not isinstance(value, str):
        cell.value = value
        return
    cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
    cell.data_type = "s"
    if cell.value.startswith(FORMULA_PREFIXES):
        cell.quotePrefix = True


def _csv_value(value: str | int | Decimal | dt.date | None) -> str:
    if value is None:
        return ""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return str(value)


def write_csv(invoices: list[Invoice], folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for title, (columns, rows) in tables(invoices).items():
        path = folder / f"{title.lower().replace(' ', '_')}.csv"
        with path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow([name for name, _, _ in columns])
            writer.writerows([[_csv_value(value) for value in row] for row in rows])
