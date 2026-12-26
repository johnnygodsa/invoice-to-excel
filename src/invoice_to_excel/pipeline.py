"""Read every PDF in a folder. One bad file never stops the others."""

import datetime as dt
from pathlib import Path

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect

from .checks import check_duplicates, check_invoice
from .grounding import apply_llm
from .layouts import Layout, apply_layout
from .llm import LLMError, Provider, extract_invoice
from .models import Invoice

MAX_PAGES = 50


class UnreadableFile(Exception):
    pass


def read_text(path: Path) -> str:
    try:
        with pdfplumber.open(path) as pdf:
            if len(pdf.pages) > MAX_PAGES:
                raise UnreadableFile(f"more than {MAX_PAGES} pages; not an invoice?")
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    except UnreadableFile:
        raise
    except Exception as error:  # pdfminer raises many unrelated types on damaged files
        cause = error.args[0] if error.args else error
        if isinstance(error, PDFPasswordIncorrect) or isinstance(cause, PDFPasswordIncorrect):
            raise UnreadableFile("the PDF is password protected") from error
        raise UnreadableFile(f"could not read the PDF ({type(cause).__name__})") from error
    if not text.strip():
        raise UnreadableFile("no text layer (a scan or image); OCR is not supported")
    return text


async def process_file(
    path: Path, layouts: list[Layout], provider: Provider | None, today: dt.date
) -> Invoice:
    invoice = Invoice(file=path.name)
    try:
        text = read_text(path)
    except UnreadableFile as error:
        invoice.flag("file", str(error))
        return invoice

    matches = [layout for layout in layouts if layout.matches(text)]
    if matches:
        apply_layout(matches[0], text, invoice)
        if len(matches) > 1:
            names = ", ".join(layout.vendor for layout in matches)
            invoice.flag("vendor", f"more than one layout matches: {names}")
    elif provider:
        try:
            apply_llm(await extract_invoice(provider, text), text, invoice)
        except LLMError as error:
            invoice.flag("file", f"no matching layout and the LLM fallback failed: {error}")
            return invoice
    else:
        invoice.flag("vendor", "no matching layout (add a YAML file or use --llm)")
        return invoice

    check_invoice(invoice, text, today)
    return invoice


async def process_folder(
    folder: Path,
    layouts: list[Layout],
    provider: Provider | None = None,
    today: dt.date | None = None,
) -> list[Invoice]:
    today = today or dt.date.today()
    paths = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"]
    paths.sort(key=lambda p: (p.stem.lower(), p.name))
    invoices = [await process_file(path, layouts, provider, today) for path in paths]
    check_duplicates(invoices)
    return invoices
