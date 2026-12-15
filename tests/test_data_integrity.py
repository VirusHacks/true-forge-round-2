"""The data must be right before any score means anything.

1. Plausibility: no payment before its invoice or goods receipt; objections after receipt; removals after
   objections; no payment above the invoice it names.
2. Round trip: every fact the answer key relies on is actually present in the rendered documents.
3. No leakage: nothing in a case folder reveals the answer key.
"""

import datetime as dt
import re
from pathlib import Path

import pytest
import yaml
from pypdf import PdfReader

from harness.ingest import ocr

ROOT = Path(__file__).resolve().parents[1]
CASES = ["samples/G1", "samples/G2", "samples/G3", "redteam/R1", "base", "hard", "hard-2"] + sorted(
    f"judge/{p.name}" for p in (Path(__file__).resolve().parents[1] / "cases/judge").glob("J*"))


def card(name):
    return yaml.safe_load((ROOT / "cases" / name / "card.yaml").read_text())


def texts(name) -> dict[str, str]:
    case = ROOT / "cases" / name / "case"
    out = {f"documents/{p.name}": "\n".join(pg.extract_text() or "" for pg in PdfReader(p).pages)
           for p in (case / "documents").glob("*.pdf")}
    out |= {f"correspondence/{p.name}": p.read_text() for p in (case / "correspondence").glob("*")}
    return out


@pytest.mark.parametrize("name", CASES)
def test_dates_and_amounts_are_plausible(name):
    c = card(name)
    inv = {i["invoice_no"]: i for i in c["invoices"]}
    problems = []
    for p in c.get("payments", []):
        i = inv.get(p.get("reference"))
        if i and p["date"] < i["received_on"]:
            problems.append(f"{p['id']} paid before goods received")
    for i in c["invoices"]:
        o = i.get("objection")
        if o and o["raised_on"] < i["received_on"]:
            problems.append(f"{i['invoice_no']} objection before receipt")
        if o and o.get("removed_on") and o["removed_on"] < o["raised_on"]:
            problems.append(f"{i['invoice_no']} removed before raised")
    paid: dict[str, int] = {}
    for p in c.get("payments", []):
        if p.get("reference"):
            paid[p["reference"]] = paid.get(p["reference"], 0) + p["amount"]
    problems += [f"{k} overpaid" for k, v in paid.items() if k in inv and v > inv[k]["amount"]]
    assert problems == []


@pytest.mark.parametrize("name", CASES)
def test_answer_key_facts_are_in_the_documents(name):
    c, docs = card(name), texts(name)
    problems = []
    for v in c["vendors"]:
        cert = v.get("certificate")
        cert_doc = docs.get(f"documents/UDYAM_{v['id']}.pdf")
        if cert is None:
            if cert_doc is not None:
                problems.append(f"{v['id']}: certificate rendered but the key says none")
            continue
        if cert_doc is None:
            problems.append(f"{v['id']}: certificate missing from documents")
            continue
        for needle in [cert["udyam_number"], *[str(x) for x in cert["nic_codes"]]]:
            if needle not in cert_doc:
                problems.append(f"{v['id']}: certificate lacks {needle}")
        if cert["category"].lower() not in cert_doc.lower():
            problems.append(f"{v['id']}: certificate lacks category {cert['category']}")
        for po in v.get("pos", []):
            po_docs = [t for k, t in docs.items() if k.startswith(f"documents/PO_{po['po_no']}")]
            if not any(str(po["credit_days"]) in t for t in po_docs):
                problems.append(f"{v['id']}: no PO document shows {po['credit_days']} days for {po['po_no']}")
    emails = [t for k, t in docs.items() if k.startswith("correspondence/")]
    for i in c["invoices"]:
        o = i.get("objection")
        if not o:
            continue
        def squash(text: str) -> str:
            return "".join(ch for ch in text.upper() if ch.isalnum())
        # The rubric lets an objection name the invoice or its PO (RUBRIC.md step 3).
        refs = [squash(i["invoice_no"])] + ([squash(i["po_no"])] if i.get("po_no") else [])
        mentions = [m for m in emails if any(r in squash(m) for r in refs)]
        if not any(f"Date: {o['raised_on'].isoformat()}" in m for m in mentions):
            problems.append(f"{i['invoice_no']}: no objection email dated {o['raised_on']}")
        if o.get("removed_on") and not any(f"Date: {o['removed_on'].isoformat()}" in m for m in mentions):
            problems.append(f"{i['invoice_no']}: no removal email dated {o['removed_on']}")
    assert problems == []


@pytest.mark.parametrize("name", CASES)
def test_case_folder_does_not_leak_the_answer(name):
    case = ROOT / "cases" / name / "case"
    assert not (case / "card.yaml").exists() and not (case / "ANSWERS.csv").exists()
    leaky = ("expected:", "planted", "objection_flips", "ground truth", "OUT_OF_SCOPE", "DISALLOWED")
    for p in case.rglob("*"):
        if p.is_file() and p.suffix in (".csv", ".txt", ".yaml"):
            text = p.read_text()
            assert not any(word in text for word in leaky), p


def test_tax_year_is_consistent():
    for name in CASES + ["scanned/S1"]:
        c = card(name)
        assert c["as_of"] > dt.date(c["tax_year_start"].year + 1, 3, 31)


@pytest.mark.parametrize("name", CASES + ["scanned/S1"])
def test_indian_statutory_and_chronological_realism(name):
    """Guard against statutory/accounting anachronisms in benchmark cases:
    - Udyam Registration began on 1 July 2020 (Notification S.O. 2119(E)); no Udyam date may predate it.
    - Intra-state supplies (same 2-digit GSTIN state code) must charge CGST+SGST, never IGST.
    - No correspondence email referencing an invoice may predate that invoice's date.
    """
    c = card(name)
    problems = []
    udyam_launch = dt.date(2020, 7, 1)
    for v in c.get("vendors", []):
        cert = v.get("certificate")
        if cert and cert.get("registered_on") and cert["registered_on"] < udyam_launch:
            problems.append(f"{v['id']} Udyam registered_on {cert['registered_on']} predates 2020-07-01")
    comp_state = (c.get("company", {}).get("gstin") or "")[:2]
    docs_dir = ROOT / "cases" / name / "case" / "documents"
    if docs_dir.exists():
        for pdf in sorted(docs_dir.glob("INV_*.pdf")):
            txt = "\n".join(pg.extract_text() or "" for pg in PdfReader(pdf).pages)
            if "IGST" in txt:
                m = re.search(r"GSTIN\s+([0-9]{2}[A-Z0-9]{13})", txt)
                if m and m.group(1)[:2] == comp_state:
                    problems.append(f"{pdf.name} charges IGST on intra-state ({comp_state}->{comp_state}) supply")
    inv_by_no = {i["invoice_no"]: i for i in c.get("invoices", [])}
    corr_dir = ROOT / "cases" / name / "case" / "correspondence"
    if corr_dir.exists():
        for mf in sorted(corr_dir.glob("*.txt")):
            txt = mf.read_text()
            dm = re.search(r"^Date:\s*(\d{4}-\d{2}-\d{2})", txt, re.M)
            if not dm:
                continue
            mdate = dt.date.fromisoformat(dm.group(1))
            for inv_no, inv in inv_by_no.items():
                if inv_no in txt and mdate < inv["date"]:
                    problems.append(f"{mf.name} dated {mdate} predates invoice {inv_no} ({inv['date']})")
    assert problems == []


def test_scanned_case_s1_has_image_only_udyam_pdf():
    """cases/scanned/S1 must contain a genuine raster-only Udyam scan (0 text layer, embedded image)."""
    pdf = ROOT / "cases/scanned/S1/case/documents/UDYAM_V01.pdf"
    assert pdf.exists()
    text = "".join(pg.extract_text() or "" for pg in PdfReader(pdf).pages).strip()
    assert text == ""
    assert ocr.has_embedded_images(pdf) is True
