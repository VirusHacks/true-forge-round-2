"""Judge-style inputs from the brief: missing fields, duplicate entries, suspicious transactions.

The review must finish, hold only the affected invoices, and explain why (HARDNESS.md section 3).
"""

import json
import shutil
from pathlib import Path

import pytest

from harness.mcp.server import build_server

ROOT = Path(__file__).resolve().parents[1]


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert old in text, old
    path.write_text(text.replace(old, new, 1))


@pytest.fixture
def judge(tmp_path):
    shutil.copytree(ROOT / "cases/samples/G1/case", tmp_path / "j" / "case")
    server = build_server(ROOT / "domains/msme_43bh/domain.yaml", tmp_path)

    def run(edit) -> dict:
        edit(tmp_path / "j" / "case")
        out = server.open_case("j/case")
        start = json.loads(out)
        import asyncio
        res = asyncio.run(server.call_tool("compute_review", {}))
        computed = json.loads("".join(getattr(c, "text", "") for c in res.content))
        return {"start": start, "result": computed["result"]}
    return run


def test_missing_receipt_date_holds_one_invoice(judge):
    r = judge(lambda c: _edit(c / "grn.csv", ",A2,2027-03-10", ",A2,"))
    assert r["start"]["data_problems_held"] == {"A2": "MISSING_ACCEPTANCE_DATE"}
    assert r["result"]["disallowed_total"] == 0                    # A2 was the only disallowed invoice
    assert "A2: MISSING_ACCEPTANCE_DATE" in r["result"]["held"]


def test_duplicate_invoice_is_held_not_double_counted(judge):
    def dup(c):
        rows = (c / "ledger.csv").read_text().splitlines()
        b1 = next(r for r in rows if ",INVOICE,B1," in r)
        (c / "ledger.csv").write_text("\n".join(rows + [b1.replace(b1.split(",")[0], "L-09999")]) + "\n")
    r = judge(dup)
    assert r["start"]["data_problems_held"]["B1"] == "DUPLICATE_INVOICE"
    assert r["result"]["disallowed_total"] == 180_000              # A2 still disallowed, B1 held


def test_unknown_vendor_is_held(judge):
    r = judge(lambda c: _edit(c / "ledger.csv", "V01,INVOICE,A1", "V99,INVOICE,A1"))
    assert r["start"]["data_problems_held"]["A1"] == "UNKNOWN_VENDOR"


def test_overpayment_is_flagged_and_spills_to_the_oldest_invoice(judge):
    r = judge(lambda c: _edit(c / "ledger.csv", "PAY-1,240000,A1", "PAY-1,300000,A1"))
    assert r["result"]["disallowed_total"] == 120_000              # 60,000 of A2 now paid on 1 Feb
    assert any("more than the open invoices" in w for w in r["result"]["warnings"])


def test_missing_file_still_stops_the_case(tmp_path):
    shutil.copytree(ROOT / "cases/samples/G1/case", tmp_path / "j" / "case")
    (tmp_path / "j" / "case" / "grn.csv").unlink()
    server = build_server(ROOT / "domains/msme_43bh/domain.yaml", tmp_path)
    assert server.open_case("j/case").startswith("The case cannot be read")


def test_objection_from_the_template_is_found(tmp_path):
    """RUBRIC way B: a judge fills in cases/templates/email_objection.txt; the vendor must go to investigation."""
    shutil.copytree(ROOT / "cases/samples/G1/case", tmp_path / "j" / "case")
    text = (ROOT / "cases/templates/email_objection.txt").read_text()
    for old, new in [("<supplier>", "shree-ganesh-castings"), ("YYYY-MM-DD", "2027-03-14"),
                     ("DD/MM/YYYY", "10/03/2027"), ("<INVOICE_NO>", "A2"), ("<PO_NO>", "P-101"),
                     ("<the defect>", "cracks on several castings")]:
        text = text.replace(old, new)
    (tmp_path / "j/case/correspondence/EM-9001.txt").write_text(text)
    server = build_server(ROOT / "domains/msme_43bh/domain.yaml", tmp_path)
    start = json.loads(server.open_case("j/case"))
    assert "V01" in start["flagged_for_investigation"]
