import asyncio
import datetime as dt
from pathlib import Path

import pytest
from reportlab.pdfgen import canvas

from invoice_to_excel.layouts import load_layouts
from invoice_to_excel.llm import Completion
from invoice_to_excel.pipeline import process_folder

SAMPLES = Path(__file__).parent.parent / "examples" / "invoices"
TODAY = dt.date(2026, 12, 31)


def run(folder, provider=None, layouts=None):
    return asyncio.run(process_folder(folder, layouts or load_layouts(), provider, TODAY))


def make_pdf(path, rows, **options):
    page = canvas.Canvas(str(path), **options)
    for i, row in enumerate(rows):
        page.drawString(50, 800 - i * 18, row)
    page.rect(50, 50, 100, 100)
    page.save()


class FakeProvider:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.prompts = []

    async def complete(self, system, prompt):
        self.prompts.append(prompt)
        return Completion(self.replies.pop(0), 1, 1)


@pytest.fixture(scope="session")
def samples():
    return run(SAMPLES)
