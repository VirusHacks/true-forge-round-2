"use client";

import {
  Camera,
  CheckCircle2,
  Copy,
  FilePlus2,
  RefreshCw,
  ScanLine,
  Settings as SettingsIcon,
  Webhook,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { GuideButton, HelpTip } from "@/components/Guide";
import { Card, Kpi, Loading, PageHeader, short } from "@/components/ui";
import { day, inr } from "@/lib/api";
import {
  clients,
  type Cite,
  type Client,
  type HalfSummary,
  type Ingest,
  type Item,
  type MonthlySummary,
  type ScanResult,
  type Settings,
} from "@/lib/clients";

const SOURCE: Record<Ingest["source"], string> = { email: "Email", upload: "Upload", tally: "Tally", app: "In the app" };
const STATE: Record<Ingest["status"], [string, string]> = {
  added: ["Added", "ok"],
  needs_attention: ["Needs a look", "warn"],
  held_sender: ["Held: sender not on the list", "warn"],
  nothing_new: ["Nothing new", "quiet"],
  failed: ["Failed", "bad"],
  rejected: ["Refused", "bad"],
  accepted: ["Accepted", "ok"],
};
const TABLE: Record<string, string> = {
  "ledger.csv": "ledger rows",
  "grn.csv": "goods receipts",
  "vendor_master.csv": "suppliers",
};
const WEEKDAYS: [string, string][] = [
  ["mon", "Monday"],
  ["tue", "Tuesday"],
  ["wed", "Wednesday"],
  ["thu", "Thursday"],
  ["fri", "Friday"],
  ["sat", "Saturday"],
  ["sun", "Sunday"],
];

function when(days?: number) {
  if (days == null) return "";
  if (days < 0) return `${-days} day${days === -1 ? "" : "s"} late`;
  if (days === 0) return "today";
  return `in ${days} day${days === 1 ? "" : "s"}`;
}

function vendorRequestEmail(company: string, item: Item) {
  const invs = (item.invoices ?? (item.invoice_no ? [item.invoice_no] : [])).join(", ");
  return `Subject: Document requested for MSME payment compliance — ${company}

Dear ${item.vendor} Accounts Team,

To ensure timely processing and compliance under MSMED Act s.15 and Income-tax Act s.37(2)(g), please share the following for invoice(s) ${invs}:

- ${item.action}

Please reply with the PDF or clear photo attached so we can release payment without delay.

Warm regards,
Accounts Team, ${company}`;
}

function DocViewer({ id, cite, close }: { id: string; cite: Cite; close: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close]);
  const url = clients.docUrl(id, cite.doc_id);
  const isImage = /\.(png|jpe?g|webp)$/i.test(cite.doc_id);
  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-label={cite.doc_id} onClick={close}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <header>
          <span><strong>{cite.doc_id}</strong>{cite.row ? `, row ${cite.row}` : ""}</span>
          <button className="btn sm" onClick={close} autoFocus>Close</button>
        </header>
        {isImage ? (
          <div style={{ flex: 1, overflow: "auto", background: "#f8fafc", display: "grid", placeItems: "center", padding: 16 }}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={url} alt={cite.doc_id} style={{ maxWidth: "100%", maxHeight: "100%", borderRadius: 8, boxShadow: "var(--shadow)" }} />
          </div>
        ) : (
          <iframe src={url} title={cite.doc_id} />
        )}
      </div>
    </div>
  );
}

function MailViewer({ id, name, close }: { id: string; name: string; close: () => void }) {
  const [mail, setMail] = useState<{ subject: string; to: string; date: string; html: string; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { clients.mail(id, name).then(setMail).catch((e) => setError((e as Error).message)); }, [id, name]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close]);
  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-label="Email" onClick={close}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <header>
          <span><strong>{mail?.subject ?? "Email"}</strong>{mail ? ` · to ${mail.to}` : ""}</span>
          <button className="btn sm" onClick={close} autoFocus>Close</button>
        </header>
        {error ? <p className="error" style={{ padding: 16 }}>{error}</p> : mail && (
          <iframe sandbox="" srcDoc={mail.html || `<pre style="white-space:pre-wrap;font:14px system-ui">${mail.text
            .replace(/&/g, "&amp;").replace(/</g, "&lt;")}</pre>`} title="Email" />
        )}
      </div>
    </div>
  );
}

function AddInvoiceModal({
  id,
  today,
  vendors,
  onSaved,
  close,
}: {
  id: string;
  today: string;
  vendors: MonthlySummary["vendors"];
  onSaved: () => Promise<void>;
  close: () => void;
}) {
  const [mode, setMode] = useState<"scan" | "manual">("scan");
  const [scanning, setScanning] = useState(false);
  const [saving, setSaving] = useState(false);
  const [scanFile, setScanFile] = useState<File | null>(null);
  const [saveDoc, setSaveDoc] = useState(true);
  const [scanMeta, setScanMeta] = useState<ScanResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const scanInput = useRef<HTMLInputElement>(null);

  const [form, setForm] = useState({
    vendor_id: "",
    vendor_name: "",
    gstin: "",
    udyam_number: "",
    msme_flag: "Y",
    invoice_no: "",
    invoice_date: today,
    received_on: today,
    amount: "",
    po_no: "",
    expense_type: "REVENUE",
  });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close]);

  async function handleScan(file: File) {
    setScanning(true);
    setErr(null);
    setScanFile(file);
    try {
      const res = await clients.scanInvoice(id, file);
      setScanMeta(res);
      setForm((prev) => ({
        ...prev,
        vendor_id: res.extracted.vendor_id || "",
        vendor_name: res.extracted.vendor_name || prev.vendor_name,
        gstin: res.extracted.gstin || prev.gstin,
        udyam_number: res.extracted.udyam_number || prev.udyam_number,
        msme_flag: res.extracted.msme_flag || prev.msme_flag,
        invoice_no: res.extracted.invoice_no || prev.invoice_no,
        invoice_date: res.extracted.invoice_date || prev.invoice_date,
        received_on: res.extracted.received_on || res.extracted.invoice_date || prev.received_on,
        amount: res.extracted.amount ? String(res.extracted.amount) : prev.amount,
        po_no: res.extracted.po_no || prev.po_no,
        expense_type: res.extracted.expense_type || "REVENUE",
      }));
      toast.success(
        res.ocr_used
          ? "Bill scanned with TrueForge Vision OCR — check the pre-filled fields below"
          : "Bill read — check the pre-filled fields below",
      );
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setScanning(false);
    }
  }

  function pickVendor(vid: string) {
    const found = vendors.find((v) => v.vendor_id === vid);
    if (!found) {
      setForm((f) => ({ ...f, vendor_id: "" }));
      return;
    }
    setForm((f) => ({
      ...f,
      vendor_id: found.vendor_id,
      vendor_name: found.vendor_name,
      gstin: found.gstin || "",
      udyam_number: found.udyam_number || "",
      msme_flag: found.msme_flag || "",
    }));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setErr(null);
    try {
      if (scanFile && saveDoc) {
        await clients.upload(id, [scanFile]).catch(() => {});
      }
      await clients.addInvoice(id, {
        ...form,
        amount: Number(form.amount),
      });
      await onSaved();
      window.dispatchEvent(new Event("cd:notifications-refresh"));
      toast.success(`Invoice ${form.invoice_no} saved — deadlines & alerts recalculated`);
      close();
    } catch (e) {
      setErr((e as Error).message);
      setSaving(false);
    }
  }

  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-label="Add or scan invoice" onClick={close}>
      <div className="modal auto" style={{ width: "min(680px, 95vw)" }} onClick={(e) => e.stopPropagation()}>
        <form className="sheet-form" onSubmit={submit}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h2 className="row" style={{ gap: 6 }}>
              Add or scan a bill <HelpTip glossary="ocr" />
            </h2>
            <div className="scan-tabs" role="tablist">
              <button type="button" className={mode === "scan" ? "active" : ""} onClick={() => setMode("scan")}>
                <ScanLine size={14} /> Scan PDF / Photo
              </button>
              <button type="button" className={mode === "manual" ? "active" : ""} onClick={() => setMode("manual")}>
                <FilePlus2 size={14} /> Manual entry
              </button>
            </div>
          </div>

          {mode === "scan" && (
            <div className="stack" style={{ gap: 10 }}>
              <div
                className="drop"
                role="button"
                tabIndex={0}
                onClick={() => scanInput.current?.click()}
                onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && scanInput.current?.click()}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  const f = e.dataTransfer.files[0];
                  if (f) handleScan(f);
                }}
              >
                {scanning ? (
                  <><span className="spinner" /> Reading bill via TrueForge Vision OCR…</>
                ) : (
                  <>
                    <Camera size={20} style={{ marginBottom: 4, color: "var(--brand)" }} />
                    <br />
                    <b>{scanFile ? `Scanned: ${scanFile.name} (click to scan another)` : "Drop a bill photo or PDF, or click to upload"}</b>
                    <br />
                    <small>Accepts .pdf, .png, .jpg, .webp — auto-fills supplier, invoice number, date &amp; taxable amount for your review</small>
                  </>
                )}
                <input
                  ref={scanInput}
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg,.webp"
                  hidden
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) handleScan(f);
                    e.target.value = "";
                  }}
                />
              </div>

              {scanMeta && (
                <div className={`alert ${scanMeta.warnings.length ? "hold" : "ok"}`} style={{ fontSize: "0.82rem" }}>
                  <div>
                    <b>
                      {scanMeta.ocr_used
                        ? `TrueForge Vision OCR (${scanMeta.ocr_meta?.model ?? "msme-ocr"})`
                        : "PDF text extracted"}
                    </b>
                    {scanMeta.warnings.length > 0 && (
                      <ul style={{ margin: "4px 0 0", paddingLeft: 16 }}>
                        {scanMeta.warnings.map((w, i) => <li key={i}>{w}</li>)}
                      </ul>
                    )}
                  </div>
                </div>
              )}

              {scanFile && (
                <label className="check">
                  <input type="checkbox" checked={saveDoc} onChange={(e) => setSaveDoc(e.target.checked)} />
                  Also attach <b>{scanFile.name}</b> to this client&apos;s permanent document archive
                </label>
              )}
            </div>
          )}

          <fieldset>
            <legend>Supplier</legend>
            {vendors.length > 0 && (
              <label>
                Existing supplier <small>pick one or leave blank to add a new supplier below</small>
                <select value={form.vendor_id} onChange={(e) => pickVendor(e.target.value)}>
                  <option value="">+ New supplier (enter name below)</option>
                  {vendors.map((v) => (
                    <option key={v.vendor_id} value={v.vendor_id}>
                      {v.vendor_name} {v.msme_flag === "Y" ? "(MSME)" : v.msme_flag === "N" ? "(Not MSME)" : ""}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <div className="grid2" style={{ gap: 10 }}>
              <label>
                Supplier name
                <input
                  required
                  value={form.vendor_name}
                  onChange={(e) => setForm({ ...form, vendor_name: e.target.value })}
                  placeholder="Precision Gears Pvt Ltd"
                />
              </label>
              <label>
                MSME status
                <select value={form.msme_flag} onChange={(e) => setForm({ ...form, msme_flag: e.target.value })}>
                  <option value="Y">Micro / Small (MSME)</option>
                  <option value="">Unknown (ask for Udyam)</option>
                  <option value="N">Not MSME (Medium / Large / Trader)</option>
                </select>
              </label>
            </div>
            <div className="grid2" style={{ gap: 10 }}>
              <label>
                GSTIN <small>optional</small>
                <input maxLength={15} value={form.gstin} onChange={(e) => setForm({ ...form, gstin: e.target.value.toUpperCase() })} placeholder="27AAACP1234A1Z5" />
              </label>
              <label>
                Udyam number <small>optional</small>
                <input value={form.udyam_number} onChange={(e) => setForm({ ...form, udyam_number: e.target.value.toUpperCase() })} placeholder="UDYAM-MH-18-0012345" />
              </label>
            </div>
          </fieldset>

          <fieldset>
            <legend>Invoice details</legend>
            <div className="row3">
              <label>
                Invoice number
                <input required value={form.invoice_no} onChange={(e) => setForm({ ...form, invoice_no: e.target.value })} placeholder="INV-2026-041" />
              </label>
              <label>
                Invoice date
                <input required type="date" value={form.invoice_date} onChange={(e) => setForm({ ...form, invoice_date: e.target.value })} />
              </label>
              <label>
                Goods received (GRN)
                <input type="date" value={form.received_on} onChange={(e) => setForm({ ...form, received_on: e.target.value })} />
              </label>
            </div>
            <div className="row3">
              <label>
                Taxable amount (₹) <small>before GST</small>
                <input required type="number" min={1} step={1} value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} placeholder="185000" />
              </label>
              <label>
                PO number <small>optional</small>
                <input value={form.po_no} onChange={(e) => setForm({ ...form, po_no: e.target.value })} placeholder="PO-2026-08" />
              </label>
              <label>
                Expense type
                <select value={form.expense_type} onChange={(e) => setForm({ ...form, expense_type: e.target.value })}>
                  <option value="REVENUE">Revenue (s.37(2)(g) applies)</option>
                  <option value="CAPITAL">Capital asset</option>
                </select>
              </label>
            </div>
          </fieldset>

          {err && <p className="error" role="alert">{err}</p>}
          <div className="form-actions">
            <button className="btn primary" disabled={saving || scanning}>
              {saving ? "Saving & checking…" : "Save invoice & recalculate"}
            </button>
            <button type="button" className="btn" onClick={close}>Cancel</button>
          </div>
        </form>
      </div>
    </div>
  );
}

function ItemRow({
  company,
  today,
  item,
  open,
  onNotMsme,
  onMarkPaid,
}: {
  company: string;
  today: string;
  item: Item;
  open: (c: Cite) => void;
  onNotMsme: (i: Item, why: string) => void;
  onMarkPaid: (i: Item, paidDate: string, amount: number, utr: string) => Promise<void>;
}) {
  const money = item.unpaid ?? item.amount;
  const [asking, setAsking] = useState(false);
  const [why, setWhy] = useState("");
  const [paying, setPaying] = useState(false);
  const [paidDate, setPaidDate] = useState(today);
  const [paidAmt, setPaidAmt] = useState(String(money || ""));
  const [utr, setUtr] = useState("");
  const [savingPay, setSavingPay] = useState(false);

  const canPay = (item.kind === "overdue" || item.kind === "due_soon") && !!item.invoice_no;

  async function submitPay(e: React.FormEvent) {
    e.preventDefault();
    setSavingPay(true);
    try {
      await onMarkPaid(item, paidDate, Number(paidAmt), utr);
      setPaying(false);
    } finally {
      setSavingPay(false);
    }
  }

  return (
    <li className={`todo k-${item.kind}`}>
      <div className="todo-main">
        <b>{item.vendor}</b>
        <small>
          {item.invoice_no
            ? `invoice ${item.invoice_no}`
            : `${item.invoices?.length === 1 ? "invoice" : `${item.invoices?.length ?? 0} invoices:`} ${(item.invoices ?? []).slice(0, 4).join(", ")}${(item.invoices?.length ?? 0) > 4 ? "…" : ""}`}
        </small>
        <p>{item.action.replace(/\.$/, "")}{item.kind === "overdue" && item.interest ? `. Interest so far ${inr(item.interest)}` : ""}.</p>
        {(item.kind === "overdue" || item.kind === "due_soon") && (
          <small className="why">{item.provisional ? <span className="flag">Earliest date</span> : null} {item.why}</small>
        )}
        <span className="chips-inline">
          {item.cite.filter((c) => c.doc_id).slice(0, 4).map((c, i) => (
            <button key={i} className="cite" onClick={() => open(c)}>{c.doc_id.split("/").pop()}{c.row ? ` ${c.row}` : ""}</button>
          ))}
          {canPay && !paying && (
            <button
              type="button"
              className="btn sm"
              style={{ background: "var(--ok-soft)", borderColor: "#96cdb8", color: "#0b5a40" }}
              onClick={() => {
                setPaidAmt(String(money || ""));
                setPaying(true);
              }}
            >
              <CheckCircle2 size={13} aria-hidden="true" /> Mark Paid
            </button>
          )}
          {item.kind === "needs_evidence" && (
            <button
              type="button"
              className="btn sm"
              onClick={() => {
                navigator.clipboard.writeText(vendorRequestEmail(company, item));
                toast.success(`Copied document request email for ${item.vendor}`);
              }}
            >
              <Copy size={12} aria-hidden="true" /> Copy vendor request
            </button>
          )}
          {item.can_mark_not_msme && !asking && (
            <button className="btn sm ghost" onClick={() => setAsking(true)}>Not an MSME</button>
          )}
        </span>

        {paying && (
          <form className="mark-paid-box" onSubmit={submitPay}>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <b style={{ fontSize: "0.82rem", color: "#0b5a40" }}>Record payment for {item.invoice_no}</b>
              <HelpTip glossary="mark_paid" />
            </div>
            <div className="mark-paid-row">
              <label>
                Paid date
                <input required type="date" value={paidDate} onChange={(e) => setPaidDate(e.target.value)} />
              </label>
              <label>
                Amount (₹)
                <input required type="number" min={1} step={1} value={paidAmt} onChange={(e) => setPaidAmt(e.target.value)} />
              </label>
              <label>
                Bank UTR / ref (optional)
                <input value={utr} onChange={(e) => setUtr(e.target.value)} placeholder="NEFT26121500918" />
              </label>
            </div>
            <div className="btns">
              <button className="btn sm primary" disabled={savingPay}>{savingPay ? "Saving…" : "Confirm payment"}</button>
              <button type="button" className="btn sm" onClick={() => setPaying(false)}>Cancel</button>
            </div>
          </form>
        )}

        {asking && (
          <form className="confirm" onSubmit={(e) => { e.preventDefault(); if (why.trim()) onNotMsme(item, why.trim()); }}>
            <label>How do you know {item.vendor} has no Udyam registration? <small>Kept on record. Their invoices then fall outside the MSME rules.</small>
              <input autoFocus required value={why} onChange={(e) => setWhy(e.target.value)} placeholder="Confirmed by their accounts team on 14 Dec" />
            </label>
            <span className="btns">
              <button className="btn sm primary">Mark not MSME</button>
              <button type="button" className="btn sm" onClick={() => setAsking(false)}>Cancel</button>
            </span>
          </form>
        )}
      </div>
      <div className="todo-fig">
        {money ? <b className={`fig ${item.kind === "overdue" ? "neg" : ""}`}>{inr(money)}</b> : null}
        {item.due_date && (
          <small>
            due {day(item.due_date)}<br />
            <span className={item.kind === "overdue" ? "neg" : ""}>{when(item.days)}</span>
          </small>
        )}
      </div>
    </li>
  );
}

function IngestRow({ g, open, accept }: { g: Ingest; open: (c: Cite) => void; accept: (g: Ingest) => void }) {
  const [label, tone] = STATE[g.status] ?? [g.status, "quiet"];
  const rows = Object.entries(g.rows ?? {}).filter(([, r]) => r.added || r.updated);
  const docs = g.added.filter((a) => !a.duplicate);
  return (
    <li className="ingest">
      <div className="ingest-when">{day(g.at)}<small>{g.at.slice(11, 16)}</small></div>
      <div className="ingest-body">
        <p><span className="source">{SOURCE[g.source]}</span> <b>{g.subject || "(no subject)"}</b>
          {g.from ? <small> from {g.from}</small> : null} <span className={`pill ${tone}`}>{label}</span></p>
        {(docs.length > 0 || rows.length > 0) && (
          <p className="added">
            {docs.map((a) => (
              <button key={a.path} className="cite" onClick={() => open({ doc_id: a.path })} title={a.original}>
                {a.what}: {a.original.length > 34 ? `${a.original.slice(0, 32)}…` : a.original}
              </button>
            ))}
            {rows.map(([t, r]) => (
              <span key={t} className="chip">{r.added ? `+${r.added}` : ""}{r.added && r.updated ? ", " : ""}{r.updated ? `${r.updated} updated` : ""} {TABLE[t] ?? t}</span>
            ))}
          </p>
        )}
        {g.added.some((a) => a.duplicate) && <small>{g.added.filter((a) => a.duplicate).length} already on file</small>}
        {g.attention.length > 0 && <ul className="attention">{g.attention.map((a, i) => <li key={i}>{a}</li>)}</ul>}
        {(g.notes ?? []).length > 0 && <ul className="notes">{g.notes!.map((a, i) => <li key={i}>{a}</li>)}</ul>}
        {g.status === "held_sender" && (g.accepted
          ? <small>Accepted and taken in.</small>
          : <button className="btn sm" onClick={() => accept(g)}>Accept and take it in</button>)}
      </div>
    </li>
  );
}

function SettingsForm({ s, save, close }: { s: Settings; save: (c: Record<string, unknown>) => Promise<string | null>; close: () => void }) {
  const [f, setF] = useState({
    name: s.name,
    gstin: s.gstin,
    tax_rate: s.tax_rate,
    senders: s.intake.allowed_senders.join(", "),
    recipients: s.alerts.recipients.join(", "),
    webhook_url: s.alerts.webhook_url ?? "",
    lead_days: s.alerts.lead_days,
    send_hour: s.alerts.send_hour,
    weekly_day: s.alerts.weekly_day,
    paused: s.alerts.paused,
    tally: s.tally.enabled,
    url: s.tally.url,
    company: s.tally.company,
    every: s.tally.every_hours,
    receipt: s.tally.receipt_date_from,
    unmarked: s.tally.unmarked_suppliers,
  });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const list = (x: string) => x.split(/[\s,;]+/).map((v) => v.trim()).filter(Boolean);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      const err = await save({
        name: f.name,
        gstin: f.gstin.toUpperCase(),
        tax_rate: f.tax_rate,
        intake: { allowed_senders: list(f.senders) },
        alerts: {
          recipients: list(f.recipients),
          webhook_url: f.webhook_url.trim(),
          lead_days: Number(f.lead_days),
          send_hour: Number(f.send_hour),
          weekly_day: f.weekly_day,
          paused: f.paused,
        },
        tally: {
          enabled: f.tally,
          url: f.url,
          company: f.company,
          every_hours: Number(f.every),
          receipt_date_from: f.receipt,
          unmarked_suppliers: f.unmarked,
        },
      });
      if (err) setProblem(err);
      else close();
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="sheet-form" onSubmit={submit}>
      <h2>Settings</h2>
      <fieldset>
        <legend>Client</legend>
        <label>Company name<input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
        <label>GSTIN<input value={f.gstin} maxLength={15} onChange={(e) => setF({ ...f, gstin: e.target.value })} /></label>
        <label>Tax rate <small>as a fraction; 0.25168 is 22% with surcharge and cess</small>
          <input value={f.tax_rate} onChange={(e) => setF({ ...f, tax_rate: e.target.value })} /></label>
      </fieldset>
      <fieldset>
        <legend>Documents by email</legend>
        <label>Who may send documents <small>addresses or @domain; anything else waits for you to accept it</small>
          <input value={f.senders} onChange={(e) => setF({ ...f, senders: e.target.value })} /></label>
      </fieldset>
      <fieldset>
        <legend>Automated Alerts (Email + Slack / WhatsApp)</legend>
        <label>Email recipients <small>comma-separated; sent via Resend API or SMTP</small>
          <input value={f.recipients} onChange={(e) => setF({ ...f, recipients: e.target.value })} placeholder="accounts@client.in, cfo@client.in" /></label>
        <label>
          <span className="row" style={{ gap: 6 }}>Slack / WhatsApp / Teams webhook URL <HelpTip glossary="webhook" /></span>
          <small>optional HTTPS incoming webhook for instant team chat alerts</small>
          <input value={f.webhook_url} onChange={(e) => setF({ ...f, webhook_url: e.target.value })} placeholder="https://hooks.slack.com/services/..." />
        </label>
        <div className="row3">
          <label>Warn days before due<input type="number" min={1} max={45} value={f.lead_days}
            onChange={(e) => setF({ ...f, lead_days: Number(e.target.value) })} /></label>
          <label>Send hour (IST)<input type="number" min={0} max={23} value={f.send_hour}
            onChange={(e) => setF({ ...f, send_hour: Number(e.target.value) })} /></label>
          <label>Weekly summary on<select value={f.weekly_day} onChange={(e) => setF({ ...f, weekly_day: e.target.value })}>
            {WEEKDAYS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        </div>
        <label className="check"><input type="checkbox" checked={f.paused} onChange={(e) => setF({ ...f, paused: e.target.checked })} /> Pause automated emails</label>
      </fieldset>
      <fieldset>
        <legend>Tally (read only)</legend>
        <label className="check"><input type="checkbox" checked={f.tally} onChange={(e) => setF({ ...f, tally: e.target.checked })} /> Read this client&apos;s books from TallyPrime</label>
        {f.tally && (
          <>
            <div className="row3">
              <label>Tally address<input value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} /></label>
              <label>Company name in Tally<input value={f.company} onChange={(e) => setF({ ...f, company: e.target.value })} /></label>
              <label>Read every (hours)<input type="number" min={1} max={168} value={f.every}
                onChange={(e) => setF({ ...f, every: Number(e.target.value) })} /></label>
            </div>
            <label>When did goods arrive?<select value={f.receipt} onChange={(e) => setF({ ...f, receipt: e.target.value })}>
              <option value="voucher_date">On the purchase voucher date (bills are booked when goods arrive)</option>
              <option value="none">Unknown until a goods-receipt file is sent (invoices wait on hold)</option></select></label>
            <label>Suppliers with no MSME details in Tally<select value={f.unmarked} onChange={(e) => setF({ ...f, unmarked: e.target.value })}>
              <option value="unknown">Ask for their Udyam certificate (on hold until it arrives)</option>
              <option value="not_msme">Treat them as not MSME</option></select></label>
          </>
        )}
      </fieldset>
      {problem && <p className="error" role="alert">{problem}</p>}
      <div className="form-actions">
        <button className="btn primary" disabled={busy}>{busy ? "Saving…" : "Save"}</button>
        <button type="button" className="btn" onClick={close}>Cancel</button>
      </div>
    </form>
  );
}

function HalfBadge({ h }: { h: HalfSummary }) {
  const tone = h.state === "action_needed" ? "b-bad" : h.state === "verify_docs" ? "b-hold" : h.state === "clear" ? "b-ok" : "b-out";
  const label =
    h.state === "action_needed"
      ? `${h.overdue_count} overdue (${short(h.overdue_amount)})`
      : h.state === "verify_docs"
        ? `${h.held_count} waiting docs`
        : h.state === "clear"
          ? "✓ All clear"
          : "No bills yet";
  return (
    <div className="msme1-pill">
      <div>
        <b>Form MSME-1 {h.half} ({h.period})</b>
        <div className="muted" style={{ fontSize: "0.75rem" }}>
          Due {day(h.due_date)} · {h.invoices} bill{h.invoices === 1 ? "" : "s"}
        </div>
      </div>
      <span className={`badge ${tone}`}>{label}</span>
    </div>
  );
}

export default function ClientPage() {
  const [id, setId] = useState<string | null>(null);
  useEffect(() => { setId(new URLSearchParams(window.location.search).get("id")); }, []);
  if (id === null) return <main className="page"><Loading label="Opening the client file…" /></main>;
  if (!id) return <main className="page"><p className="error">No client named in the address.</p><Link href="/clients">All clients</Link></main>;
  return <ClientView id={id} />;
}

function ClientView({ id }: { id: string }) {
  const router = useRouter();
  const [c, setC] = useState<Client | null>(null);
  const [monthly, setMonthly] = useState<MonthlySummary | null>(null);
  const [monthFilter, setMonthFilter] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [cite, setCite] = useState<Cite | null>(null);
  const [mail, setMail] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [addingBill, setAddingBill] = useState(false);
  const [drag, setDrag] = useState(false);
  const [copied, setCopied] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    try {
      const [cl, mo] = await Promise.all([clients.get(id), clients.monthly(id).catch(() => null)]);
      setC(cl);
      setMonthly(mo);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);

  useEffect(() => { refresh(); }, [refresh]);

  async function act(label: string, fn: () => Promise<unknown>, done?: (r: unknown) => string | null) {
    setBusy(label);
    setError(null);
    try {
      const r = await fn();
      await refresh();
      window.dispatchEvent(new Event("cd:notifications-refresh"));
      const msg = done ? done(r) : null;
      if (msg) toast.success(msg);
    } catch (e) {
      const msg = (e as Error).message;
      setError(msg);
      toast.error(msg);
    } finally {
      setBusy(null);
    }
  }

  const upload = (files: File[]) =>
    files.length &&
    act("upload", () => clients.upload(id, files), (r) => {
      const ing = (r as { ingests: Ingest[] }).ingests;
      const added = ing.reduce((n, g) => n + g.added.filter((a) => !a.duplicate).length, 0);
      const rows = ing.reduce((n, g) => n + Object.values(g.rows ?? {}).reduce((m, x) => m + x.added + x.updated, 0), 0);
      return `Took in ${files.length} file${files.length > 1 ? "s" : ""}: ${added} doc${added === 1 ? "" : "s"}, ${rows} row${rows === 1 ? "" : "s"}. Checked again.`;
    });

  if (error && !c) return <main className="page"><div className="alert bad"><span>⚠</span>{error}</div><Link href="/clients">All clients</Link></main>;
  if (!c) return <main className="page"><Loading label="Opening the client file…" hint="Checking every invoice against its due date" /></main>;

  const s = c.status;
  const h = s?.headline;
  const matchesMonth = (item: Item) => !monthFilter || (item.invoice_date ?? "").startsWith(monthFilter);
  const groups: [string, Item[], string][] = s
    ? [
        ["Overdue", s.items.filter((i) => i.kind === "overdue" && matchesMonth(i)), "Late already. Statutory s.16 interest is accruing daily — pay & click Mark Paid."],
        ["Due soon", s.items.filter((i) => i.kind === "due_soon" && matchesMonth(i)), `Falling due in the next ${c.settings.alerts.lead_days} days.`],
        ["Waiting for a document", s.items.filter((i) => i.kind === "needs_evidence" && matchesMonth(i)), "Deadline paused until the Udyam certificate or PO arrives."],
        ["Emails to read", s.items.filter((i) => i.kind === "review_email" && matchesMonth(i)), "May shift a due date; the dates above show the earliest limit."],
      ]
    : [];
  const heldMail = c.ingests.filter((g) => g.status === "held_sender" && !g.accepted).length;
  const canNotify = c.settings.alerts.recipients.length > 0 || !!c.settings.alerts.webhook_url;

  const notMsme = (i: Item, why: string) =>
    act("override", () => clients.notMsme(id, i.vendor_id, why), () => `${i.vendor} marked not MSME. Checked again.`);

  const markPaid = async (i: Item, paidDate: string, amount: number, utr: string) => {
    await act(
      "mark-paid",
      () => clients.markPaid(id, { invoice_no: i.invoice_no!, vendor_id: i.vendor_id, paid_date: paidDate, amount, reference_utr: utr }),
      () => `Marked ${i.invoice_no} paid (${inr(amount)}) — ledger & alerts updated`,
    );
  };

  return (
    <main className="page client">
      <PageHeader
        eyebrow={
          <>
            <Link href="/clients">Clients</Link>
            <span>/</span>
            <span>{c.settings.gstin || "no GSTIN"}</span>
            {s ? <><span>·</span><span>{s.tax_year.label}</span><span>·</span><span>checked {day(s.checked_at)} {s.checked_at.slice(11, 16)}</span></> : null}
          </>
        }
        title={c.settings.name}
        actions={
          <span className="row" style={{ gap: 8 }} data-tour="client-quick-actions">
            <button className="btn primary" onClick={() => setAddingBill(true)}>
              <ScanLine size={15} aria-hidden="true" /> Add / Scan Invoice
            </button>
            <GuideButton tour="client" label="Guide me" />
            <button className="btn" disabled={!!busy} onClick={() => act("check", () => clients.check(id), () => "Daily check refreshed.")}>
              {busy === "check" ? <><span className="spinner" /> Checking…</> : <><RefreshCw size={14} aria-hidden="true" /> Check now</>}
            </button>
            <button className="btn" onClick={() => setEditing(true)}>
              <SettingsIcon size={14} aria-hidden="true" /> Settings
            </button>
          </span>
        }
      />

      {s && h && (
        <div className="stack" style={{ marginBottom: 18 }} data-tour="client-headline">
          <section className="card pad" style={{ fontSize: "1.15rem", fontWeight: 700, lineHeight: 1.4 }}>
            {h.overdue_amount + h.due_soon_amount > 0 ? (
              <>
                Pay <span>{inr(h.overdue_amount + h.due_soon_amount)}</span> to MSME suppliers
                {h.overdue_amount > 0 ? <>; <span className="neg">{inr(h.overdue_amount)}</span> is already late.</> : <> in the next {c.settings.alerts.lead_days} days.</>}
              </>
            ) : h.needs_evidence > 0 ? (
              <>Nothing is due this week. <span className="held">{h.needs_evidence} invoice{h.needs_evidence > 1 ? "s wait" : " waits"}</span> for a missing document.</>
            ) : s.invoices ? (
              <>✓ All clear — nothing due to MSME suppliers in the next {c.settings.alerts.lead_days} days.</>
            ) : (
              <>No bills yet. Click <b>Add / Scan Invoice</b>, drop monthly files, or connect Tally to start.</>
            )}
          </section>
          <div className="kpis">
            <Kpi label="Already late" value={short(h.overdue_amount)} tone={h.overdue_amount ? "bad" : "ok"} hint={`${h.overdue_count} invoice${h.overdue_count === 1 ? "" : "s"}`} glossary="overdue_client" />
            <Kpi label={`Due in ${c.settings.alerts.lead_days} days`} value={short(h.due_soon_amount)} tone="hold" hint={`${h.due_soon_count} invoice${h.due_soon_count === 1 ? "" : "s"}`} glossary="due_soon_client" />
            <Kpi label="Interest so far" value={short(h.interest_accrued)} hint="MSMED s.16 · owed to suppliers, never deductible" glossary="s16_interest" />
            <Kpi label={`At risk on ${day(s.tax_year.end)}`} value={short(h.at_risk_year_end)} tone="brand" hint={`extra tax ${inr(h.tax_at_risk)}`} glossary="year_end_risk" />
          </div>
        </div>
      )}

      {monthly && (
        <div style={{ marginBottom: 18 }} data-tour="client-monthly">
          <Card
            title={<span className="row" style={{ gap: 6 }}>Monthly compliance tracker · {monthly.tax_year.label} <HelpTip glossary="monthly_bar" /></span>}
            sub="Click any month to filter bills below. Red = overdue, amber = due soon, purple = waiting on docs, green = clear."
            actions={monthFilter ? (
              <button className="btn sm" onClick={() => setMonthFilter(null)}>Showing {monthFilter} · Show all</button>
            ) : undefined}
          >
            <div className="fy-strip">
              {monthly.months.map((m) => (
                <button
                  key={m.month}
                  type="button"
                  className={`fy-cell st-${m.status} ${monthFilter === m.month ? "active" : ""} ${m.is_current ? "is-now" : ""}`}
                  onClick={() => setMonthFilter(monthFilter === m.month ? null : m.month)}
                  title={`${m.label} ${m.year}: ${m.invoices} invoice(s), ${inr(m.billed)} billed, ${m.overdue_count} overdue`}
                >
                  <span className="fy-m">{m.label}</span>
                  <span className="fy-dot" aria-hidden="true" />
                  <span className="fy-n">{m.invoices > 0 ? `${m.invoices} bill${m.invoices === 1 ? "" : "s"}` : "—"}</span>
                </button>
              ))}
            </div>
            <div className="msme1-bar">
              <HalfBadge h={monthly.msme1.h1} />
              <HalfBadge h={monthly.msme1.h2} />
            </div>
          </Card>
        </div>
      )}

      {error && <div className="alert bad" role="alert" style={{ marginBottom: 14 }}><span>⚠</span>{error}</div>}

      <div className="client-grid">
        <section className="stack" data-tour="client-todos">
          {s && s.fatal.length > 0 && (
            <div className="alert bad"><span>⚠</span><span><b>The file can&apos;t be read:</b><ul>{s.fatal.map((p, i) => <li key={i}>{p}</li>)}</ul></span></div>
          )}
          {groups.map(([title, items, lead]) => items.length > 0 && (
            <Card key={title} title={<>{title} <span className="chip" style={{ marginLeft: 6 }}>{items.length}</span></>} sub={lead} bodyClass="">
              <ul className="todos" style={{ marginTop: 10 }}>
                {items.map((i) => (
                  <ItemRow key={i.key} company={c.settings.name} today={c.today} item={i} open={setCite} onNotMsme={notMsme} onMarkPaid={markPaid} />
                ))}
              </ul>
            </Card>
          ))}
          {s && groups.every(([, items]) => items.length === 0) && s.invoices > 0 && (
            <div className="card pad">
              <span className="badge b-ok">✓ All clear</span>{" "}
              <span className="muted">
                {monthFilter ? `No open items for ${monthFilter}.` : "Nothing urgent today. Every invoice is paid or due later."}
              </span>
            </div>
          )}

          {s && s.upcoming.length > 0 && (
            <Card title="Coming up" sub="Unpaid invoices due later — click Mark Paid anytime once cleared" bodyClass="">
              <div className="table-wrap" style={{ marginTop: 10 }}>
                <table className="tbl flush">
                  <thead><tr><th>Due</th><th>Supplier</th><th>Invoice</th><th className="num">Unpaid</th><th /></tr></thead>
                  <tbody>
                    {s.upcoming.filter(matchesMonth).slice(0, 12).map((u) => (
                      <tr key={u.key ?? u.invoice_no}>
                        <td>{day(u.due_date)}<small>{when(u.days)}</small></td>
                        <td>{u.vendor}</td>
                        <td>{u.invoice_no}{u.provisional ? <small>earliest date</small> : null}</td>
                        <td className="num fig">{inr(u.unpaid)}</td>
                        <td style={{ textAlign: "right" }}>
                          {u.invoice_no && (
                            <button
                              type="button"
                              className="btn sm"
                              disabled={!!busy}
                              onClick={() => markPaid(u, c.today, u.unpaid ?? u.amount, "")}
                            >
                              Mark Paid
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          <Card title="Activity log (everything that came in)" sub={`${c.ingests.length} update${c.ingests.length === 1 ? "" : "s"}${heldMail ? `, ${heldMail} waiting for you` : ""}`} bodyClass="">
            {c.ingests.length === 0 ? (
              <p className="empty" style={{ padding: 18 }}>Nothing yet. Click Add / Scan Invoice, drop monthly files on the right, or connect Tally.</p>
            ) : (
              <ul className="ingests" style={{ marginTop: 10 }}>
                {c.ingests.map((g) => (
                  <IngestRow key={g.id} g={g} open={setCite} accept={(x) => act("accept", () => clients.accept(id, x.id), () => "Accepted and taken in. Checked again.")} />
                ))}
              </ul>
            )}
          </Card>
        </section>

        <aside className="client-side" data-tour="client-intake">
          <div className="card side-card">
            <h3>Monthly uploads &amp; email intake</h3>
            {c.intake_address ? (
              <p>Forward invoices, POs, Udyam PDFs and supplier emails to
                <button className="address" onClick={() => { navigator.clipboard.writeText(c.intake_address!); setCopied(true); toast.success("Intake address copied"); setTimeout(() => setCopied(false), 1600); }}
                  title="Copy">{c.intake_address}</button>{copied ? <small> copied</small> : null}</p>
            ) : <p className="muted" style={{ fontSize: "0.8rem" }}>Drop monthly CSVs, PDFs, scanned photos, or Tally XML exports below.</p>}
            <small>Allowed email senders: {c.settings.intake.allowed_senders.length ? c.settings.intake.allowed_senders.join(", ") : "none yet (unknown emails wait for approval)"}.</small>
            <div
              className={`drop ${drag ? "over" : ""}`}
              onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => { e.preventDefault(); setDrag(false); upload(Array.from(e.dataTransfer.files)); }}
              onClick={() => fileInput.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && fileInput.current?.click()}
            >
              {busy === "upload" ? <><span className="spinner" /> Taking it in…</> : <>Drop monthly files here, or click<br /><small>.pdf, .png/.jpg scans, .csv, .eml, Tally .xml</small></>}
              <input ref={fileInput} type="file" multiple hidden accept=".eml,.pdf,.csv,.xml,.png,.jpg,.jpeg,.webp"
                onChange={(e) => { upload(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
            </div>
          </div>

          <div className="card side-card">
            <h3 className="row" style={{ gap: 6 }}>TallyPrime <HelpTip glossary="tally_sync" /></h3>
            {c.settings.tally.enabled ? (
              <>
                <p>Reading <b>{c.settings.tally.company || "the loaded company"}</b> at {c.settings.tally.url}, every {c.settings.tally.every_hours} h (strictly read-only).</p>
                <small>{c.settings.tally.last_sync ? `Last read ${day(c.settings.tally.last_sync)} ${c.settings.tally.last_sync.slice(11, 16)}` : "Not read yet"}</small>
                {c.settings.tally.last_error ? <p className="error">{c.settings.tally.last_error}</p> : null}
                <button className="btn" disabled={!!busy} onClick={() => act("sync", () => clients.sync(id), (r) => {
                  const g = r as Ingest; return g.status === "failed" ? null : `Read Tally: ${g.subject}. Checked again.`;
                })}>
                  {busy === "sync" ? "Reading…" : "Read Tally now"}
                </button>
              </>
            ) : <p className="muted" style={{ fontSize: "0.8rem" }}>Not connected. Turn it on in Settings, or drop a Tally XML export above.</p>}
          </div>

          <div className="card side-card">
            <h3 className="row" style={{ gap: 6 }}>Automated alerts <HelpTip glossary="webhook" /></h3>
            <p>
              {c.settings.alerts.recipients.length
                ? c.settings.alerts.recipients.join(", ")
                : <span className="warn">No email recipients yet — add in Settings.</span>}
            </p>
            <div className="row" style={{ gap: 6 }}>
              <span className={`badge ${c.smtp ? "b-ok" : "b-out"}`}>
                {c.mail_provider === "resend" ? "✓ Resend API" : c.mail_provider === "smtp" ? "✓ SMTP" : "Outbox preview"}
              </span>
              {c.settings.alerts.webhook_url && (
                <span className="badge b-brand"><Webhook size={11} aria-hidden="true" /> Webhook on</span>
              )}
            </div>
            <small>
              Daily check at {c.settings.alerts.send_hour}:00 IST ({c.settings.alerts.lead_days}d ahead); weekly summary every {WEEKDAYS.find(([v]) => v === c.settings.alerts.weekly_day)?.[1]}.{c.settings.alerts.paused ? " Paused." : ""}
            </small>
            <div className="btns">
              <button className="btn sm" disabled={!!busy || !canNotify} onClick={() => act("weekly", () => clients.notify(id, "weekly"), () => "Weekly summary dispatched.")}>
                {busy === "weekly" ? "Sending…" : "Send weekly summary"}
              </button>
              <button className="btn sm" disabled={!!busy || !canNotify} onClick={() => act("alerts", () => clients.notify(id, "alerts"), (r) => (r as { sent: { skipped?: string }[] }).sent[0]?.skipped ?? "New alerts dispatched.")}>
                Send new alerts
              </button>
            </div>
            {c.outbox.length > 0 && (
              <ul className="outbox">
                {c.outbox.slice(0, 6).map((m) => (
                  <li key={m.name}>
                    <button className="linkish" onClick={() => setMail(m.name)}>{m.subject.replace(`${c.settings.name}: `, "")}</button>
                    <small>{day(m.at)} {m.at.slice(11, 16)} · {m.kind === "weekly" ? "weekly" : "alert"} · {m.sent ? `sent (${m.provider})` : "outbox"}{m.webhook_sent ? " + webhook" : ""}</small>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {s && s.deadlines.length > 0 && (
            <div className="card side-card">
              <h3>Statutory dates ahead</h3>
              <ul className="dates">
                {s.deadlines.slice(0, 4).map((d) => (
                  <li key={d.name}><b>{day(d.date)}</b><span>{d.name}</span></li>
                ))}
              </ul>
            </div>
          )}

          <div className="card side-card">
            <h3>Year-end review snapshot</h3>
            <p>Freeze everything on file for a closed financial year and run the full TrueForge AI audit &amp; Form 3CD pack.</p>
            {c.review_years.length ? c.review_years.map((y) => (
              <button key={y.end} className="btn primary" disabled={!!busy} onClick={() => act("review", async () => {
                await clients.review(id, y.end);
                router.push("/review");
              })}>Review {y.label} <small>({y.invoices} invoices)</small></button>
            )) : <small>{s ? `Opens once ${s.tax_year.label} ends on ${day(s.tax_year.end)}.` : ""}</small>}
            {c.reviews.length > 0 && <small>{c.reviews.length} earlier snapshot{c.reviews.length === 1 ? "" : "s"}.</small>}
          </div>

          <div className="card side-card">
            <p>{s ? `${s.suppliers} suppliers · ${s.invoices} invoices · ${s.documents} documents & emails on file.` : ""}</p>
          </div>
        </aside>
      </div>

      {addingBill && (
        <AddInvoiceModal
          id={id}
          today={c.today}
          vendors={monthly?.vendors ?? []}
          onSaved={refresh}
          close={() => setAddingBill(false)}
        />
      )}

      {editing && (
        <div className="overlay" role="dialog" aria-modal="true" aria-label="Settings" onClick={() => setEditing(false)}>
          <div className="modal auto" style={{ width: "min(760px, 94vw)" }} onClick={(e) => e.stopPropagation()}>
            <SettingsForm
              s={c.settings}
              close={() => setEditing(false)}
              save={async (changes) => {
                try {
                  setC(await clients.save(id, changes));
                  await refresh();
                  toast.success("Client settings saved & checked again.");
                  return null;
                } catch (e) {
                  return (e as Error).message;
                }
              }}
            />
          </div>
        </div>
      )}
      {cite && <DocViewer id={id} cite={cite} close={() => setCite(null)} />}
      {mail && <MailViewer id={id} name={mail} close={() => setMail(null)} />}
    </main>
  );
}
