from conftest import make_pdf, run

from invoice_to_excel.layouts import ConfigError, load_layouts

HEAD = ["Northfield Paper Co.", "Invoice No: NFP-1 Date: 2026-09-03",
        "Description Qty Unit price Amount"]  # fmt: skip


def issues(invoice):
    return {issue.field: issue.reason for issue in invoice.issues}


def test_arithmetic_date_and_currency_checks(tmp_path):
    rows = ["Northfield Paper Co.", "Invoice No: NFP-1 Date: 2027-03-01", HEAD[2],
            "Label roll 2 6.75 14.00", "Subtotal 15.00", "Tax 5% 2.00",
            "Total EUR 18.00"]  # fmt: skip
    make_pdf(tmp_path / "a.pdf", rows)
    found = issues(run(tmp_path)[0])
    assert set(found) == {"line 1 amount", "subtotal", "tax", "total", "date", "currency"}
    assert "13.50" in found["line 1 amount"]
    assert "future" in found["date"]


def test_an_unreadable_row_is_reported_not_dropped(tmp_path):
    rows = [*HEAD, "Label roll 2 6.75 13.50", "Freight TBD", "Subtotal 13.50",
            "Tax 5% 0.68", "Total 14.18"]  # fmt: skip
    make_pdf(tmp_path / "a.pdf", rows)
    assert issues(run(tmp_path)[0]) == {"line items": "could not read row 'Freight TBD'"}


def test_bad_files_are_listed_and_do_not_stop_the_others(tmp_path):
    (tmp_path / "broken.pdf").write_bytes(b"not a pdf")
    make_pdf(tmp_path / "locked.pdf", ["secret"], encrypt="pw")
    make_pdf(tmp_path / "scan.pdf", [])
    make_pdf(tmp_path / "unknown.pdf", ["Some Other Vendor"])
    good = [*HEAD, "Label roll 2 6.75 13.50", "Subtotal 13.50", "Tax 5% 0.68", "Total 14.18"]
    make_pdf(tmp_path / "good.pdf", good)

    result = {i.file: issues(i) for i in run(tmp_path)}
    assert result["good.pdf"] == {}
    assert "could not read" in result["broken.pdf"]["file"]
    assert "password" in result["locked.pdf"]["file"]
    assert "OCR is not supported" in result["scan.pdf"]["file"]
    assert "no matching layout" in result["unknown.pdf"]["vendor"]


def test_a_new_vendor_needs_only_a_yaml_file(tmp_path):
    (tmp_path / "acme.yaml").write_text(
        'vendor: Acme\nmatch: [Acme Tools]\ncurrency: EUR\ndate_format: "%d.%m.%Y"\n'
        "labels: {invoice_number: Nr., date: Datum, subtotal: Net, tax: VAT, total: Gross}\n"
        "table_header: Qty Item Price Sum\n"
        "columns: [quantity, description, unit_price, amount]\n",
        "utf-8",
    )
    rows = ["Acme Tools", "Nr. A-7", "Datum 05.10.2026", "Qty Item Price Sum",
            "3 Steel hook M6 €2.00 €6.00", "Net €6.00", "VAT (19%) €1.14",
            "Gross €7.14"]  # fmt: skip
    make_pdf(tmp_path / "acme.pdf", rows)
    invoice = run(tmp_path, layouts=load_layouts(tmp_path))[0]
    assert invoice.issues == []
    assert (invoice.lines[0].description, str(invoice.total)) == ("Steel hook M6", "7.14")


def test_a_broken_layout_file_is_named(tmp_path):
    (tmp_path / "bad.yaml").write_text("vendor: X\n", "utf-8")
    try:
        load_layouts(tmp_path)
    except ConfigError as error:
        assert "bad.yaml" in str(error)
    else:
        raise AssertionError("expected ConfigError")
