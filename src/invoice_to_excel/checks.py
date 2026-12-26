"""Arithmetic and consistency checks. Each failure becomes a review item."""

import datetime as dt
import re
from decimal import ROUND_HALF_UP, Decimal

from .models import Invoice

CURRENCY_MARKERS = {
    "AUD": r"\bAUD\b",
    "CAD": r"\bCAD\b",
    "CNY": r"\bCNY\b",
    "EUR": r"\bEUR\b|€",
    "GBP": r"\bGBP\b|£",
    "JPY": r"\bJPY\b",
    "TWD": r"\bTWD\b|NT\$",
    "USD": r"\bUSD\b|US\$",
}
REQUIRED = {"number": "invoice number", "date": "date", "subtotal": "subtotal",
            "tax": "tax", "total": "total", "vendor": "vendor"}  # fmt: skip


def currencies_in(text: str) -> list[str]:
    return [code for code, pattern in CURRENCY_MARKERS.items() if re.search(pattern, text)]


def cents(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def check_invoice(invoice: Invoice, text: str, today: dt.date) -> None:
    flagged = {issue.field for issue in invoice.issues}
    for attribute, label in REQUIRED.items():
        if getattr(invoice, attribute) is None and label not in flagged:
            invoice.flag(label, "missing")

    for index, line in enumerate(invoice.lines, 1):
        if None in (line.quantity, line.unit_price, line.amount):
            invoice.flag(f"line {index}", "quantity, unit price or amount is missing")
        elif (expected := cents(line.quantity * line.unit_price)) != line.amount:
            reason = f"{line.quantity} x {line.unit_price} = {expected}, PDF shows {line.amount}"
            invoice.flag(f"line {index} amount", reason)

    subtotal, tax, total = invoice.subtotal, invoice.tax, invoice.total
    amounts = [line.amount for line in invoice.lines]
    if subtotal is not None and amounts and None not in amounts and sum(amounts) != subtotal:
        invoice.flag("subtotal", f"lines add up to {sum(amounts)}, PDF shows {subtotal}")
    if None not in (subtotal, tax, invoice.tax_rate):
        expected = cents(subtotal * invoice.tax_rate / 100)
        if abs(expected - tax) > Decimal("0.01"):  # vendors round differently
            invoice.flag("tax", f"{invoice.tax_rate}% of {subtotal} = {expected}, PDF shows {tax}")
    if None not in (subtotal, tax, total) and subtotal + tax != total:
        invoice.flag("total", f"subtotal + tax = {subtotal + tax}, PDF shows {total}")

    if invoice.date and invoice.date > today:
        invoice.flag("date", f"{invoice.date} is in the future")
    elif invoice.date and invoice.date.year < 2000:
        invoice.flag("date", f"{invoice.date} is implausibly old")

    found = currencies_in(text)
    if invoice.currency is None:
        invoice.flag("currency", "not stated in the PDF")
    elif found and found != [invoice.currency]:
        invoice.flag("currency", f"PDF shows {', '.join(found)}, expected {invoice.currency}")


def check_duplicates(invoices: list[Invoice]) -> None:
    """Flag every repeat of a vendor + invoice number; the first file stays as it is."""
    first: dict[tuple[str, str], str] = {}
    for invoice in invoices:
        if not (invoice.vendor and invoice.number):
            continue
        key = (invoice.vendor.casefold(), invoice.number.casefold())
        if key in first:
            invoice.flag("invoice number", f"duplicate of {first[key]}")
        else:
            first[key] = invoice.file
