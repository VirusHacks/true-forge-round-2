"""Tests for day-to-day invoice operations, Vision OCR scan pre-fill, 12-month FY tracker,
escalation notifications (with local fallback), Resend/webhook SSRF checks, and REST endpoints."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from domains.msme_43bh.generator import client_demo
from harness.ingest import ocr
from harness.mcp.server import build_server
from harness.workspace import check, intake, mailer, ops, store
from harness.workspace.store import IST

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = ROOT / "domains" / "msme_43bh" / "domain.yaml"
T = date(2026, 12, 14)


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    base = tmp_path / "cases" / "workspaces"
    monkeypatch.setenv("HARNESS_WORKSPACES_DIR", str(base))
    monkeypatch.setenv("HARNESS_OCR_CACHE_DIR", str(tmp_path / "ocr_cache"))
    monkeypatch.setenv("HARNESS_OCR", "cache_only")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    return base


@pytest.fixture
def demo_ws(env: Path, tmp_path: Path) -> store.Workspace:
    ws = store.create(
        client_demo.COMPANY["name"],
        client_id="zenith-ops",
        gstin=client_demo.COMPANY["gstin"],
        intake={"allowed_senders": ["@zenith-auto.example"]},
        alerts={"recipients": ["accounts@zenith-auto.example"]},
    )
    out = tmp_path / "demo_files"
    client_demo.make_files(out, T, "closedesk+zenith-ops@example.com")
    for name in ("ledgers.xml", "daybook.xml"):
        intake.ingest_file(ws, name, (out / "tally" / name).read_bytes())
    for f in sorted((out / "email").glob("*.eml")):
        intake.ingest_email(ws, f.read_bytes())
    check.run_check(ws, on=T)
    return ws


def test_mark_invoice_paid_updates_ledger_and_resolves_alert(demo_ws: store.Workspace) -> None:
    st_before = demo_ws.status()
    assert st_before is not None
    overdue_items = [i for i in st_before["items"] if i["kind"] == "overdue"]
    assert overdue_items, "expected at least one overdue invoice in demo client"
    target = overdue_items[0]
    inv_no = target["invoice_no"]
    before_overdue = st_before["headline"]["overdue_amount"]

    feed_before = ops.list_notifications([demo_ws])
    assert any(n["invoice_no"] == inv_no and n["kind"] == "overdue" for n in feed_before["items"])

    res = ops.mark_invoice_paid(
        demo_ws,
        invoice_no=inv_no,
        vendor_id=target["vendor_id"],
        paid_date=T.isoformat(),
        amount=target["unpaid"],
        reference_utr="NEFT202612140099",
    )
    assert res["invoice_no"] == inv_no
    assert res["status"]["headline"]["overdue_amount"] < before_overdue
    # Overdue notification for that paid invoice is auto-resolved
    feed_after = ops.list_notifications([demo_ws])
    assert not any(n["invoice_no"] == inv_no and n["kind"] == "overdue" for n in feed_after["items"])


def test_add_manual_invoice_creates_vendor_ledger_and_grn(env: Path) -> None:
    ws = store.create("Bright Forge Pvt Ltd")
    out = ops.add_manual_invoice(ws, {
        "vendor_name": "Kaveri Fasteners",
        "gstin": "27AAACK1234A1Z5",
        "udyam_number": "UDYAM-MH-18-0044321",
        "msme_flag": "Y",
        "invoice_no": "KF-2026-101",
        "invoice_date": "2026-10-01",
        "received_on": "2026-10-02",
        "amount": 125000,
        "po_no": "PO-99",
        "expense_type": "REVENUE",
    })
    assert out["invoice_no"] == "KF-2026-101"
    assert any(r["doc_no"] == "KF-2026-101" for r in ws.table("ledger.csv"))
    assert any(r["invoice_no"] == "KF-2026-101" for r in ws.table("grn.csv"))
    assert any(v["vendor_name"] == "Kaveri Fasteners" for v in ws.table("vendor_master.csv"))

    with pytest.raises(ValueError, match="GSTIN"):
        ops.add_manual_invoice(ws, {
            "vendor_name": "Bad GST Co",
            "gstin": "INVALID",
            "invoice_no": "BAD-1",
            "invoice_date": "2026-11-01",
            "amount": 5000,
        })


def test_scan_invoice_document_with_cached_vision_ocr(env: Path, tmp_path: Path) -> None:
    ws = store.create("Scan Test Industries")
    ops.add_manual_invoice(ws, {
        "vendor_name": "Apex Tooling Works",
        "gstin": "29AAACA9988B1Z2",
        "udyam_number": "UDYAM-KA-05-0011223",
        "msme_flag": "Y",
        "invoice_no": "ATW-001",
        "invoice_date": "2026-09-01",
        "amount": 40000,
    })

    img_path = tmp_path / "bill_photo.png"
    img_bytes = b"\x89PNG\r\n\x1a\nfake-scanned-invoice-bytes"
    img_path.write_bytes(img_bytes)
    ocr.seed_cache(
        img_path,
        pages=[(
            "APEX TOOLING WORKS\n"
            "GSTIN: 29AAACA9988B1Z2\n"
            "UDYAM-KA-05-0011223\n"
            "TAX INVOICE\n"
            "Invoice No: ATW-2026-088\n"
            "Invoice Date: 12 Nov 2026\n"
            "PO No: PO-2026-44\n"
            "Taxable Value: ₹ 2,45,000.00\n"
            "Grand Total: ₹ 2,89,100.00\n"
        )],
        model="google-gemini/gemini-3-5-flash",
        session_id="ses_ocr_scan_test",
    )

    scanned = ops.scan_invoice_document(ws, "bill_photo.png", img_bytes)
    assert scanned["ocr_used"] is True
    assert scanned["ocr_meta"]["session_id"] == "ses_ocr_scan_test"
    ex = scanned["extracted"]
    assert ex["vendor_name"] == "Apex Tooling Works"
    assert ex["vendor_id"] != ""
    assert ex["invoice_no"] == "ATW-2026-088"
    assert ex["invoice_date"] == "2026-11-12"
    assert ex["amount"] == 245000
    assert ex["po_no"] == "PO-2026-44"


def test_monthly_summary_returns_12_months_and_msme1_halves(demo_ws: store.Workspace) -> None:
    m = ops.monthly_summary(demo_ws, on=T)
    assert m["tax_year"]["label"] == "FY 2026-27"
    assert len(m["months"]) == 12
    assert m["months"][0]["label"] == "Apr"
    assert m["months"][-1]["label"] == "Mar"
    assert m["msme1"]["h1"]["due_date"] == "2026-10-31"
    assert m["msme1"]["h2"]["due_date"] == "2027-04-30"
    assert sum(b["invoices"] for b in m["months"]) > 0
    assert len(m["vendors"]) > 0


def test_notifications_escalation_ack_snooze_and_msme1_window(demo_ws: store.Workspace) -> None:
    # Trigger MSME-1 window in late October
    oct_day = date(2026, 10, 22)
    st = check.run_check(demo_ws, on=oct_day)
    alerts = ops.sync_notifications(demo_ws, st, on=oct_day)
    assert any(a["kind"] == "msme1_window" for a in alerts)

    feed = ops.list_notifications([demo_ws])
    assert feed["storage"] == "local"
    assert feed["unread"] >= 1
    first = feed["items"][0]

    # Acknowledge
    acked = ops.act_notification(demo_ws, first["id"], "ack")
    assert acked["status"] == "acked"

    # Snooze then expire snooze to verify wakeup
    snoozed = ops.act_notification(demo_ws, first["id"], "snooze", snooze_days=2)
    assert snoozed["status"] == "snoozed"
    assert snoozed["snooze_until"] is not None

    # Force snooze_until into the past and confirm list_notifications wakes it back to unread
    raw = ops._load_local(demo_ws)
    raw[first["id"]]["snooze_until"] = (datetime.now(IST) - timedelta(hours=1)).isoformat()
    ops._save_local(demo_ws, raw)
    woke = ops.list_notifications([demo_ws])
    refreshed = next(x for x in woke["items"] if x["id"] == first["id"])
    assert refreshed["status"] == "unread"


def test_webhook_ssrf_blocking_and_resend_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    assert mailer.validate_webhook_url("https://hooks.slack.com/services/T000/B000/XXX").startswith("https://")
    for bad in (
        "http://hooks.slack.com/services/insecure",
        "https://127.0.0.1:8790/hook",
        "https://localhost/hook",
        "https://169.254.169.254/latest/meta-data",
        "https://10.0.0.5/internal",
        "https://trueforge:8790/api",
        "https://[::ffff:127.0.0.1]/hook",
    ):
        with pytest.raises(ValueError):
            mailer.validate_webhook_url(bad)

    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    assert mailer.mail_provider() is None
    monkeypatch.setenv("RESEND_API_KEY", "re_test_123")
    assert mailer.mail_provider() == "resend"
    assert mailer.smtp_configured() is True


def test_rest_ops_and_notifications_routes(demo_ws: store.Workspace, tmp_path: Path) -> None:
    server = build_server(DOMAIN, tmp_path / "cases")
    client = TestClient(server.streamable_http_app())

    r_notif = client.get("/api/notifications")
    assert r_notif.status_code == 200
    data = r_notif.json()
    assert data["unread"] > 0
    nid = data["items"][0]["id"]

    r_ack = client.post(f"/api/notifications/{demo_ws.id}/{nid}", json={"action": "ack"})
    assert r_ack.status_code == 200
    assert r_ack.json()["status"] == "acked"

    r_month = client.get(f"/api/clients/{demo_ws.id}/monthly")
    assert r_month.status_code == 200
    assert len(r_month.json()["months"]) == 12

    r_add = client.post(
        f"/api/clients/{demo_ws.id}/invoices/add",
        json={
            "vendor_name": "Narmada Springs",
            "msme_flag": "Y",
            "invoice_no": "NS-2026-77",
            "invoice_date": "2026-12-01",
            "received_on": "2026-12-01",
            "amount": 88000,
        },
    )
    assert r_add.status_code == 200
    assert r_add.json()["invoice_no"] == "NS-2026-77"

    r_pay = client.post(
        f"/api/clients/{demo_ws.id}/invoices/mark-paid",
        json={"invoice_no": "NS-2026-77", "paid_date": "2026-12-10", "amount": 88000, "reference_utr": "UTR9988"},
    )
    assert r_pay.status_code == 200
    assert r_pay.json()["amount"] == 88000
