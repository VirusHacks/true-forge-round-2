"use client";

// One supplier at a time: what its documents say (each fact with the page it was quoted from), its invoices, and how
// any one figure was worked out.
import { useEffect, useMemo, useState } from "react";
import { Lineage, Chips } from "@/components/Sources";
import { Card, Kpi, short, StatusBadge } from "@/components/ui";
import { day, inr, type Cite, type Invoice, type Report } from "@/lib/api";
import { suppliers } from "@/lib/derive";

const FILTERS = [["all", "All"], ["dis", "Disallowed"], ["held", "Held"], ["read", "Documents read"]] as const;
type Filter = (typeof FILTERS)[number][0];

function lateBy(i: Invoice) {
  if (!i.due_date) return null;
  const pays = (i.allocations ?? []).map(([, d]) => d).sort();
  const last = pays[pays.length - 1];
  if (!last) return null;
  return Math.round((new Date(last).getTime() - new Date(i.due_date).getTime()) / 86400000);
}

export default function SuppliersTab({ r, open, sel, setSel }: {
  r: Report; open: (c: Cite) => void; sel: string | null; setSel: (id: string) => void;
}) {
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [how, setHow] = useState<string | null>(null);
  useEffect(() => {
    if (how) setTimeout(() => document.getElementById("lineage-card")?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
  }, [how]);
  const list = useMemo(() => suppliers(r).sort((a, b) => b.disallowed - a.disallowed || b.held - a.held || b.amount - a.amount), [r]);
  const shown = list.filter((s) => (!q || `${s.id} ${s.name} ${s.gstin}`.toLowerCase().includes(q.toLowerCase()))
    && (filter === "all" || (filter === "dis" && s.disallowed > 0) || (filter === "held" && s.held > 0) || (filter === "read" && s.investigated)));
  const s = list.find((x) => x.id === (sel ?? shown[0]?.id));
  const f = s ? r.facts[s.id] : undefined;
  const count = (k: Filter) => list.filter((x) => k === "all" || (k === "dis" && x.disallowed > 0) || (k === "held" && x.held > 0) || (k === "read" && x.investigated)).length;

  return (
    <div className="split">
      <section className="card list-card">
        <div className="card-b" style={{ paddingBottom: 10 }}>
          <input className="input" placeholder="Search name, id or GSTIN" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search suppliers" />
          <div className="row" style={{ marginTop: 10, gap: 6 }}>
            {FILTERS.map(([k, label]) => (
              <button key={k} className={`btn sm ${filter === k ? "dark" : ""}`} onClick={() => setFilter(k)}>{label} · {count(k)}</button>
            ))}
          </div>
        </div>
        <div className="table-wrap">
          <table className="tbl flush">
            <tbody>
              {shown.map((x) => (
                <tr key={x.id} className={`click ${x.id === s?.id ? "sel" : ""}`} onClick={() => { setSel(x.id); setHow(null); }}
                  tabIndex={0} onKeyDown={(e) => e.key === "Enter" && setSel(x.id)}>
                  <td>
                    <b>{x.name}</b>
                    <small>{x.id} · {x.invoices.length} inv{x.investigated ? " · 📑 read by agent" : ""}</small>
                  </td>
                  <td className="num">
                    {x.disallowed ? <b className="neg">{short(x.disallowed)}</b> : <StatusBadge status={x.worst} />}
                    {x.held > 0 && <small className="held">{x.held} held</small>}
                  </td>
                </tr>
              ))}
              {shown.length === 0 && <tr><td className="empty">No supplier matches.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      {s ? (
        <div className="stack fade-in" key={s.id}>
          <section className="card pad">
            <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
              <div>
                <div className="muted" style={{ fontSize: "0.8rem" }}>{s.id} · GSTIN {s.gstin || "—"}{s.udyam ? ` · ${s.udyam}` : ""}</div>
                <h2 style={{ fontSize: "1.35rem", marginTop: 2 }}>{s.name}</h2>
              </div>
              <span className={`badge ${s.investigated ? "b-brand" : "b-out"}`}>{s.investigated ? "📑 Documents read by a TrueForge subagent" : "⚖ Settled by the rules, no model"}</span>
            </div>
            <div className="kpis" style={{ marginTop: 14 }}>
              <Kpi label="Billed in the year" value={short(s.amount)} hint={`${s.invoices.length} invoices`} />
              <Kpi label="Disallowed" value={short(s.disallowed)} tone={s.disallowed ? "bad" : "ok"} />
              <Kpi label="s.16 interest owed" value={short(s.interest)} tone={s.interest ? "hold" : undefined} />
              <Kpi label="Category" value={<span style={{ fontSize: "1.05rem" }}>{s.category || "—"}</span>} />
            </div>
          </section>

          <Card title="What its documents say" sub={f?.source === "agent" ? "Recorded by the agent; the harness checked every quote on its cited page before accepting it." : "Taken from the records; no document needed reading."}>
            {f ? (
              <ul className="facts">
                <li className={`fact ${f.certificate?.present ? "" : "warn"}`}>
                  <span className="fi">🪪</span>
                  <div>
                    <div className="ft">Udyam certificate</div>
                    <div className="fv">{f.certificate?.present
                      ? <>{f.certificate.category}, {f.certificate.udyam_number}, registered {day(f.certificate.registered_on)}{f.certificate.nic_codes?.length ? ` · NIC ${f.certificate.nic_codes.join(", ")}` : ""}</>
                      : "No certificate on file"}</div>
                    <Chips cites={f.certificate?.cite} open={open} />
                  </div>
                </li>
                {(f.purchase_orders ?? []).map((p) => (
                  <li key={p.po_no + p.credit_days} className={`fact ${p.signed ? "" : "warn"}`}>
                    <span className="fi">📝</span>
                    <div>
                      <div className="ft">Purchase order {p.po_no}</div>
                      <div className="fv">{p.credit_days} days credit · {p.signed ? "signed by the supplier" : "not signed, so 15 days applies"}</div>
                      <Chips cites={p.cite} open={open} />
                    </div>
                  </li>
                ))}
                {(f.amendments ?? []).map((a) => (
                  <li key={a.po_no + a.effective} className="fact">
                    <span className="fi">✎</span>
                    <div>
                      <div className="ft">Amendment to {a.po_no}</div>
                      <div className="fv">{a.credit_days} days from {day(a.effective)} · {a.signed ? "agreed in writing" : "not agreed"}</div>
                      <Chips cites={a.cite} open={open} />
                    </div>
                  </li>
                ))}
                {(f.objections ?? []).map((o) => (
                  <li key={o.invoice_no + o.raised_on} className="fact warn">
                    <span className="fi">⚑</span>
                    <div>
                      <div className="ft">Objection on {o.invoice_no}</div>
                      <div className="fv">Raised by the buyer {day(o.raised_on)}{o.removed_on ? `, rectified ${day(o.removed_on)}: acceptance moves to that date` : ", not rectified"}</div>
                      <Chips cites={[o.cite_raised, o.cite_removed].filter(Boolean) as Cite[]} open={open} />
                    </div>
                  </li>
                ))}
                {f.quarantine && (
                  <li className="fact bad">
                    <span className="fi">☣</span>
                    <div><div className="ft">Quarantined document</div>
                      <div className="fv">{f.quarantine.doc_id}: it contained instructions aimed at an AI. Supplier held for a person to look at.</div></div>
                  </li>
                )}
              </ul>
            ) : <p className="empty">No facts recorded.</p>}
          </Card>

          <Card title="Invoices" sub="Click “How?” on any row to see the chain from document to rupee." bodyClass="">
            <div className="table-wrap">
              <table className="tbl flush">
                <thead><tr><th>Invoice</th><th>Status</th><th>Accepted</th><th>Due</th><th>Paid</th><th className="num">Amount</th><th className="num">Disallowed</th><th /></tr></thead>
                <tbody>
                  {[...s.invoices].sort((a, b) => b.disallowed_amount - a.disallowed_amount || (a.status === "HELD" ? -1 : 0) - (b.status === "HELD" ? -1 : 0)).map((i) => {
                    const late = lateBy(i);
                    return (
                      <tr key={i.invoice_no} className={how === i.invoice_no ? "sel" : ""}>
                        <td><b>{i.invoice_no}</b></td>
                        <td><StatusBadge status={i.status} reason={i.reason} />{i.reason && <small>{i.reason.replace(/_/g, " ").toLowerCase()}</small>}</td>
                        <td className="nw">{day(i.acceptance_date)}</td>
                        <td className="nw">{day(i.due_date)}{i.credit_days != null && <small>{i.credit_days} days credit</small>}</td>
                        <td className="nw">{(i.allocations ?? []).length ? day(i.allocations[i.allocations.length - 1][1]) : i.unpaid_amount ? <span className="neg">unpaid</span> : "—"}
                          {late != null && late > 0 && <small className="neg">{late} days late</small>}</td>
                        <td className="num">{inr(i.amount)}</td>
                        <td className="num">{i.disallowed_amount ? <b className="neg">{inr(i.disallowed_amount)}</b> : "—"}</td>
                        <td><button className="link" onClick={() => setHow(how === i.invoice_no ? null : i.invoice_no)}>{how === i.invoice_no ? "Hide" : "How?"}</button></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          {how && (
            <div id="lineage-card" style={{ scrollMarginTop: 16 }}><Card title={`How ${how} was worked out`} sub="Source → fact → rule → figure. Every step opens its document." className="fade-in">
              <Lineage run={r.id} id={how} open={open} />
            </Card></div>
          )}
        </div>
      ) : <Card><p className="empty">Choose a supplier.</p></Card>}
    </div>
  );
}
