"use client";

// Beside the work: the words the agents quoted, one agent in detail, and the TrueForge session itself.
import { ExternalLink } from "lucide-react";
import { useState } from "react";
import { Cite } from "@/components/Evidence";
import { Empty, Mark, More, Note, plural } from "@/components/ui";
import { inr } from "@/lib/api";
import { isPlumbing, type Agent, type Step, type Supplier, type View } from "@/lib/investigation";
import { flagReasons, reasonText, refusalLines, seconds } from "@/lib/plain";
import { sessionUrl } from "@/lib/trueforge";
import { FileRow, Moves, tookOf, Elapsed } from "./parts";

/** Every quote, newest supplier first. What was sent back is listed too: a refusal is the check doing its work. */
export function Found({ view, onPick }: { view: View; onPick: (id: string) => void }) {
  const rows = view.suppliers.filter((s) => s.quotes.length || s.refusals.length)
    .map((s) => ({ s, at: s.agent?.steps.filter((x) => x.tool === "record_facts").at(-1)?.end ?? 0 }))
    .sort((a, b) => b.at - a.at);
  if (!rows.length) {
    if (view.loaded.state === "done" && !view.suppliers.length && view.phase !== "starting") return (
      <div style={{ padding: "4px 20px" }}><Empty title="Nothing had to be read">Code settled every supplier from the accounts and from the text of the documents, so no agent had to quote anything.</Empty></div>
    );
    return (
      <div style={{ padding: "4px 20px" }}>
        <Empty title="No evidence yet">When an agent hands in its facts, the exact words it relied on appear here. Each quote is checked against the file before it is accepted.</Empty>
      </div>
    );
  }
  return (
    <ul className="found">
      {rows.map(({ s }) => (
        <li key={s.id}>
          <button type="button" className="found-who" onClick={() => onPick(s.id)}>{s.name}</button>
          {s.state === "corrected" && <p className="found-no"><b>Sent back.</b> {refusalLines(s.refusals.at(-1))[0]}</p>}
          {s.state !== "corrected" && s.refusals.length > 0 && <p className="dim" style={{ fontSize: "var(--t-xs)" }}>Accepted after {plural(s.refusals.length, "correction")}</p>}
          {s.quotes.slice(0, 2).map((q) => <QuoteLine key={q.quote} q={q} />)}
          {s.quotes.length > 2 && <More label={plural(s.quotes.length - 2, "more quote")}><div className="stack" style={{ gap: 12, paddingTop: 6 }}>{s.quotes.slice(2).map((q) => <QuoteLine key={q.quote} q={q} />)}</div></More>}
        </li>
      ))}
    </ul>
  );
}

function QuoteLine({ q }: { q: Supplier["quotes"][number] }) {
  return (
    <div className="found-q">
      <b>{q.fact}</b>
      <p><q className="quote-mark">{q.quote}</q></p>
      <Cite c={{ doc_id: q.doc_id, page: q.page, quote: q.quote, fact: q.fact }} />
    </div>
  );
}

const DID: Record<string, string> = {
  start_case: "Opened the case", get_context_pack: "Received the evidence pack", expand: "Opened a document in full", record_facts: "Handed in the facts",
  compute_review: "Asked code to calculate", verify_findings: "Asked code to check every figure", release_payment_batch: "Asked to release the payment batch",
  file_return: "Asked to file Form MSME-1", create_sub_agent: "Started an agent", trace_figure: "Traced a figure to its source",
};

export function StepList({ a, start }: { a: Agent; start: number }) {
  const steps = a.steps.filter((x) => !isPlumbing(x.tool));
  if (!steps.length) return <p className="muted">It has not done anything yet.</p>;
  return (
    <ol className="acts">
      {steps.map((x, i) => <StepLine key={`${x.n}-${i}`} x={x} start={start} />)}
    </ol>
  );
}

function StepLine({ x, start }: { x: Step; start: number }) {
  if (x.kind === "said") return <li><time>{seconds(x.at - start)}</time>Wrote<p>{x.text}</p></li>;
  const a = x.call?.args ?? {};
  const open = x.end === undefined;
  return (
    <li className={open ? "now" : x.ok ? "ok" : "no"}>
      <time>{seconds(x.at - start)}</time>
      {DID[x.tool ?? ""] ?? "Used a tool"} <span className="code dim">{x.tool}</span>
      {x.tool === "create_sub_agent" && a.name && <p>{String(a.name)}</p>}
      {x.tool === "expand" && <p>{String(a.doc_id ?? "")}</p>}
      {x.tool === "record_facts" && x.ok && <p>{plural(x.call?.quotes ?? 0, "quote")} checked against the files. Accepted in {seconds((x.end ?? x.at) - x.at)}.</p>}
      {open && <p>Waiting for the answer</p>}
      {x.ok === false && refusalLines(x.answer).map((l) => <p key={l} style={{ color: "var(--bad)" }}>{l}</p>)}
    </li>
  );
}

/** One supplier and the agent reading it, or the main agent on its own. */
export function Inspector({ view, supplier: s, agent: a }: { view: View; supplier?: Supplier; agent?: Agent }) {
  const opened = s?.state === "recorded" || !!a?.steps.some((x) => x.tool === "get_context_pack" && x.ok);
  const start = a?.began ?? a?.started ?? 0;
  return (
    <div className="ins">
      <header>
        <h2>{s?.name ?? a?.title ?? "Agent"}</h2>
        <p className="muted">
          {a ? a.main ? "Read by the main agent" : a.queued ? "Its own agent, waiting for a free place" : <>Its own agent, {a.state === "working" ? "working for " : "finished in "}<Elapsed from={a.began ?? a.started} to={a.ended} /></> : "No agent has been started for it yet"}
        </p>
      </header>
      {s && (
        <section>
          <h3>Why it needs reading</h3>
          <ul className="plain-list">{flagReasons(s.brief).map((f) => <li key={f.code}>{f.text}{f.n > 1 ? ` (${f.n} files)` : ""}</li>)}</ul>
        </section>
      )}
      {s?.state === "corrected" && <Note tone="bad" title="Its last answer was sent back">{refusalLines(s.refusals.at(-1)).join(". ")}</Note>}
      {s && s.changes.length > 0 && <section><h3>What its findings changed</h3>{s.changes.map((c) => <p className="dim" key={c.id} style={{ fontSize: "var(--t-xs)" }}>{reasonText(c.nowReason)}</p>)}<Moves s={s} /></section>}
      {s && s.brief.records.length > 0 && !s.changes.length && (
        <section>
          <h3>Its bills in the first pass</h3>
          <ul className="ins-bills">{s.brief.records.slice(0, 6).map((r) => <li key={r.id}><span className="cond">{r.id}</span><span className="money">{inr(r.amount)}</span>{r.status && <Mark status={r.status} size={15} />}</li>)}</ul>
          {s.brief.records.length > 6 && <p className="dim">and {plural(s.brief.records.length - 6, "more bill")}</p>}
        </section>
      )}
      {s && (
        <section>
          <h3>{plural(s.brief.documents.length, "file")} in its evidence pack</h3>
          {s.brief.documents.map((d) => <FileRow key={d.doc_id} d={d} opened={opened} quotes={s.quotes.filter((q) => q.doc_id === d.doc_id)} />)}
        </section>
      )}
      {a && <section><h3>What {a.main ? "the main agent" : "the agent"} did</h3><StepList a={a} start={start} /></section>}
      {a?.task && (
        <section>
          <More label="The task it was given"><p className="said">{a.task}</p></More>
          <More label="Technical details">
            <dl className="facts"><div><dt>Thread</dt><dd className="code">{a.thread}</dd></div><div><dt>Model</dt><dd className="code">{a.models.join(", ") || "not reported"}</dd></div>
              <div><dt>Tokens</dt><dd className="num">{a.tokens.toLocaleString("en-IN")}</dd></div>{tookOf(a) !== undefined && <div><dt>Time</dt><dd>{seconds(tookOf(a)!)}</dd></div>}</dl>
          </More>
        </section>
      )}
      {!a && view.phase === "reading" && <p className="dim">TrueForge runs up to ten agents at the same time. This supplier is waiting for a place.</p>}
    </div>
  );
}

export function Session({ session, agent, asked }: { session: string | null; agent: string; asked: boolean }) {
  const src = sessionUrl(session, agent);
  // TrueForge puts the cursor in its chat box as it opens, which would scroll this page. It may take the focus once it has settled.
  const [settling, setSettling] = useState(true);
  const loaded = () => { setTimeout(() => setSettling(false), 1800); };
  return (
    <div className="sess-wrap">
      <div className="sess-h">
        {asked ? <p><b>Your approval is waiting.</b> Choose Approve once, or Deny from the menu beside it.</p> : <p>{session ? "The live session: the agents, every tool call and the approvals." : "The session opens when a review starts."}</p>}
        <a className="btn sm" href={src} target="_blank" rel="noreferrer"><ExternalLink size={14} aria-hidden="true" />New tab</a>
      </div>
      <iframe className="sess" src={src} title="TrueForge session" allow="clipboard-write" inert={settling} onLoad={loaded} />
    </div>
  );
}
