# invoice-to-excel

Turns a folder of invoice PDFs into an Excel workbook, and lists everything that does not check out.

This is a demonstration project, not client work. All vendors, invoices and amounts are fictional.

![Excel output for the 15 sample invoices](docs/screenshot.png)

## Features

- Vendor layouts are small YAML files; adding a vendor needs no code change.
- Checks: quantity x unit price, sum of lines, tax, total, date, currency, duplicate vendor + invoice number.
- Four sheets: `Invoices`, `Line items`, `Needs review` (file, field, reason) and `Summary` (live formulas).
- Real dates and numbers, frozen headers, filters, optional CSV copies.
- A damaged, password-protected or scanned PDF is listed for review; the other files are still processed.
- Text from a PDF is never written as a formula.
- Optional LLM fallback for unknown layouts (off by default). A value that is not found in the PDF text is flagged.

## Quick start

Python 3.10 or newer.

```bash
pip install .
invoice-to-excel examples/invoices -o out.xlsx
```

```text
15 files: 12 OK, 3 need review
  HLS-2132.pdf: date: missing
  NFP-2041-resent.pdf: invoice number: duplicate of NFP-2041.pdf
  NFP-2125.pdf: total: subtotal + tax = 1488.32, PDF shows 1497.32
Wrote out.xlsx
```

The 15 samples are 12 correct invoices in three layouts and 3 with a deliberate problem. `python examples/make_samples.py` recreates them (needs `pip install ".[dev]"`).

Add `--csv out/` for CSV copies.

## How it works

1. `pdfplumber` reads the text layer of each PDF.
2. The first layout whose `match` strings all appear in the text is applied.
3. The checks run on `Decimal` amounts; each failure becomes one row in `Needs review`.
4. `openpyxl` writes the workbook. `Summary` adds up only invoices marked OK, per currency.

### Adding a vendor

Copy one of the files in `src/invoice_to_excel/vendors/` into your own folder, edit it, and pass `--vendors my-vendors/`. The folder replaces the built-in sample layouts.

```yaml
vendor: Northfield Paper Co.
match: ["Northfield Paper Co."]   # every string must appear in the PDF text
currency: USD
date_format: "%Y-%m-%d"
labels:
  invoice_number: "Invoice No:"
  date: "Date:"
  subtotal: Subtotal
  tax: Tax
  total: Total
table_header: Description Qty Unit price Amount
columns: [description, quantity, unit_price, amount]
```

### LLM fallback

```bash
pip install ".[llm]"
invoice-to-excel invoices -o out.xlsx --llm anthropic          # needs ANTHROPIC_API_KEY
invoice-to-excel invoices -o out.xlsx --llm openai --model NAME --base-url http://127.0.0.1:11434/v1
```

Without `--base-url`, `--llm openai` needs `OPENAI_API_KEY`. Only PDFs that match no layout are sent, and their full text goes to the provider.

## Limitations

- No OCR: scans and photos are listed for review, not read.
- Layouts work on text lines. Each line item must be on one line, in the column order given in the YAML. Wrapped descriptions are flagged.
- Amounts must use `.` for decimals and `,` for thousands. One tax amount per invoice; discounts and shipping are not modelled, so such invoices are flagged.
- The currency comes from the layout; it is flagged if the PDF shows a different currency code or symbol (`$` alone is not checked).
- Duplicates are detected within one run, not against earlier runs.
- The LLM check proves a value appears in the PDF, not that it was put in the right field. Rows read this way are marked `llm` in the `Read by` column.
- The LLM providers are tested with fakes only; they have not been run against a real service.

## Tests

```bash
pip install -e ".[dev]"
ruff check
pytest
```

The tests run offline. `tests/expected.json` holds the values the sample invoices were generated from, and all 12 correct invoices are compared with it field by field.

## License

MIT

Built with AI coding tools (Claude Code), reviewed and tested before release.
