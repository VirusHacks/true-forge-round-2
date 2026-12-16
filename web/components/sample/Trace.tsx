"use client";

// One bill from the files to the answer: the first answer beside the final one, the day line, and the chain of proof.
import { FileText } from "lucide-react";
import { ActorIcon } from "@/components/icons";
import { Mark, Money, plural } from "@/components/ui";
import { Ruler } from "@/components/report/Ruler";
import { day, dayShort, daysBetween, inr } from "@/lib/api";
import { SAMPLE } from "@/lib/sample";
import { asInvoice, bill as getBill, inOrder, objection, read, supplier, type BillNo } from "./data";
import { CHAIN, RECORD } from "./record";
import { SourceChips } from "./Viewer";

/** What turned each bill, in a sentence. Every date and number comes from the record. */
export function story(no: BillNo): string {
  const b = getBill(no), o = objection(no), v = RECORD.facts[b.supplier];
  const po = v.purchase_orders?.[0], amd = v.amendments?.[0];
  if (no === "D1" && o && po && amd) return `The order allowed ${po.credit_days} days and a signed amendment ${amd.credit_days}. The goods were rejected on ${dayShort(o.raised_on)} and fixed on ${dayShort(o.removed_on)}, so the count started again from the fix.`;
  if (no === "D2" && o) return `These goods were rejected too, but ${daysBetween(b.received, o.raised_on)} days after they arrived. A rejection counts only within 15 days, so the count runs from the day of delivery.`;
  if (no === "E1" && po) return `The order says ${po.credit_days} days, but the supplier never signed it. Without a signed agreement the law allows 15 days, whatever the bill's own footer says.`;
  return `The supplier's certificate lists making and trading. The law covers only makers and service providers, so code holds the bill until a person says which this one was.`;
}

function Answer({ no, pass }: { no: BillNo; pass: "first" | "final" }) {
  const b = getBill(no), inv = asInvoice(b, pass), first = pass === "first";
  const state = first ? "pencil" : "settled";
  return (
    <div className={`sa-ans ${pass}`}>
      <h4>{first ? "From the accounts alone" : "After the documents were read"}</h4>
      <div className="sa-ans-top">
        <Mark status={inv.status} />
        <span className="sa-ans-fig"><Money value={inv.disallowed_amount} state={state} /> <span>cannot be deducted</span></span>
      </div>
      <p>
        {inv.status === "HELD" ? (first ? "No due date can be worked out from the accounts." : `Held until a person gives ${RECORD.held.resolve_with}.`)
          : `Counted from ${day(inv.acceptance_date)}: ${plural(inv.credit_days ?? 0, "day")}, so due on ${day(inv.due_date)}.`}
        {!first && inv.s16_interest > 0 && <> Interest owed to the supplier: {inr(inv.s16_interest)}.</>}
      </p>
      {inv.acceptance_date && inv.due_date
        ? <div className="sa-rul"><Ruler inv={inv} end={SAMPLE.taxYear.end} asOf={SAMPLE.asOf} /></div>
        : <p className="sa-noline">Received {day(b.received)}. {b.paid ? `Paid ${day(b.paid)}.` : `Not paid when the books were taken, ${day(SAMPLE.asOf)}.`}</p>}
    </div>
  );
}

export function Trace({ no }: { no: BillNo }) {
  const b = getBill(no), t = CHAIN[no], nodes = inOrder(t);
  return (
    <div className="sa-trace">
      <header className="sa-bill-h">
        <h3>Bill {no}, <Money value={b.amount} /> from {supplier(b.supplier).name}</h3>
        <p>{story(no)}</p>
      </header>

      <div className="sa-answers">
        <Answer no={no} pass="first" />
        <Answer no={no} pass="final" />
      </div>

      <div className="sa-chain">
        <h4>The chain, from the files to the figure</h4>
        <div className="proof-key">
          <span><span className="sa-keydoc"><FileText size={11} aria-hidden="true" /></span>From the accounts</span>
          <span><ActorIcon actor="ai" size={16} />A fact, with its quote</span>
          <span><ActorIcon actor="code" size={16} />Worked out by code</span>
        </div>
        <ol className="proof">
          {nodes.map((n, i) => {
            const rules = [...new Set(t.edges.filter((e) => e.to === n.id && e.rule).map((e) => e.rule))];
            return (
              <li key={n.id} className={`${n.kind === "fact" ? "ai" : ""} ${i === nodes.length - 1 ? "end" : ""}`}>
                <span className="p-i">{n.kind === "fact" ? <ActorIcon actor="ai" size={24} /> : n.kind === "evidence" ? <span className="p-doc"><FileText size={14} aria-hidden="true" /></span> : <ActorIcon actor="code" size={24} />}</span>
                <div>
                  <b>{read(n.label)}</b>
                  {rules.map((x) => <p className="rule" key={x}>{read(x)}</p>)}
                  <SourceChips cites={n.cite} fact={read(n.label)} />
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    </div>
  );
}
