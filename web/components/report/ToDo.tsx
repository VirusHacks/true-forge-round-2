"use client";

// What a person still has to do, in the order it helps most: ask for what is missing, pay what is overdue, file the form.
import { Check, Copy, ExternalLink, Mail } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { ActorIcon } from "@/components/icons";
import { More, Note, plural, Section } from "@/components/ui";
import { clock, day, daysBetween, inr, type Report } from "@/lib/api";
import { entry, heldBills, names } from "@/lib/derive";
import { reasonText } from "@/lib/plain";
import { sessionUrl } from "@/lib/trueforge";
import type { Go } from "./ReportPage";

const letter = (company: string, supplier: string, need: string, bills: string) => `Dear ${supplier},

For our year-end review of payments to micro and small enterprises, we need ${need} for: ${bills}.

Until we receive it, we have to hold these bills in our review. Please reply with the document attached.

Regards,
Accounts, ${company}`;
const SUBJECT = "Document needed for our year-end MSME review";

export default function ToDo({ r, go }: { r: Report; go: Go }) {
  const nm = names(r), card = r.ui.card, company = r.config.company?.name ?? "our company";
  const pay = entry(r, "release_payment_batch"), file = entry(r, "file_return");
  const owed = r.result.invoices.filter((i) => i.s16_interest > 0).sort((a, b) => b.s16_interest - a.s16_interest);
  const left = r.filing && r.config.as_of ? daysBetween(r.config.as_of, r.filing.due_by) : null;
  const ask = r.session ? <a className="btn person sm" href={sessionUrl(r.session)} target="_blank" rel="noreferrer">Approve in TrueForge<ExternalLink size={14} aria-hidden="true" /></a> : null;
  const [sent, setSent] = useState<string | null>(null);
  const copy = async (key: string, text: string) => {
    try { await navigator.clipboard.writeText(`Subject: ${SUBJECT}\n\n${text}`); setSent(key); toast.success("Letter copied", { description: "Paste it into an email to the supplier." }); }
    catch { toast.error("The browser did not allow copying", { description: "Open the letter below and select its text." }); }
  };
  return (
    <>
      <Section title="Ask for documents" help="held" note={card.held.length ? "A held bill cannot be decided until its document arrives. Then run the review again." : undefined}>
        {card.held.length === 0 ? <Note tone="ok" title="Nothing is held">Every bill could be decided from the papers on file.</Note> : (
          <ul className="todo">
            {card.held.map((h) => {
              const name = nm.get(h.vendor) ?? h.vendor, key = h.vendor + h.reason, bills = heldBills(r, h), text = letter(company, name, h.resolve_with, bills.join(", "));
              return (
                <li key={key}>
                  <div>
                    <h3><button type="button" className="link" onClick={() => go({ tab: "suppliers", supplier: h.vendor, bill: null, show: null })}>{name}</button></h3>
                    <p>{reasonText(h.reason)}. To settle it, get {h.resolve_with}.</p>
                    <p>{bills.length === 1 ? `Bill ${bills[0]} is held.` : `${plural(bills.length, "bill")} held: ${bills.slice(0, 5).join(", ")}${bills.length > 5 ? ` and ${bills.length - 5} more` : ""}.`}</p>
                  </div>
                  <div className="row">
                    <button type="button" className="btn sm" onClick={() => copy(key, text)}>{sent === key ? <Check size={15} aria-hidden="true" /> : <Copy size={15} aria-hidden="true" />}Copy the letter</button>
                    <a className="btn sm" href={`mailto:?subject=${encodeURIComponent(SUBJECT)}&body=${encodeURIComponent(text)}`}><Mail size={15} aria-hidden="true" />Open in email</a>
                  </div>
                  <div className="full"><More label="Read the letter"><pre className="letter-x">{text}</pre></More></div>
                </li>
              );
            })}
          </ul>
        )}
      </Section>

      <Section title="Pay what is overdue" note="Interest stops on the day a supplier is paid. Here the payment itself is simulated.">
        <ul className="todo">
          <li className={pay ? "done" : ""}>
            <div>
              <h3>{r.batch.items.length ? `${plural(r.batch.items.length, "overdue bill")}, ${inr(r.batch.total)}` : "No overdue bill is left to pay"}</h3>
              {pay ? <p className="sign yes" style={{ display: "inline-flex" }}><ActorIcon actor="person" size={17} /><b>Payment batch approved on {day(pay.at)}, {clock(pay.at)}</b></p> : <p>The payment batch has no approval. {r.session ? "A person approves or declines it in the TrueForge session." : "This review was run without a TrueForge session, so nobody was asked."}</p>}
            </div>
            <div className="row">{!pay && ask}</div>
            {r.batch.items.length > 0 && (
              <div className="full"><More label="See the bills" open={r.batch.items.length < 6}>
                <div className="tbl-wrap" style={{ marginTop: 8, boxShadow: "none" }}>
                  <table className="tbl">
                    <thead><tr><th>Bill</th><th>Supplier</th><th>Due since</th><th className="r">To pay</th></tr></thead>
                    <tbody>{r.batch.items.map((i) => <tr key={i.invoice_no}><td><b>{i.invoice_no}</b></td><td>{nm.get(i.vendor_id) ?? i.vendor_id}</td><td className="nowrap">{day(i.due_date)}</td><td className="r">{inr(i.amount)}</td></tr>)}</tbody>
                    <tfoot><tr><td colSpan={3}>Payment batch</td><td className="r">{inr(r.batch.total)}</td></tr></tfoot>
                  </table>
                </div>
              </More></div>
            )}
          </li>
        </ul>
      </Section>

      <Section title="File and report" help="msme1_v3" note="Here the filing itself is simulated.">
        <ul className="todo">
          {r.filing ? (
            <li className={file ? "done" : ""}>
              <div>
                <h3>Form MSME-1, {r.filing.period.split(" to ").map((d) => day(d)).join(" to ")}</h3>
                <p>{r.filing.items.length ? `Lists ${plural(r.filing.items.length, "bill")} unpaid for more than 45 days, ${inr(r.filing.total_due)} in all.` : "No bill has to be listed for this half-year."}{r.filing.not_included_held_invoices ? ` ${plural(r.filing.not_included_held_invoices, "held bill")} ${r.filing.not_included_held_invoices === 1 ? "is" : "are"} not in it yet.` : ""}</p>
                {file ? <p className="sign yes" style={{ display: "inline-flex" }}><ActorIcon actor="person" size={17} /><b>Approved on {day(file.at)}, {clock(file.at)}</b></p>
                  : <p className={`when ${left !== null && left < 0 ? "late" : left !== null && left <= 15 ? "soon" : ""}`}>Due by {day(r.filing.due_by)}{left === null ? "" : left < 0 ? `, ${plural(-left, "day")} before this review` : `, ${plural(left, "day")} after this review`}</p>}
              </div>
              <div className="row">{!file && ask}<button type="button" className="btn sm" onClick={() => go({ tab: "audit" })}>See the form</button></div>
            </li>
          ) : <li className="done"><div><h3>Form MSME-1 is not needed</h3><p>No covered supplier was left unpaid for more than 45 days in this half-year.</p></div><span /></li>}
          <li>
            <div><h3>Tax-audit schedule</h3><p>{plural(r.batch.tax_audit_schedule?.disallowed_invoices ?? 0, "bill")}, {inr(r.batch.tax_audit_schedule?.disallowed_total ?? r.result.disallowed_total)}, for Form 3CD clause 22 or Form 26. Hand it to the auditor with the audit pack.</p></div>
            <div className="row"><button type="button" className="btn sm" onClick={() => go({ tab: "audit" })}>See the schedule</button></div>
          </li>
        </ul>
      </Section>

      <Section title="Interest to set aside" help="s16_interest" note="Owed to the suppliers even if they never ask. Compound, at three times the bank rate, and never deductible.">
        {owed.length === 0 ? <p className="muted">No interest is owed.</p> : (
          <div className="tbl-wrap">
            <table className="tbl">
              <thead><tr><th>Bill</th><th>Supplier</th><th>Was due</th><th className="r">Interest</th></tr></thead>
              <tbody>{owed.slice(0, 12).map((i) => <tr key={i.invoice_no}><td><b>{i.invoice_no}</b></td><td>{nm.get(i.vendor_id) ?? i.vendor_id}</td><td className="nowrap">{day(i.due_date)}</td><td className="r">{inr(i.s16_interest)}</td></tr>)}</tbody>
              <tfoot><tr><td colSpan={3}>{owed.length > 12 ? `All ${owed.length} bills. The other ${owed.length - 12} are in the CSV file` : "Total"}</td><td className="r">{inr(r.result.s16_interest_total)}</td></tr></tfoot>
            </table>
          </div>
        )}
      </Section>
    </>
  );
}
