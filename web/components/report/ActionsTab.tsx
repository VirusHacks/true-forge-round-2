"use client";

// Everything the review could not finish on its own, in the order a CA would work through it, each with its deadline.
import { useState } from "react";
import { toast } from "sonner";
import { HelpTip } from "@/components/Guide";
import { Card, short } from "@/components/ui";
import { day, inr, type Report } from "@/lib/api";
import { daysTo, invoiceList, names, released } from "@/lib/derive";
import { sessionUrl } from "@/components/Session";

function letter(company: string, supplier: string, need: string, invoices: string) {
  return `Subject: Document needed for our year-end MSME review

Dear ${supplier},

For our year-end review of payments to micro and small enterprises, we need ${need} for: ${invoices}.

Until we receive it, we must hold these invoices in our review. Please reply with the document attached.

Regards,
Accounts, ${company}`;
}

function Due({ days }: { days: number | null }) {
  if (days == null) return null;
  return <span className={`due ${days < 0 ? "late" : days <= 15 ? "soon" : "okd"}`}>{days < 0 ? `${-days} days late` : days === 0 ? "due today" : `in ${days} days`}</span>;
}

export default function ActionsTab({ r }: { r: Report }) {
  const [copied, setCopied] = useState<string | null>(null);
  const [openBatch, setOpenBatch] = useState(false);
  const card = r.ui.card;
  const nm = names(r);
  const company = r.config.company?.name ?? "our company";
  const pay = released(r, "release_payment_batch");
  const filed = released(r, "file_return");
  const owed = r.result.invoices.filter((i) => i.s16_interest > 0).sort((a, b) => b.s16_interest - a.s16_interest);
  const asOf = r.config.as_of;

  async function copy(key: string, text: string) {
    await navigator.clipboard.writeText(text);
    setCopied(key);
    toast.success("Vendor document request email copied — paste it into your email client.");
    setTimeout(() => setCopied(null), 1800);
  }

  return (
    <div className="stack">
      <div className="section-title" style={{ marginTop: 0 }}>1 · Ask suppliers for what is missing</div>
      {card.held.length === 0 ? (
        <div className="card pad"><span className="badge b-ok">✓ Nothing held</span> <span className="muted">Every invoice could be decided from the evidence.</span></div>
      ) : (
        <ul className="actions-list">
          {card.held.map((h) => {
            const name = nm.get(h.vendor) ?? h.vendor;
            const key = h.vendor + h.reason;
            const invs = invoiceList(h.invoices);
            return (
              <li key={key} className="card action">
                <span className="a-ic" style={{ background: "var(--hold-soft)" }}>⏸</span>
                <div>
                  <b>{name}</b> <span className="chip">{h.reason.replace(/_/g, " ").toLowerCase()}</span>
                  <p>Needs <b>{h.resolve_with}</b> · held: {invs.length > 90 ? `${invs.slice(0, 88)}…` : invs}</p>
                </div>
                <button className="btn sm" onClick={() => copy(key, letter(company, name, h.resolve_with, invs))}>{copied === key ? "✓ Copied" : "Copy request email"}</button>
              </li>
            );
          })}
        </ul>
      )}

      <div className="section-title row" style={{ gap: 6 }}>2 · Release the payment batch <HelpTip glossary="findings_hash" /></div>
      <div className={`card action ${pay ? "done" : ""}`}>
        <span className="a-ic" style={{ background: pay ? "var(--ok-soft)" : "var(--brand-soft)" }}>{pay ? "✓" : "₹"}</span>
        <div>
          <b>Pay {r.batch.items.length} late invoice{r.batch.items.length === 1 ? "" : "s"}: {inr(r.batch.total)}</b>
          <p>{pay ? `Approved in TrueForge and released ${day(pay.at)}, tied to findings hash ${pay.hash.slice(0, 8)}.`
            : "Paying now stops s.16 interest from growing. A person approves the batch in the TrueForge session."}</p>
        </div>
        <div className="row" style={{ gap: 6 }}>
          {r.batch.items.length > 0 && <button className="btn sm" onClick={() => setOpenBatch(!openBatch)}>{openBatch ? "Hide" : "See"} invoices</button>}
          {!pay && r.session && <a className="btn sm dark" href={sessionUrl(r.session)} target="_blank" rel="noreferrer">Approve in TrueForge ↗</a>}
        </div>
      </div>
      {openBatch && (
        <Card bodyClass="" className="fade-in">
          <div className="table-wrap">
            <table className="tbl flush">
              <thead><tr><th>Invoice</th><th>Supplier</th><th>Due since</th><th className="num">Amount</th></tr></thead>
              <tbody>
                {r.batch.items.map((i) => (
                  <tr key={i.invoice_no}><td><b>{i.invoice_no}</b></td><td>{nm.get(i.vendor_id) ?? i.vendor_id}</td>
                    <td>{day(i.due_date)}</td><td className="num">{inr(i.amount)}</td></tr>
                ))}
                <tr className="total"><td colSpan={3}>Payment batch</td><td className="num">{inr(r.batch.total)}</td></tr>
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <div className="section-title row" style={{ gap: 6 }}>3 · File returns and the audit schedule <HelpTip glossary="msme1_v3" /></div>
      {r.filing ? (
        <div className={`card action ${filed ? "done" : ""}`}>
          <span className="a-ic" style={{ background: filed ? "var(--ok-soft)" : "var(--bad-soft)" }}>{filed ? "✓" : "🧾"}</span>
          <div>
            <b>Form MSME-1 · {r.filing.period.split(" to ").map(day).join(" – ")}</b>
            <p>{r.filing.items.length} invoice{r.filing.items.length === 1 ? "" : "s"} unpaid more than 45 days, {inr(r.filing.total_due)} · due {day(r.filing.due_by)}
              {r.filing.not_included_held_invoices ? ` · ${r.filing.not_included_held_invoices} held invoices not in it yet` : ""}</p>
          </div>
          {filed ? <span className="badge b-ok">Filed {day(filed.at)} (mock)</span> : <Due days={daysTo(r.filing.due_by, asOf)} />}
        </div>
      ) : <div className="card pad muted">No MSME-1 return is due.</div>}
      <div className="card action">
        <span className="a-ic" style={{ background: "var(--ok-soft)" }}>✓</span>
        <div>
          <b>Tax-audit schedule ready</b>
          <p>Form 3CD clause 22 / Form No. 26: {r.batch.tax_audit_schedule?.disallowed_invoices ?? 0} invoices, {short(r.batch.tax_audit_schedule?.disallowed_total ?? r.result.disallowed_total)}.</p>
        </div>
        <span className="badge b-ok">in the audit pack</span>
      </div>

      <div className="section-title row" style={{ gap: 6 }}>4 · Interest owed to suppliers (memo) <HelpTip glossary="s16_interest" /></div>
      <Card sub="MSMED s.16: compound interest at three times the RBI bank rate, monthly rests. Payable to the supplier and never deductible (s.23)." bodyClass="">
        {owed.length === 0 ? <p className="empty" style={{ padding: 18 }}>No interest owed.</p> : (
          <div className="table-wrap">
            <table className="tbl flush">
              <thead><tr><th>Invoice</th><th>Supplier</th><th>Due</th><th className="num">Interest</th></tr></thead>
              <tbody>
                {owed.slice(0, 10).map((i) => (
                  <tr key={i.invoice_no}><td><b>{i.invoice_no}</b></td><td>{nm.get(i.vendor_id) ?? i.vendor_id}</td><td>{day(i.due_date)}</td>
                    <td className="num neg">{inr(i.s16_interest)}</td></tr>
                ))}
                <tr className="total"><td colSpan={3}>Total{owed.length > 10 ? ` (${owed.length} invoices)` : ""}</td><td className="num neg">{inr(r.result.s16_interest_total)}</td></tr>
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
