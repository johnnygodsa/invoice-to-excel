import csv
import datetime as dt

from conftest import SAMPLES
from openpyxl import load_workbook

from invoice_to_excel.cli import main
from invoice_to_excel.export import write_csv, write_xlsx
from invoice_to_excel.models import Invoice, LineItem


def test_workbook_has_real_types_formulas_and_filters(tmp_path):
    out = tmp_path / "out.xlsx"
    assert main([str(SAMPLES), "-o", str(out), "--csv", str(tmp_path / "csv")]) == 0
    book = load_workbook(out)
    assert book.sheetnames == ["Invoices", "Line items", "Needs review", "Summary"]
    invoices = book["Invoices"]
    assert invoices.max_row == 16
    assert isinstance(invoices["D2"].value, dt.datetime)
    assert invoices["D2"].number_format == "yyyy-mm-dd"
    assert isinstance(invoices["H2"].value, (int, float))
    assert (invoices.freeze_panes, invoices.auto_filter.ref) == ("A2", "A1:J16")
    assert book["Needs review"].max_row == 4
    assert book["Summary"]["B2"].value.startswith("=COUNTIF(")
    with (tmp_path / "csv" / "needs_review.csv").open(encoding="utf-8-sig") as handle:
        assert len(list(csv.reader(handle))) == 4


def test_text_that_looks_like_a_formula_stays_text(tmp_path):
    invoice = Invoice(file="=a.pdf", read_by="llm", vendor='=HYPERLINK("x")', number="@n",
                      lines=[LineItem(description="+1\x07")])  # fmt: skip
    invoice.flag("vendor", "-bad")
    write_xlsx([invoice], tmp_path / "out.xlsx")
    book = load_workbook(tmp_path / "out.xlsx")
    cells = [book["Invoices"][c] for c in ("A2", "B2", "C2")]
    cells += [book["Line items"]["E2"], book["Needs review"]["C2"], book["Summary"]["A7"]]
    assert all(cell.data_type == "s" for cell in cells)
    assert book["Line items"]["E2"].value == "+1"
    write_csv([invoice], tmp_path)
    assert "'=HYPERLINK" in (tmp_path / "invoices.csv").read_text("utf-8-sig")


def test_cli_rejects_a_missing_folder(tmp_path, capsys):
    assert main([str(tmp_path / "nope"), "-o", str(tmp_path / "o.xlsx")]) == 2
    assert "not a folder" in capsys.readouterr().err
