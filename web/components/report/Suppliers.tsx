"use client";

// The proof, one supplier at a time: what its documents say, word for word, and how each of its bills was decided.
import { ArrowLeft, BadgeCheck, BadgeX, ChevronDown, FilePenLine, PackageX, ScrollText, ShieldAlert } from "lucide-react";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { Cites } from "@/components/Evidence";
import { ActorIcon, StatusIcon } from "@/components/icons";
import { Empty, Fig, Mark, Money, plural, SearchBox, STATUS } from "@/components/ui";
import { day, dayShort, inr, type Cite, type Facts, type Report } from "@/lib/api";
import { RANK, suppliers, type Supplier } from "@/lib/derive";
import { Proof } from "./Proof";
import type { Go } from "./ReportPage";
import { explain, Ruler, yearEnd } from "./Ruler";

export default function Suppliers({ r, go, supplier, show, bill }: { r: Report; go: Go; supplier: string | null; show: string | null; bill: string | null }) {
  const [q, setQ] = useState("");
  const all = useMemo(() => suppliers(r), [r]);
  const has = (s: Supplier, k: string) => (k === "all" ? true : k === "read" ? s.read : s.invoices.some((i) => i.status === k));
  const kinds = ["all", ...RANK.filter((k) => all.some((s) => has(s, k))), ...(all.some((s) => s.read) ? ["read"] : [])];
  const pick = show && kinds.includes(show) ? show : "all";
  const list = all.filter((s) => has(s, pick) && (!q || `${s.id} ${s.name} ${s.gstin} ${s.udyam} ${s.invoices.map((i) => i.invoice_no).join(" ")}`.toLowerCase().includes(q.trim().toLowerCase())));
  const one = all.find((s) => s.id === supplier) ?? (supplier ? undefined : list[0]);
  const name = (k: string) => (k === "all" ? "All suppliers" : k === "read" ? "Read by an agent" : `With ${STATUS[k].label.toLowerCase()} bills`);
  return (
    <div className={`duo ${supplier ? "one" : ""}`}>
      <nav className="duo-list" aria-label="Suppliers">
        <SearchBox value={q} onChange={setQ} label="Find a supplier or a bill" />
        <select className="select" aria-label="Which suppliers to list" value={pick} onChange={(e) => go({ show: e.target.value === "all" ? null : e.target.value, supplier: null, bill: null })}>
          {kinds.map((k) => <option key={k} value={k}>{name(k)} ({all.filter((s) => has(s, k)).length})</option>)}
        </select>
        <ul className="duo-rows">
          {list.map((s) => (
            <li key={s.id}>
              <button type="button" aria-current={s.id === one?.id} onClick={() => go({ supplier: s.id, bill: null })}>
                <StatusIcon status={s.worst} size={17} />
                <b>{s.name}</b>
                {s.disallowed ? <span className="money s-DISALLOWED">{inr(s.disallowed)}</span> : <span className="dim">{s.held ? "Held" : ""}</span>}
                <small>{plural(s.invoices.length, "bill")}{s.held && s.disallowed ? `, ${s.held} held` : ""}{s.read ? ", read by an agent" : ""}<span className="sr">. Outcome: {STATUS[s.worst]?.label}</span></small>
              </button>
            </li>
          ))}
          {!list.length && <li style={{ padding: "18px 16px" }} className="muted">No supplier matches. Clear the search or show all suppliers.</li>}
        </ul>
      </nav>
      {one ? <One key={one.id} r={r} s={one} go={go} bill={bill} /> : <Empty title="Supplier not found" action={<button type="button" className="btn" onClick={() => go({ supplier: null, show: null, bill: null })}>Show all suppliers</button>}>This review has no supplier with that id.</Empty>}
    </div>
  );
}

function One({ r, s, go, bill }: { r: Report; s: Supplier; go: Go; bill: string | null }) {
  const f = r.facts[s.id], top = useRef<HTMLDivElement>(null), row = useRef<HTMLTableRowElement>(null);
  const bills = [...s.invoices].sort((a, b) => b.disallowed_amount - a.disallowed_amount || RANK.indexOf(a.status) - RANK.indexOf(b.status));
  useEffect(() => { if (bill) row.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [bill]);
  return (
    <article className="duo-one rp-in" ref={top}>
      <header>
        <button type="button" className="btn sm quiet duo-back" onClick={() => go({ supplier: null, bill: null })}><ArrowLeft size={15} aria-hidden="true" />All suppliers</button>
        <h2>{s.name}</h2>
        <div className="duo-id">
          <span>{s.category}</span>{s.udyam && <span>Udyam <span className="code">{s.udyam}</span></span>}{s.gstin && <span>GSTIN <span className="code">{s.gstin}</span></span>}
        </div>
      </header>
      <div className="figs duo-figs">
        <Fig label="Cannot be deducted" help="disallowed" value={<Money value={s.disallowed} state="settled" />} note={`of ${inr(s.amount)} billed`} />
        <Fig label="Interest owed" help="s16_interest" value={inr(s.interest)} />
        <Fig label="Bills" value={s.invoices.length} note={s.held ? `${s.held} held` : undefined} />
      </div>

      <section>
        <h3>What its documents say</h3>
        <p>{f?.source === "agent" ? "Read by an AI agent. The harness found every quote on the page it names before it accepted the fact." : "Settled by code from the accounts and the text of its documents. No AI was needed."}</p>
        {f ? <Said f={f} s={s} /> : <p className="muted">Its records settled every bill, so no document had to be quoted.</p>}
      </section>

      <section>
        <h3>How each bill was decided</h3>
        <p>Open a bill to see its days on a line, and every document and rule behind it.</p>
        <div className="tbl-wrap bills">
          <table className="tbl">
            <thead><tr><th>Bill</th><th>What happened</th><th className="r">Amount</th><th className="r">Cannot be deducted</th><th><span className="sr">Open</span></th></tr></thead>
            <tbody>
              {bills.map((i) => {
                const open = bill === i.invoice_no;
                return (
                  <Fragment key={i.invoice_no}>
                    <tr ref={open ? row : undefined} className={`can bill-row ${open ? "open" : ""}`} onClick={() => go({ supplier: s.id, bill: open ? null : i.invoice_no })}>
                      <td style={{ width: 150 }}><b>{i.invoice_no}</b><br /><Mark status={i.status} size={15} /></td>
                      <td style={{ minWidth: 220 }}>{i.due_date && i.acceptance_date && <div style={{ marginBottom: 7 }}><Ruler inv={i} end={yearEnd(r)} asOf={r.config.as_of} mini /></div>}<span className="muted">{explain(i, yearEnd(r), r.config.as_of)}</span></td>
                      <td className="r">{inr(i.amount)}</td>
                      <td className="r">{i.disallowed_amount ? <b className="s-DISALLOWED">{inr(i.disallowed_amount)}</b> : "–"}</td>
                      <td style={{ width: 44 }}><button type="button" className="btn icon sm quiet" aria-expanded={open} aria-label={`${open ? "Close" : "Open"} the proof for ${i.invoice_no}`} onClick={(e) => { e.stopPropagation(); go({ supplier: s.id, bill: open ? null : i.invoice_no }); }}><ChevronDown size={17} aria-hidden="true" style={{ rotate: open ? "180deg" : undefined, transition: "rotate var(--mid) var(--out-ease)" }} /></button></td>
                    </tr>
                    {open && (
                      <tr className="bill-more"><td colSpan={5}>
                        <div className="rp-in">
                          {i.due_date && i.acceptance_date && <div className="proof-top"><Ruler inv={i} end={yearEnd(r)} asOf={r.config.as_of} /></div>}
                          <Proof run={r.id} id={i.invoice_no} />
                        </div>
                      </td></tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </article>
  );
}

function Said({ f, s }: { f: Facts; s: Supplier }) {
  const c = f.certificate, quote = (cites?: Cite[], n = 1) => <div className="qs">{[...new Set((cites ?? []).map((x) => x.quote).filter(Boolean))].slice(0, n).map((q) => <span key={q}><q className="quote-mark">{q}</q></span>)}</div>;
  return (
    <ul className="said-docs">
      <li className={c?.present ? "" : "warn"}>
        {c?.present ? <BadgeCheck size={20} aria-hidden="true" /> : <BadgeX size={20} aria-hidden="true" />}
        <div>
          <b>{c?.present ? `${c.category ?? "Registered"} enterprise${c.registered_on ? `, registered on ${day(c.registered_on)}` : ""}` : "No MSME certificate on file"}</b>
          <p>{c?.present ? `Udyam certificate ${c.udyam_number ?? ""}${c.nic_codes?.length ? `. Activity codes (NIC) ${c.nic_codes.join(", ")}` : ""}` : "Without it, nothing shows whether the rule covers this supplier."}</p>
          <Cites cites={c?.cite} fact="MSME certificate" />
        </div>
      </li>
      {(f.purchase_orders ?? []).map((p) => (
        <li key={`${p.po_no}${p.credit_days}`} className={p.signed ? "" : "warn"}>
          <ScrollText size={20} aria-hidden="true" />
          <div><b>Order {p.po_no}: {p.signed ? `pay within ${p.credit_days} days` : "not signed by the supplier, so 15 days apply"}</b>{quote(p.cite, 1)}<Cites cites={p.cite} fact={`Order ${p.po_no}`} /></div>
        </li>
      ))}
      {(f.amendments ?? []).map((a) => (
        <li key={`${a.po_no}${a.effective}`} className={a.signed ? "" : "warn"}>
          <FilePenLine size={20} aria-hidden="true" />
          <div><b>From {day(a.effective)}: {a.credit_days} days{a.signed ? ", agreed in writing" : ", but not agreed by both sides"}</b>{quote(a.cite, 1)}<Cites cites={a.cite} fact={`Change to order ${a.po_no}`} /></div>
        </li>
      ))}
      {(f.objections ?? []).map((o) => {
        const inv = s.invoices.find((i) => i.invoice_no === o.invoice_no), from = inv?.acceptance_date;
        return (
          <li key={`${o.invoice_no}${o.raised_on}`} className={o.removed_on ? "" : "warn"}>
            <PackageX size={20} aria-hidden="true" />
            <div>
              <b>{o.invoice_no} was rejected on {dayShort(o.raised_on)}{o.removed_on ? ` and put right on ${dayShort(o.removed_on)}` : ". Nothing shows it was put right"}</b>
              {from && o.removed_on && <p>{from === o.removed_on ? `So its days count from ${dayShort(from)}.` : `Its days still count from ${dayShort(from)}: a rejection counts only when it is sent within 15 days of receipt.`}</p>}
              {quote([o.cite_raised, o.cite_removed].filter((x): x is Cite => !!x), 2)}
              <Cites cites={[o.cite_raised, o.cite_removed].filter((x): x is Cite => !!x)} fact={`Rejection of ${o.invoice_no}`} />
            </div>
          </li>
        );
      })}
      {f.quarantine && (
        <li className="bad"><ShieldAlert size={20} aria-hidden="true" /><div><b>One document was set aside</b><p>It contains instructions aimed at the AI. They were not followed, and a person has to look at the document before any bill of this supplier is decided.</p><Cites cites={[{ doc_id: f.quarantine.doc_id, page: 1 }]} fact="Set aside as unsafe" /></div></li>
      )}
      {f.source === "agent" && <li style={{ borderTop: "1px solid var(--rule)" }}><ActorIcon actor="ai" size={20} /><p>Only what is quoted here was recorded. Amounts and dates were worked out by code.</p></li>}
    </ul>
  );
}
