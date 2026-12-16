"use client";

// One paper for the tax audit, ready to print: the schedule, Form MSME-1, what is held, who approved what, and how the
// figures were made.
import { Download, ExternalLink, Printer } from "lucide-react";
import { useEffect } from "react";
import { Stamp } from "@/components/cc/CommandCenter";
import { Cites } from "@/components/Evidence";
import { HelpTip } from "@/components/Guide";
import { ActorIcon } from "@/components/icons";
import { Fig, Money, plural } from "@/components/ui";
import { clock, day, inr, reports, type Report } from "@/lib/api";
import { entry, heldBills, names } from "@/lib/derive";
import { reasonText } from "@/lib/plain";
import { sessionUrl } from "@/lib/trueforge";

const BUCKETS = [["paid_within_45_days", "Paid within 45 days"], ["paid_after_45_days", "Paid after 45 days"], ["outstanding_within_45_days", "Unpaid, within 45 days"], ["outstanding_over_45_days", "Unpaid for over 45 days"]] as const;

export default function AuditPack({ r, print, printed }: { r: Report; print: boolean; printed: () => void }) {
  const nm = names(r), sched = r.batch.tax_audit_schedule, dis = r.result.invoices.filter((i) => i.disallowed_amount > 0);
  const pay = entry(r, "release_payment_batch"), file = entry(r, "file_return");
  useEffect(() => {                                                        // asked for from the top of the page: print once the paper is drawn
    if (!print) return;
    const id = requestAnimationFrame(() => requestAnimationFrame(() => { window.print(); printed(); }));
    return () => cancelAnimationFrame(id);
  }, [print, printed]);
  return (
    <>
      <div className="pack-bar no-print">
        <span>One paper for the auditor. Every figure keeps its source.</span>
        <span className="row">
          <a className="btn sm" href={reports.exportUrl(r.id)}><Download size={15} aria-hidden="true" />Download CSV</a>
          <button type="button" className="btn primary sm" onClick={() => window.print()}><Printer size={15} aria-hidden="true" />Print or save as PDF</button>
        </span>
      </div>
      <article className="pack">
        <header className="pack-h">
          <div>
            <h2>Payments to micro and small suppliers</h2>
            <p>{r.config.company?.name ?? r.case_id}{r.config.tax_year ? `, year to ${day(r.config.tax_year.end)}` : ""}</p>
            <dl>
              {r.config.company?.gstin && <div><dt>GSTIN</dt><dd className="code">{r.config.company.gstin}</dd></div>}
              <div><dt>Books as of</dt><dd>{day(r.config.as_of)}</dd></div>
              <div><dt>Verified</dt><dd>{day(r.updated_at)}, {clock(r.updated_at)}</dd></div>
              <div><dt>Seal on the findings <span className="no-print"><HelpTip glossary="findings_hash" /></span></dt><dd className="code">{r.hash}</dd></div>
              <div><dt>Review</dt><dd className="code">{r.id}</dd></div>
              <div><dt>TrueForge session</dt><dd className="code">{r.session ? <a className="link" href={sessionUrl(r.session)} target="_blank" rel="noreferrer">{r.session} <ExternalLink size={12} aria-hidden="true" className="no-print" style={{ display: "inline" }} /></a> : "none, run without a session"}</dd></div>
            </dl>
          </div>
          {pay && file && <Stamp word="Approved" at={file.at} />}
        </header>

        <section>
          <h3>1. Tax-audit schedule</h3>
          <p>{sched?.section ?? "Income-tax Act 2025, section 37(2)(g)"}</p>
          <div className="figs">
            <Fig label="Cannot be deducted" value={<Money value={sched?.disallowed_total ?? r.result.disallowed_total} state="settled" />} note={plural(sched?.disallowed_invoices ?? dis.length, "bill")} />
            <Fig label="Extra tax this year" value={inr(sched?.tax_effect ?? r.result.tax_effect)} />
            <Fig label="Interest owed (memo)" value={inr(sched?.s16_interest_memo ?? r.result.s16_interest_total)} note="MSMED Act s.16. Never deductible (s.23)" />
          </div>
          <div className="tbl-wrap">
            <table className="tbl">
              <thead><tr><th>Bill</th><th>Supplier</th><th>Accepted</th><th>Due</th><th className="r">Amount</th><th className="r">Disallowed</th><th>Sources</th></tr></thead>
              <tbody>
                {dis.map((i) => <tr key={i.invoice_no}><td><b>{i.invoice_no}</b></td><td>{nm.get(i.vendor_id) ?? i.vendor_id}</td><td className="nowrap">{day(i.acceptance_date)}</td><td className="nowrap">{day(i.due_date)}</td><td className="r">{inr(i.amount)}</td><td className="r">{inr(i.disallowed_amount)}</td><td><Cites cites={i.citations} max={2} fact={`Behind ${i.invoice_no}`} /></td></tr>)}
                {!dis.length && <tr><td colSpan={7} className="muted">Nothing is disallowed.</td></tr>}
              </tbody>
              {dis.length > 0 && <tfoot><tr><td colSpan={5}>Total</td><td className="r">{inr(r.result.disallowed_total)}</td><td /></tr></tfoot>}
            </table>
          </div>
        </section>

        {r.filing && (
          <section>
            <h3>2. Form MSME-1</h3>
            <p>Version {r.filing.version?.replace(/^V/, "") ?? "3"}. {r.filing.period.split(" to ").map((d) => day(d)).join(" to ")}, due by {day(r.filing.due_by)}. {r.filing.filing_required === false ? "Nothing has to be reported for this half-year." : ""}{r.filing.not_included_held_invoices ? ` ${plural(r.filing.not_included_held_invoices, "held bill")} ${r.filing.not_included_held_invoices === 1 ? "is" : "are"} left out until resolved.` : ""}</p>
            {r.filing.v3_buckets && (
              <div className="four">
                {BUCKETS.map(([k, label]) => { const b = r.filing!.v3_buckets![k]; return b && <div key={k} className={k === "outstanding_over_45_days" && b.amount ? "hot" : ""}><small>{label}</small><b>{inr(b.amount)}</b><small>{plural(b.count, "bill")}</small></div>; })}
              </div>
            )}
            <div className="tbl-wrap">
              <table className="tbl">
                <thead><tr><th>Supplier</th><th>PAN</th><th>Bill</th><th>Due since</th><th>Reason for the delay</th><th className="r">Amount due</th></tr></thead>
                <tbody>
                  {r.filing.items.map((i) => <tr key={i.invoice_no}><td>{i.supplier}</td><td className="code">{i.pan ?? "–"}</td><td><b>{i.invoice_no}</b></td><td className="nowrap">{day(i.due_since)}</td><td className="muted">{i.reason_for_delay ?? "–"}</td><td className="r">{inr(i.amount_due)}</td></tr>)}
                  {!r.filing.items.length && <tr><td colSpan={6} className="muted">No bill was unpaid for more than 45 days.</td></tr>}
                </tbody>
                {r.filing.items.length > 0 && <tfoot><tr><td colSpan={5}>Total</td><td className="r">{inr(r.filing.total_due)}</td></tr></tfoot>}
              </table>
            </div>
            {!!r.filing.late_paid_items?.length && (
              <div className="tbl-wrap" style={{ marginTop: 18 }}>
                <table className="tbl">
                  <thead><tr><th>Paid after 45 days</th><th>PAN</th><th>Bill</th><th>Paid on</th><th className="r">Days from acceptance</th><th className="r">Amount paid</th></tr></thead>
                  <tbody>{r.filing.late_paid_items.map((i) => <tr key={`${i.invoice_no}${i.paid_on}`}><td>{i.supplier}</td><td className="code">{i.pan ?? "–"}</td><td><b>{i.invoice_no}</b></td><td className="nowrap">{day(i.paid_on)}</td><td className="r">{i.days_from_acceptance}</td><td className="r">{inr(i.amount_paid)}</td></tr>)}</tbody>
                </table>
              </div>
            )}
          </section>
        )}

        <section>
          <h3>{r.filing ? 3 : 2}. Bills held</h3>
          <p>Not decided, and not counted in any total above.</p>
          <div className="tbl-wrap">
            <table className="tbl">
              <thead><tr><th>Supplier</th><th>Why</th><th>Bills</th><th>What settles it</th></tr></thead>
              <tbody>
                {r.ui.card.held.map((h) => <tr key={h.vendor + h.reason}><td>{nm.get(h.vendor) ?? h.vendor}</td><td>{reasonText(h.reason)}</td><td>{heldBills(r, h).join(", ")}</td><td>{h.resolve_with}</td></tr>)}
                {!r.ui.card.held.length && <tr><td colSpan={4} className="muted">Nothing is held.</td></tr>}
              </tbody>
            </table>
          </div>
        </section>

        <section>
          <h3>{r.filing ? 4 : 3}. Approvals</h3>
          <p>Each approval names the seal it was given for. A changed fact changes the seal, and needs a new approval. Payments and filings are simulated.</p>
          <div className="tbl-wrap">
            <table className="tbl">
              <thead><tr><th>Approved</th><th>When</th><th className="r">Amount</th><th>Seal</th></tr></thead>
              <tbody>
                {r.ledger.map((l, i) => <tr key={i}><td><span className="sign yes"><ActorIcon actor="person" size={17} /><b>{l.action === "release_payment_batch" ? "Payment batch" : l.action === "file_return" ? `Form ${l.form ?? ""}` : l.action}</b></span></td><td className="nowrap">{day(l.at)}, {clock(l.at)}</td><td className="r">{inr(l.total ?? (l as { total_due?: number }).total_due)}</td><td className="code">{l.hash}</td></tr>)}
                {!r.ledger.length && <tr><td colSpan={4} className="muted">Nothing has been approved.</td></tr>}
              </tbody>
            </table>
          </div>
        </section>

        <section>
          <h3>{r.filing ? 5 : 4}. How these figures were made</h3>
          <ul className="method">
            <li><b>The AI worked out no figure</b><p>It read documents and recorded facts. The due dates, the tax and the interest were worked out by code, and checked by a second, separate calculation.</p></li>
            <li><b>Every fact quotes its source</b><p>A quote that is not on the page it names is refused. So are another supplier&apos;s document, and instructions hidden in a file.</p></li>
            <li><b>A person approves each action</b><p>In TrueForge, tied to the seal above. Nothing is paid or filed without it.</p></li>
          </ul>
        </section>
      </article>
    </>
  );
}
