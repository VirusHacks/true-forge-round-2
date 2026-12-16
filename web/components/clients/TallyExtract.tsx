"use client";

// Connect to a Windows TallyPrime server (or read-only public tunnel/proxy), inspect companies & counts,
// and extract suppliers, purchases, payments and debit notes into the client's books — strictly read-only.
import { CheckCircle2, Database, PlugZap, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Dialog } from "@/components/Dialog";
import { Note, plural } from "@/components/ui";
import { day } from "@/lib/api";
import { clients, type Client, type Ingest, type TallyProbeResult } from "@/lib/clients";
import { Field, tie } from "./parts";

const URL_RE = /^https?:\/\/[^\s/?#]+(:\d+)?(\/[^\s?#]*)?$/;
const MODE_LABEL: Record<TallyProbeResult["mode"], string> = {
  tally_xml: "TallyPrime XML (Export only)",
  shared_folder: "Windows shared folder (read-only)",
  http_json: "Windows proxy (read-only JSON)",
  http_xml_get: "Windows proxy (read-only XML)",
};
const TABLE_LABEL: Record<string, string> = {
  "vendor_master.csv": "suppliers",
  "ledger.csv": "ledger rows",
  "grn.csv": "goods receipts",
};

export default function TallyExtract({ open, onClose, c, onExtracted }: {
  open: boolean;
  onClose: () => void;
  c: Client;
  onExtracted: () => Promise<void>;
}) {
  const t = c.settings.tally;
  const [url, setUrl] = useState(t.url || "");
  const [company, setCompany] = useState(t.company || "");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [saveConn, setSaveConn] = useState(!t.enabled);
  const [touchedUrl, setTouchedUrl] = useState(false);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState<"probe" | "extract" | null>(null);
  const [probe, setProbe] = useState<TallyProbeResult | null>(null);
  const [probeErr, setProbeErr] = useState<string | null>(null);
  const [extractErr, setExtractErr] = useState<string | null>(null);
  const [done, setDone] = useState<Ingest | null>(null);

  useEffect(() => {
    if (!open) return;
    setUrl(t.url || "");
    setCompany(t.company || "");
    setStart("");
    setEnd("");
    setSaveConn(!t.enabled);
    setTouchedUrl(false);
    setTried(false);
    setProbe(null);
    setProbeErr(null);
    setExtractErr(null);
    setDone(null);
  }, [open, t.url, t.company, t.enabled]);

  const trimmedUrl = url.trim();
  const urlErr = !trimmedUrl
    ? "Paste your Tally server or public tunnel URL (for example http://192.168.1.20:9000 or https://xxxx.ngrok-free.app)."
    : !URL_RE.test(trimmedUrl)
      ? "The address must start with http:// or https:// and contain no spaces or query parameters."
      : "";
  const dateErr = start && end && start > end ? "The start date cannot be after the end date." : "";
  const showUrlErr = (tried || touchedUrl) ? urlErr : "";
  const showDateErr = tried ? dateErr : "";

  function validate(): boolean {
    setTried(true);
    if (urlErr) { document.getElementById("te-url")?.focus(); return false; }
    if (dateErr) { document.getElementById("te-start")?.focus(); return false; }
    return true;
  }

  async function runProbe() {
    if (!validate()) return;
    setBusy("probe");
    setProbeErr(null);
    setExtractErr(null);
    try {
      const res = await clients.tallyProbe(c.id, {
        url: trimmedUrl,
        company: company.trim() || undefined,
        start: start || undefined,
        end: end || undefined,
      });
      setProbe(res);
      if (!company.trim() && res.company) setCompany(res.company);
      if (!start && res.window.start) setStart(res.window.start);
      if (!end && res.window.end) setEnd(res.window.end);
      toast.success("Tally server reached (read-only)", {
        description: `${plural(res.counts.suppliers, "supplier")}, ${plural(res.counts.vouchers, "voucher")} in ${res.latency_ms} ms.`,
      });
    } catch (e) {
      setProbe(null);
      setProbeErr((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  async function runExtract(e: React.FormEvent) {
    e.preventDefault();
    if (!validate()) return;
    setBusy("extract");
    setExtractErr(null);
    try {
      const rec = await clients.sync(c.id, {
        url: trimmedUrl,
        company: company.trim() || undefined,
        start: start || undefined,
        end: end || undefined,
        save_connection: saveConn,
      });
      await onExtracted();
      window.dispatchEvent(new Event("cd:notifications-refresh"));
      if (rec.status === "failed") {
        setExtractErr(rec.attention.join(" ") || "Tally could not be read.");
        toast.error("Tally extraction failed", { description: rec.attention[0] });
        return;
      }
      setDone(rec);
      toast.success("Extracted from Tally", { description: `${rec.subject ?? "Books updated"}. Due dates recalculated.` });
    } catch (err) {
      const msg = (err as Error).message;
      setExtractErr(msg);
      toast.error("Could not extract from Tally", { description: msg });
    } finally {
      setBusy(null);
    }
  }

  const companies = probe?.companies ?? [];
  const rowsChanged = done
    ? Object.entries(done.rows ?? {}).filter(([, r]) => r.added || r.updated)
    : [];

  return (
    <Dialog
      open={open}
      onClose={onClose}
      width={660}
      title="Extract data from Tally"
      sub="Read suppliers, purchases, payments and debit notes from a Windows TallyPrime server or public tunnel."
      footer={done ? (
        <>
          <button type="button" className="btn" onClick={() => setDone(null)}>Extract another range</button>
          <button type="button" className="btn primary" onClick={onClose}>Done</button>
        </>
      ) : (
        <>
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="button" className="btn" disabled={!!busy} onClick={runProbe}>
            {busy === "probe" ? <><span className="spin" aria-hidden="true" />Testing</> : <><PlugZap size={15} aria-hidden="true" />Test &amp; inspect</>}
          </button>
          <button type="submit" form="tally-extract" className="btn primary" disabled={!!busy}>
            {busy === "extract" ? <><span className="spin" aria-hidden="true" />Extracting</> : <><Database size={15} aria-hidden="true" />Extract from Tally</>}
          </button>
        </>
      )}
    >
      {done ? (
        <div className="cl-form" aria-live="polite">
          <Note tone={done.attention.length ? "hold" : "ok"} title={done.subject || "Books extracted from Tally"}>
            <p>Due dates, MSME status and alerts for <b>{c.settings.name}</b> were updated. Nothing was written to Tally.</p>
            {rowsChanged.length > 0 && (
              <div className="got" style={{ marginTop: 8 }}>
                {rowsChanged.map(([tbl, r]) => (
                  <span key={tbl} className="cl-rowsum">
                    {[r.added ? `${r.added} new` : "", r.updated ? `${r.updated} updated` : ""].filter(Boolean).join(", ")} {TABLE_LABEL[tbl] ?? tbl}
                  </span>
                ))}
              </div>
            )}
            {done.attention.length > 0 && (
              <ul className="cl-list look" style={{ marginTop: 8 }}>
                {done.attention.map((a, i) => <li key={i}>{a}</li>)}
              </ul>
            )}
            {(done.notes ?? []).length > 0 && (
              <ul className="cl-list dim" style={{ marginTop: 8 }}>
                {done.notes!.map((n, i) => <li key={i}>{n}</li>)}
              </ul>
            )}
          </Note>
        </div>
      ) : (
        <form id="tally-extract" className="cl-form" onSubmit={runExtract} noValidate>
          <div className="cl-tally-ro">
            <ShieldCheck size={16} aria-hidden="true" />
            <span><b>Strictly read-only.</b> Only Tally <span className="code">Export</span> or HTTP <span className="code">GET</span> requests are sent. No vouchers or ledgers can ever be modified.</span>
          </div>

          {extractErr && (
            <Note tone="bad" live title="Extraction failed">{extractErr}</Note>
          )}
          {probeErr && (
            <Note tone="bad" live title="Could not reach the Tally server">{probeErr}</Note>
          )}

          <fieldset className="cl-fs">
            <legend>Windows Tally server</legend>
            <Field
              id="te-url"
              label="Server or temp public link"
              hint="Paste a LAN address (http://192.168.x.x:9000) or public tunnel link (https://….ngrok-free.app / trycloudflare.com)."
              error={showUrlErr}
            >
              <input
                type="url"
                name="url"
                className="input code"
                autoFocus
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
                enterKeyHint="next"
                placeholder="https://your-temp-link.ngrok-free.app"
                {...tie("te-url", showUrlErr, true)}
                value={url}
                onChange={(e) => { setUrl(e.target.value); setProbeErr(null); setExtractErr(null); }}
                onBlur={() => setTouchedUrl(true)}
              />
            </Field>

            {companies.length >= 2 && companies.length <= 5 ? (
              <fieldset className="cl-tally-radios">
                <legend className="lbl">Loaded companies on server</legend>
                {companies.map((co) => (
                  <label key={co.name} className="check">
                    <input
                      type="radio"
                      name="company"
                      value={co.name}
                      checked={company === co.name}
                      onChange={() => setCompany(co.name)}
                    />
                    <span>
                      <b>{co.name}</b>
                      {co.books_from || co.last_voucher_date ? (
                        <small className="cl-sub">
                          Books {co.books_from ? `from ${day(co.books_from)}` : ""}{co.last_voucher_date ? ` · last voucher ${day(co.last_voucher_date)}` : ""}
                        </small>
                      ) : null}
                    </span>
                  </label>
                ))}
              </fieldset>
            ) : companies.length > 5 ? (
              <Field id="te-company" label="Company in Tally" hint="Discovered from the server.">
                <select id="te-company" name="company" className="select" value={company} onChange={(e) => setCompany(e.target.value)}>
                  <option value="">Default loaded company</option>
                  {companies.map((co) => <option key={co.name} value={co.name}>{co.name}</option>)}
                </select>
              </Field>
            ) : (
              <Field
                id="te-company"
                label="Company name in Tally"
                hint="Optional — leave blank to auto-detect the open company on the server."
              >
                <input
                  type="text"
                  name="company"
                  className="input"
                  enterKeyHint="next"
                  placeholder="Auto-detect loaded company"
                  {...tie("te-company", "", true)}
                  value={company}
                  onChange={(e) => setCompany(e.target.value)}
                />
              </Field>
            )}
          </fieldset>

          <fieldset className="cl-fs">
            <legend>Date window (optional)</legend>
            <div className="cl-grid2">
              <Field id="te-start" label="From date" hint="Leave blank to auto-detect active books." error={showDateErr}>
                <input
                  type="date"
                  name="start"
                  className="input"
                  {...tie("te-start", showDateErr, true)}
                  value={start}
                  onChange={(e) => setStart(e.target.value)}
                />
              </Field>
              <Field id="te-end" label="To date" hint="Defaults to today (or last voucher date).">
                <input
                  type="date"
                  name="end"
                  className="input"
                  {...tie("te-end", "", true)}
                  value={end}
                  onChange={(e) => setEnd(e.target.value)}
                />
              </Field>
            </div>
            <label className="check">
              <input type="checkbox" name="save_connection" checked={saveConn} onChange={(e) => setSaveConn(e.target.checked)} />
              <span>Save this Tally address on <b>{c.settings.name}</b> for one-click future syncs</span>
            </label>
          </fieldset>

          {probe && (
            <div className="cl-tally-preview" role="status" aria-live="polite">
              <div className="cl-tally-head">
                <span className="cl-st ok"><CheckCircle2 size={15} aria-hidden="true" />Connected · {MODE_LABEL[probe.mode]}</span>
                <small className="dim">{probe.latency_ms} ms · {probe.voucher_method}</small>
              </div>
              <dl className="cl-tally-stats">
                <div><dt>Suppliers</dt><dd><b>{probe.counts.suppliers}</b><small>{probe.counts.suppliers_with_msme} MSME · {probe.counts.suppliers_with_gstin} GSTIN</small></dd></div>
                <div><dt>Purchases</dt><dd><b>{probe.counts.purchases}</b><small>bills to track</small></dd></div>
                <div><dt>Payments</dt><dd><b>{probe.counts.payments}</b><small>settlements</small></dd></div>
                <div><dt>Debit notes</dt><dd><b>{probe.counts.debit_notes}</b><small>returns / adjustments</small></dd></div>
              </dl>
              <small className="dim">
                Window {day(probe.window.start)} to {day(probe.window.end)}
                {probe.voucher_dates ? ` (vouchers ${day(probe.voucher_dates.earliest)} – ${day(probe.voucher_dates.latest)})` : ""}
                {probe.counts.other_vouchers ? ` · ${probe.counts.other_vouchers} non-purchase vouchers ignored` : ""}.
              </small>
              {probe.sample_suppliers.length > 0 && (
                <small className="dim">
                  Sample suppliers: {probe.sample_suppliers.slice(0, 5).map((s) => s.name).join(", ")}
                  {probe.counts.suppliers > 5 ? ` and ${probe.counts.suppliers - 5} more` : ""}.
                </small>
              )}
              {probe.warnings.length > 0 && (
                <ul className="cl-list look">{probe.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
              )}
              {probe.notes.length > 0 && (
                <ul className="cl-list dim">{probe.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
              )}
            </div>
          )}
        </form>
      )}
    </Dialog>
  );
}
