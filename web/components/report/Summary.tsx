"use client";

// The first screen a CA sees: the answer in one sentence, the four numbers that go in the file, and the pictures that
// explain them (what was decided, who drives it, how late, when, and what reading the documents changed).
import { BarList, Columns, Donut, Ring, Segmented } from "@/components/charts";
import { HelpTip } from "@/components/Guide";
import { Chips } from "@/components/Sources";
import { Card, Kpi, short, STATUS, StatusBadge } from "@/components/ui";
import { inr, type Cite, type Report } from "@/lib/api";
import { beforeAfter, byMonth, daysTo, names, released, statusMix, suppliers, timing } from "@/lib/derive";
import { useState } from "react";
import type { TabId } from "@/components/report/types";

export default function Summary({ r, go, open, pickSupplier }: {
  r: Report; go: (t: TabId) => void; open: (c: Cite) => void; pickSupplier: (id: string) => void;
}) {
  const [hot, setHot] = useState<string | null>(null);
  const sup = suppliers(r);
  const mix = statusMix(r);
  const total = r.result.invoices.length;
  const held = mix.find((m) => m.status === "HELD")?.count ?? 0;
  const disInv = r.result.invoices.filter((i) => i.disallowed_amount > 0);
  const disSup = new Set(disInv.map((i) => i.vendor_id)).size;
  const top = sup.filter((s) => s.disallowed > 0).sort((a, b) => b.disallowed - a.disallowed).slice(0, 8);
  const tm = timing(r);
  const months = byMonth(r);
  const ba = beforeAfter(r);
  const nm = names(r);
  const rate = r.config.tax_rate;
  const pay = released(r, "release_payment_batch");
  const filed = released(r, "file_return");
  const order = ["DISALLOWED", "PARTLY_DISALLOWED", "HELD", "ALLOWED", "CAPITAL", "OUT_OF_SCOPE"];
  const parts = (m: Map<string, number>) => order.filter((s) => m.get(s)).map((s) => ({
    key: s, label: STATUS[s]?.label ?? s, value: m.get(s)!, color: STATUS[s]?.color ?? "var(--out)" }));
  const filingDays = daysTo(r.filing?.due_by, r.config.as_of);

  return (
    <div className="stack">
      <section className="card pad" data-tour="report-verdict" style={{ display: "flex", gap: 20, alignItems: "center", flexWrap: "wrap" }}>
        <div style={{ flex: 1, minWidth: 300 }}>
          <div style={{ fontSize: "1.3rem", fontWeight: 700, lineHeight: 1.35 }}>
            {r.result.disallowed_total > 0 ? (
              <><span className="neg">{inr(r.result.disallowed_total)}</span> of MSME supplier payments is not deductible this year:{" "}
                {disInv.length} invoice{disInv.length === 1 ? "" : "s"} from {disSup} supplier{disSup === 1 ? "" : "s"} paid after the MSMED due date.</>
            ) : <>Every MSME supplier was paid in time: <span className="pos">nothing is disallowed</span> this year.</>}
          </div>
          <p className="muted" style={{ marginTop: 6 }}>
            Income-tax Act 2025 s.37(2)(g) (old s.43B(h)): a late payment to a micro or small enterprise is deductible only in the year it is
            actually paid. {held ? <><b className="held">{held} invoice{held > 1 ? "s are" : " is"} held</b> until a document arrives, so the total can still move.</> : "Every invoice could be decided."}
          </p>
        </div>
        <div className="row" style={{ gap: 12 }}>
          <Ring value={total - held} total={total} size={64} color={held ? "var(--hold)" : "var(--ok)"} />
          <div><b style={{ fontSize: "1.2rem" }}>{(total - held).toLocaleString("en-IN")} / {total.toLocaleString("en-IN")}</b><br /><small className="muted">invoices decided</small></div>
        </div>
      </section>

      <div className="kpis" data-tour="report-kpis">
        <Kpi label="Disallowed u/s 37(2)(g)" value={short(r.result.disallowed_total)} tone="bad"
          hint={`${disInv.length} invoices · ${disSup} suppliers`} glossary="disallowed" />
        <Kpi label="Tax effect" value={short(r.result.tax_effect)} tone="brand"
          hint={rate ? `at ${(rate * 100).toFixed(2)}% effective rate` : "this year"} glossary="tax_effect" />
        <Kpi label="Interest owed to suppliers" value={short(r.result.s16_interest_total)} tone="hold"
          hint="MSMED s.16 · never deductible (s.23)" glossary="s16_interest" />
        <Kpi label="Held for a document" value={held} tone={held ? "hold" : "ok"}
          hint={held ? `${r.ui.card.held.length} request${r.ui.card.held.length === 1 ? "" : "s"} to suppliers` : "nothing pending"} glossary="held" />
      </div>

      <div className="grid2" data-tour="report-charts">
        <Card title="Where the invoices stand" sub="Every invoice in the year, by outcome. Hover a slice for its value.">
          <div className="donut-wrap">
            <Donut data={mix.map((m) => ({ key: m.status, label: STATUS[m.status]?.label ?? m.status, value: m.count,
              color: STATUS[m.status]?.color ?? "var(--out)", sub: short(m.amount) }))}
              center={total.toLocaleString("en-IN")} centerSub="invoices" hot={hot} onHot={setHot} />
            <ul className="legend">
              {mix.map((m) => (
                <li key={m.status} className={hot === m.status ? "hot" : ""} onMouseEnter={() => setHot(m.status)} onMouseLeave={() => setHot(null)}
                  title={STATUS[m.status]?.plain}>
                  <span className="sw" style={{ background: STATUS[m.status]?.color }} />
                  <span><StatusBadge status={m.status} /></span>
                  <span className="lv">{short(m.amount)}</span>
                  <b>{m.count.toLocaleString("en-IN")}</b>
                </li>
              ))}
            </ul>
          </div>
        </Card>

        <Card title="Who drives the disallowance" sub={top.length ? "Top suppliers by disallowed amount. Click one to open it." : undefined}>
          {top.length ? (
            <BarList format={short} onPick={(id) => pickSupplier(id)}
              items={top.map((s) => ({ key: s.id, label: s.name, sub: `${s.invoices.filter((i) => i.disallowed_amount > 0).length} inv · ${s.category || s.id}`,
                value: s.disallowed, color: "var(--bad)",
                tip: `${inr(s.disallowed)} disallowed of ${inr(s.amount)} billed · s.16 interest ${inr(s.interest)}` }))} />
          ) : <div className="empty-state"><h3>✓ No supplier</h3><p>No MSME payment crossed its due date unpaid at year end.</p></div>}
        </Card>
      </div>

      <div className="grid2">
        <Card title="How late were MSME payments" sub="Value paid against each due date (MSMED s.15: agreed days, at most 45; else 15).">
          <Columns cols={tm.map((b) => ({ ...b, tip: `${inr(b.value)} · ${b.count} payment${b.count === 1 ? "" : "s"}` }))} format={short} />
        </Card>
        <Card title="When the disallowed payments fell due" sub="Disallowed value by due month. Clusters point to a cash-flow pattern worth raising with the client.">
          {months.some((m) => m.value) ? (
            <Columns cols={months.map((m) => ({ key: m.key, label: m.label, value: m.value, color: "var(--bad)",
              tip: `${inr(m.value)} · ${m.count} invoice${m.count === 1 ? "" : "s"}` }))} format={short} />
          ) : <div className="empty-state"><p>Nothing disallowed in any month.</p></div>}
        </Card>
      </div>

      <div data-tour="report-before-after">
      <Card title={<span className="row" style={{ gap: 6 }}>What reading the documents changed <HelpTip glossary="before_after" /></span>} sub="Fixed rules decide from the CSV books first. Then AI subagents read PDFs, POs and emails; only proven invoices moved.">
        {ba.list.length === 0 ? (
          <p className="empty">The documents confirmed the first pass: no invoice changed.</p>
        ) : (
          <div className="stack" style={{ gap: 14 }}>
            <div className="flow">
              <span className="f-label">Books only<small>rules first pass</small></span>
              <Segmented parts={parts(ba.before)} height={18} />
              <span className="f-label">After reading<small>final</small></span>
              <Segmented parts={parts(ba.after)} height={18} />
            </div>
            <div className="row">
              {ba.moves.map(([k, n]) => {
                const [from, to] = k.split("→");
                return <span key={k} className="chip"><StatusBadge status={from} /> → <StatusBadge status={to} /> <b>×{n}</b></span>;
              })}
            </div>
            <div className="table-wrap">
              <table className="tbl">
                <thead><tr><th>Invoice</th><th>Supplier</th><th>Was</th><th>Now</th><th className="num">Disallowed</th><th>Why (sources)</th></tr></thead>
                <tbody>
                  {[...ba.list].sort((a, b) => b.disallowed_amount - a.disallowed_amount || (a.status === "OUT_OF_SCOPE" ? 1 : 0) - (b.status === "OUT_OF_SCOPE" ? 1 : 0)).slice(0, 8).map((c) => {
                    const inv = r.result.invoices.find((i) => i.invoice_no === c.invoice_no);
                    return (
                      <tr key={c.invoice_no}>
                        <td><b>{c.invoice_no}</b></td>
                        <td>{nm.get(c.vendor_id) ?? c.vendor_id}</td>
                        <td><StatusBadge status={c.was.split("/")[0]} reason={c.was.split("/")[1]} /></td>
                        <td><StatusBadge status={c.status} reason={c.reason} /></td>
                        <td className="num">{c.disallowed_amount ? <span className="neg">{inr(c.disallowed_amount)}</span> : "—"}</td>
                        <td><Chips cites={inv?.citations} open={open} onlyDocs max={2} /></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {ba.list.length > 8 && <small className="muted">and {ba.list.length - 8} more — see Suppliers.</small>}
          </div>
        )}
      </Card>
      </div>

      <Card title="Before you sign off" actions={<button className="btn sm" onClick={() => go("actions")}>Open the action list →</button>}>
        <div className="grid3">
          <button className="card pad" style={{ textAlign: "left" }} onClick={() => go("actions")}>
            <span className="badge b-hold">⏸ {r.ui.card.held.length} to request</span>
            <p style={{ marginTop: 8 }}><b>Documents from suppliers</b></p>
            <small className="muted">{held} invoices wait on them</small>
          </button>
          <button className="card pad" style={{ textAlign: "left" }} onClick={() => go("actions")}>
            <span className={`badge ${pay ? "b-ok" : "b-brand"}`}>{pay ? "✓ approved" : "awaiting approval"}</span>
            <p style={{ marginTop: 8 }}><b>Pay {r.batch.items.length} late invoice{r.batch.items.length === 1 ? "" : "s"}: {short(r.batch.total)}</b></p>
            <small className="muted">stops further s.16 interest</small>
          </button>
          <button className="card pad" style={{ textAlign: "left" }} onClick={() => go("audit")}>
            <span className={`badge ${filed ? "b-ok" : r.filing?.late_at_review ? "b-bad" : "b-hold"}`}>
              {filed ? "✓ filed (mock)" : r.filing ? (filingDays != null && filingDays < 0 ? `${-filingDays} days late` : `due in ${filingDays} days`) : "none due"}</span>
            <p style={{ marginTop: 8 }}><b>Form MSME-1 and the tax-audit schedule</b></p>
            <small className="muted">Form 3CD cl. 22 / Form 26 ready in the audit pack</small>
          </button>
        </div>
      </Card>
    </div>
  );
}
