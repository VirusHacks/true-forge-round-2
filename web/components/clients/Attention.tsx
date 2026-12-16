"use client";

// What needs doing for this client, the most urgent first: what is late, what falls due, what waits for a document,
// which emails to read, and what comes after.
import { Check, Copy, Mail, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Dialog } from "@/components/Dialog";
import { Cites, useSource } from "@/components/Evidence";
import { HelpTip } from "@/components/Guide";
import { Failed, More, Note, plural, Section, Skeleton } from "@/components/ui";
import { day, dayShort, daysBetween, inr } from "@/lib/api";
import { clients, type Client, type Item, type MonthlySummary } from "@/lib/clients";
import { reasonText } from "@/lib/plain";
import { Field, sentence, tie, when, type Got } from "./parts";
import { Halves, monthName, Year } from "./Year";

type Bill = Item & { acceptance_date?: string; credit_days?: number };
type Done = { title: string; text: string };

const GROUPS: { kind: Item["kind"]; title: string; note: (lead: number) => string }[] = [
  { kind: "overdue", title: "Overdue", note: () => "Past the legal due date. Interest is added every day until the supplier is paid." },
  { kind: "due_soon", title: "Due soon", note: (lead) => `Due within ${plural(lead, "day")}. Paid by then, a bill owes no interest and keeps its deduction.` },
  { kind: "needs_evidence", title: "Documents missing", note: () => "These bills wait. Their due date cannot be worked out until the document arrives." },
  { kind: "review_email", title: "Emails to read", note: () => "An email may move a due date. Until it is read, the earliest date is used." },
];

const SUBJECT = "Document needed for our MSME payment records";
const letter = (company: string, i: Item) => {
  const bills = (i.invoices ?? (i.invoice_no ? [i.invoice_no] : [])).join(", ");
  return `Dear ${i.vendor},

To pay you within the time the law sets for micro and small enterprises, we need a document for ${bills.includes(",") ? "bills" : "bill"} ${bills}:

${sentence(i.action)}

Please reply with the document attached, as a PDF or a clear photo.

Regards,
Accounts, ${company}`;
};

export default function Attention({ c, mo, month, setMonth, retryMonthly, refresh }: {
  c: Client; mo: Got<MonthlySummary> | null; month: string | null; setMonth: (m: string | null) => void;
  retryMonthly: () => void; refresh: () => Promise<void>;
}) {
  const s = c.status, lead = c.settings.alerts.lead_days;
  const [paying, setPaying] = useState<Bill | null>(null);
  const [notSmall, setNotSmall] = useState<Item | null>(null);
  const [done, setDone] = useState<Done | null>(null);
  const inMonth = (i: Item) => !month || (i.invoice_date ?? "").startsWith(month);
  const groups = GROUPS.map((g) => ({ ...g, items: (s?.items ?? []).filter((i) => i.kind === g.kind && inMonth(i)) }));
  const upcoming = (s?.upcoming ?? []).filter(inMonth);
  const open = groups.reduce((n, g) => n + g.items.length, 0);
  const finish = (d: Done) => { setDone(d); toast.success(d.title, { description: d.text }); window.dispatchEvent(new Event("cd:notifications-refresh")); };

  return (
    <>
      <Section title="The year" help="monthly_bar" tour="client-monthly"
        note={mo?.data ? `Money billed each month of ${mo.data.tax_year.label}, and how much is still unpaid. Choose a month to see only its bills.` : undefined}>
        {!mo ? <Skeleton h={200} />
          : mo.error ? <Failed what="The months of this year" error={mo.error} retry={retryMonthly} />
          : mo.data && !mo.data.months.some((m) => m.invoices) ? <p className="muted">No bill is dated in this year yet. Each month fills in as bills arrive.</p>
          : mo.data && (
            <div className="stack">
              <Year months={mo.data.months} month={month} onPick={setMonth} />
              <Halves h1={mo.data.msme1.h1} h2={mo.data.msme1.h2} />
            </div>
          )}
      </Section>

      <div data-tour="client-todos" className="cl-todos">
        {(month || done) && (
          <div className="cl-status">
            {month && (
              <Note title={`Showing bills dated ${monthName(month)} only`} live
                action={<button type="button" className="btn sm" onClick={() => setMonth(null)}><X size={15} aria-hidden="true" />Show every month</button>}>
                {`${plural(open + upcoming.length, "open bill")} from that month. Bills of other months are hidden, not settled.`}
              </Note>
            )}
            {done && <Note tone="ok" title={done.title} live action={<button type="button" className="btn sm quiet" onClick={() => setDone(null)}>Dismiss</button>}>{done.text}</Note>}
          </div>
        )}

        {s && s.fatal.length > 0 && (
          <Section title="Cannot read the books">
            <Note tone="bad" title="The client's files could not be read, so nothing below can be trusted">
              <ul className="cl-list">{s.fatal.map((p, i) => <li key={i}>{p}</li>)}</ul>
            </Note>
          </Section>
        )}
        {s && s.problems.length > 0 && (
          <Section title="Rows set aside">
            <Note tone="hold" title={`${plural(s.problems.length, "row")} could not be used`}>
              <ul className="cl-list">{s.problems.map((p, i) => <li key={i}>{p}</li>)}</ul>
            </Note>
          </Section>
        )}

        {!s ? (
          <Section title="Needs attention"><Note title="This client has not been checked yet">Use Check now at the top to work out every due date from the files on record.</Note></Section>
        ) : open === 0 ? (
          <Section title="Needs attention">
            <Note tone="ok" title={month ? `Nothing open from ${monthName(month)}` : "Nothing needs you today"}>
              {month ? "No bill dated that month is late, due soon, or waiting for a document." : s.invoices ? `No bill is late or due within ${plural(lead, "day")}, and no document is missing.` : "There are no bills on file yet. Add a bill, upload monthly files or link Tally under Books and intake."}
            </Note>
          </Section>
        ) : groups.filter((g) => g.items.length).map((g) => (
          <Section key={g.kind} title={<>{g.title} <span className="cl-n">{g.items.length}</span></>} note={g.note(lead)} help={g.kind === "needs_evidence" ? "held" : g.kind === "overdue" ? "overdue_client" : g.kind === "due_soon" ? "due_soon_client" : undefined}>
            <ul className="cl-todo">
              {g.items.map((i) => <Row key={i.key} i={i as Bill} c={c} onPay={setPaying} onNotSmall={setNotSmall} />)}
            </ul>
          </Section>
        ))}

        {s && upcoming.length > 0 && (
          <Section title={<>Coming up <span className="cl-n">{upcoming.length}</span></>} note="Unpaid and not yet due. Mark one as paid once the money has gone.">
            <Upcoming list={upcoming as Bill[]} onPay={setPaying} />
          </Section>
        )}
      </div>

      <Pay bill={paying} c={c} onClose={() => setPaying(null)} onDone={async (d) => { await refresh(); finish(d); }} />
      <NotSmall item={notSmall} c={c} onClose={() => setNotSmall(null)} onDone={async (d) => { await refresh(); finish(d); }} />
    </>
  );
}

function Row({ i, c, onPay, onNotSmall }: { i: Bill; c: Client; onPay: (i: Bill) => void; onNotSmall: (i: Item) => void }) {
  const open = useSource();
  const [copied, setCopied] = useState(false);
  const money = i.unpaid ?? i.amount, bills = i.invoices ?? (i.invoice_no ? [i.invoice_no] : []);
  const pay = (i.kind === "overdue" || i.kind === "due_soon") && !!i.invoice_no;
  const why = i.kind === "needs_evidence" ? sentence(reasonText(i.reason)) : sentence(i.why);
  const text = letter(c.settings.name, i);
  const copy = async () => {
    try { await navigator.clipboard.writeText(`Subject: ${SUBJECT}\n\n${text}`); setCopied(true); toast.success("Letter copied", { description: `Paste it into an email to ${i.vendor}. Nothing has been sent.` }); }
    catch { toast.error("The browser did not allow copying", { description: "Open the letter below and select its text." }); }
  };
  return (
    <li className={`cl-item k-${i.kind}`}>
      <div className="what">
        <h3>{i.vendor}</h3>
        <p className="bills">{i.invoice_no ? <>Bill <span className="code">{i.invoice_no}</span>{i.invoice_date ? `, dated ${day(i.invoice_date)}` : ""}</> : `${bills.length === 1 ? "Bill" : `${bills.length} bills:`} ${bills.slice(0, 4).join(", ")}${bills.length > 4 ? ` and ${bills.length - 4} more` : ""}`}</p>
        <p className="why">{why}{i.kind === "needs_evidence" && i.why ? ` ${sentence(i.why)}` : ""}</p>
        <p className="fix"><b>To settle it</b> {sentence(i.action)}</p>
      </div>
      <div className="cl-amtcol">
        {money ? <b className={`num amt ${i.kind === "overdue" ? "bad" : ""}`}>{inr(money)}</b> : null}
        {money && i.unpaid != null && i.unpaid !== i.amount ? <small>unpaid of {inr(i.amount)}</small> : null}
        {i.due_date && (
          <small className={i.kind === "overdue" ? "late" : ""}>
            {i.kind === "overdue" ? "Was due" : "Due"} <span className={i.provisional ? "pencil" : ""}>{day(i.due_date)}</span>
            <span className="d">{when(i.days)}{i.provisional ? ", at the earliest" : ""}</span>
          </small>
        )}
        {i.kind === "overdue" && i.interest ? <small>Interest so far {inr(i.interest)}</small> : null}
      </div>
      {i.acceptance_date && i.due_date && (i.kind === "overdue" || i.kind === "due_soon") && <DayLine i={i} today={c.status?.as_of ?? c.today} />}
      <div className="cl-acts-row">
        {pay && <button type="button" className="btn sm" onClick={() => onPay(i)}><Check size={15} aria-hidden="true" />Mark as paid</button>}
        {i.kind === "needs_evidence" && <>
          <button type="button" className="btn sm" onClick={copy}>{copied ? <Check size={15} aria-hidden="true" /> : <Copy size={15} aria-hidden="true" />}Copy the letter</button>
          <a className="btn sm" href={`mailto:?subject=${encodeURIComponent(SUBJECT)}&body=${encodeURIComponent(text)}`}><Mail size={15} aria-hidden="true" />Open in email</a>
        </>}
        {i.can_mark_not_msme && <button type="button" className="btn sm quiet" onClick={() => onNotSmall(i)}>Not a small supplier</button>}
        {i.kind === "review_email" && i.cite[0] && <button type="button" className="btn sm" onClick={() => open(i.cite[0])}><Mail size={15} aria-hidden="true" />Read the email</button>}
        <Cites cites={i.cite.filter((x) => x.doc_id)} max={3} />
      </div>
      {i.kind === "needs_evidence" && <div className="full"><More label="Read the letter"><pre className="cl-letter">{`Subject: ${SUBJECT}\n\n${text}`}</pre></More></div>}
    </li>
  );
}

/** The bill's days: accepted, due, and where today falls. */
function DayLine({ i, today }: { i: Bill; today: string }) {
  const from = i.acceptance_date!, due = daysBetween(from, i.due_date!), now = daysBetween(from, today);
  const last = Math.max(due, now, 1), pct = (x: number) => Math.min(100, Math.max(0, (x / last) * 100));
  const late = now > due;
  const place = (x: number) => (pct(x) < 14 ? "at-start" : pct(x) > 86 ? "at-end" : "at-mid");
  return (
    <div className="cl-days" role="img" aria-label={`Accepted ${day(from)}. ${i.credit_days ? `${plural(i.credit_days, "day")} allowed, so due` : "Due"} ${day(i.due_date)}. ${late ? `${plural(now - due, "day")} late` : `${plural(due - now, "day")} left`} on ${day(today)}.`}>
      <div className="up">
        <span className="at-start" style={{ left: 0 }}><b>Accepted {dayShort(from)}</b></span>
        <span className={place(now)} style={{ left: `${pct(now)}%` }}><b>{today === i.acceptance_date ? "Today" : `Checked ${dayShort(today)}`}</b></span>
      </div>
      <div className="t">
        <i className="ok" style={{ width: `${pct(due)}%` }} />
        {late && <i className="late" style={{ left: `${pct(due)}%`, width: `${pct(now) - pct(due)}%` }} />}
        <i className="k" style={{ left: 0 }} /><i className="k" style={{ left: `${pct(due)}%` }} />
        <i className="now" style={{ left: `${pct(now)}%` }} />
      </div>
      <div className="down">
        <span className={place(due)} style={{ left: `${pct(due)}%` }}><b>Due {dayShort(i.due_date)}</b>{i.credit_days ? `${plural(i.credit_days, "day")} allowed` : ""}</span>
      </div>
    </div>
  );
}

function Upcoming({ list, onPay }: { list: Bill[]; onPay: (i: Bill) => void }) {
  const [all, setAll] = useState(false);
  const shown = all ? list : list.slice(0, 8);
  return (
    <div className="tbl-wrap">
      <table className="tbl cl-up">
        <thead><tr><th>Due</th><th>Supplier</th><th>Bill</th><th className="r">Unpaid</th><th><span className="sr">Action</span></th></tr></thead>
        <tbody>
          {shown.map((u) => (
            <tr key={u.key ?? u.invoice_no}>
              <td className="nowrap"><span className={u.provisional ? "pencil" : ""}>{day(u.due_date)}</span><small className="dim">{when(u.days)}{u.provisional ? ", at the earliest" : ""}</small></td>
              <td>{u.vendor}</td>
              <td className="code">{u.invoice_no}</td>
              <td className="r">{inr(u.unpaid ?? u.amount)}</td>
              <td className="r">{u.invoice_no && <button type="button" className="btn sm" onClick={() => onPay(u)}>Mark as paid</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {list.length > 8 && <div className="cl-more"><button type="button" className="btn sm" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${list.length}`}</button></div>}
    </div>
  );
}

const REF = /^[A-Za-z0-9/-]{6,40}$/;

function Pay({ bill, c, onClose, onDone }: { bill: Bill | null; c: Client; onClose: () => void; onDone: (d: Done) => Promise<void> }) {
  const [f, setF] = useState({ date: "", amount: "", utr: "" });
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [fail, setFail] = useState<string | null>(null);
  const [was, setWas] = useState<string | null>(null);
  const due = bill ? bill.unpaid ?? bill.amount : 0;
  if (bill && was !== bill.key) {                                           // a new bill opens with its own sensible values
    setWas(bill.key); setF({ date: c.today, amount: String(due || ""), utr: "" }); setTried(false); setFail(null); setBusy(false);
  }
  const amt = Number(f.amount);
  const errors = {
    date: !f.date ? "Give the day the money was paid." : f.date > c.today ? "The payment day cannot be after today." : bill?.invoice_date && f.date < bill.invoice_date ? `The bill is dated ${day(bill.invoice_date)}. A payment cannot come before it.` : "",
    amount: !f.amount ? "Give the amount paid." : !(amt > 0) || !Number.isFinite(amt) ? "The amount must be more than zero." : amt > due ? `Only ${inr(due)} is unpaid on this bill.` : "",
    utr: f.utr.trim() && !REF.test(f.utr.trim()) ? "A bank reference has 6 to 40 letters and digits, such as NEFT26121500918." : "",
  };
  const show = (k: keyof typeof errors) => (tried ? errors[k] : "");
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!bill) return;
    setTried(true);
    const first = (Object.keys(errors) as (keyof typeof errors)[]).find((k) => errors[k]);
    if (first) { document.getElementById(`pay-${first}`)?.focus(); return; }
    setBusy(true); setFail(null);
    try {
      await clients.markPaid(c.id, { invoice_no: bill.invoice_no!, vendor_id: bill.vendor_id, paid_date: f.date, amount: Math.round(amt), reference_utr: f.utr.trim() });
      onClose();
      await onDone({ title: "Marked as paid", text: `${bill.invoice_no} from ${bill.vendor}: ${inr(amt)} paid on ${day(f.date)}${amt < due ? `. ${inr(due - amt)} is still unpaid` : ""}. Due dates and alerts were checked again.` });
    } catch (err) { setFail((err as Error).message); setBusy(false); }
  }
  return (
    <Dialog open={!!bill} onClose={onClose} kind="mid" width={560} title={bill ? `Mark ${bill.invoice_no} as paid` : "Mark as paid"}
      sub={bill ? `${bill.vendor}. ${inr(due)} unpaid${bill.due_date ? `, due ${day(bill.due_date)}` : ""}.` : undefined}
      footer={<>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
        <button type="submit" form="pay-form" className="btn primary" disabled={busy}>{busy ? <><span className="spin" aria-hidden="true" />Marking as paid</> : "Mark as paid"}</button>
      </>}>
      <form id="pay-form" className="cl-form" onSubmit={submit} noValidate>
        <p className="muted">Record a payment that has already been made. No money moves from here. Interest stops on the day paid. <HelpTip glossary="mark_paid" /></p>
        {fail && <Note tone="bad" title="The payment was not recorded">{`${fail} Nothing was changed.`}</Note>}
        <div className="cl-grid2">
          <Field id="pay-date" label="Paid on" error={show("date")}>
            <input className="input" type="date" {...tie("pay-date", show("date"))} max={c.today} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} />
          </Field>
          <Field id="pay-amount" label="Amount paid, in rupees" hint={amt > 0 && amt < due ? `A part payment. ${inr(due - amt)} stays unpaid.` : undefined} error={show("amount")}>
            <input className="input num" inputMode="numeric" {...tie("pay-amount", show("amount"), amt > 0 && amt < due)} value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value.replace(/[^\d.]/g, "") })} />
          </Field>
        </div>
        <Field id="pay-utr" label="Bank reference (UTR), if you have it" hint="Kept with the payment, so the auditor can match it to the bank statement." error={show("utr")}>
          <input className="input code" {...tie("pay-utr", show("utr"), true)} value={f.utr} onChange={(e) => setF({ ...f, utr: e.target.value.toUpperCase() })} placeholder="NEFT26121500918" spellCheck={false} />
        </Field>
      </form>
    </Dialog>
  );
}

function NotSmall({ item, c, onClose, onDone }: { item: Item | null; c: Client; onClose: () => void; onDone: (d: Done) => Promise<void> }) {
  const [why, setWhy] = useState("");
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [fail, setFail] = useState<string | null>(null);
  const [was, setWas] = useState<string | null>(null);
  if (item && was !== item.key) { setWas(item.key); setWhy(""); setTried(false); setFail(null); setBusy(false); }
  const error = why.trim().length < 12 ? "Write how you know, in a few words. It is kept on record for the auditor." : "";
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!item) return;
    setTried(true);
    if (error) { document.getElementById("ns-why")?.focus(); return; }
    setBusy(true); setFail(null);
    try {
      await clients.notMsme(c.id, item.vendor_id, why.trim());
      onClose();
      await onDone({ title: "Marked as not a small supplier", text: `${item.vendor}. Their bills are now outside the rule, and your reason is on record.` });
    } catch (err) { setFail((err as Error).message); setBusy(false); }
  }
  return (
    <Dialog open={!!item} onClose={onClose} kind="mid" width={560} title="Mark as not a small supplier" sub={item?.vendor}
      footer={<>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
        <button type="submit" form="ns-form" className="btn primary" disabled={busy}>{busy ? <><span className="spin" aria-hidden="true" />Saving</> : "Mark as not a small supplier"}</button>
      </>}>
      <form id="ns-form" className="cl-form" onSubmit={submit} noValidate>
        <p className="muted">Only do this if you know the supplier has no Udyam registration as a micro or small enterprise. Their bills then fall outside the payment rule, and stop waiting for a certificate.</p>
        {fail && <Note tone="bad" title="Nothing was changed">{fail}</Note>}
        <Field id="ns-why" label="How do you know?" error={tried ? error : ""} hint="For example: confirmed by their accounts team by phone on 14 December.">
          <textarea className="area" {...tie("ns-why", tried ? error : "", true)} value={why} onChange={(e) => setWhy(e.target.value)} />
        </Field>
      </form>
    </Dialog>
  );
}
