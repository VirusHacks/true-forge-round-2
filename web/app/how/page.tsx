import Link from "next/link";
import { Card, PageHeader } from "@/components/ui";

const VIEWS: [string, string, string][] = [
  ["alive", "How the graph steers TrueForge", "TrueForge decides when an agent acts; our workflow graph decides what is allowed next."],
  ["workflow", "From a case folder to an approved, traceable answer", "The review end to end, across TrueForge and our harness."],
  ["architecture", "Where each stage runs", "Ten stages, two systems, one TrueForge session."],
  ["graphs", "Three graphs, every node and edge", "Evidence, workflow and lineage: what agents read, what they may do, how each figure was made."],
  ["context", "Each agent reads only what it needs", "One supplier's evidence pack, about 7% of the case, with a receipt."],
];

const MODELS: [string, string, string, string][] = [
  ["DeepSeek V4.1 Flash (default)", "51 of 51", "108 s", "$0.18"],
  ["GLM 5.3 Flash", "17 of 17", "99 s", "$0.13"],
  ["Claude Haiku 5.5 (fallback)", "17 of 17", "93 s", "$0.39"],
  ["Claude Sonnet 5.5", "17 of 17", "86 s", "$6.60"],
  ["Claude Opus 5.5", "17 of 17", "127 s", "$11.52"],
];

const PRINCIPLES: [string, string, string][] = [
  ["📄", "The model reads the evidence", "Subagents read certificates, purchase orders and emails, one supplier each, and record facts with exact quotes."],
  ["∑", "Code computes every rupee", "MSMED s.15/16 and s.37(2)(g) run as code; an independent second implementation checks every figure."],
  ["✋", "A person approves every action", "The payment batch and the MSME-1 filing wait for approval in TrueForge, tied to the findings hash."],
];

export default function How() {
  return (
    <main className="page how">
      <PageHeader eyebrow="How it works" title="The model reads. Code computes. You approve."
        sub={<>Built on TrueForge: it runs the agents, every model call and the approvals. Our MCP harness holds the evidence graph, the rules
          and the checks. <Link href="/review">Run a review</Link> to see it live.</>} />
      <div className="principles">
        {PRINCIPLES.map(([ic, t, d]) => (
          <div key={t} className="card principle"><span className="p-ic">{ic}</span><b>{t}</b><p>{d}</p></div>
        ))}
      </div>
      <div className="section-title">The review, animated</div>
      <figure className="card pad">
        <video src="/diagrams/alive.mp4" autoPlay loop muted playsInline poster="/diagrams/alive.png" />
        <figcaption><b>{VIEWS[0][1]}.</b> {VIEWS[0][2]}</figcaption>
      </figure>
      <div className="section-title">Architecture</div>
      <div className="grid2">
        {VIEWS.slice(1).map(([f, t, d]) => (
          <figure key={f} className="card pad">
            <a href={`/diagrams/${f}.png`} target="_blank" rel="noreferrer"><img src={`/diagrams/${f}.png`} alt={t} /></a>
            <figcaption><b>{t}.</b> {d}</figcaption>
          </figure>
        ))}
      </div>
      <div className="grid2" style={{ marginTop: 18 }}>
        <Card title="Controls you can rely on">
          <ul style={{ margin: 0, paddingLeft: 18, color: "var(--ink-2)", lineHeight: 1.7, fontSize: "0.9rem" }}>
            <li><b>No silent errors.</b> 120 of 120 live reviews exact on DeepSeek and the Claude models; anything the evidence cannot settle is held, with what would resolve it.</li>
            <li><b>Every figure traceable</b> to a page or a row, from the results and the audit pack.</li>
            <li><b>Prompt injection contained.</b> Instructions to an AI found in a document quarantine it; the supplier is held.</li>
            <li><b>Approvals in TrueForge</b> for the payment batch and the MSME-1 filing, tied to the checked findings.</li>
            <li><b>Your data stays yours.</b> Only model calls leave the server, through your TrueFoundry gateway.</li>
          </ul>
        </Card>
        <Card title="Models measured" sub="The same 17 cases" bodyClass="">
          <div className="table-wrap" style={{ marginTop: 10 }}>
            <table className="tbl flush">
              <thead><tr><th>Model</th><th>Exact</th><th className="num">600 invoices</th><th className="num">Cost of 17</th></tr></thead>
              <tbody>{MODELS.map(([m, e, t, c]) => <tr key={m}><td>{m}</td><td><span className="badge b-ok">✓ {e}</span></td><td className="num">{t}</td><td className="num">{c}</td></tr>)}</tbody>
            </table>
          </div>
          <p className="muted" style={{ padding: "10px 18px 16px", fontSize: "0.8rem" }}>Any model in your TrueForge works; switching is one command. Figures from docs/RUNS.md.</p>
        </Card>
      </div>
    </main>
  );
}
