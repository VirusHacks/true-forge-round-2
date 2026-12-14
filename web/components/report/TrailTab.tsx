"use client";

// Transparency: what ran where, which model made each call and what it cost, what the harness refused, and a replay
// of the whole review at a readable pace.
import { useMemo, useState } from "react";
import LiveRun from "@/components/LiveRun";
import { BarList } from "@/components/charts";
import { sessionUrl } from "@/components/Session";
import { Card } from "@/components/ui";
import type { Report } from "@/lib/api";
import { narrate, withFirstPass } from "@/lib/narrate";
import { suppliers } from "@/lib/derive";

const usd = (n: number) => `$${n < 0.01 ? n.toFixed(4) : n.toFixed(3)}`;

export default function TrailTab({ r }: { r: Report }) {
  const [replay, setReplay] = useState(false);
  const [only, setOnly] = useState<"all" | "refused">("all");
  const trace = r.trace ?? [];
  const t = r.timings ?? {};
  const sup = suppliers(r);
  const read = sup.filter((s) => s.investigated);
  const flagged = read.map((s) => s.id);
  const events = useMemo(() => withFirstPass(trace).map((l, i) => narrate(l, i, { flagged: flagged.length, suppliers: sup.length })),
    [trace, flagged.length, sup.length]);
  const refused = events.filter((e) => e.tone === "refused");
  const packs = trace.filter((l) => l.tool === "get_context_pack" && !l.args?.cached);
  const packChars = packs.reduce((a, l) => a + l.chars_out, 0);
  const compute = trace.find((l) => l.tool === "compute_review");

  const byModel = new Map<string, { calls: number; cost: number; tokens: number; out: number }>();
  for (const d of r.routing ?? []) {
    const m = byModel.get(d.model) ?? { calls: 0, cost: 0, tokens: 0, out: 0 };
    m.calls += 1; m.cost += d.cost_usd ?? 0; m.tokens += d.prompt_tokens ?? 0; m.out += d.completion_tokens ?? 0;
    byModel.set(d.model, m);
  }
  const bySup = new Map<string, { tokens: number; cost: number; calls: number }>();
  for (const d of r.routing ?? []) {
    const k = d.thread === "main" ? "Main agent (orchestrator)" : `Subagent · ${d.entity ?? "?"}`;
    const m = bySup.get(k) ?? { tokens: 0, cost: 0, calls: 0 };
    m.tokens += d.prompt_tokens ?? 0; m.cost += d.cost_usd ?? 0; m.calls++;
    bySup.set(k, m);
  }
  const moved = (r.routing ?? []).filter((d) => d.refusals > 0 || d.attempts?.length || d.reasons.some((x) => x.includes("up")));
  const total = (r.routing ?? []).reduce((a, d) => a + (d.cost_usd ?? 0), 0);
  const calls = (r.routing ?? []).length;

  const nodes = [
    { t: "Case files", v: `${t.rows?.toLocaleString("en-IN") ?? "—"} rows`, s: `${t.pdfs ?? "—"} PDFs · ${t.emails ?? "—"} emails · read in ${t.ingest_ms ?? "—"} ms` },
    { t: "Evidence graph", v: `${t.graph_ms ?? "—"} ms`, s: "documents linked to suppliers, POs and invoices" },
    { t: "Rules first pass", v: `${sup.length - read.length} of ${sup.length}`, s: `suppliers settled in ${t.first_pass_ms ?? "—"} ms, no model` },
    { t: "TrueForge subagents", v: `${read.length}`, s: `one per unclear supplier · ${packs.length} packs, ${(packChars / 1000).toFixed(0)}K chars` },
    { t: "Rules engine + verifier", v: compute ? `${compute.ms} ms` : "—", s: `${r.ledger.length} approved action${r.ledger.length === 1 ? "" : "s"} · hash ${r.hash?.slice(0, 8) ?? "—"}` },
  ];

  return (
    <div className="stack">
      <Card title="What ran where" sub="TrueForge runs the agent, its subagents, every model call and the approvals. Our MCP harness owns the evidence, the rules and the checks."
        actions={r.session ? <a className="btn sm" href={sessionUrl(r.session)} target="_blank" rel="noreferrer">Open the TrueForge session ↗</a> : undefined}>
        <div className="arch">
          {nodes.map((n) => (
            <div key={n.t} className="node"><b>{n.t}</b><small>{n.s}</small><span className="n-val">{n.v}</span></div>
          ))}
        </div>
      </Card>

      <div className="grid2">
        <Card title="Model calls" sub={calls ? `${calls} calls through TrueForge to the TrueFoundry gateway · ${usd(total)} in all` : "No routed model calls were recorded for this review."} bodyClass="">
          {calls > 0 && (
            <div className="table-wrap">
              <table className="tbl flush">
                <thead><tr><th>Model</th><th className="num">Calls</th><th className="num">Input tokens</th><th className="num">Output</th><th className="num">Cost</th></tr></thead>
                <tbody>
                  {[...byModel.entries()].map(([m, v]) => (
                    <tr key={m}><td><b>{m}</b></td><td className="num">{v.calls}</td><td className="num">{v.tokens.toLocaleString("en-IN")}</td>
                      <td className="num">{v.out.toLocaleString("en-IN")}</td><td className="num">{usd(v.cost)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="card-b">
            <b style={{ fontSize: "0.86rem" }}>Steps up the model ladder</b>{" "}
            <span className="muted" style={{ fontSize: "0.84rem" }}>{moved.length ? `${moved.length} call${moved.length > 1 ? "s" : ""} moved to a stronger model:` : "none — every call stayed on the calibrated model."}</span>
            {moved.slice(0, 6).map((d, i) => (
              <div key={i} style={{ fontSize: "0.8rem", marginTop: 6 }}>
                <span className="chip">{d.thread === "main" ? "main" : d.entity}</span> → <b>{d.model}</b> <span className="muted">{[...d.attempts, ...d.reasons].join("; ")}</span>
              </div>
            ))}
          </div>
        </Card>

        <Card title="Where the tokens went" sub="Input tokens per agent thread. Each subagent sees only its own supplier's evidence pack.">
          {bySup.size ? (
            <BarList format={(n) => `${(n / 1000).toFixed(1)}K`}
              items={[...bySup.entries()].sort((a, b) => b[1].tokens - a[1].tokens).slice(0, 10).map(([k, v]) => ({
                key: k, label: k, value: v.tokens, color: k.startsWith("Main") ? "var(--ink-2)" : "var(--brand)",
                tip: `${v.calls} calls · ${usd(v.cost)}` }))} />
          ) : <p className="empty">No routing log for this review.</p>}
        </Card>
      </div>

      <Card title="Guardrails that fired" sub="Each refusal is the harness rejecting a fact it could not verify. The agent re-read the page and corrected itself — nothing unverified was recorded.">
        {refused.length === 0 ? <p className="empty">None: every fact was accepted on the first try.</p> : (
          <ul className="feed" style={{ maxHeight: 320 }}>
            {refused.map((e) => (
              <li key={e.i}>
                <span className={`f-ic ${e.tone}`}>{e.icon}</span>
                <span className="f-t"><b>{e.title}</b>{e.note ? <span className="note">{e.note}</span> : <small>{e.detail} (reason not logged for reviews before 15 Dec)</small>}</span>
                <span className="f-meta">{e.at?.slice(11, 19)}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Every step of the agent" sub={`${trace.length} calls to our MCP harness, in order. Replay them at a readable pace, or read the list.`}
        actions={<div className="row" style={{ gap: 6 }}>
          {!replay && <><button className={`btn sm ${only === "all" ? "dark" : ""}`} onClick={() => setOnly("all")}>All</button>
            <button className={`btn sm ${only === "refused" ? "dark" : ""}`} onClick={() => setOnly("refused")}>Refused only</button></>}
          <button className="btn sm primary" onClick={() => setReplay(!replay)}>{replay ? "Show the list" : "▶ Replay the review"}</button>
        </div>}>
        {replay ? (
          <LiveRun key="replay" lines={trace} flagged={flagged} suppliers={sup.length} serverStage={r.stage ?? "verified"} replay />
        ) : (
          <ul className="feed" style={{ maxHeight: 560 }}>
            {events.filter((e) => only === "all" || e.tone === "refused").map((e) => (
              <li key={e.i} style={{ animation: "none" }}>
                <span className={`f-ic ${e.tone}`}>{e.icon}</span>
                <span className="f-t"><b>{e.title}</b>{e.detail && <small>{e.detail}</small>}{e.note && <span className="note">{e.note}</span>}</span>
                <span className="f-meta">#{e.i + 1}{e.ms ? <><br />{e.ms} ms</> : null}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
