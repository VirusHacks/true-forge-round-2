"""A year-round demo client, dated around today, and the files that would reach it (all synthetic).

  python -m domains.msme_43bh.generator.client_demo [--fill] [--reset] [--out examples/client-demo]

Makes, under --out:
  tally/ledgers.xml, tally/daybook.xml   the client's books as a Tally export (serve them with make fake-tally)
  email/01-certificates-and-po.eml       accounts forwards Udyam certificates, a signed PO and two invoices
  email/02-quality-rejection.eml         accounts forwards (inline) the rejection they sent a supplier
  email/03-unknown-sender.eml            an invoice from an address the client has not allowed (held)
and the client "zenith-auto" (allowed senders @zenith-auto.example; Tally at http://127.0.0.1:9000).
With --fill it also takes in the Tally export and the three emails and runs the check, as if a week had passed.

What the client then sees (dates relative to today, T):
- Precision Bearings Works (Small, signed PO 45 days): PBW/2211 due T+5 (due soon); PBW/2290 due later
- Nimbus Facility Services (Micro, no signed PO so 15 days): NFS-0912 overdue since T-5, interest building up
- Sharma Engineering (Micro, 15 days): SE/77 due T+3, but a rejection email may move it (provisional)
- Orbit Castings (no certificate yet): on hold until the Udyam certificate arrives
- Kaveri Steel Traders (a trader, NIC 46): outside the MSME rule, nothing to do
- Bharat Freight Lines (no MSME details in Tally): on hold until its status is known
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import tempfile
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

from harness.workspace import fake_tally, store
from harness.workspace.store import IST

from . import pdfs

ROOT = Path(__file__).resolve().parents[3]
COMPANY = {"name": "Zenith Auto Components Pvt Ltd", "gstin": "27AAACZ1234B1Z5"}
DOMAIN = "zenith-auto.example"

SUPPLIERS = [
    {"name": "Precision Bearings Works", "gstin": "27AABCP4444D1Z4", "udyam": "UDYAM-MH-26-0040004",
     "msme_type": "Small Enterprise", "cert": {"category": "Small", "nic_codes": ["28140"], "registered": 900},
     "po": {"po_no": "ZA-PO-1031", "credit_days": 45, "signed": True}},
    {"name": "Nimbus Facility Services", "gstin": "27AABCN5555E1Z5", "udyam": "UDYAM-MH-18-0050005",
     "msme_type": "Micro Enterprise", "cert": {"category": "Micro", "nic_codes": ["81210"], "registered": 1500}},
    {"name": "Sharma Engineering", "gstin": "27AAKFS7777G1Z7", "udyam": "UDYAM-MH-26-0070007",
     "msme_type": "Micro Enterprise", "cert": {"category": "Micro", "nic_codes": ["25920"], "registered": 700}},
    {"name": "Orbit Castings", "gstin": "27AABCO6666F1Z6", "udyam": "UDYAM-MH-26-0060006",
     "msme_type": "Small Enterprise", "cert": None},
    {"name": "Kaveri Steel Traders", "gstin": "27AAFCK8888H1Z8", "udyam": "UDYAM-MH-26-0080008",
     "msme_type": "Micro Enterprise", "cert": {"category": "Micro", "nic_codes": ["46620"], "registered": 1200}},
    {"name": "Bharat Freight Lines Ltd", "gstin": "27AABCB9999J1Z9", "udyam": "", "msme_type": "", "cert": None},
]


def _books(t: date) -> tuple[list[dict], list[dict]]:
    """Ledgers and vouchers. Purchases are booked on the day goods arrive (voucher date = receipt date)."""
    ledgers = [{"name": s["name"], "parent": "Sundry Creditors", "gstin": s["gstin"], "udyam": s["udyam"],
                "msme_type": s["msme_type"], "guid": f"guid-ledger-{i}"} for i, s in enumerate(SUPPLIERS)]
    ledgers += [{"name": "Purchase - Components", "parent": "Purchase Accounts"},
                {"name": "Facility Services", "parent": "Indirect Expenses"},
                {"name": "Freight Inward", "parent": "Direct Expenses"},
                {"name": "Input CGST", "parent": "Duties & Taxes"},
                {"name": "Input SGST", "parent": "Duties & Taxes"},
                {"name": "HDFC Bank Current A/c", "parent": "Bank Accounts"}]
    vouchers: list[dict] = []

    def purchase(n: int, party: str, ref: str, received: date, amount: int, ledger: str, po: str = "") -> None:
        half = round(amount * 0.09)
        gst = half * 2
        vouchers.append({"type": "Purchase", "number": str(n), "date": received.isoformat(), "party": party,
                         "guid": f"guid-pur-{n}", "reference": ref, "reference_date": (received - timedelta(days=2))
                         .isoformat(), "order_no": po,
                         "entries": [{"ledger": party, "amount": amount + gst, "party": True,
                                      "bills": [{"name": ref, "type": "New Ref", "amount": amount + gst}]},
                                     {"ledger": ledger, "amount": -amount},
                                     {"ledger": "Input CGST", "amount": -half},
                                     {"ledger": "Input SGST", "amount": -half}]})

    def payment(n: int, party: str, ref: str, on: date, amount: int) -> None:
        vouchers.append({"type": "Payment", "number": f"PMT-{n}", "date": on.isoformat(), "party": party,
                         "guid": f"guid-pay-{n}",
                         "entries": [{"ledger": party, "amount": -amount, "party": True,
                                      "bills": [{"name": ref, "type": "Agst Ref", "amount": -amount}]},
                                     {"ledger": "HDFC Bank Current A/c", "amount": amount}]})

    purchase(101, "Precision Bearings Works", "PBW/2211", t - timedelta(days=40), 420000, "Purchase - Components",
             "ZA-PO-1031")
    purchase(102, "Precision Bearings Works", "PBW/2290", t - timedelta(days=10), 260000, "Purchase - Components",
             "ZA-PO-1031")
    purchase(103, "Nimbus Facility Services", "NFS-0871", t - timedelta(days=60), 85000, "Facility Services")
    payment(1, "Nimbus Facility Services", "NFS-0871", t - timedelta(days=30), round(85000 * 1.18))
    purchase(104, "Nimbus Facility Services", "NFS-0912", t - timedelta(days=20), 92000, "Facility Services")
    purchase(105, "Sharma Engineering", "SE/77", t - timedelta(days=12), 150000, "Purchase - Components")
    purchase(106, "Orbit Castings", "OC-5521", t - timedelta(days=25), 310000, "Purchase - Components")
    purchase(107, "Kaveri Steel Traders", "KST/1904", t - timedelta(days=30), 540000, "Purchase - Components")
    purchase(108, "Bharat Freight Lines Ltd", "BFL-22-118", t - timedelta(days=18), 64000, "Freight Inward")
    return ledgers, vouchers


def _vendor_for_pdf(s: dict, t: date) -> dict:
    cert = s["cert"]
    return {"name": s["name"], "gstin": s["gstin"],
            "certificate": {"udyam_number": s["udyam"], "category": cert["category"], "nic_codes": cert["nic_codes"],
                            "registered_on": t - timedelta(days=cert["registered"])} if cert else None}


def _mail(sender: str, to: str, subject: str, when: datetime, body: str) -> EmailMessage:
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = sender, to, subject
    m["Date"] = format_datetime(when)
    m["Message-ID"] = f"<demo-{hashlib.sha1((subject + when.isoformat()).encode()).hexdigest()[:16]}@{DOMAIN}>"
    m.set_content(body)
    return m


def make_files(out: Path, t: date, intake_to: str) -> None:
    (out / "tally").mkdir(parents=True, exist_ok=True)
    (out / "email").mkdir(parents=True, exist_ok=True)
    ledgers, vouchers = _books(t)
    (out / "tally" / "ledgers.xml").write_text(fake_tally.ledgers_xml(ledgers))
    (out / "tally" / "daybook.xml").write_text(fake_tally.daybook_xml(vouchers))
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        files: list[Path] = []
        for i, s in enumerate(SUPPLIERS):
            if s["cert"]:
                p = tmp / f"Udyam certificate - {s['name']}.pdf"
                pdfs.certificate(p, _vendor_for_pdf(s, t), i % 3)
                files.append(p)
        prec = SUPPLIERS[0]
        po = tmp / "ZA-PO-1031 signed.pdf"
        pdfs.purchase_order(po, prec["po"], {"name": prec["name"], "gstin": prec["gstin"]}, COMPANY,
                            t - timedelta(days=120), 1)
        files.append(po)
        for ref, amount, days in (("PBW/2211", 420000, 42), ("PBW/2290", 260000, 12)):
            p = tmp / f"Invoice {ref.replace('/', '-')}.pdf"
            pdfs.invoice(p, {"invoice_no": ref, "date": t - timedelta(days=days), "amount": amount,
                             "po_no": "ZA-PO-1031"}, {"name": prec["name"], "gstin": prec["gstin"]}, COMPANY, 0, None)
            files.append(p)
        first = _mail(f"Priya Nair <accounts@{DOMAIN}>", intake_to, "Fwd: Udyam certificates and the bearings PO",
                      datetime.combine(t - timedelta(days=6), datetime.min.time(), IST).replace(hour=11),
                      "Hi,\n\nAttaching the Udyam certificates we have on file, the signed PO with Precision and "
                      "their two latest invoices. Orbit has not sent theirs yet.\n\nPriya\n")
        for p in files:
            first.add_attachment(p.read_bytes(), maintype="application", subtype="pdf", filename=p.name)
        (out / "email" / "01-certificates-and-po.eml").write_bytes(bytes(first))

        unknown_pdf = tmp / "invoice.pdf"
        pdfs.invoice(unknown_pdf, {"invoice_no": "OC-5521", "date": t - timedelta(days=27), "amount": 310000},
                     {"name": "Orbit Castings", "gstin": "27AABCO6666F1Z6"}, COMPANY, 2, None)
        third = _mail("Orbit Castings Billing <billing.orbitcastings@gmail.com>", intake_to, "Invoice OC-5521",
                      datetime.combine(t - timedelta(days=2), datetime.min.time(), IST).replace(hour=16),
                      "Dear Sir, please find our invoice attached. Kindly arrange the payment.\n")
        third.add_attachment(unknown_pdf.read_bytes(), maintype="application", subtype="pdf", filename="invoice.pdf")
        (out / "email" / "03-unknown-sender.eml").write_bytes(bytes(third))

    rejected_on = t - timedelta(days=9)
    original = (f"---------- Forwarded message ---------\n"
                f"From: Stores and Quality <quality@{DOMAIN}>\n"
                f"Date: {rejected_on.strftime('%a, %-d %b %Y')} at 10:40\n"
                f"Subject: Quality rejection - invoice SE/77\n"
                f"To: Sharma Engineering <dispatch@sharma-engineering.example>\n\n"
                f"Dear Sir,\n\nThe brackets received on {(t - timedelta(days=12)).strftime('%d/%m/%Y')} against your "
                "invoice SE/77 were inspected by our quality team. 40 pieces have cracks at the weld. The consignment "
                "is not accepted and is held at our stores pending replacement.\n\nRegards,\nStores and Quality, "
                "Zenith Auto Components\n")
    second = _mail(f"Priya Nair <accounts@{DOMAIN}>", intake_to, "Fwd: Quality rejection - invoice SE/77",
                   datetime.combine(t - timedelta(days=4), datetime.min.time(), IST).replace(hour=15),
                   "FYI for the MSME file.\n\n" + original)
    (out / "email" / "02-quality-rejection.eml").write_bytes(bytes(second))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "examples" / "client-demo"))
    ap.add_argument("--fill", action="store_true", help="also take everything in and run the check")
    ap.add_argument("--reset", action="store_true", help="delete the demo client first if it exists")
    ap.add_argument("--id", default="zenith-auto")
    args = ap.parse_args()
    t = store.today()
    base = store.workspaces_root()
    if (base / args.id).exists():
        if not args.reset:
            raise SystemExit(f"client {args.id!r} exists; pass --reset to make it again")
        shutil.rmtree(base / args.id)
    ws = store.create(COMPANY["name"], client_id=args.id, gstin=COMPANY["gstin"],
                      intake={"allowed_senders": [f"@{DOMAIN}"]},
                      alerts={"recipients": [f"accounts@{DOMAIN}", f"cfo@{DOMAIN}"]},
                      tally={"enabled": True, "url": "http://127.0.0.1:9000", "company": COMPANY["name"]})
    to = store.intake_address(ws.id) or f"closedesk+{ws.id}@example.com"
    out = Path(args.out)
    make_files(out, t, to)
    print(f"client {ws.id} at {ws.root}\nfiles in {out}")
    if args.fill:
        from harness.workspace import check, intake
        for name in ("ledgers.xml", "daybook.xml"):          # as a client would upload two Tally exports
            rec = intake.ingest_file(ws, name, (out / "tally" / name).read_bytes())
            print(f"tally {name}:", rec["status"], rec.get("rows"), rec.get("attention"))
        for f in sorted((out / "email").glob("*.eml")):
            rec = intake.ingest_email(ws, f.read_bytes())
            print(f.name, rec["status"], len(rec.get("added", [])), "item(s)", rec.get("attention", [])[:2])
        st = check.run_check(ws)
        print("check:", st["headline"])


if __name__ == "__main__":
    main()
