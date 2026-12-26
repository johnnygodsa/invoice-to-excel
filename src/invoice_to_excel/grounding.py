"""Accept an LLM value only if it can be found in the text of the PDF."""

import datetime as dt
import re
from decimal import InvalidOperation

from .checks import currencies_in
from .layouts import NUMBER, parse_amount
from .llm import LLMInvoice
from .models import Invoice, LineItem

DATE_FORMATS = ("%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y",
                "%m/%d/%Y", "%d/%m/%Y", "%d.%m.%Y")  # fmt: skip
NOT_FOUND = "value from the LLM was not found in the PDF text"


def apply_llm(data: LLMInvoice, text: str, invoice: Invoice) -> None:
    flat = " ".join(text.split())
    pattern = rf"(?<![\w.,-])({NUMBER})(?!\w|[.,]\d)"
    numbers = {parse_amount(match[1]) for match in re.finditer(pattern, flat)}

    def words(value: str | None, field: str) -> str | None:
        if not value or not value.strip():
            return None
        value = " ".join(value.split())
        if not re.search(rf"(?<!\w){re.escape(value)}(?!\w|[.,]\d)", flat, re.I):
            invoice.flag(field, NOT_FOUND)
        return value

    def number(value: str | None, field: str):
        if not value or not value.strip():
            return None
        try:
            parsed = parse_amount(value)
        except InvalidOperation:
            invoice.flag(field, f"LLM value '{value}' is not a number")
            return None
        if parsed not in numbers:
            invoice.flag(field, NOT_FOUND)
        return parsed

    invoice.read_by = "llm"
    invoice.vendor = words(data.vendor, "vendor")
    invoice.number = words(data.invoice_number, "invoice number")
    invoice.subtotal = number(data.subtotal, "subtotal")
    invoice.tax = number(data.tax, "tax")
    invoice.total = number(data.total, "total")
    for index, line in enumerate(data.lines, 1):
        invoice.lines.append(
            LineItem(
                description=words(line.description, f"line {index} description") or "",
                quantity=number(line.quantity, f"line {index} quantity"),
                unit_price=number(line.unit_price, f"line {index} unit price"),
                amount=number(line.amount, f"line {index} amount"),
            )
        )
    if not invoice.lines:
        invoice.flag("line items", "no line items found")

    invoice.date = data.date
    if data.date:
        printed = words(data.date_text, "date")
        readings = _readings(printed or "")
        if data.date not in readings:
            invoice.flag("date", f"{data.date} does not match the printed date '{printed}'")
        elif len(readings) > 1:
            invoice.flag("date", f"'{printed}' could be day/month or month/day; please confirm")

    found = currencies_in(text)
    invoice.currency = found[0] if len(found) == 1 else None


def _readings(printed: str) -> set[dt.date]:
    readings = set()
    for date_format in DATE_FORMATS:
        try:
            readings.add(dt.datetime.strptime(printed, date_format).date())
        except ValueError:
            pass
    return readings
