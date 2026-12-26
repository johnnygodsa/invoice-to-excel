"""Create the sample invoices (all fictional) and the expected values used by the tests.

12 correct invoices in three layouts, plus 3 with a deliberate problem.
Run from the project root: python examples/make_samples.py
"""

import datetime as dt
import json
import random
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent.parent
ITEMS = [
    ("Printer paper A4", "4.50"), ("Shipping box M", "1.20"), ("Label roll", "6.75"),
    ("Packing tape", "2.40"), ("Toner cartridge", "58.00"), ("Bubble wrap 50m", "14.90"),
]  # fmt: skip
LAYOUTS = [
    {"vendor": "Northfield Paper Co.", "prefix": "NFP", "title_x": 50, "number": "Invoice No: ",
     "date": "Date: ", "format": "%Y-%m-%d", "total": "Total"},
    {"vendor": "Harbor Lane Supplies", "prefix": "HLS", "title_x": 330, "number": "INVOICE # ",
     "date": "Issued: ", "format": "%d %b %Y", "total": "Amount due"},
    {"vendor": "Quill & Crate Ltd.", "prefix": "QCL", "title_x": 50, "number": "Ref. ",
     "date": "Invoice date: ", "format": "%m/%d/%Y", "total": "Grand total"},
]  # fmt: skip


def cents(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def make_invoice(n: int, rng: random.Random) -> dict:
    layout = LAYOUTS[n % 3]
    lines = [
        (name, rng.randint(2, 40), Decimal(price))
        for name, price in rng.sample(ITEMS, rng.randint(2, 5))
    ]
    subtotal = sum(cents(qty * price) for _, qty, price in lines)
    tax = cents(subtotal * Decimal("0.05"))
    return {
        "layout": layout,
        "number": f"{layout['prefix']}-{2041 + n * 7}",
        "date": dt.date(2026, 9, 3) + dt.timedelta(days=n * 7),
        "lines": lines,
        "subtotal": subtotal,
        "tax": tax,
        "total": subtotal + tax,
    }


def draw(path: Path, invoice: dict, with_date: bool = True) -> None:
    layout = invoice["layout"]
    page = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    page.setFont("Helvetica-Bold", 18)
    page.drawString(layout["title_x"], 780, layout["vendor"])
    page.setFont("Helvetica", 10)
    page.drawString(50, 755, "SAMPLE - fictional data")
    page.drawString(50, 740, layout["number"] + invoice["number"])
    if with_date:
        page.drawString(330, 740, layout["date"] + invoice["date"].strftime(layout["format"]))
    y = 700
    for x, title in ((50, "Description"), (300, "Qty"), (370, "Unit price"), (470, "Amount")):
        page.drawString(x, y, title)
    page.line(50, y - 5, 540, y - 5)
    for name, qty, price in invoice["lines"]:
        y -= 20
        for x, text in ((50, name), (300, str(qty)), (370, f"{price:.2f}")):
            page.drawString(x, y, text)
        page.drawString(470, y, f"{qty * price:,.2f}")
    totals = (("Subtotal", "subtotal"), ("Tax 5%", "tax"), (layout["total"], "total"))
    for label, key in totals:
        y -= 24
        page.drawString(370, y, label)
        page.drawString(470, y, f"{invoice[key]:,.2f}")
    page.save()


def expected(invoice: dict) -> dict:
    return {
        "vendor": invoice["layout"]["vendor"],
        "number": invoice["number"],
        "date": invoice["date"].isoformat(),
        "currency": "USD",
        "subtotal": str(invoice["subtotal"]),
        "tax": str(invoice["tax"]),
        "total": str(invoice["total"]),
        "lines": [
            [name, str(qty), str(price), str(qty * price)] for name, qty, price in invoice["lines"]
        ],  # fmt: skip
    }


def main() -> None:
    folder = ROOT / "examples" / "invoices"
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(7)
    invoices = [make_invoice(n, rng) for n in range(14)]
    for invoice in invoices[:12]:
        draw(folder / f"{invoice['number']}.pdf", invoice)
    values = {f"{i['number']}.pdf": expected(i) for i in invoices[:12]}
    (ROOT / "tests" / "expected.json").write_text(json.dumps(values, indent=1) + "\n", "utf-8")

    wrong_total, no_date = invoices[12], invoices[13]
    wrong_total["total"] += 9  # problem 1: the total does not add up
    draw(folder / f"{wrong_total['number']}.pdf", wrong_total)
    draw(folder / f"{invoices[0]['number']}-resent.pdf", invoices[0])  # problem 2: a duplicate
    draw(folder / f"{no_date['number']}.pdf", no_date, with_date=False)  # problem 3: no date


if __name__ == "__main__":
    main()
