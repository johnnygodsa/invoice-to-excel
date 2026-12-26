import json
from pathlib import Path

import pytest

EXPECTED = json.loads((Path(__file__).parent / "expected.json").read_text("utf-8"))


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_every_field_matches_the_source_data(samples, name):
    invoice = next(i for i in samples if i.file == name)
    lines = [
        [x.description, str(x.quantity), str(x.unit_price), str(x.amount)] for x in invoice.lines
    ]
    actual = invoice.model_dump(mode="json", include=set(EXPECTED[name]) - {"lines"})
    assert {**actual, "lines": lines} == EXPECTED[name]
    assert invoice.issues == []


def test_only_the_three_problem_invoices_need_review(samples):
    problems = {i.file: [(x.field, x.reason) for x in i.issues] for i in samples if i.issues}
    assert len(samples) == 15
    assert set(problems) == {"NFP-2125.pdf", "NFP-2041-resent.pdf", "HLS-2132.pdf"}
    assert [field for field, _ in problems["NFP-2125.pdf"]] == ["total"]
    assert problems["NFP-2041-resent.pdf"] == [("invoice number", "duplicate of NFP-2041.pdf")]
    assert problems["HLS-2132.pdf"] == [("date", "missing")]
