"use client";

// One bill into the client's books, typed in or read from a photo or PDF. Nothing is saved until the person checks it.
import { FileText, Paperclip, ScanLine, Upload, X } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { Dialog } from "@/components/Dialog";
import { HelpTip } from "@/components/Guide";
import { Note, plural, Seg } from "@/components/ui";
import { day, inr } from "@/lib/api";
import { clients, type MonthlySummary, type ScanResult } from "@/lib/clients";
import { badGstin, Field, tie } from "./parts";

type Way = "type" | "scan";
const UDYAM = /^UDYAM-[A-Z]{2}-\d{2}-\d{7}$/;
const blank = (today: string) => ({ vendor_id: "", vendor_name: "", gstin: "", udyam_number: "", msme_flag: "Y", invoice_no: "", invoice_date: today, received_on: today, amount: "", po_no: "", expense_type: "REVENUE" });
type F = ReturnType<typeof blank>;
type K = keyof F;
// Which field a warning from the scan is about, so it can be shown beside that field.
const ABOUT: [RegExp, K][] = [[/gstin/i, "gstin"], [/udyam/i, "udyam_number"], [/amount|total|taxable/i, "amount"], [/invoice (no|number)|bill number/i, "invoice_no"], [/receiv|grn|goods/i, "received_on"], [/date/i, "invoice_date"], [/vendor|supplier/i, "vendor_name"], [/\bpo\b|order/i, "po_no"]];

/** After a save: the bill is in the books; the attachment may still need to go up. */
type Saved = { invoice: string; vendor: string; file: File | null; error: string | null };

export default function AddBill({ open, onClose, id, today, vendors, onSaved }: {
  open: boolean; onClose: () => void; id: string; today: string; vendors: MonthlySummary["vendors"] | null; onSaved: () => Promise<void>;
}) {
  const [way, setWay] = useState<Way>("type");
  const [f, setF] = useState<F>(() => blank(today));
  const [read, setRead] = useState<Set<K>>(new Set());
  const [scan, setScan] = useState<ScanResult | null>(null);
  const [scanning, setScanning] = useState(false);
  const [scanFail, setScanFail] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [keep, setKeep] = useState(true);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState<"save" | "attach" | null>(null);
  const [fail, setFail] = useState<string | null>(null);
  const [saved, setSaved] = useState<Saved | null>(null);
  const scanPick = useRef<HTMLInputElement>(null), attachPick = useRef<HTMLInputElement>(null);

  const reset = () => { setWay("type"); setF(blank(today)); setRead(new Set()); setScan(null); setScanFail(null); setFile(null); setKeep(true); setTried(false); setBusy(null); setFail(null); setSaved(null); };
  const close = () => { onClose(); setTimeout(reset, 300); };
  const put = (k: K, v: string) => { setF((x) => ({ ...x, [k]: v })); if (read.has(k)) setRead((r) => { const n = new Set(r); n.delete(k); return n; }); };

  async function doScan(x: File) {
    setScanning(true); setScanFail(null); setFile(x); setScan(null);
    try {
      const r = await clients.scanInvoice(id, x), e = r.extracted, got = new Set<K>();
      const next = { ...f };
      for (const k of Object.keys(e) as (keyof ScanResult["extracted"])[]) {
        const v = e[k];
        if (v !== "" && v != null && k in next) { (next as Record<string, string>)[k] = String(v); got.add(k as K); }
      }
      if (e.invoice_date && !e.received_on) next.received_on = e.invoice_date;
      setF(next); setRead(got); setScan(r);
    } catch (err) { setScanFail((err as Error).message); }
    finally { setScanning(false); }
  }

  function pickVendor(vid: string) {
    const v = vendors?.find((x) => x.vendor_id === vid);
    setF((x) => v ? { ...x, vendor_id: v.vendor_id, vendor_name: v.vendor_name, gstin: v.gstin || "", udyam_number: v.udyam_number || "", msme_flag: v.msme_flag || "" } : { ...x, vendor_id: "" });
  }

  const amt = Number(f.amount);
  const errors: Partial<Record<K, string>> = {
    vendor_name: f.vendor_name.trim() ? "" : "Give the supplier's name.",
    gstin: badGstin(f.gstin),
    udyam_number: f.udyam_number.trim() && !UDYAM.test(f.udyam_number.trim().toUpperCase()) ? "A Udyam number looks like UDYAM-MH-18-0012345." : "",
    invoice_no: f.invoice_no.trim() ? "" : "Give the bill number.",
    invoice_date: !f.invoice_date ? "Give the date on the bill." : f.invoice_date > today ? "The bill date cannot be after today." : "",
    received_on: f.received_on && f.received_on > today ? "The goods cannot arrive after today." : "",
    amount: !f.amount ? "Give the amount before GST." : !(amt > 0) || !Number.isFinite(amt) ? "The amount must be more than zero." : "",
  };
  const warn = (k: K) => (scan?.warnings ?? []).filter((w) => ABOUT.find(([re]) => re.test(w))?.[1] === k);
  const loose = (scan?.warnings ?? []).filter((w) => !ABOUT.some(([re]) => re.test(w)));
  const show = (k: K) => (tried ? errors[k] ?? "" : "");
  const props = (k: K) => {
    const w = warn(k), e = show(k), hint = read.has(k) || w.length > 0;
    return { ...tie(`ab-${k}`, e, hint), value: f[k], onChange: (ev: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => put(k, ev.target.value) };
  };
  const note = (k: K) => {
    const w = warn(k);
    if (!read.has(k) && !w.length) return undefined;
    return <span className={`cl-read ${w.length ? "warn" : ""}`}>{w.length ? w.join(" ") : "Read from the scan. Check it."}</span>;
  };
  const attachment = way === "scan" ? (keep ? file : null) : file;

  async function attach(x: File, s: Saved) {
    setBusy("attach");
    try {
      await clients.upload(id, [x]);
      await onSaved();
      toast.success("Attachment added", { description: `${x.name} is with ${s.vendor}'s documents.` });
      close();
    } catch (err) { setSaved({ ...s, error: (err as Error).message }); setBusy(null); }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (saved) return;
    setTried(true);
    const first = (Object.keys(errors) as K[]).find((k) => errors[k]);
    if (first) { document.getElementById(`ab-${first}`)?.focus(); return; }
    setBusy("save"); setFail(null);
    let done: Saved;
    try {
      const r = await clients.addInvoice(id, { ...f, vendor_name: f.vendor_name.trim(), invoice_no: f.invoice_no.trim(), gstin: f.gstin.trim().toUpperCase(), udyam_number: f.udyam_number.trim().toUpperCase(), amount: Math.round(amt) });
      done = { invoice: r.invoice_no, vendor: f.vendor_name.trim(), file: attachment, error: null };
    } catch (err) { setFail((err as Error).message); setBusy(null); return; }
    await onSaved().catch(() => {});
    window.dispatchEvent(new Event("cd:notifications-refresh"));
    toast.success("Bill saved", { description: `${done.invoice} from ${done.vendor}, ${inr(amt)}. Due dates were checked again.` });
    if (!done.file) { close(); return; }
    setSaved(done);
    await attach(done.file, done);
  }

  const v = vendors ?? [];
  return (
    <Dialog open={open} onClose={close} width={640} title="Add a bill"
      sub="Type it in, or let a photo or PDF fill the form for you to check. Due dates and alerts are worked out again once it is saved."
      footer={saved ? (
        <>
          <button type="button" className="btn" onClick={close}>Close without the attachment</button>
          {saved.file && <button type="button" className="btn primary" disabled={busy === "attach"} onClick={() => attach(saved.file!, saved)}>{busy === "attach" ? <><span className="spin" aria-hidden="true" />Adding the attachment</> : "Try the attachment again"}</button>}
        </>
      ) : (
        <>
          <button type="button" className="btn" onClick={close}>Cancel</button>
          <button type="submit" form="add-bill" className="btn primary" disabled={!!busy || scanning}>{busy === "save" ? <><span className="spin" aria-hidden="true" />Saving the bill</> : "Save the bill"}</button>
        </>
      )}>
      {saved ? (
        <div className="cl-form" aria-live="polite">
          <Note tone="ok" title={`Bill ${saved.invoice} is saved`}>{`It is in the books for ${saved.vendor}, and its due date was worked out.`}</Note>
          {busy === "attach" ? <Note title={`Adding ${saved.file?.name}`}>The attachment is being uploaded.</Note>
            : saved.error && <Note tone="bad" title={`The attachment ${saved.file?.name} was not added`}>{`${saved.error} The bill itself is saved; only the file is missing. Try again, or close and upload it later under Books and intake.`}</Note>}
        </div>
      ) : (
        <form id="add-bill" className="cl-form" onSubmit={submit} noValidate>
          <Seg label="How to add it" value={way} onChange={(w) => setWay(w)} items={[{ id: "type", label: "Type it in" }, { id: "scan", label: "Read a photo or PDF" }]} />
          {fail && <Note tone="bad" title="The bill was not saved">{`${fail} Your entries are kept.`}</Note>}

          {way === "scan" && (
            <div className="stack cl-scan">
              <button type="button" className="cl-drop" disabled={scanning} onClick={() => scanPick.current?.click()}
                onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); const x = e.dataTransfer.files[0]; if (x) doScan(x); }}>
                {scanning ? <><span className="spin" aria-hidden="true" /><b>Reading {file?.name}</b><small>A vision model is reading the bill. This can take a little while.</small></>
                  : <><ScanLine size={22} aria-hidden="true" /><b>{file && scan ? `Read ${file.name}. Choose another` : "Choose a photo or PDF of the bill"}</b><small>PDF, PNG, JPG or WebP. The supplier, bill number, dates and amount are filled in for you to check.</small></>}
              </button>
              <small className="dim">How a scan is read <HelpTip glossary="ocr" /></small>
              <input ref={scanPick} type="file" hidden accept=".pdf,.png,.jpg,.jpeg,.webp" onChange={(e) => { const x = e.target.files?.[0]; if (x) doScan(x); e.target.value = ""; }} />
              {scanFail && <Note tone="bad" title="The bill could not be read">{`${scanFail} Try a sharper photo, or type the bill in.`}</Note>}
              {scan && (
                <Note tone={scan.warnings.length ? "hold" : "info"} live title={read.size ? `${plural(read.size, "field")} read from ${scan.filename}` : `Nothing could be read from ${scan.filename}`}>
                  <p>{scan.ocr_used ? `Read by ${scan.ocr_meta?.model ?? "a vision model"} in TrueForge.` : "Read from the text inside the PDF."} Marked fields came from the file. Check each one before saving.</p>
                  {loose.length > 0 && <ul className="cl-list">{loose.map((w, i) => <li key={i}>{w}</li>)}</ul>}
                </Note>
              )}
              {file && scan && <label className="check"><input type="checkbox" checked={keep} onChange={(e) => setKeep(e.target.checked)} /><span>Keep {file.name} with this client&apos;s documents</span></label>}
            </div>
          )}

          <fieldset className="cl-fs">
            <legend>Supplier</legend>
            {v.length > 0 && (
              <Field id="ab-vendor" label="A supplier already on file" hint="Or leave this empty and type a new supplier below.">
                <select className="select" id="ab-vendor" aria-describedby="ab-vendor-hint" value={f.vendor_id} onChange={(e) => pickVendor(e.target.value)}>
                  <option value="">A new supplier</option>
                  {v.map((x) => <option key={x.vendor_id} value={x.vendor_id}>{x.vendor_name}{x.msme_flag === "Y" ? `, ${x.msme_category ? x.msme_category.toLowerCase() : "small"} enterprise` : x.msme_flag === "N" ? ", not a small supplier" : ""}</option>)}
                </select>
              </Field>
            )}
            <div className="cl-grid2">
              <Field id="ab-vendor_name" label="Supplier name" hint={note("vendor_name")} error={show("vendor_name")}><input className={`input ${read.has("vendor_name") ? "cl-was-read" : ""}`} {...props("vendor_name")} /></Field>
              <Field id="ab-msme_flag" label="Small supplier?">
                <select className="select" {...props("msme_flag")}>
                  <option value="Y">Yes, micro or small</option>
                  <option value="">Not known: ask for the Udyam certificate</option>
                  <option value="N">No: medium, large or a trader</option>
                </select>
              </Field>
              <Field id="ab-gstin" label="GSTIN, if known" hint={note("gstin")} error={show("gstin")}><input className={`input code ${read.has("gstin") ? "cl-was-read" : ""}`} maxLength={15} spellCheck={false} {...props("gstin")} onChange={(e) => put("gstin", e.target.value.toUpperCase())} /></Field>
              <Field id="ab-udyam_number" label="Udyam number, if known" hint={note("udyam_number")} error={show("udyam_number")}><input className={`input code ${read.has("udyam_number") ? "cl-was-read" : ""}`} spellCheck={false} {...props("udyam_number")} onChange={(e) => put("udyam_number", e.target.value.toUpperCase())} /></Field>
            </div>
          </fieldset>

          <fieldset className="cl-fs">
            <legend>The bill</legend>
            <div className="cl-grid2">
              <Field id="ab-invoice_no" label="Bill number" hint={note("invoice_no")} error={show("invoice_no")}><input className={`input code ${read.has("invoice_no") ? "cl-was-read" : ""}`} spellCheck={false} {...props("invoice_no")} /></Field>
              <Field id="ab-amount" label="Amount before GST, in rupees" hint={note("amount") ?? (amt > 0 ? inr(amt) : undefined)} error={show("amount")}><input className={`input num ${read.has("amount") ? "cl-was-read" : ""}`} inputMode="numeric" {...props("amount")} onChange={(e) => put("amount", e.target.value.replace(/[^\d.]/g, ""))} /></Field>
              <Field id="ab-invoice_date" label="Date on the bill" hint={note("invoice_date")} error={show("invoice_date")}><input type="date" max={today} className={`input ${read.has("invoice_date") ? "cl-was-read" : ""}`} {...props("invoice_date")} /></Field>
              <Field id="ab-received_on" label="Goods accepted on" hint={note("received_on") ?? "The legal count of days starts here."} error={show("received_on")}><input type="date" max={today} className={`input ${read.has("received_on") ? "cl-was-read" : ""}`} {...props("received_on")} /></Field>
              <Field id="ab-po_no" label="Order number, if any" hint={note("po_no")}><input className={`input code ${read.has("po_no") ? "cl-was-read" : ""}`} spellCheck={false} {...props("po_no")} /></Field>
              <Field id="ab-expense_type" label="What it bought">
                <select className="select" {...props("expense_type")}>
                  <option value="REVENUE">Goods or services used up in the year</option>
                  <option value="CAPITAL">An asset, such as a machine</option>
                </select>
              </Field>
            </div>
            {f.invoice_date && f.received_on && f.received_on < f.invoice_date && <small className="dim">The goods were accepted before the bill date, on {day(f.received_on)}. That is fine if it is what happened.</small>}
          </fieldset>

          {way === "type" && (
            <div className="cl-attach">
              <span className="lbl">Attach the bill, if you have it</span>
              {file ? (
                <span className="cl-file"><FileText size={16} aria-hidden="true" /><span>{file.name}</span><button type="button" className="btn sm quiet" onClick={() => setFile(null)} aria-label={`Remove ${file.name}`}><X size={15} aria-hidden="true" />Remove</button></span>
              ) : <button type="button" className="btn sm" onClick={() => attachPick.current?.click()}><Paperclip size={15} aria-hidden="true" />Choose a file</button>}
              <input ref={attachPick} type="file" hidden accept=".pdf,.png,.jpg,.jpeg,.webp" onChange={(e) => { setFile(e.target.files?.[0] ?? null); e.target.value = ""; }} />
              <small className="dim">Kept with the client&apos;s documents. The bill is saved first, then the file.</small>
            </div>
          )}
          {way === "scan" && !file && !scanning && <small className="dim"><Upload size={13} aria-hidden="true" style={{ display: "inline", verticalAlign: -2 }} /> Or fill the form by hand.</small>}
        </form>
      )}
    </Dialog>
  );
}
