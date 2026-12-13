"use client";

import { Chips, useViewer } from "@/components/Sources";
import { day, inr, reports } from "@/lib/api";
import { invoiceList, names } from "@/lib/derive";
import { useReport } from "@/lib/report";

const TRUEFORGE = process.env.NEXT_PUBLIC_TRUEFORGE_URL ?? "http://localhost:8790";

export default function Audit() {
  const { report: r } = useReport();
  const { open, viewer } = useViewer(r?.id);
  if (!r) return <main className="page"><p className="empty">No review to show yet.</p></main>;
  const nm = names(r);
  const sched = r.batch.tax_audit_schedule;
  const dis = r.result.invoices.filter((i) => i.disallowed_amount > 0);
  const fy = r.config.tax_year ? `${day(r.config.tax_year.start)} to ${day(r.config.tax_year.end)}` : "";

  return (
    <main className="page audit">
      <div className="actions no-print">
        <a className="secondary" href={reports.exportUrl(r.id)}>Download the answer sheet (CSV)</a>
        <button className="primary" onClick={() => window.print()}>Print or save as PDF</button>
      </div>
      <p className="kicker">Audit pack</p>
      <h1>{r.config.company?.name}: MSME payments, {fy}</h1>
      <dl className="meta">
        <div><dt>Review</dt><dd>{r.id}</dd></div>
        <div><dt>Verified</dt><dd>{day(r.updated_at)} {r.updated_at?.slice(11, 16)}</dd></div>
        <div><dt>Findings hash</dt><dd className="mono">{r.hash}</dd></div>
        <div><dt>TrueForge session</dt><dd>{r.session ? <a href={`${TRUEFORGE}/sessions/${r.session}`} target="_blank" rel="noreferrer" className="mono">{r.session}</a> : "run headless (benchmark)"}</dd></div>
      </dl>

      <section>
        <h2>1. Tax-audit schedule</h2>
        <p className="note">{sched?.section}</p>
        <ul className="ledger-row small">
          <li><span>Invoices disallowed</span><b className="fig">{sched?.disallowed_invoices ?? dis.length}</b></li>
          <li><span>Disallowed total</span><b className="fig neg">{inr(sched?.disallowed_total ?? r.result.disallowed_total)}</b></li>
          <li><span>Tax effect</span><b className="fig">{inr(sched?.tax_effect ?? r.result.tax_effect)}</b></li>
          <li><span>s.16 interest (memo)</span><b className="fig">{inr(sched?.s16_interest_memo ?? r.result.s16_interest_total)}</b></li>
        </ul>
        <table className="grid compact">
          <thead><tr><th>Invoice</th><th>Supplier</th><th>Due</th><th className="num">Amount</th><th className="num">Disallowed</th><th>Sources</th></tr></thead>
          <tbody>
            {dis.map((i) => (
              <tr key={i.invoice_no}>
                <td><b>{i.invoice_no}</b></td><td>{nm.get(i.vendor_id) ?? i.vendor_id}</td><td>{day(i.due_date)}</td>
                <td className="num fig">{inr(i.amount)}</td><td className="num fig neg">{inr(i.disallowed_amount)}</td>
                <td><Chips cites={i.citations} open={open} /></td>
              </tr>
            ))}
            {dis.length === 0 && <tr><td colSpan={6} className="empty">Nothing is disallowed.</td></tr>}
          </tbody>
        </table>
      </section>

      {r.filing && (
        <section>
          <h2>2. Form MSME-1 · {r.filing.period.split(" to ").map(day).join(" to ")}</h2>
          <p className="note">Due {day(r.filing.due_by)}. Amounts owed to micro and small suppliers, unpaid at the half-year end more than
            45 days after acceptance. {r.filing.not_included_held_invoices} held invoices are excluded until resolved.</p>
          <table className="grid compact">
            <thead><tr><th>Supplier</th><th>PAN</th><th>Invoice</th><th>Due since</th><th className="num">Amount due</th></tr></thead>
            <tbody>
              {r.filing.items.map((i) => (
                <tr key={i.invoice_no}><td>{i.supplier}</td><td className="mono">{i.pan ?? "—"}</td><td>{i.invoice_no}</td>
                  <td>{day(i.due_since)}</td><td className="num fig">{inr(i.amount_due)}</td></tr>
              ))}
              {r.filing.items.length === 0 && <tr><td colSpan={5} className="empty">Nothing to report for this half-year.</td></tr>}
            </tbody>
          </table>
        </section>
      )}

      <section>
        <h2>3. Held invoices</h2>
        <table className="grid compact">
          <thead><tr><th>Supplier</th><th>Reason</th><th>Invoices</th><th>Resolve with</th></tr></thead>
          <tbody>
            {r.ui.card.held.map((h) => (
              <tr key={h.vendor + h.reason}><td>{nm.get(h.vendor) ?? h.vendor}</td><td>{h.reason.replace(/_/g, " ").toLowerCase()}</td>
                <td>{invoiceList(h.invoices)}</td><td>{h.resolve_with}</td></tr>
            ))}
            {r.ui.card.held.length === 0 && <tr><td colSpan={4} className="empty">Nothing is held.</td></tr>}
          </tbody>
        </table>
      </section>

      <section>
        <h2>4. Actions taken</h2>
        <table className="grid compact">
          <thead><tr><th>Action</th><th>When</th><th>Findings hash</th></tr></thead>
          <tbody>
            {r.ledger.map((l, i) => (
              <tr key={i}><td>{l.action === "release_payment_batch" ? "Payment batch released" : l.action === "file_return" ? `Form ${l.form ?? ""} filed (mock)` : l.action}</td>
                <td>{day(l.at)} {l.at.slice(11, 16)}</td><td className="mono">{l.hash}</td></tr>
            ))}
            {r.ledger.length === 0 && <tr><td colSpan={3} className="empty">No action released yet: approval pending in TrueForge.</td></tr>}
          </tbody>
        </table>
      </section>

      <section>
        <h2>5. How these figures were produced</h2>
        <ul className="controls">
          <li><b>The model never computed a figure.</b> It read documents and recorded facts; the MSMED Act s.15/16 and
            s.37(2)(g) rules ran as code, checked by an independent second implementation.</li>
          <li><b>Every fact quotes its source.</b> A quote not found on the cited page, a document of another supplier, an
            objection not sent by the buyer, or injected instructions were refused before anything was recorded.</li>
          <li><b>A person approved each action</b> in TrueForge, tied to the findings hash above; a change to any fact
            would have changed the hash and required approval again.</li>
        </ul>
      </section>
      {viewer}
    </main>
  );
}
