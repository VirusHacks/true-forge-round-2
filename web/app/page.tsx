"use client";

import Link from "next/link";
import { day, inr } from "@/lib/api";
import { released, STATUS, suppliers } from "@/lib/derive";
import { useReport } from "@/lib/report";

export default function Overview() {
  const { report: r, runs, error, loading, pick } = useReport();
  if (loading && !r) return <main className="page"><p className="empty">Opening the latest review…</p></main>;
  if (!r) {
    return (
      <main className="page">
        <h1 className="statement">No review yet.</h1>
        <p className="lead">{error} Load your case and run the first review; the results appear here.</p>
        <Link className="primary big" href="/review">Run a review</Link>
      </main>
    );
  }
  const card = r.ui.card;
  const fy = r.config.tax_year ? `FY ${r.config.tax_year.start.slice(0, 4)}-${r.config.tax_year.end.slice(2, 4)}` : "";
  const pay = released(r, "release_payment_batch");
  const filed = released(r, "file_return");
  const sup = suppliers(r);
  const investigated = sup.filter((s) => s.investigated).length;
  const counts = Object.entries(card.status_counts).filter(([, n]) => n > 0);
  const total = counts.reduce((a, [, n]) => a + n, 0);

  return (
    <main className="page">
      <p className="kicker">
        {r.config.company?.name} · {fy} · review of {day(r.updated_at)} ·{" "}
        {r.stage === "released" ? <span className="ok">approved</span> : <span className="warn">awaiting approval</span>}
      </p>
      <h1 className="statement">
        {r.result.disallowed_total > 0 ? (
          <><span className="fig neg">{inr(r.result.disallowed_total)}</span> of supplier payments cannot be deducted this year.</>
        ) : (
          <>Every MSME supplier was paid in time: nothing is disallowed this year.</>
        )}
      </h1>
      <p className="lead">
        Income-tax Act 2025 s.37(2)(g): a payment to a micro or small supplier made after the MSMED Act due date is
        deductible only in the year it is paid. Tax effect this year <b>{inr(r.result.tax_effect)}</b>.
      </p>

      <ul className="ledger-row" aria-label="Key figures">
        <li><span>Disallowed this year</span><b className="fig neg">{inr(r.result.disallowed_total)}</b></li>
        <li><span>Tax effect</span><b className="fig">{inr(r.result.tax_effect)}</b></li>
        <li><span>Interest owed to suppliers <small>MSMED s.16, never deductible</small></span>
          <b className="fig neg">{inr(r.result.s16_interest_total)}</b></li>
        <li><span>Invoices held for a document</span><b className="fig held">{card.kpis["Invoices held"]}</b></li>
      </ul>

      <section className="two">
        <div>
          <h2>Before you close the books</h2>
          <ol className="checklist">
            <li className={card.held.length ? "" : "done"}>
              <b>{card.held.length ? `Request ${card.held.length} document${card.held.length > 1 ? "s" : ""} from suppliers` : "No documents to request"}</b>
              <span>{card.held.length ? `${card.kpis["Invoices held"]} invoices stay held until they arrive.` : "Every invoice could be decided."}</span>
              {card.held.length > 0 && <Link href="/todo">See the requests</Link>}
            </li>
            <li className={pay ? "done" : ""}>
              <b>{r.batch.items.length ? `Pay ${r.batch.items.length} late invoice${r.batch.items.length > 1 ? "s" : ""}: ${inr(r.batch.total)}` : "No late invoices left unpaid"}</b>
              <span>{pay ? `Approved and released ${day(pay.at)}.` : "Paying stops s.16 interest. Waiting for approval in TrueForge."}</span>
            </li>
            {r.filing && (
              <li className={filed ? "done" : r.filing.late_at_review ? "late" : ""}>
                <b>File Form MSME-1 for {r.filing.period.split(" to ").map(day).join(" – ")}</b>
                <span>
                  Due {day(r.filing.due_by)}. {r.filing.items.length} invoice{r.filing.items.length === 1 ? "" : "s"},{" "}
                  {inr(r.filing.total_due)}. {filed ? `Filed ${day(filed.at)} (mock).` : "Waiting for approval."}
                </span>
              </li>
            )}
            <li className="done">
              <b>Tax-audit schedule ready</b>
              <span>Form 3CD clause 22 / Form No. 26: {r.batch.tax_audit_schedule?.disallowed_invoices ?? 0} invoices.</span>
              <Link href="/audit">Open the audit pack</Link>
            </li>
          </ol>
        </div>
        <div>
          <h2>Where the invoices stand</h2>
          <div className="stack" role="img" aria-label="Invoices by status">
            {counts.map(([k, n]) => (
              <span key={k} style={{ flex: n, background: STATUS[k]?.[1] ?? "#999" }} title={`${STATUS[k]?.[0] ?? k}: ${n}`} />
            ))}
          </div>
          <ul className="legend">
            {counts.map(([k, n]) => (
              <li key={k}><i style={{ background: STATUS[k]?.[1] }} />{STATUS[k]?.[0] ?? k}<b>{n.toLocaleString("en-IN")}</b></li>
            ))}
            <li className="sum">Invoices reviewed<b>{total.toLocaleString("en-IN")}</b></li>
          </ul>
          <p className="note">
            {sup.length} suppliers. The rules settled {sup.length - investigated}; {investigated} needed their documents
            read, by one TrueForge subagent each. <Link href="/suppliers">See the suppliers</Link>
          </p>
        </div>
      </section>

      <section>
        <h2>Approved reviews <small>newest first</small></h2>
        <table className="grid">
          <thead><tr><th>Date</th><th>Case</th><th className="num">Disallowed</th><th className="num">Tax effect</th><th>Status</th><th /></tr></thead>
          <tbody>
            {runs.filter((x) => x.stage === "released").slice(0, 8).map((x) => (
              <tr key={x.id} aria-current={x.id === r.id ? "true" : undefined}>
                <td>{day(x.updated_at)} {x.updated_at?.slice(11, 16)}</td>
                <td>{x.case_id}</td>
                <td className="num fig">{inr(x.totals.disallowed_total)}</td>
                <td className="num fig">{inr(x.totals.tax_effect)}</td>
                <td>{x.stage === "released" ? "Approved" : "Awaiting approval"}</td>
                <td>{x.id === r.id ? "Showing" : <button className="linkish" onClick={() => pick(x.id)}>Open</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}
