"use client";

import { useEffect, useMemo, useState } from "react";
import { api, type Citation, type InvoiceRow, type RunState, type Trace } from "@/lib/api";

const STAGES: [RunState["stage"], string][] = [
  ["started", "Case read and first pass done"],
  ["computed", "Rules applied"],
  ["verified", "Findings verified"],
  ["released", "Payment batch approved"],
];

function Cites({ cites, open }: { cites: Citation[]; open: (c: Citation) => void }) {
  const seen = new Set<string>();
  const unique = cites.filter((c) => {
    const key = `${c.doc_id}|${c.page ?? c.row ?? ""}`;
    return seen.has(key) ? false : (seen.add(key), true);
  });
  return (
    <span>
      {unique.map((c, i) => (
        <button key={i} className="cite" onClick={() => open(c)} title={c.quote ?? c.doc_id}>
          {c.doc_id.split("/").pop()}
          {c.page ? ` p${c.page}` : c.row ? ` ${c.row}` : ""}
        </button>
      ))}
    </span>
  );
}

function Viewer({ cite, close }: { cite: Citation; close: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close]);
  const src = api.docUrl(cite.doc_id) + (cite.page && cite.doc_id.endsWith(".pdf") ? `#page=${cite.page}` : "");
  const isImg = /\.(png|jpe?g|webp)$/i.test(cite.doc_id);
  return (
    <div className="viewer" role="dialog" aria-modal="true" aria-label={cite.doc_id} onClick={close}>
      <div className="paper" onClick={(e) => e.stopPropagation()}>
        <header>
          <span>
            <strong>{cite.doc_id}</strong>
            {cite.page ? `, page ${cite.page}` : ""}
            {cite.row ? `, row ${cite.row}` : ""}
            {cite.quote && <> · <q>{cite.quote}</q></>}
          </span>
          <button onClick={close} autoFocus>Close</button>
        </header>
        {isImg ? (
          <div style={{ flex: 1, overflow: "auto", padding: "1rem", textAlign: "center", background: "#f5f5f5" }}>
            <img src={src} alt={cite.doc_id} style={{ maxWidth: "100%", height: "auto" }} />
          </div>
        ) : (
          <iframe src={src} title={cite.doc_id} />
        )}
      </div>
    </div>
  );
}

function Lineage({ id, open }: { id: string; open: (c: Citation) => void }) {
  const [trace, setTrace] = useState<Trace | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setTrace(null);
    setError(null);
    api.trace(id).then(setTrace).catch((e) => setError((e as Error).message));
  }, [id]);
  if (error) return <p className="empty">{error}</p>;
  if (!trace) return <p className="empty">Working it out…</p>;
  const byId = new Map(trace.nodes.map((n) => [n.id, n]));
  return (
    <ol className="lineage">
      {trace.edges.map((e, i) => {
        const from = byId.get(e.from)!;
        const to = byId.get(e.to)!;
        return (
          <li key={i}>
            <span className={`node k-${from.kind}`}>{from.label}</span>
            <Cites cites={from.cite} open={open} />
            <small className="rule">{e.rule}</small>
            {i === trace.edges.length - 1 && <span className={`node k-${to.kind}`}>{to.label}</span>}
          </li>
        );
      })}
    </ol>
  );
}

export default function Register({ caseKey, title }: { caseKey: string; title?: string }) {
  const [run, setRun] = useState<RunState | null>(null);
  const [cite, setCite] = useState<Citation | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    let alive = true;
    const tick = () => api.run().then((r) => alive && setRun(r)).catch(() => {});
    tick();
    const id = setInterval(tick, 2000);
    return () => { alive = false; clearInterval(id); };
  }, [caseKey]);

  const byNo = useMemo(() => {
    const m = new Map<string, InvoiceRow>();
    run?.result?.invoices.forEach((r) => m.set(r.invoice_no, r));
    return m;
  }, [run?.result]);

  if (!run || !run.case) {
    return (
      <aside className="register" aria-label="Register">
        <h2>Register</h2>
        <p className="empty">Load a case on the left. Progress and every figure, with its source, appear here.</p>
      </aside>
    );
  }

  const card = run.result?.card;
  const reached = STAGES.findIndex(([s]) => s === run.stage);
  const found = query.trim() ? byNo.get(query.trim()) : undefined;

  return (
    <aside className="register" aria-label="Register">
      <h2>{title ?? run.case.replace(/\/case$/, "")}</h2>

      {run.start_error && (
        <p className="error" role="alert">Review turn failed: {run.start_error}</p>
      )}

      {run.stage === "new" ? (
        <p className="empty">
          {run.starting
            ? "Starting TrueForge session and reading documents…"
            : "Loaded. Click Start review, or in the session ask: “Run the year-end MSME review for this case.”"}
        </p>
      ) : (
        <div className="progress" aria-live="polite">
          {run.flagged.length > 0 && (
            <>
              <div>
                Suppliers investigated: {run.recorded.length} of {run.flagged.length}
              </div>
              <div className="bar" aria-hidden="true">
                <span style={{ width: `${(100 * run.recorded.length) / run.flagged.length}%` }} />
              </div>
              <div className="chips">
                {run.flagged.map((v) => (
                  <span key={v} className={`chip ${run.recorded.includes(v) ? "done" : ""}`}>{v}</span>
                ))}
              </div>
            </>
          )}
          {run.usage && (
            <p className="usage">
              This review: {run.usage.seconds} s · {Math.round(run.usage.input_tokens / 1000)}K input tokens ·
              ${run.usage.cost_usd.toFixed(4)} (TrueForge metrics)
            </p>
          )}
          <ol className="steps">
            {STAGES.map(([s, label], i) => (
              <li key={s} style={{ color: i <= reached ? "var(--ink)" : undefined }}>{label}</li>
            ))}
          </ol>
        </div>
      )}

      {card && (
        <>
          <h3>Totals</h3>
          <ul className="ruled">
            <li className="total">
              <span className="label">Disallowed for the year</span>
              <span className="fig st-DISALLOWED">{card.kpis["Disallowed total"]}</span>
            </li>
            <li>
              <span className="label">Tax effect (deduction moves to the year of payment)</span>
              <span className="fig">{card.kpis["Tax effect"]}</span>
            </li>
            <li>
              <span className="label">
                Interest owed to suppliers for paying late
                <small>MSMED s.16: compound, monthly rests, 3 × the RBI bank rate. A memo: never deductible.</small>
              </span>
              <span className="fig st-DISALLOWED">{card.kpis["s.16 interest owed (memo)"]}</span>
            </li>
            <li>
              <span className="label">Invoices reviewed</span>
              <span className="fig">{card.kpis["Invoices reviewed"]}</span>
            </li>
            <li>
              <span className="label">Held for a document</span>
              <span className="fig st-HELD">{card.kpis["Invoices held"]}</span>
            </li>
          </ul>

          <h3>Changed by the investigation</h3>
          {card.changed.length === 0 ? (
            <p className="empty">Nothing changed from the first pass.</p>
          ) : (
            <ul className="ruled">
              {card.changed.map((c) => (
                <li key={c.invoice}>
                  <span className="label">
                    {c.invoice} <small>{c.was} → {c.now}</small>
                    <Cites cites={(byNo.get(c.invoice)?.citations ?? []).filter((x) => x.doc_id.includes("/"))} open={setCite} />
                  </span>
                  <span className={`fig st-${c.now.split("/")[0]}`}>{c.disallowed}</span>
                </li>
              ))}
            </ul>
          )}

          <h3>Held, and what would resolve it</h3>
          {card.held.length === 0 ? (
            <p className="empty">Nothing is held.</p>
          ) : (
            <ul className="ruled">
              {card.held.map((h) => (
                <li key={h.vendor + h.reason}>
                  <span className="label">
                    {h.vendor}, {h.reason.toLowerCase().replace(/_/g, " ")}
                    <small>{h.invoices}. Needs {h.resolve_with}.</small>
                  </span>
                </li>
              ))}
            </ul>
          )}

          <h3>Payment batch</h3>
          <ul className="ruled">
            <li>
              <span className="label">
                {card.payment_batch.items} late invoices to pay now
                <small>{run.stage === "released" ? "Approved in the session." : "Waiting for approval in the session."}</small>
              </span>
              <span className="fig">{card.payment_batch.total}</span>
            </li>
          </ul>

          {card.statutory_return && (
            <>
              <h3>Statutory return</h3>
              <ul className="ruled">
                <li>
                  <span className="label">
                    Form {card.statutory_return.form}, {card.statutory_return.period}
                    <small>
                      {card.statutory_return.items} invoices unpaid 45+ days after acceptance at the half-year end ·
                      due by {card.statutory_return.due_by}
                      {card.statutory_return.late_at_review ? " (already late at the review date)" : ""} ·{" "}
                      {run.filed ? "Filed after approval (mock)." : "Waiting for approval in the session."}
                    </small>
                  </span>
                  <span className="fig">₹{card.statutory_return.total_due.toLocaleString("en-IN")}</span>
                </li>
              </ul>
            </>
          )}

          {run.result && run.result.invoices.length <= 40 && (
            <>
              <h3>Answer sheet: every invoice</h3>
              <ul className="ruled sheet">
                {[...run.result.invoices].sort((x, y) => x.invoice_no.localeCompare(y.invoice_no)).map((r) => (
                  <li key={r.invoice_no}>
                    <button className="linkish" onClick={() => setQuery(r.invoice_no)}>{r.invoice_no}</button>
                    <span className="label">
                      <small>
                        {r.vendor_id} · {r.status}{r.reason ? ` (${r.reason.replace(/_/g, " ").toLowerCase()})` : ""}
                        {r.due_date ? ` · due ${r.due_date}` : ""}
                      </small>
                    </span>
                    <span className={`fig st-${r.status}`}>₹{r.disallowed_amount.toLocaleString("en-IN")}</span>
                  </li>
                ))}
              </ul>
            </>
          )}

          <h3>Check one invoice</h3>
          <div className="lookup">
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Invoice number, e.g. D1"
              aria-label="Invoice number" />
          </div>
          {query.trim() && !found && <p className="empty">No invoice {query.trim()} in this case.</p>}
          {found && (
            <ul className="ruled">
              <li>
                <span className="label">
                  {found.invoice_no} <small>{found.vendor_id}, {found.status}{found.reason ? ` (${found.reason})` : ""}</small>
                  <small>Accepted {found.acceptance_date ?? "—"}, due {found.due_date ?? "—"}</small>
                </span>
                <span className={`fig st-${found.status}`}>
                  ₹{found.disallowed_amount.toLocaleString("en-IN")}
                </span>
              </li>
            </ul>
          )}
          {found && (
            <>
              <h3>How this was worked out</h3>
              <Lineage id={found.invoice_no} open={setCite} />
            </>
          )}
        </>
      )}

      {cite && <Viewer cite={cite} close={() => setCite(null)} />}
    </aside>
  );
}
