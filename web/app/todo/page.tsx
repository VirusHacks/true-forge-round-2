"use client";

import Link from "next/link";
import { useState } from "react";
import { day, inr } from "@/lib/api";
import { invoiceList, names, released } from "@/lib/derive";
import { useReport } from "@/lib/report";

function letter(company: string, supplier: string, need: string, invoices: string) {
  return `Subject: Document needed for our year-end MSME review

Dear ${supplier},

For our year-end review of payments to micro and small enterprises, we need ${need} for: ${invoices}.

Until we receive it, we must hold these invoices in our review. Please reply with the document attached.

Regards,
Accounts, ${company}`;
}

export default function ToDo() {
  const { report: r } = useReport();
  const [copied, setCopied] = useState<string | null>(null);
  if (!r) return <main className="page"><p className="empty">No review to show yet.</p></main>;
  const card = r.ui.card;
  const nm = names(r);
  const company = r.config.company?.name ?? "our company";
  const pay = released(r, "release_payment_batch");
  const filed = released(r, "file_return");
  const owed = r.result.invoices.filter((i) => i.s16_interest > 0).sort((a, b) => b.s16_interest - a.s16_interest);

  async function copy(key: string, text: string) {
    await navigator.clipboard.writeText(text);
    setCopied(key);
    setTimeout(() => setCopied(null), 1800);
  }

  return (
    <main className="page">
      <h1>To do before you close the books</h1>
      <p className="lead">Everything the review could not finish on its own, with what resolves it.</p>

      <section>
        <h2>Documents to request <small>{card.held.length} supplier{card.held.length === 1 ? "" : "s"}</small></h2>
        {card.held.length === 0 ? <p className="empty">Nothing is held. Every invoice could be decided from the evidence.</p> : (
          <ul className="tasks">
            {card.held.map((h) => {
              const name = nm.get(h.vendor) ?? h.vendor;
              const key = h.vendor + h.reason;
              return (
                <li key={key}>
                  <div>
                    <b>{name}</b> <small>{h.vendor} · {h.reason.replace(/_/g, " ").toLowerCase()}</small>
                    <p>Needs {h.resolve_with}.</p>
                    <small>Held invoices: {invoiceList(h.invoices)}</small>
                  </div>
                  <button className="secondary" onClick={() => copy(key, letter(company, name, h.resolve_with, invoiceList(h.invoices)))}>
                    {copied === key ? "Copied" : "Copy request email"}
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section className="two">
        <div>
          <h2>Payments to release <small>{pay ? "approved" : "waiting for approval"}</small></h2>
          {r.batch.items.length === 0 ? <p className="empty">No late invoice is unpaid.</p> : (
            <table className="grid compact">
              <thead><tr><th>Invoice</th><th>Supplier</th><th>Due since</th><th className="num">Amount</th></tr></thead>
              <tbody>
                {r.batch.items.map((i) => (
                  <tr key={i.invoice_no}><td><b>{i.invoice_no}</b></td><td>{nm.get(i.vendor_id) ?? i.vendor_id}</td>
                    <td>{day(i.due_date)}</td><td className="num fig">{inr(i.amount)}</td></tr>
                ))}
                <tr className="total"><td colSpan={3}>Payment batch</td><td className="num fig">{inr(r.batch.total)}</td></tr>
              </tbody>
            </table>
          )}
          <p className="note">{pay ? `Released ${day(pay.at)}, after a person approved it in TrueForge.` :
            <>A person approves the batch in the TrueForge session. <Link href="/review">Open the review</Link></>}</p>
        </div>
        <div>
          <h2>Returns to file</h2>
          {r.filing ? (
            <ul className="tasks">
              <li className={filed ? "done" : ""}>
                <div>
                  <b>Form MSME-1 · {r.filing.period.split(" to ").map(day).join(" – ")}</b>
                  <p>Due {day(r.filing.due_by)}{r.filing.late_at_review ? " (already past at the review date)" : ""}.{" "}
                    {r.filing.items.length} invoice{r.filing.items.length === 1 ? "" : "s"} unpaid more than 45 days, {inr(r.filing.total_due)}.</p>
                  <small>{filed ? `Filed ${day(filed.at)} (mock filing).` : "Waiting for approval in TrueForge."}
                    {r.filing.not_included_held_invoices ? ` ${r.filing.not_included_held_invoices} held invoices are not in it yet.` : ""}</small>
                </div>
              </li>
            </ul>
          ) : <p className="empty">No return due.</p>}

          <h2>Interest owed to suppliers <small>MSMED s.16 · memo</small></h2>
          {owed.length === 0 ? <p className="empty">No interest owed.</p> : (
            <table className="grid compact">
              <tbody>
                {owed.slice(0, 8).map((i) => (
                  <tr key={i.invoice_no}><td><b>{i.invoice_no}</b><small>{nm.get(i.vendor_id) ?? i.vendor_id}</small></td>
                    <td className="num fig neg">{inr(i.s16_interest)}</td></tr>
                ))}
                <tr className="total"><td>Total</td><td className="num fig neg">{inr(r.result.s16_interest_total)}</td></tr>
              </tbody>
            </table>
          )}
        </div>
      </section>
    </main>
  );
}
