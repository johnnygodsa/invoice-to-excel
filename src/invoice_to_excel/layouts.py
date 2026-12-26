"""Vendor layouts: one YAML file per vendor, applied to the text of a PDF."""

import datetime as dt
import re
from decimal import Decimal
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .models import Invoice, LineItem

BUILTIN_DIR = Path(__file__).parent / "vendors"

# 1234.50 or 1,234.50, optionally signed or prefixed with a currency symbol.
NUMBER = r"-?(?:(?:NT\$|US\$|[$€£¥])\s?)?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"

Column = Literal["description", "quantity", "unit_price", "amount"]


class ConfigError(Exception):
    pass


class Labels(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_number: str
    date: str
    subtotal: str
    tax: str
    total: str


class Layout(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vendor: str
    match: list[str] = Field(min_length=1)
    currency: str
    date_format: str
    labels: Labels
    table_header: str
    columns: list[Column]

    @field_validator("columns")
    @classmethod
    def each_column_once(cls, columns: list[str]) -> list[str]:
        if sorted(columns) != ["amount", "description", "quantity", "unit_price"]:
            raise ValueError("list description, quantity, unit_price and amount once each")
        return columns

    def matches(self, text: str) -> bool:
        return all(marker in text for marker in self.match)


def load_layouts(folder: Path = BUILTIN_DIR) -> list[Layout]:
    layouts = []
    for path in sorted(folder.glob("*.yaml")):
        try:
            layouts.append(Layout.model_validate(yaml.safe_load(path.read_text("utf-8"))))
        except (OSError, yaml.YAMLError, ValidationError) as error:
            raise ConfigError(f"{path.name}: {error}") from error
    if not layouts:
        raise ConfigError(f"no *.yaml vendor layouts in {folder}")
    return layouts


def parse_amount(text: str) -> Decimal:
    return Decimal(re.sub(r"[^\d.\-]", "", text))


def apply_layout(layout: Layout, text: str, invoice: Invoice) -> None:
    rows = [" ".join(row.split()) for row in text.splitlines() if row.strip()]
    body = "\n".join(rows)
    labels = layout.labels
    invoice.read_by = "template"
    invoice.vendor = layout.vendor
    invoice.currency = layout.currency

    if found := re.search(rf"{re.escape(labels.invoice_number)} *(\S+)", body):
        invoice.number = found[1]
    words = len(layout.date_format.split())
    if found := re.search(rf"{re.escape(labels.date)} *(\S+(?: \S+){{{words - 1}}})", body):
        try:
            invoice.date = dt.datetime.strptime(found[1], layout.date_format).date()
        except ValueError:
            invoice.flag("date", f"'{found[1]}' does not match format {layout.date_format}")

    for name in ("subtotal", "tax", "total"):
        pattern = (
            rf"^{re.escape(getattr(labels, name))}(?!\w)(?: *\(?(\d+(?:\.\d+)?) ?%\)?)?"
            rf" *:? *(?:[A-Z]{{3}} )?({NUMBER})(?: [A-Z]{{3}})?$"
        )
        if found := re.search(pattern, body, re.M):
            setattr(invoice, name, parse_amount(found[2]))
            if name == "tax" and found[1]:
                invoice.tax_rate = Decimal(found[1])

    _read_lines(layout, rows, invoice)


def _read_lines(layout: Layout, rows: list[str], invoice: Invoice) -> None:
    header = " ".join(layout.table_header.split())
    if header not in rows:
        invoice.flag("line items", f"table header '{header}' not found")
        return
    row_pattern = " +".join(
        "(?P<description>.+?)" if column == "description" else f"(?P<{column}>{NUMBER})"
        for column in layout.columns
    )
    for row in rows[rows.index(header) + 1 :]:
        if row.startswith(layout.labels.subtotal):
            break
        if row == header:  # repeated on a new page
            continue
        if found := re.fullmatch(row_pattern, row):
            values = found.groupdict()
            description = values.pop("description")
            amounts = {name: parse_amount(value) for name, value in values.items()}
            invoice.lines.append(LineItem(description=description, **amounts))
        else:
            invoice.flag("line items", f"could not read row '{row}'")
    if not invoice.lines:
        invoice.flag("line items", "no line items found")
