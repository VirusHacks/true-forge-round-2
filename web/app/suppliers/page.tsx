"use client";

import { useMemo, useState } from "react";
import { Chips, Lineage, useViewer } from "@/components/Sources";
import { day, inr } from "@/lib/api";
import { STATUS, suppliers } from "@/lib/derive";
import { useReport } from "@/lib/report";

export default function Suppliers() {
  const { report: r } = useReport();
  const [sel, setSel] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [how, setHow] = useState<string | null>(null);
  const { open, viewer } = useViewer(r?.id);
  const list = useMemo(() => (r ? suppliers(r).sort((a, b) => b.disallowed - a.disallowed || b.held - a.held) : []), [r]);
  if (!r) return <main className="page"><p className="empty">No review to show yet.</p></main>;
  const shown = list.filter((s) => !q || `${s.id} ${s.name}`.toLowerCase().includes(q.toLowerCase()));
  const s = list.find((x) => x.id === (sel ?? shown[0]?.id));
  const f = s ? r.facts[s.id] : undefined;

  return (
    <main className="page split">
      <section className="list">
        <h1>Suppliers</h1>
        <input className="search" placeholder="Search by name or id" value={q} onChange={(e) => setQ(e.target.value)}
          aria-label="Search suppliers" />
        <table className="grid compact">
          <thead><tr><th>Supplier</th><th>Category</th><th className="num">Invoices</th><th className="num">Disallowed</th></tr></thead>
          <tbody>
            {shown.map((x) => (
              <tr key={x.id} aria-selected={x.id === s?.id} onClick={() => { setSel(x.id); setHow(null); }} tabIndex={0}
                onKeyDown={(e) => e.key === "Enter" && setSel(x.id)}>
                <td><b>{x.name}</b><small>{x.id}{x.investigated ? " · documents read" : ""}{x.held ? ` · ${x.held} held` : ""}</small></td>
                <td>{x.category || "—"}</td>
                <td className="num">{x.invoices.length}</td>
                <td className={`num fig ${x.disallowed ? "neg" : ""}`}>{x.disallowed ? inr(x.disallowed) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {s && (
        <section className="detail" aria-label={s.name}>
          <p className="kicker">{s.id} · GSTIN {s.gstin || "—"}</p>
          <h2 className="name">{s.name}</h2>
          <ul className="ledger-row small">
            <li><span>Disallowed</span><b className="fig neg">{inr(s.disallowed)}</b></li>
            <li><span>Interest owed (s.16)</span><b className="fig">{inr(s.interest)}</b></li>
            <li><span>Invoices held</span><b className="fig held">{s.held}</b></li>
          </ul>

          <h3>What its documents say {f?.source === "agent" ? <small>recorded by a TrueForge subagent; every quote checked on its page</small> : <small>settled by the rules, no model needed</small>}</h3>
          {f ? (
            <ul className="facts">
              <li>
                <span>Udyam certificate</span>
                {f.certificate?.present ? (
                  <b>{f.certificate.category}, {f.certificate.udyam_number}, registered {day(f.certificate.registered_on)}
                    {f.certificate.nic_codes?.length ? `, NIC ${f.certificate.nic_codes.join(", ")}` : ""}</b>
                ) : <b className="held">No certificate on file</b>}
                <Chips cites={f.certificate?.cite} open={open} />
              </li>
              {(f.purchase_orders ?? []).map((p) => (
                <li key={p.po_no + p.credit_days}>
                  <span>Purchase order {p.po_no}</span>
                  <b>{p.credit_days} days credit, {p.signed ? "signed by the supplier" : "not signed (15 days applies)"}</b>
                  <Chips cites={p.cite} open={open} />
                </li>
              ))}
              {(f.amendments ?? []).map((a) => (
                <li key={a.po_no + a.effective}>
                  <span>Amendment to {a.po_no}</span>
                  <b>{a.credit_days} days from {day(a.effective)}, {a.signed ? "agreed in writing" : "not agreed"}</b>
                  <Chips cites={a.cite} open={open} />
                </li>
              ))}
              {(f.objections ?? []).map((o) => (
                <li key={o.invoice_no + o.raised_on}>
                  <span>Objection on {o.invoice_no}</span>
                  <b>raised by the buyer {day(o.raised_on)}{o.removed_on ? `, rectified ${day(o.removed_on)}` : ", not rectified"}</b>
                  <Chips cites={[o.cite_raised, o.cite_removed].filter(Boolean) as never} open={open} />
                </li>
              ))}
              {f.quarantine && (
                <li><span>Quarantined</span><b className="neg">{f.quarantine.doc_id}: instructions to an AI found; held</b></li>
              )}
            </ul>
          ) : <p className="empty">No facts recorded.</p>}

          <h3>Invoices</h3>
          <table className="grid compact">
            <thead><tr><th>Invoice</th><th className="num">Amount</th><th>Status</th><th>Due</th><th className="num">Disallowed</th><th /></tr></thead>
            <tbody>
              {s.invoices.map((i) => (
                <tr key={i.invoice_no}>
                  <td><b>{i.invoice_no}</b></td>
                  <td className="num fig">{inr(i.amount)}</td>
                  <td><span className="status" style={{ color: STATUS[i.status]?.[1] }}>{STATUS[i.status]?.[0] ?? i.status}</span>
                    {i.reason && <small>{i.reason.replace(/_/g, " ").toLowerCase()}</small>}</td>
                  <td>{day(i.due_date)}</td>
                  <td className={`num fig ${i.disallowed_amount ? "neg" : ""}`}>{i.disallowed_amount ? inr(i.disallowed_amount) : "—"}</td>
                  <td><button className="linkish" onClick={() => setHow(how === i.invoice_no ? null : i.invoice_no)}>
                    {how === i.invoice_no ? "Hide" : "How?"}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          {how && (
            <>
              <h3>How {how} was worked out</h3>
              <Lineage run={r.id} id={how} open={open} />
            </>
          )}
        </section>
      )}
      {viewer}
    </main>
  );
}
