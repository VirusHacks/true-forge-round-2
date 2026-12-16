"use client";

// The answer, and the pictures that explain it: what every bill came to, what the documents moved, who was paid late
// and how late, and what is left to do.
import { ArrowRight, ChevronRight } from "lucide-react";
import { useEffect, useState } from "react";
import { Cite } from "@/components/Evidence";
import { ActorIcon, StatusIcon } from "@/components/icons";
import { Empty, Fig, Money, plural, Section, short, STATUS } from "@/components/ui";
import { api, day, daysBetween, inr, type Investigation, type Report } from "@/lib/api";
import { byMonth, changes, entry, flows, lateness, names, reasonsFor, statusMix, suppliers, type Change } from "@/lib/derive";
import { count, reasonText } from "@/lib/plain";
import { Bars, Cols, Flow, Mix } from "./charts";
import type { Go } from "./ReportPage";

export default function Summary({ r, go }: { r: Report; go: Go }) {
  const sup = suppliers(r), mix = statusMix(r), bills = r.result.invoices;
  const held = mix.find((m) => m.status === "HELD")?.count ?? 0;
  const late = sup.filter((s) => s.disallowed > 0), [all, setAll] = useState(false);
  const moved = changes(r), bands = flows(r);
  const days = lateness(r), months = byMonth(r), past = months.slice(12);
  const pay = entry(r, "release_payment_batch"), file = entry(r, "file_return");
  const due = r.filing && r.config.as_of ? daysBetween(r.config.as_of, r.filing.due_by) : null;

  const [first, setFirst] = useState<Investigation["first_pass"] | null>(null);       // what the accounts alone gave
  useEffect(() => {
    const stop = new AbortController();
    setFirst(null);
    api.investigation(r.id, stop.signal).then((i) => setFirst(i.first_pass ?? null)).catch(() => {});
    return () => stop.abort();
  }, [r.id]);

  return (
    <>
      <Section title="What it costs" note={r.config.as_of ? `As the books stood on ${day(r.config.as_of)}.` : undefined}>
        <div className="figs">
          <Fig label="Extra tax this year" help="tax_effect" value={<Money value={r.result.tax_effect} state="settled" />}
            note={r.result.disallowed_total ? `${((r.config.tax_rate ?? 0) * 100).toFixed(3).replace(/\.?0+$/, "")}% of ${inr(r.result.disallowed_total)}. It comes back in the year the suppliers are paid.` : "Nothing is added to the profit."} />
          <Fig label="Interest owed to suppliers" help="s16_interest" value={<Money value={r.result.s16_interest_total} state="settled" />}
            note={r.result.s16_interest_total ? "The law adds it to every late payment by itself." : "No covered bill was paid late."} />
          <Fig label="Bills held" help="held" value={held} tone={held ? "hold" : undefined}
            note={held ? "Waiting for a document. The total can still move." : "Every bill could be decided."} />
          <Fig label="Bills checked" value={bills.length.toLocaleString("en-IN")} note={`From ${plural(new Set(bills.map((i) => i.vendor_id)).size, "supplier")}. Each has an answer, or a named reason to wait.`} />
        </div>
      </Section>

      <Section title="Every bill, by outcome" note="The wider the part, the more money in it. Choose one to see its suppliers." tour="report-split">
        <Mix mix={mix} onPick={(show) => go({ tab: "suppliers", show, supplier: null, bill: null })} />
      </Section>

      <Section title="What the documents changed" help="before_after" tour="report-before-after"
        note={moved.length ? "Pencil is the result from the accounts alone. Ink is the result once every certificate, order and email was read." : undefined}>
        <div className="flow-l top">
          <span><b>From the accounts alone</b></span>
          {first && <span>Cannot be deducted <span className="money pencil">{inr(first.disallowed_total)}</span></span>}
        </div>
        <Flow bands={bands}>
          <div className="flow-l end">
            <span><b>After the documents were read</b></span>
            <span>Cannot be deducted <Money value={r.result.disallowed_total} state="settled" /></span>
          </div>
        </Flow>
        {moved.length > 0 && <Moved r={r} list={moved} go={go} />}
      </Section>

      <Section title="Who was paid late" note={late.length ? "What cannot be deducted, by supplier. Choose one to see the proof." : undefined}
        action={late.length > 8 ? <button type="button" className="btn sm" onClick={() => setAll(!all)}>{all ? "Show the largest" : `Show all ${late.length}`}</button> : undefined}>
        {late.length ? <Bars items={(all ? late : late.slice(0, 8)).map((s) => ({ id: s.id, label: s.name, value: s.disallowed, note: `${plural(s.invoices.filter((i) => i.disallowed_amount > 0).length, "bill")} of ${s.invoices.length}. Interest owed ${inr(s.interest)}` }))} onPick={(supplier) => go({ tab: "suppliers", supplier, bill: null, show: null })} />
          : <Empty title="No supplier">{held ? "Nothing is disallowed so far. The held bills are still open." : "No covered bill crossed its due date and the close of the year unpaid."}</Empty>}
      </Section>

      {days.some((d) => d.value) && (
        <Section title="How late, and when" note="Covered bills only. The law allows the agreed days, at most 45, or 15 with no signed agreement.">
          <div className="cols2">
            <div><h3>Payments, by days after the due date</h3><Cols items={days.map((d, i) => ({ ...d, ok: i === 0 }))} /></div>
            <div><h3>What cannot be deducted, by the month it fell due</h3>
              {months.some((m) => m.value) ? <Cols items={months.map((m) => ({ ...m, sub: String(m.year) }))} /> : <p className="muted">Nothing, in any month.</p>}
              {past.some((m) => m.value) && <p className="dim" style={{ fontSize: "var(--t-xs)", marginTop: 8 }}>{past.map((m) => m.label).join(" and ")} {past[0].year} fell after the year closed. A bill due then and still not paid in time is disallowed as well.</p>}
            </div>
          </div>
        </Section>
      )}

      <Section title="What is left to do" action={<button type="button" className="btn sm" onClick={() => go({ tab: "actions" })}>Open the list</button>}>
        <ul className="lines sheet">
          <Todo on={() => go({ tab: "actions" })} done={!r.ui.card.held.length} title={r.ui.card.held.length ? `Ask for ${plural(r.ui.card.held.length, "document")}` : "No document is missing"} note={held ? `${plural(held, "held bill")} cannot be decided without ${r.ui.card.held.length === 1 ? "it. The letter is" : "them. The letters are"} written.` : "Every bill could be decided from the papers on file."} />
          <Todo on={() => go({ tab: "actions" })} person done={!!pay} title={r.batch.items.length ? `Pay ${plural(r.batch.items.length, "overdue bill")}, ${inr(r.batch.total)}` : "Payment batch"} note={`${pay ? `Approved on ${day(pay.at)}.` : "Not approved."} ${r.batch.items.length ? "Interest stops once they are paid." : "No overdue bill is left to pay."}`} />
          {r.filing && <Todo on={() => go({ tab: "audit" })} person done={!!file} title="Form MSME-1" note={`${file ? `Approved on ${day(file.at)}.` : `Not approved. Due by ${day(r.filing.due_by)}${due !== null && due < 0 ? `, ${plural(-due, "day")} before this review` : ""}.`} ${r.filing.items.length ? `Lists ${plural(r.filing.items.length, "bill")}, ${inr(r.filing.total_due)}.` : "No bill has to be listed."}`} />}
          <Todo on={() => go({ tab: "audit" })} done title="Tax-audit schedule" note="For Form 3CD, clause 22, or Form 26 under the 2025 Act. Ready in the audit pack." />
        </ul>
      </Section>
    </>
  );
}

function Todo({ title, note, done, person, on }: { title: string; note: string; done?: boolean; person?: boolean; on: () => void }) {
  return (
    <li style={{ padding: 0 }}>
      <button type="button" onClick={on} style={{ display: "grid", gridTemplateColumns: "24px minmax(0, 1fr) 18px", gap: "2px 14px", alignItems: "center", width: "100%", padding: "13px 16px" }}>
        {done ? person ? <ActorIcon actor="person" size={21} /> : <StatusIcon status="ALLOWED" size={20} /> : <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="8.5" fill="none" stroke={person ? "var(--person)" : "var(--hold)"} strokeWidth="1.8" strokeDasharray="3 2.35" /></svg>}
        <span><b>{title}</b><span className="muted" style={{ display: "block" }}>{note}</span></span>
        <ChevronRight className="go" size={18} aria-hidden="true" />
      </button>
    </li>
  );
}

/** Each bill a document moved, with the words that moved it. Many bills of one supplier that moved alike are one line. */
function Moved({ r, list, go }: { r: Report; list: Change[]; go: Go }) {
  const [all, setAll] = useState(false);
  const nm = names(r), groups = new Map<string, Change[]>();
  for (const c of [...list].sort((a, b) => b.amount - a.amount)) { const k = `${c.vendor_id}|${c.was}|${c.now}`; groups.set(k, [...(groups.get(k) ?? []), c]); }
  const rows = [...groups.values()].sort((a, b) => b.reduce((n, c) => n + c.amount, 0) - a.reduce((n, c) => n + c.amount, 0));
  const shown = all ? rows : rows.slice(0, 4);
  return (
    <>
      <ul className="moved-list">
        {shown.map((g) => {
          const c = g[0], words = reasonsFor(c, r.facts[c.vendor_id]);
          return (
            <li key={`${c.vendor_id}${c.was}${c.now}`}>
              <div>
                <h3><button type="button" className="link" onClick={() => go({ tab: "suppliers", supplier: c.vendor_id, bill: g.length === 1 ? c.invoice_no : null, show: null })}>{g.length === 1 ? c.invoice_no : `${count(g.length, true)} bills`}, {inr(g.reduce((n, x) => n + x.amount, 0))}</button></h3>
                <p className="muted">{nm.get(c.vendor_id) ?? c.vendor_id}</p>
                <p className="turn"><span className="was">{STATUS[c.was]?.label ?? c.was}</span><ArrowRight className="to" size={14} aria-label="is now" /><span className={`mark s-${c.now}`}><StatusIcon status={c.now} size={16} />{STATUS[c.now]?.label ?? c.now}</span></p>
                {c.nowReason && <p className="dim" style={{ fontSize: "var(--t-xs)", marginTop: 4 }}>{reasonText(c.nowReason)}</p>}
              </div>
              {words.length ? (
                <ul className="moved-q">
                  {words.map((q, i) => {
                    const same = (x?: typeof q) => x?.doc_id === q.doc_id && x?.fact === q.fact;      // two quotes of one fact from one file: said once
                    return <li key={q.quote}>{!same(words[i - 1]) && <small>{q.fact}</small>}<p><q className="quote-mark">{q.quote}</q></p>{!same(words[i + 1]) && <Cite c={{ doc_id: q.doc_id, page: q.page, quote: q.quote, fact: q.fact }} />}</li>;
                  })}
                </ul>
              ) : <p className="muted">Open the supplier to see what its documents say.</p>}
            </li>
          );
        })}
      </ul>
      {rows.length > 4 && <button type="button" className="btn sm" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${rows.length} changes, ${short(list.reduce((n, c) => n + c.amount, 0))} in all`}</button>}
    </>
  );
}
