"use client";

// How this result was made: who did what, who worked when, what was refused, which models read and what they cost, and
// the recorded run itself, to watch again.
import { ExternalLink, Pause, Play, RotateCcw, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import CommandCenter from "@/components/cc/CommandCenter";
import AgentFlowGraph from "@/components/cc/AgentFlowGraph";
import { Clock } from "@/components/cc/parts";
import { Inspector } from "@/components/cc/Side";
import { DevLog, Lanes } from "@/components/cc/Timeline";
import { Dialog } from "@/components/Dialog";
import { ActorIcon } from "@/components/icons";
import { Failed, Loading, More, Note, plural, Section, Seg } from "@/components/ui";
import { clock, inr, type Report, type RunState } from "@/lib/api";
import { names, suppliers } from "@/lib/derive";
import { activityAt, buildView, isPlumbing, upTo } from "@/lib/investigation";
import { count, refusalLines, seconds } from "@/lib/plain";
import { sessionUrl } from "@/lib/trueforge";
import { useInvestigation, type Live } from "@/lib/useInvestigation";

const usd = (n: number) => `$${n < 0.01 ? n.toFixed(4) : n.toFixed(3)}`;
const RISK: Record<string, string> = { routine: "Routine", ocr_vision: "A scan to read by eye", adversarial: "Instructions hidden in a file", legal_judgment: "Wording that needs judgement" };
const TOOL: Record<string, string> = { start_case: "Opening the case", get_context_pack: "Asking for an evidence pack", expand: "Opening a document", record_facts: "Handing in facts", compute_review: "Asking for the calculation", verify_findings: "Asking for the check", release_payment_batch: "Asking to release the payment batch", file_return: "Asking to file Form MSME-1", trace_figure: "Tracing a figure" };

export default function HowItRan({ r }: { r: Report }) {
  const live = useInvestigation({ runId: r.id });
  const { view, activity, events } = live;
  const [replay, setReplay] = useState(false);
  const [thread, setThread] = useState<string | null>(null);
  const nm = names(r), t = r.timings ?? {}, trace = r.trace ?? [];
  const readBy = suppliers(r).filter((s) => s.read), total = r.entities.length;
  const took = (tool: string) => trace.findLast((l) => l.tool === tool && l.args?.ok !== false)?.ms;
  const refused = trace.filter((l) => l.args?.ok === false);
  const agent = [view.main, ...view.agents].find((a) => a?.thread === thread), supplier = view.suppliers.find((s) => !agent?.main && agent?.suppliers.includes(s.id));
  const waited = [view.pay, view.file].reduce((n, d) => n + (d.asked && d.at ? d.at - d.asked : 0), 0);
  const calc = took("compute_review"), check = took("verify_findings");

  if (replay) return <Replay r={r} live={live} close={() => setReplay(false)} />;
  return (
    <>
      <Section title="Who did what" note="The AI only read. Code worked out every figure. A person decided.">
        <ol className="ran">
          <li><h3><ActorIcon actor="code" size={18} />Code prepared the case</h3><p className="big">{t.total_ms != null ? `${t.total_ms.toLocaleString("en-IN")} ms` : "–"}</p>
            <p>{t.rows != null ? `${plural(t.rows, "row")} and ${plural((t.pdfs ?? 0) + (t.images ?? 0) + (t.emails ?? 0), "document")} read and linked. ` : ""}{total - readBy.length ? `${count(total - readBy.length, true)} of ${total} suppliers settled with no AI.` : "Every supplier needed a reader."}</p></li>
          <li><h3><ActorIcon actor="ai" size={18} />AI read the documents</h3><p className="big">{view.agents.length || (activity && !view.hasLog ? readBy.length : 0)}</p>
            <p>{view.agents.length ? `${view.agents.length === 1 ? "Agent, for one supplier" : `Agents, one for each supplier, up to ${view.peak} at the same time`}.` : readBy.length ? view.hasLog ? "Extra agents. The main agent read the documents itself." : `${readBy.length === 1 ? "Supplier" : "Suppliers"} read. The number of agents is not on record.` : "Agents. Nothing had to be read."}</p></li>
          <li><h3><ActorIcon actor="code" size={18} />Code calculated and checked</h3><p className="big">{calc != null ? `${calc + (check ?? 0)} ms` : "–"}</p>
            <p>{plural(r.result.invoices.length, "bill")} worked out twice, by two separate calculations that had to agree. Every quote was looked up again.</p></li>
          <li><h3><ActorIcon actor="person" size={18} />A person approved</h3><p className="big">{r.ledger.length}<span style={{ fontSize: "var(--t-m)", color: "var(--ink-3)" }}> of 2</span></p>
            <p>{[view.pay, view.file].some((d) => d.state === "asked") ? "An approval is still waiting in TrueForge." : r.ledger.length ? `In TrueForge${waited ? `, after ${seconds(waited)} of waiting for an answer` : ""}.` : "Nothing was approved in this review."}</p></li>
        </ol>
      </Section>

      <Section title="Verification & agent flow" note="Every stage, spawned supplier reader, deterministic check and approval. Click any node to open its details.">
        <AgentFlowGraph live={live} report={r} title="Verification Process — How it ran" />
      </Section>

      <Section title="Who worked when" note={view.agents.length ? "From TrueForge’s own event log. Choose an agent to see its task, its files and every step." : undefined}
        action={view.hasLog ? <button type="button" className="btn sm" onClick={() => setReplay(true)}><Play size={14} aria-hidden="true" />Watch it again</button> : undefined}>
        {!live.ready ? <Loading label="Reading the event log" /> : live.offline ? <Failed what="The event log" error={live.offline} retry={live.refresh} />
          : view.hasLog ? <Clock skew={0} running={false} at={view.ended ?? view.last ?? 0}><Lanes view={view} onPick={setThread} all /></Clock>
          : <Note tone="info" title={activity?.feed.state === "gone" ? "The TrueForge session of this review no longer exists" : "This review has no TrueForge session"}>{activity?.feed.state === "gone" ? "Its event log went with it, so the agents cannot be drawn. The harness kept its own log of every tool call, below." : "It was run without one, for a test or a benchmark. The harness kept its own log of every tool call, below."}</Note>}
      </Section>

      <Section title="What was sent back" note="When an answer could not be proved, the harness refused it and said why. The agent had to read again.">
        {refused.length ? (
          <ul className="sent">
            {refused.map((l, i) => (
              <li key={i}>
                <div><b>{l.args.entity_id ? nm.get(String(l.args.entity_id)) ?? String(l.args.entity_id) : "The main agent"}</b><p>{TOOL[l.tool] ?? l.tool}{l.at ? `, ${clock(l.at)}` : ""}</p></div>
                <div className="stack" style={{ gap: 3 }}>{l.note ? refusalLines(l.note).map((x) => <span key={x}>{x}</span>) : <span className="muted">The reason was not written down.</span>}</div>
              </li>
            ))}
          </ul>
        ) : <p className="muted">Nothing. Every fact was proved the first time.</p>}
      </Section>

      <Models r={r} live={live} nm={nm} />

      <Section title="For developers" action={r.session ? <a className="btn sm" href={sessionUrl(r.session)} target="_blank" rel="noreferrer">TrueForge session<ExternalLink size={14} aria-hidden="true" /></a> : undefined}>
        <More label={`The complete log: ${view.hasLog ? `${plural(events.length, "TrueForge event")}, ` : ""}${plural(trace.length, "tool call")}`}><DevLog events={events} view={view} activity={activity} /></More>
      </Section>

      <Dialog open={!!agent} onClose={() => setThread(null)} width={520} flush title={supplier ? "Supplier" : "Main agent"}>{agent && <Inspector view={view} supplier={supplier} agent={agent} />}</Dialog>
    </>
  );
}

// ---- Models ----

function Models({ r, live, nm }: { r: Report; live: Live; nm: Map<string, string> }) {
  const calls = r.routing ?? [], [by, setBy] = useState<"model" | "who">("model"), [all, setAll] = useState(false);
  const sum = (key: (d: Report["routing"][number]) => string) => {
    const m = new Map<string, { calls: number; tin: number; tout: number; cost: number }>();
    for (const d of calls) { const x = m.get(key(d)) ?? { calls: 0, tin: 0, tout: 0, cost: 0 }; x.calls++; x.tin += d.prompt_tokens ?? 0; x.tout += d.completion_tokens ?? 0; x.cost += d.cost_usd ?? 0; m.set(key(d), x); }
    return [...m].sort((a, b) => b[1].tin - a[1].tin);
  };
  const who = (d: Report["routing"][number]) => (d.thread === "main" ? "Main agent" : d.entity ? nm.get(d.entity) ?? d.entity : "An agent");
  const cost = calls.reduce((n, d) => n + (d.cost_usd ?? 0), 0), rows = sum(by === "model" ? (d) => d.model : who);
  const picks = calls.filter((d, i) => d.entity && calls.findIndex((x) => x.entity === d.entity && x.model === d.model) === i);
  const { view } = live;
  if (!calls.length) return (
    <Section title="Models and cost" help="router">
      {view.models.length || view.tokens ? (
        <dl className="facts"><div><dt>Model</dt><dd className="code">{view.models.join(", ") || "not reported"}</dd></div><div><dt>Tokens</dt><dd className="num">{view.tokens ? view.tokens.toLocaleString("en-IN") : "not reported"}</dd></div>{view.cost != null && <div><dt>Cost</dt><dd className="num">{usd(view.cost)}</dd></div>}</dl>
      ) : <p className="muted">No model call was recorded for this review.</p>}
    </Section>
  );
  return (
    <Section title="Models and cost" help="router" note={`${plural(calls.length, "call")} to a model, ${usd(cost)} in all.`}>
      <div className="stack">
        <Seg label="Group the calls" value={by} onChange={setBy} items={[{ id: "model", label: "By model" }, { id: "who", label: "By agent" }]} />
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>{by === "model" ? "Model" : "Agent"}</th><th className="r">Calls</th><th className="r">Tokens read</th><th className="r">Tokens written</th><th className="r">Cost</th></tr></thead>
            <tbody>{(all ? rows : rows.slice(0, 8)).map(([k, v]) => <tr key={k}><td><b>{k}</b></td><td className="r">{v.calls}</td><td className="r">{v.tin.toLocaleString("en-IN")}</td><td className="r">{v.tout.toLocaleString("en-IN")}</td><td className="r">{usd(v.cost)}</td></tr>)}</tbody>
          </table>
        </div>
        {rows.length > 8 && <button type="button" className="btn sm" style={{ justifySelf: "start" }} onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${rows.length}`}</button>}
        {picks.length > 0 && (
          <More label="Why each supplier got its model">
            <div className="tbl-wrap" style={{ marginTop: 8, maxHeight: 420, overflow: "auto" }}>
              <table className="tbl">
                <thead><tr><th>Supplier</th><th>What made it hard</th><th className="r">Money at stake</th><th>Model</th><th>Moved up because</th></tr></thead>
                <tbody>{picks.map((d, i) => <tr key={i}><td><b>{who(d)}</b></td><td>{RISK[d.risk_class ?? ""] ?? (d.risk_class ?? "Not recorded").replace(/_/g, " ")}{d.materiality && d.materiality !== "standard" ? `, ${d.materiality} amount` : ""}</td><td className="r">{d.exposure_amount ? inr(d.exposure_amount) : "–"}</td><td className="code">{d.model}</td><td className="muted">{[d.refusals ? `${plural(d.refusals, "answer")} sent back` : "", ...(d.attempts ?? []), ...d.reasons.filter((x) => /up|floor|critical|high|boundary/i.test(x))].filter(Boolean).join("; ") || "–"}</td></tr>)}</tbody>
              </table>
            </div>
          </More>
        )}
      </div>
    </Section>
  );
}

// ---- The recorded run, at its own pace ----

function Replay({ r, live, close }: { r: Report; live: Live; close: () => void }) {
  const { activity, events, brief } = live;
  const t0 = live.view.started ?? Date.parse(events[0]?.at ?? ""), end = (live.view.ended ?? live.view.last ?? t0) + 400;
  // Minutes spent waiting for an approval are skipped, and said so; everything else keeps its real pace.
  const waits = useMemo(() => [live.view.pay, live.view.file].flatMap((d) => (d.asked && d.at && d.at - d.asked > 4000 ? [[d.asked + 1500, d.at - 1500] as const] : [])), [live.view.pay, live.view.file]);
  const skipped = waits.reduce((n, [a, b]) => n + b - a, 0), len = end - t0 - skipped;
  const real = (pos: number) => { let t = t0 + pos; for (const [a, b] of waits) if (t > a) t += b - a; return Math.min(t, end); };
  const [pos, setPos] = useState(0), [play, setPlay] = useState(true), [speed, setSpeed] = useState(1), [seen, setSeen] = useState(0);
  const at = real(pos);
  const last = useRef(0);
  useEffect(() => {
    if (!play) return;
    let id = 0;
    last.current = performance.now();
    const tick = (now: number) => {
      const step = (now - last.current) * speed;
      if (step > 60) {                                                      // sixteen pictures a second are plenty for a log
        last.current = now;
        setPos((p) => Math.min(p + step, len));
      }
      id = requestAnimationFrame(tick);
    };
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [play, speed, len]);
  useEffect(() => { if (pos >= len) setPlay(false); }, [pos, len]);
  const go = (to: number) => { setPos(to); setSeen(upTo(events, real(to)).at(-1)?.n ?? 0); };

  const now = useMemo<Live>(() => {
    const act = activity ? activityAt(activity, at) : null, list = upTo(events, at);
    const b = brief && act && act.stage !== "new" ? { ...brief, entities: brief.entities.map((e) => { const has = act.recorded.includes(e.id); return { ...e, recorded: has, facts: has ? e.facts : null }; }) } : null;
    const run = act && ["verified", "released"].includes(act.stage) ? ({ result: { card: r.ui.card, invoices: r.ui.invoices, findings_hash: r.ui.findings_hash } } as RunState) : null;
    return { ...live, activity: act && { ...act, active: false }, events: list, brief: b, run, view: buildView(act, list, b), seen, skew: 0 };
  }, [activity, events, brief, at, live, r, seen]);
  const calls = now.events.reduce((n, e) => n + (e.kind === "message" ? e.calls.filter((c) => !isPlumbing(c.tool)).length : 0), 0);

  return (
    <div style={{ paddingTop: 18 }}>
      <div className="rep-bar no-print">
        <button type="button" className="btn primary sm" onClick={() => { if (pos >= len) go(0); setPlay(!play); }}>{play ? <Pause size={15} aria-hidden="true" /> : pos >= len ? <RotateCcw size={15} aria-hidden="true" /> : <Play size={15} aria-hidden="true" />}{play ? "Pause" : pos >= len ? "Play again" : "Play"}</button>
        <span className="num">{seconds(pos)} <span className="dim">of {seconds(len)}, {plural(calls, "tool call")}</span></span>
        <input type="range" aria-label="Moment in the review" aria-valuetext={`${seconds(pos)} of ${seconds(len)}`} min={0} max={Math.round(len)} step={100} value={Math.round(pos)} style={{ "--p": `${(pos / len) * 100}%` } as React.CSSProperties} onChange={(e) => { setPlay(false); go(Number(e.target.value)); }} />
        <span className="row" style={{ gap: 4, flexWrap: "nowrap" }}>
          <button type="button" className="btn sm quiet" aria-pressed={speed > 1} onClick={() => setSpeed(speed === 1 ? 4 : 1)}>{speed === 1 ? "Real pace" : "4 times faster"}</button>
          <button type="button" className="btn sm" onClick={close}><X size={15} aria-hidden="true" />Close</button>
        </span>
        {skipped > 0 && <small className="dim">The {seconds(skipped)} a person took to answer {waits.length > 1 ? "two approvals are" : "an approval is"} left out.</small>}
      </div>
      <CommandCenter live={now} company={r.config.company?.name ?? r.case_id ?? ""} agent="" replayAt={at} />
    </div>
  );
}
