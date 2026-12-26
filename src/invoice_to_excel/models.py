import datetime as dt
from decimal import Decimal

from pydantic import BaseModel


class LineItem(BaseModel):
    description: str
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    amount: Decimal | None = None


class Issue(BaseModel):
    field: str
    reason: str


class Invoice(BaseModel):
    file: str
    read_by: str | None = None  # "template" or "llm"; None when nothing could be read
    vendor: str | None = None
    number: str | None = None
    date: dt.date | None = None
    currency: str | None = None
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    tax_rate: Decimal | None = None
    total: Decimal | None = None
    lines: list[LineItem] = []
    issues: list[Issue] = []

    def flag(self, field: str, reason: str) -> None:
        self.issues.append(Issue(field=field, reason=reason))

    @property
    def status(self) -> str:
        return "REVIEW" if self.issues else "OK"
