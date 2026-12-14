"""Year-round client workspaces: intake by email and upload, the read-only Tally connection, the daily check, alert
and weekly emails, mailbox routing, the REST routes and the year-end snapshot."""

from __future__ import annotations

import email
import email.policy
import threading
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

import pytest
import yaml
from starlette.testclient import TestClient

from domains.msme_43bh.generator import client_demo
from harness.ingest.validate import validate_case
from harness.workspace import check, connectors, fake_tally, intake, mailbox, mailer, notify, store, tally
from harness.workspace.store import IST

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = ROOT / "domains/msme_43bh/domain.yaml"
G2 = ROOT / "cases/samples/G2/case"
T = date(2026, 12, 14)                       # "today" for the demo client


@pytest.fixture
def root(tmp_path, monkeypatch):
    base = tmp_path / "cases" / "workspaces"
    monkeypatch.setenv("HARNESS_WORKSPACES_DIR", str(base))
    monkeypatch.setenv("INTAKE_ADDRESS", "closedesk@example.com")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    return base


@pytest.fixture
def ws(root):
    return store.create("Acme Components Pvt Ltd", gstin="27AAACA1234A1Z5",
                        intake={"allowed_senders": ["@acme.example"]},
                        alerts={"recipients": ["cfo@acme.example"]})


def mail(sender: str, subject: str, body: str, when: datetime | None = None) -> EmailMessage:
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = sender, "closedesk+acme-components@example.com", subject
    m["Date"] = format_datetime(when or datetime(2027, 3, 10, 11, 0, tzinfo=IST))
    m["Message-ID"] = f"<{abs(hash((sender, subject, body)))}@test>"
    m.set_content(body)
    return m


@pytest.fixture
def demo(root, tmp_path):
    """The demo client with its Tally export and the three emails taken in, as of T."""
    w = store.create(client_demo.COMPANY["name"], client_id="zenith-auto", gstin=client_demo.COMPANY["gstin"],
                     intake={"allowed_senders": ["@zenith-auto.example"]},
                     alerts={"recipients": ["accounts@zenith-auto.example"]},
                     tally={"enabled": True, "company": client_demo.COMPANY["name"]})
    out = tmp_path / "demo"
    client_demo.make_files(out, T, "closedesk+zenith-auto@example.com")
    for name in ("ledgers.xml", "daybook.xml"):
        intake.ingest_file(w, name, (out / "tally" / name).read_bytes())
    for f in sorted((out / "email").glob("*.eml")):
        intake.ingest_email(w, f.read_bytes())
    return w, out


# ---- settings ----------------------------------------------------------------------------------------------------
def test_create_validates_and_names_the_intake_address(root):
    with pytest.raises(ValueError, match="GSTIN"):
        store.create("Bad Co", gstin="12345")
    with pytest.raises(ValueError, match="not an email address"):
        store.create("Bad Co", alerts={"recipients": ["nobody"]})
    w = store.create("Acme Components Pvt Ltd")
    assert w.id == "acme-components" and store.create("Acme Components Pvt Ltd").id == "acme-components-2"
    assert store.intake_address(w.id) == "closedesk+acme-components@example.com"
    cfg = yaml.safe_load((w.live / "case.yaml").read_text())
    assert cfg["mode"] == "year_round" and cfg["tax_year"]["start"].endswith("-04-01")
    assert validate_case(w.live, DOMAIN) == []          # an empty living case is a valid case


def test_year_round_mode_is_checked_during_the_year_but_a_year_end_review_is_not(tmp_path):
    case = tmp_path / "case"
    import shutil
    shutil.copytree(G2, case)
    cfg = yaml.safe_load((case / "case.yaml").read_text())
    cfg.update({"mode": "year_end_review", "as_of": "2027-02-01"})
    (case / "case.yaml").write_text(yaml.safe_dump(cfg))
    assert any("must be after" in str(p) for p in validate_case(case, DOMAIN))
    cfg["mode"] = "year_round"
    (case / "case.yaml").write_text(yaml.safe_dump(cfg))
    assert not any("must be after" in str(p) for p in validate_case(case, DOMAIN))


# ---- email intake ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("raw, expected", [
    ("Fri, 5 Mar 2027 10:12:00 +0530", date(2027, 3, 5)),
    ("Fri, Mar 5, 2027 at 10:12 AM", date(2027, 3, 5)),
    ("Friday, March 5, 2027 10:12 AM", date(2027, 3, 5)),
    ("5 March 2027 at 10:12:00 GMT+5:30", date(2027, 3, 5)),
    ("05/03/2027", date(2027, 3, 5)),
    ("2027-03-05", date(2027, 3, 5)),
    ("sometime last week", None),
])
def test_mail_dates_in_the_forms_mail_clients_write(raw, expected):
    assert intake.read_mail_date(raw) == expected


def test_an_inline_forward_keeps_the_original_sender_and_date(ws):
    body = ("FYI.\n\n---------- Forwarded message ---------\nFrom: Stores <quality@acme.example>\n"
            "Date: Fri, Mar 5, 2027 at 10:40\nSubject: Quality rejection - invoice D1\n"
            "To: Sales <sales@precision.example>\n\nThe consignment is not accepted.\n")
    rec = intake.ingest_email(ws, bytes(mail("Priya <accounts@acme.example>", "Fwd: rejection", body)))
    assert rec["status"] == "added" and len(rec["added"]) == 1
    text = (ws.live / rec["added"][0]["path"]).read_text()
    assert "Date: 2027-03-05" in text and "From: Stores <quality@acme.example>" in text
    assert "not accepted" in text and "FYI" not in text            # the forwarder's note is not evidence


def test_attachments_are_classified_by_content_and_a_cover_note_is_not_stored(ws):
    m = mail("accounts@acme.example", "documents", "Attached.")
    for f in ("UDYAM_V04.pdf", "PO_P-401.pdf", "AMD_P-401_1.pdf", "INV_D1.pdf"):
        m.add_attachment((G2 / "documents" / f).read_bytes(), maintype="application", subtype="pdf",
                         filename=f"scan {f[-6:]}")             # the sender's filename says nothing
    rec = intake.ingest_email(ws, bytes(m))
    kinds = sorted(a["path"].split("/")[1].split("_")[0] for a in rec["added"])
    assert kinds == ["AMD", "INV", "PO", "UDYAM"]
    assert not list((ws.live / "correspondence").glob("*"))
    again = intake.ingest_email(ws, bytes(m))                  # the same files again: nothing new
    assert all(a["duplicate"] for a in again["added"]) and again["status"] == "nothing_new"


def test_an_attached_email_is_evidence_with_its_own_headers_and_attachments(ws):
    inner = mail("Sales <sales@precision.example>", "Re: rectified", "We replaced the parts today.",
                 datetime(2027, 3, 15, 9, 0, tzinfo=IST))
    inner.add_attachment((G2 / "documents/UDYAM_V04.pdf").read_bytes(), maintype="application", subtype="pdf",
                         filename="cert.pdf")
    outer = mail("accounts@acme.example", "Fwd: rectified", "See attached.")
    outer.add_attachment(inner)                                 # forwarded "as attachment" (message/rfc822)
    rec = intake.ingest_email(ws, bytes(outer))
    by_kind = {a["kind"]: a for a in rec["added"]}
    assert set(by_kind) == {"email", "document"}
    assert "Date: 2027-03-15" in (ws.live / by_kind["email"]["path"]).read_text()


def test_an_unknown_sender_is_held_until_someone_accepts_it(ws):
    m = mail("someone@gmail.com", "invoice", "please pay")
    m.add_attachment((G2 / "documents/INV_E1.pdf").read_bytes(), maintype="application", subtype="pdf",
                     filename="inv.pdf")
    held = intake.ingest_email(ws, bytes(m))
    assert held["status"] == "held_sender" and not list((ws.live / "documents").glob("*"))
    taken = intake.accept_held(ws, held["id"])
    assert taken["accepts"] == held["id"] and taken["added"]
    with pytest.raises(KeyError):
        intake.accept_held(ws, held["id"])                      # never twice


def test_a_failed_sender_check_is_held_even_from_an_allowed_address(ws):
    m = mail("accounts@acme.example", "x", "y")
    m["Authentication-Results"] = "mx.example; spf=fail smtp.mailfrom=acme.example; dmarc=fail"
    assert intake.ingest_email(ws, bytes(m))["status"] == "held_sender"


def test_csv_exports_merge_by_key_with_spreadsheet_headers(ws):
    csv_text = "Supplier ID,Party Name,GSTIN,Udyam No,Is MSME,Category\nV9,Nine Works,27AABCN9999E1Z5,,y,small\n"
    rec = intake.ingest_file(ws, "suppliers.csv", csv_text.encode())
    assert rec["rows"] == {"vendor_master.csv": {"added": 1, "updated": 0, "unchanged": 0}}
    row = ws.table("vendor_master.csv")[0]
    assert (row["vendor_id"], row["msme_flag"], row["msme_category"]) == ("V9", "Y", "Small")
    rec = intake.ingest_file(ws, "suppliers.csv", csv_text.replace("small", "micro").encode())
    assert rec["rows"]["vendor_master.csv"]["updated"] == 1
    bad = intake.ingest_file(ws, "random.csv", b"a,b\n1,2\n")
    assert bad["status"] == "needs_attention" and "match none" in bad["attention"][0]


def test_images_and_unknown_files_are_explained_not_silently_dropped(ws):
    rec = intake.ingest_file(ws, "photo.jpg", b"\xff\xd8\xff")
    assert rec["status"] == "needs_attention" and "image" in rec["attention"][0]


# ---- Tally -------------------------------------------------------------------------------------------------------
def test_the_tally_client_refuses_anything_but_an_export():
    c = tally.TallyClient("http://127.0.0.1:1")
    with pytest.raises(tally.TallyError, match="only read-only Export"):
        c.post("<ENVELOPE><HEADER><TALLYREQUEST>Import</TALLYREQUEST></HEADER></ENVELOPE>")
    with pytest.raises(tally.TallyError, match="only read-only Export"):
        c.post("<ENVELOPE><HEADER><TALLYREQUEST>Export</TALLYREQUEST><TALLYREQUEST>Import</TALLYREQUEST></HEADER>"
               "</ENVELOPE>")


def test_tally_vouchers_map_to_taxable_invoices_and_payments(root, tmp_path):
    ledgers, vouchers = client_demo._books(T)
    w = store.create("Zenith", gstin="27AAACZ1234B1Z5")
    for xml in (fake_tally.ledgers_xml(ledgers), fake_tally.daybook_xml(vouchers)):
        intake.ingest_file(w, "export.xml", xml.encode())
    rows = {r["doc_no"]: r for r in w.table("ledger.csv")}
    assert rows["PBW/2211"]["amount"] == "420000"               # taxable value: GST left out
    assert rows["PBW/2211"]["po_no"] == "ZA-PO-1031"
    pay = next(r for r in rows.values() if r["type"] == "PAYMENT")
    assert (pay["reference"], pay["amount"]) == ("NFS-0871", "85000")   # gross payment, taxable share
    vendors = {r["vendor_name"]: r for r in w.table("vendor_master.csv")}
    assert vendors["Precision Bearings Works"]["udyam_number"] == "UDYAM-MH-26-0040004"
    assert vendors["Bharat Freight Lines Ltd"]["msme_flag"] == ""
    grn = {g["invoice_no"]: g for g in w.table("grn.csv")}
    assert grn["PBW/2211"]["received_on"] == (T - timedelta(days=40)).isoformat()
    # The Day Book alone again must not blank the MSME details the ledger export brought in
    intake.ingest_file(w, "daybook.xml", fake_tally.daybook_xml(vouchers).encode())
    assert {r["vendor_name"]: r for r in w.table("vendor_master.csv")}["Precision Bearings Works"]["udyam_number"]
    # A real goods receipt replaces the one derived from the voucher date
    intake.ingest_file(w, "grn.csv", f"grn_no,invoice_no,received_on\nG-1,PBW/2211,{T - timedelta(days=38)}\n".encode())
    grn = [g for g in w.table("grn.csv") if g["invoice_no"] == "PBW/2211"]
    assert [g["grn_no"] for g in grn] == ["G-1"]


def test_a_live_sync_reads_tally_over_http_with_export_requests_only(demo, tmp_path):
    w, out = demo
    server = fake_tally.serve(out / "tally", port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        w.save_settings({"tally": {"url": f"http://127.0.0.1:{server.server_address[1]}"}})
        rec = connectors.tally_sync(w)
        assert rec["status"] in ("added", "nothing_new"), rec
        handler = server.RequestHandlerClass
        assert handler.requests and all("<TALLYREQUEST>Export</TALLYREQUEST>" in r for r in handler.requests)
        assert w.settings["tally"]["last_sync"]
    finally:
        server.shutdown()
    w.save_settings({"tally": {"url": "http://127.0.0.1:1"}})
    failed = connectors.tally_sync(w)
    assert failed["status"] == "failed" and "could not reach Tally" in failed["attention"][0]


# ---- the daily check ---------------------------------------------------------------------------------------------
def test_the_check_reports_what_is_due_late_missing_and_provisional(demo):
    w, _ = demo
    st = check.run_check(w, T)
    kinds = {(i["kind"], i.get("invoice_no") or ",".join(i.get("invoices", []))) for i in st["items"]}
    assert ("overdue", "NFS-0912") in kinds
    assert ("due_soon", "PBW/2211") in kinds and ("due_soon", "SE/77") in kinds
    assert ("needs_evidence", "OC-5521") in kinds and ("needs_evidence", "BFL-22-118") in kinds
    assert ("review_email", "SE/77") in kinds
    pbw = next(i for i in st["items"] if i.get("invoice_no") == "PBW/2211")
    assert pbw["credit_days"] == 45 and pbw["due_date"] == (T + timedelta(days=5)).isoformat()   # the signed PO
    se = next(i for i in st["items"] if i.get("invoice_no") == "SE/77" and i["kind"] == "due_soon")
    assert se["provisional"] is True
    bharat = next(i for i in st["items"] if i.get("vendor") == "Bharat Freight Lines Ltd")
    assert bharat["can_mark_not_msme"] is True
    h = st["headline"]
    assert h["overdue_amount"] == 92000 and h["due_soon_amount"] == 570000 and h["interest_accrued"] > 0
    assert not any(i.get("invoice_no") == "KST/1904" for i in st["items"])   # a trader: outside the rule


def test_marking_a_supplier_not_msme_clears_its_hold_and_survives_a_sync(demo):
    w, out = demo
    vid = next(r["vendor_id"] for r in w.table("vendor_master.csv") if r["vendor_name"].startswith("Bharat"))
    w.set_override("vendor_master.csv", vid, "msme_flag", "N", "confirmed by phone")
    st = check.run_check(w, T)
    assert not any(i.get("vendor_id") == vid for i in st["items"])
    intake.ingest_file(w, "ledgers.xml", (out / "tally" / "ledgers.xml").read_bytes())
    assert next(r for r in w.table("vendor_master.csv") if r["vendor_id"] == vid)["msme_flag"] == "N"
    with pytest.raises(ValueError):
        w.set_override("vendor_master.csv", vid, "msme_flag", "maybe", "")


def test_after_the_year_ends_last_years_unpaid_invoices_still_show(demo):
    w, _ = demo
    st = check.run_check(w, date(2027, 4, 20))
    old = [i for i in st["items"] if i["kind"] == "overdue" and i.get("year") == "FY 2026-27"]
    assert old and "Not deductible for FY 2026-27" in old[0]["action"]
    assert st["tax_year"]["label"] == "FY 2027-28"


# ---- emails out ----------------------------------------------------------------------------------------------------
def test_alerts_are_sent_once_and_the_weekly_summary_on_its_day(demo):
    w, _ = demo
    st = check.run_check(w, T)
    monday_10 = datetime(2026, 12, 14, 10, 0, tzinfo=IST)           # T is a Monday
    assert monday_10.weekday() == 0
    sent = notify.run_notifications(w, st, at=monday_10)
    kinds = [s["kind"] for s in sent]
    assert kinds == ["alert", "weekly"]
    assert all(not s["sent"] and "outbox" in s["note"] for s in sent)     # no SMTP configured: kept in the outbox
    assert notify.run_notifications(w, st, at=monday_10 + timedelta(hours=2)) == []   # nothing new, already sent
    msg = email.message_from_bytes((w.root / "outbox" / f"{sent[0]['name']}.eml").read_bytes(),
                                   policy=email.policy.default)
    text = msg.get_body(("plain",)).get_content()
    assert "NFS-0912" in text and "₹92,000" in text and msg["To"] == "accounts@zenith-auto.example"
    early = notify.run_notifications(w, st, at=datetime(2026, 12, 15, 7, 0, tzinfo=IST))
    assert early == []                                               # before the client's hour


def test_no_recipients_means_nothing_is_sent(ws):
    st = check.run_check(ws, date(2027, 3, 20))
    assert "no alert recipients" in notify.run_notifications(
        store.create("Other Co"), st, force="weekly")[0]["skipped"]


def test_smtp_is_used_when_configured(demo, monkeypatch):
    w, _ = demo
    w.save_settings({"alerts": {"recipients": ["accounts@zenith-auto.in"]}})
    sent = []
    monkeypatch.setenv("SMTP_HOST", "smtp.example")
    monkeypatch.setattr(mailer, "_send_smtp", lambda m: sent.append(m["Subject"]))
    rec = notify.run_notifications(w, check.run_check(w, T), force="weekly")[0]
    assert rec["sent"] is True and sent


def test_amounts_are_written_the_indian_way():
    assert notify.inr(92000) == "₹92,000" and notify.inr(12345678) == "₹1,23,45,678" and notify.inr(500) == "₹500"


# ---- the intake mailbox ------------------------------------------------------------------------------------------
def test_mail_is_routed_by_the_plus_tag_and_never_taken_twice(ws):
    raw = bytes(mail("accounts@acme.example", "Fwd: x", "Body long enough to keep. " * 20))
    assert mailbox.client_of(raw) == "acme-components"
    first = mailbox.take_in(raw, ws.root.parent)
    assert first["routed"] and first["status"] == "added"
    assert mailbox.take_in(raw, ws.root.parent)["duplicate"] is True
    other = raw.replace(b"closedesk+acme-components@", b"closedesk+nobody@")
    assert mailbox.take_in(other, ws.root.parent) == {"routed": False, "reason": "no client 'nobody'"}


# ---- the REST routes and the year-end snapshot -----------------------------------------------------------------
def test_the_client_routes_end_to_end(root):
    from harness.mcp.server import build_server
    srv = build_server(DOMAIN, root.parent)
    with TestClient(srv.streamable_http_app()) as http:
        r = http.post("/api/clients", json={"name": "Acme Components Pvt Ltd", "gstin": "27AAACA1234A1Z5",
                                            "allowed_senders": ["@acme.example"], "recipients": ["cfo@acme.example"]})
        assert r.status_code == 200, r.text
        cid = r.json()["id"]
        assert r.json()["intake_address"] == f"closedesk+{cid}@example.com"
        files = [("file", (f, (G2 / f).read_bytes(), "text/csv")) for f in ("vendor_master.csv", "ledger.csv",
                                                                           "grn.csv")]
        files += [("file", ("cert.pdf", (G2 / "documents/UDYAM_V05.pdf").read_bytes(), "application/pdf"))]
        up = http.post(f"/api/clients/{cid}/upload", files=files)
        assert up.status_code == 200, up.text
        assert len(up.json()["ingests"]) == 4 and up.json()["status"]["invoices"] == 4
        detail = http.get(f"/api/clients/{cid}").json()
        assert detail["documents"] and detail["ingests"][0]["source"] == "upload"
        doc = detail["documents"][0]["path"]
        assert http.get(f"/api/clients/{cid}/doc", params={"path": doc}).status_code == 200
        assert http.get(f"/api/clients/{cid}/doc", params={"path": "../workspace.yaml"}).status_code == 404
        assert http.patch(f"/api/clients/{cid}", json={"alerts": {"lead_days": 99}}).status_code == 400
        assert http.patch(f"/api/clients/{cid}", json={"alerts": {"lead_days": 10}}).json()["settings"]["alerts"][
            "lead_days"] == 10
        sent = http.post(f"/api/clients/{cid}/notify", json={"kind": "weekly"}).json()["sent"]
        mail_view = http.get(f"/api/clients/{cid}/outbox/{sent[0]['name']}").json()
        assert "Acme Components" in mail_view["subject"] and mail_view["html"]
        rv = http.post(f"/api/clients/{cid}/review", json={"tax_year_end": "2027-03-31"})
        if store.today() <= date(2027, 3, 31):
            assert rv.status_code == 400 and "after the tax year ends" in rv.json()["error"]
            rv = http.post(f"/api/clients/{cid}/review", json={"tax_year_end": "2026-03-31"})
        assert rv.status_code == 200, rv.text
        case = rv.json()["case"]
        assert http.get("/api/active-case").json()["case"] == case
        cfg = yaml.safe_load((root.parent / case / "case.yaml").read_text())
        assert cfg["mode"] == "year_end_review"
        assert any(c["case"] == case and c["kind"] == "workspaces" for c in http.get("/api/cases").json())
        assert http.get("/api/clients/nope").status_code == 404
        assert http.get(f"/api/clients/{cid}/outbox/..%2Fworkspace").status_code == 404


def test_the_inbound_email_link_takes_raw_email_by_sender_and_refuses_a_wrong_token(root, monkeypatch):
    from harness.mcp.server import build_server
    monkeypatch.setenv("INTAKE_WEBHOOK_TOKEN", "s3cret-link")
    monkeypatch.setenv("INTAKE_ADDRESS", "abc123@cloudmailin.net")
    w = store.create("Acme Components Pvt Ltd", intake={"allowed_senders": ["@acme.example"]})
    m = mail("Priya <accounts@acme.example>", "Fwd: certificate", "See attached.")
    m.replace_header("To", "abc123@cloudmailin.net")              # one address for every client: no +tag
    m.add_attachment((G2 / "documents/UDYAM_V04.pdf").read_bytes(), maintype="application", subtype="pdf",
                     filename="cert.pdf")
    srv = build_server(DOMAIN, root.parent)
    with TestClient(srv.streamable_http_app()) as http:
        assert http.post("/api/intake/email/wrong", content=bytes(m)).status_code == 403
        r = http.post("/api/intake/email/s3cret-link", files={"message": ("message.eml", bytes(m), "message/rfc822")},
                      data={"envelope[from]": "accounts@acme.example"})
        assert r.status_code == 200 and r.json()["client"] == w.id and r.json()["status"] == "added", r.text
        assert any(p.name.startswith("UDYAM_") for p in (w.live / "documents").iterdir())
        again = http.post("/api/intake/email/s3cret-link", content=bytes(m), headers={"content-type": "message/rfc822"})
        assert again.json()["duplicate"] is True
        stranger = bytes(mail("x@elsewhere.example", "hi", "hello"))
        assert http.post("/api/intake/email/s3cret-link", content=stranger).json()["routed"] is False
    assert w.status() is not None


def test_test_addresses_are_never_handed_to_a_mail_server(demo, monkeypatch):
    w, _ = demo
    monkeypatch.setenv("SMTP_HOST", "smtp.example")
    monkeypatch.setattr(mailer, "_send_smtp", lambda m: pytest.fail("a .example address reached the mail server"))
    rec = notify.run_notifications(w, check.run_check(w, T), force="weekly")[0]
    assert rec["sent"] is False and "test address" in rec["note"]


def test_the_year_round_loop_can_run_inside_the_harness_process(demo, monkeypatch):
    from harness.workspace import daemon
    rounds, stop = [], threading.Event()

    def one_round():
        rounds.append(1)
        if len(rounds) == 3:
            stop.set()
        return [{"client": "x", "checked": True}]
    monkeypatch.setattr(daemon, "one_round", one_round)
    t = daemon.start_in_background(0, stop=stop, delay=0)
    t.join(timeout=5)
    assert len(rounds) == 3 and t.daemon and not t.is_alive()
