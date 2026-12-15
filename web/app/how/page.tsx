import Link from "next/link";

const VIEWS: [string, string, string][] = [
  ["alive", "How the graph steers TrueForge", "TrueForge decides when an agent acts; our workflow graph decides what is allowed next."],
  ["workflow", "From a case folder to an approved, traceable answer", "The review end to end, across TrueForge and our harness."],
  ["architecture", "Where each stage runs", "Ten stages, two systems, one TrueForge session."],
  ["graphs", "Three graphs, every node and edge", "Evidence, workflow and lineage: what agents read, what they may do, how each figure was made."],
  ["context", "Each agent reads only what it needs", "One supplier's evidence pack, about 7% of the case, with a receipt."],
];

const MODELS: [string, string, string, string][] = [
  ["DeepSeek V4.1 Flash (default, ×3)", "54 of 54", "62 s", "$0.21"],
  ["GLM 5.3 Flash", "18 of 18", "85 s", "$0.14"],
  ["MiMo v2.6 Flash", "18 of 18", "307 s", "$0.13"],
  ["Claude Haiku 5.5 (fallback)", "18 of 18", "117 s", "$0.50"],
  ["MiniMax M3.1 Flash", "18 of 18", "288 s", "$0.25"],
  ["Qwen3 8 27B", "18 of 18", "688 s", "$0.77"],
];

export default function How() {
  return (
    <main className="page how">
      <p className="kicker">How it works</p>
      <h1 className="statement">The model reads the evidence. Code computes every rupee. A person approves every action.</h1>
      <p className="lead">
        Built on TrueForge: it runs the agents, every model call and the approvals. Our MCP harness holds the evidence
        graph, the rules and the checks. <Link href="/review">Run a review</Link> to see it live.
      </p>
      <figure className="hero">
        <video src="/diagrams/alive.mp4" autoPlay loop muted playsInline poster="/diagrams/alive.png" />
        <figcaption><b>{VIEWS[0][1]}.</b> {VIEWS[0][2]}</figcaption>
      </figure>
      <div className="gallery">
        {VIEWS.slice(1).map(([f, t, d]) => (
          <figure key={f}>
            <a href={`/diagrams/${f}.png`} target="_blank" rel="noreferrer"><img src={`/diagrams/${f}.png`} alt={t} /></a>
            <figcaption><b>{t}.</b> {d}</figcaption>
          </figure>
        ))}
      </div>
      <section className="two">
        <div>
          <h2>Controls you can rely on</h2>
          <ul className="controls">
            <li><b>No silent errors.</b> 54 of 54 live reviews exact on the final release (DeepSeek, all 18 cases three
              times); anything the evidence cannot settle is held, with what would resolve it.</li>
            <li><b>Every figure traceable</b> to a page or a row, from the answer sheet and the audit pack.</li>
            <li><b>Prompt injection contained.</b> A document that gives instructions or claims a payment the ledger does not
              show is quarantined, however it is worded; the supplier is held.</li>
            <li><b>Approvals in TrueForge</b> for the payment batch and the MSME-1 filing, tied to the checked findings.</li>
            <li><b>Your data stays local.</b> The harness and TrueForge run on your machine; only model calls leave it, through
              your TrueFoundry gateway.</li>
          </ul>
        </div>
        <div>
          <h2>Models measured <small>the same 18 cases, final code</small></h2>
          <table className="grid compact">
            <thead><tr><th>Model</th><th>Exact</th><th className="num">600 invoices</th><th className="num">Cost of 18</th></tr></thead>
            <tbody>{MODELS.map(([m, e, t, c]) => <tr key={m}><td>{m}</td><td>{e}</td><td className="num">{t}</td><td className="num fig">{c}</td></tr>)}</tbody>
          </table>
          <p className="note">Any model in your TrueForge works; switching is one command. Figures from docs/RUNS.md.</p>
        </div>
      </section>
    </main>
  );
}
