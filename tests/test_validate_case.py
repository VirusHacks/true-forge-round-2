import shutil
from pathlib import Path

import pytest

from harness.ingest.validate import validate_case

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = ROOT / "domains/msme_43bh/domain.yaml"


@pytest.mark.parametrize("case", ["cases/base/case", "cases/samples/G1/case", "cases/samples/G2/case",
                                  "cases/samples/G3/case"])
def test_committed_cases_are_valid(case):
    assert validate_case(ROOT / case, DOMAIN) == []


@pytest.fixture
def g1(tmp_path):
    return Path(shutil.copytree(ROOT / "cases/samples/G1/case", tmp_path / "case"))


def _edit(path: Path, old: str, new: str) -> None:
    path.write_text(path.read_text().replace(old, new, 1))


def messages(case):
    return [str(p) for p in validate_case(case, DOMAIN)]


def test_bad_date_is_named(g1):
    _edit(g1 / "ledger.csv", "2027-02-01", "31/02/2027")            # there is no 31 February
    assert any("ledger.csv row L-00002" in m and "date like 2027-03-31" in m for m in messages(g1))


def test_day_first_date_is_accepted(g1):
    _edit(g1 / "ledger.csv", "2027-02-01", "01/02/2027")            # 1 Feb, the Indian convention
    assert not any("ledger.csv row L-00002" in m for m in messages(g1))


def test_unknown_vendor_is_named(g1):
    _edit(g1 / "ledger.csv", "V01,INVOICE,A1", "V99,INVOICE,A1")
    assert any("'vendor_id' 'V99' not found in vendor_master.csv" in m for m in messages(g1))


def test_invoice_without_goods_receipt_is_named(g1):
    _edit(g1 / "grn.csv", ",A1,", ",A1X,")
    assert any("every invoice needs a goods receipt" in m for m in messages(g1))


def test_payment_to_unknown_invoice_is_named(g1):
    _edit(g1 / "ledger.csv", "PAY-1,240000,A1", "PAY-1,240000,Z9")
    assert any("'reference' 'Z9' not found" in m for m in messages(g1))


def test_email_header_problems_are_named(g1):
    (g1 / "correspondence" / "EM-9999.txt").write_text("From: a\nTo: b\nDate: 5 March\n\nhello")
    msgs = messages(g1)
    assert any("missing header 'Subject:'" in m for m in msgs)
    assert any("Date must look like" in m for m in msgs)


def test_scanned_pdf_is_rejected(g1):
    from reportlab.pdfgen.canvas import Canvas
    c = Canvas(str(g1 / "documents" / "SCAN.pdf"))
    c.rect(10, 10, 100, 100)
    c.save()
    assert any("no selectable text" in m for m in messages(g1))
