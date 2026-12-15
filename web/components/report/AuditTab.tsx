"use client";

// The printable file for the tax audit: schedule, MSME-1, held items, actions with their hash, and the controls.
import { HelpTip } from "@/components/Guide";
import { Chips } from "@/components/Sources";
import { Card, Kpi, short } from "@/components/ui";
import { day, inr, type Cite, type Report } from "@/lib/api";
import { invoiceList, names } from "@/lib/derive";
import { sessionUrl } from "@/components/Session";

export default function AuditTab({ r, open }: { r: Report; open: (c: Cite) => void }) {
  const nm = names(r);
  const sched = r.batch.tax_audit_schedule;
  const dis = r.result.invoices.filter((i) => i.disallowed_amount > 0);
  return (
    <div className="stack">
      <section className="card pad">
        <div className="grid3" style={{ gridTemplateColumns: "repeat(4, minmax(0,1fr))", gap: 12, fontSize: "0.84rem" }}>
          <div><div className="muted">Review</div><b className="mono">{r.id}</b></div>
          <div><div className="muted">Verified</div><b>{day(r.updated_at)} {r.updated_at?.slice(11, 16)}</b></div>
          <div><div className="muted row" style={{ gap: 4 }}>Findings hash <HelpTip glossary="findings_hash" /></div><b className="mono">{r.hash}</b></div>
          <div><div className="muted">TrueForge session</div>{r.session
            ? <a className="mono" href={sessionUrl(r.session)} target="_blank" rel="noreferrer">{r.session.slice(0, 20)}… ↗</a> : <span>headless run (benchmark)</span>}</div>
        </div>
      </section>

      <Card title="1 · Tax-audit schedule" sub={sched?.section} bodyClass="">
        <div className="card-b">
          <div className="kpis">
            <Kpi label="Invoices disallowed" value={sched?.disallowed_invoices ?? dis.length} />
            <Kpi label="Disallowed total" value={short(sched?.disallowed_total ?? r.result.disallowed_total)} tone="bad" glossary="disallowed" />
            <Kpi label="Tax effect" value={short(sched?.tax_effect ?? r.result.tax_effect)} glossary="tax_effect" />
            <Kpi label="s.16 interest (memo)" value={short(sched?.s16_interest_memo ?? r.result.s16_interest_total)} glossary="s16_interest" />
          </div>
        </div>
        <div className="table-wrap">
          <table className="tbl flush">
            <thead><tr><th>Invoice</th><th>Supplier</th><th>Accepted</th><th>Due</th><th className="num">Amount</th><th className="num">Disallowed</th><th>Sources</th></tr></thead>
            <tbody>
              {dis.map((i) => (
                <tr key={i.invoice_no}>
                  <td><b>{i.invoice_no}</b></td><td>{nm.get(i.vendor_id) ?? i.vendor_id}</td><td>{day(i.acceptance_date)}</td><td>{day(i.due_date)}</td>
                  <td className="num">{inr(i.amount)}</td><td className="num neg">{inr(i.disallowed_amount)}</td>
                  <td><Chips cites={i.citations} open={open} max={3} /></td>
                </tr>
              ))}
              {dis.length === 0 && <tr><td colSpan={7} className="empty">Nothing is disallowed.</td></tr>}
              {dis.length > 0 && <tr className="total"><td colSpan={5}>Total</td><td className="num neg">{inr(r.result.disallowed_total)}</td><td /></tr>}
            </tbody>
          </table>
        </div>
      </Card>

      {r.filing && (
        <Card title={<span className="row" style={{ gap: 6 }}>2 · Form MSME-1 {r.filing.version ? `(${r.filing.version})` : ""} · {r.filing.period.split(" to ").map(day).join(" to ")} <HelpTip glossary="msme1_v3" /></span>}
          sub={`Due ${day(r.filing.due_by)}. Amounts owed to micro and small suppliers unpaid >45 days after acceptance. ${r.filing.not_included_held_invoices} held invoices are excluded until resolved.`}
          actions={r.filing.filing_required != null ? (
            <span className={`badge ${r.filing.filing_required ? "b-bad" : "b-ok"}`}>
              {r.filing.filing_required ? "Filing required" : "Nil / not required"}
            </span>
          ) : undefined}
          bodyClass="">
          {r.filing.v3_buckets && (
            <div className="v3-grid">
              {[
                ["paid_within_45_days", "Paid within 45d"],
                ["paid_after_45_days", "Paid after 45d"],
                ["outstanding_up_to_45_days", "Unpaid ≤ 45d"],
                ["outstanding_beyond_45_days", "Unpaid > 45d (Reportable)"],
              ].map(([key, label]) => {
                const b = r.filing?.v3_buckets?.[key];
                if (!b) return null;
                return (
                  <div key={key} className="v3-cell">
                    <small>{label}</small>
                    <b className={key === "outstanding_beyond_45_days" && b.total_amount > 0 ? "neg" : ""}>
                      {short(b.total_amount)}
                    </b>
                    <small>{b.count} invoice{b.count === 1 ? "" : "s"}</small>
                  </div>
                );
              })}
            </div>
          )}
          <div className="table-wrap">
            <table className="tbl flush">
              <thead><tr><th>Supplier</th><th>PAN</th><th>Invoice</th><th>Due since</th><th className="num">Amount due</th></tr></thead>
              <tbody>
                {r.filing.items.map((i) => (
                  <tr key={i.invoice_no}><td>{i.supplier}</td><td className="mono">{i.pan ?? "—"}</td><td>{i.invoice_no}</td>
                    <td>{day(i.due_since)}</td><td className="num">{inr(i.amount_due)}</td></tr>
                ))}
                {r.filing.items.length === 0 && <tr><td colSpan={5} className="empty">Nothing to report for this half-year.</td></tr>}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Card title={`${r.filing ? 3 : 2} · Held invoices`} bodyClass="">
        <div className="table-wrap">
          <table className="tbl flush">
            <thead><tr><th>Supplier</th><th>Reason</th><th>Invoices</th><th>Resolve with</th></tr></thead>
            <tbody>
              {r.ui.card.held.map((h) => (
                <tr key={h.vendor + h.reason}><td>{nm.get(h.vendor) ?? h.vendor}</td><td>{h.reason.replace(/_/g, " ").toLowerCase()}</td>
                  <td>{invoiceList(h.invoices)}</td><td>{h.resolve_with}</td></tr>
              ))}
              {r.ui.card.held.length === 0 && <tr><td colSpan={4} className="empty">Nothing is held.</td></tr>}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title={`${r.filing ? 4 : 3} · Actions taken`} sub="Each action names the findings hash it was approved against; a changed fact would change the hash and need approval again." bodyClass="">
        <div className="table-wrap">
          <table className="tbl flush">
            <thead><tr><th>Action</th><th>When</th><th>Findings hash</th></tr></thead>
            <tbody>
              {r.ledger.map((l, i) => (
                <tr key={i}><td>{l.action === "release_payment_batch" ? "Payment batch released" : l.action === "file_return" ? `Form ${l.form ?? ""} filed (mock)` : l.action}</td>
                  <td>{day(l.at)} {l.at.slice(11, 16)}</td><td className="mono">{l.hash}</td></tr>
              ))}
              {r.ledger.length === 0 && <tr><td colSpan={3} className="empty">No action released yet: approval pending in TrueForge.</td></tr>}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="How these figures were produced">
        <div className="principles">
          <div className="principle card"><span className="p-ic">∑</span><b>The model never computes a figure</b>
            <p>It reads documents and records facts. MSMED s.15/16 and s.37(2)(g) run as code, checked by an independent second implementation.</p></div>
          <div className="principle card"><span className="p-ic">📄</span><b>Every fact quotes its source</b>
            <p>A quote not on the cited page, another supplier&apos;s document, or injected instructions are refused before anything is recorded.</p></div>
          <div className="principle card"><span className="p-ic">✋</span><b>A person approves each action</b>
            <p>In TrueForge, tied to the findings hash above. Nothing is paid or filed without it.</p></div>
        </div>
      </Card>
    </div>
  );
}
