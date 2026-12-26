import asyncio
import json

import httpx
from conftest import FakeProvider, make_pdf, run

from invoice_to_excel.llm import OpenAIProvider

ROWS = ["Blue Fern Studio", "Bill B-19 dated 2 Oct 2026, amounts in USD",
        "Design work 3 40.00 120.00", "Subtotal 120.00", "Tax 6.00", "Total 126.00"]  # fmt: skip
REPLY = {
    "vendor": "Blue Fern Studio", "invoice_number": "B-19", "date_text": "2 Oct 2026",
    "date": "2026-10-02", "subtotal": "120.00", "tax": "6.00", "total": "126.00",
    "lines": [{"description": "Design work", "quantity": "3", "unit_price": "40.00",
               "amount": "120.00"}],
}  # fmt: skip


def test_grounded_llm_values_pass(tmp_path):
    make_pdf(tmp_path / "a.pdf", ROWS)
    provider = FakeProvider("not json", json.dumps(REPLY))
    invoice = run(tmp_path, provider)[0]
    assert (invoice.read_by, invoice.currency, invoice.issues) == ("llm", "USD", [])
    assert "previous reply was invalid" in provider.prompts[1]


def test_values_missing_from_the_pdf_are_flagged(tmp_path):
    make_pdf(tmp_path / "a.pdf", ROWS)
    reply = REPLY | {"invoice_number": "B-1", "total": "162.00", "date": "2026-02-10"}
    fields = {issue.field for issue in run(tmp_path, FakeProvider(json.dumps(reply)))[0].issues}
    assert {"invoice number", "total", "date"} <= fields


def test_known_layouts_never_call_the_llm(samples):
    assert all(i.read_by == "template" for i in samples)


def test_openai_compatible_provider(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def handler(request):
        assert request.url.path == "/v1/chat/completions"
        return httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})

    provider = OpenAIProvider("m", "http://127.0.0.1:1/v1", httpx.MockTransport(handler))
    assert asyncio.run(provider.complete("s", "p")).text == "hi"
