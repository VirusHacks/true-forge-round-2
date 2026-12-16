"use client";

// One review, from the first pass to the last approval, as it happens. The main thread runs down the margin: code
// prepares the case, agents branch off to read, code calculates and checks, and you approve. Everything drawn here comes
// from TrueForge's event log and the harness's own state.
import { PanelRight, PenLine, Timer } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";
import { useCallback, useContext, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Dialog } from "@/components/Dialog";
import { Sources } from "@/components/Evidence";
import { HelpTip, type GlossaryKey } from "@/components/Guide";
import { ActorIcon, StatusIcon, type Actor } from "@/components/icons";
import { More, Note, plural, Tabs } from "@/components/ui";
import { clock, day, inr } from "@/lib/api";
import { say } from "@/lib/headline";
import type { CodeStep, Decision } from "@/lib/investigation";
import { count, refusalLines } from "@/lib/plain";
import type { Live } from "@/lib/useInvestigation";
import { Clock, Elapsed } from "./parts";
import AgentFlowGraph from "./AgentFlowGraph";
import { Found, Inspector, Session } from "./Side";
import { GLIDE, Glides, SupplierGrid, Threads, Wire, type Pick } from "./Suppliers";
import { DevLog, Lanes } from "./Timeline";

type Panel = "found" | "agent" | "session";
const WIDE = 1120;

export default function CommandCenter({ live, company, agent, replayAt, tools, intake, idle, leave }: {
  live: Live; company: string; agent: string; replayAt?: number; tools?: React.ReactNode;
  /** Before the start: what is in the case, and the button that starts it. The thread below is the plan. */
  intake?: React.ReactNode; idle?: { title: string; sub: string; tools: React.ReactNode }; leave?: React.ReactNode;
}) {
  const { view, activity, brief, run, events, seen, skew, offline } = live;
  const replay = replayAt !== undefined;
  const [pick, setPick] = useState<Pick>(null);
  const [panel, setPanel] = useState<Panel>("found");
  const [drawer, setDrawer] = useState(false);
  const [wide, setWide] = useState(false);
  const [sessionSeen, setSessionSeen] = useState(false);
  const box = useRef<HTMLDivElement>(null), flow = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setWide(el.clientWidth >= WIDE));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const own = useRef(false);                                                // has the person chosen what the side panel shows?
  const show = useCallback((p: Panel) => { own.current = true; setPanel(p); if (!wide) setDrawer(true); }, [wide]);
  const choose = useCallback((p: Pick) => {
    own.current = !!p;
    setPick(p);
    if (p) { setPanel("agent"); if (!wide) setDrawer(true); } else { setPanel("found"); setDrawer(false); }
  }, [wide]);

  const supplier = view.suppliers.find((s) => s.id === pick?.supplier || (!!pick?.thread && s.agent?.thread === pick.thread && !s.agent.main));
  const picked = supplier?.agent ?? [view.main, ...view.agents].find((a) => a?.thread === pick?.thread);
  const words = idle ?? say(view, activity, brief, run);
  const tone = "tone" in words ? words.tone : undefined;
  const session = activity?.feed.session ?? null;
  const asked = !replay && (view.pay.state === "asked" || view.file.state === "asked");
  const quotes = view.suppliers.reduce((n, s) => n + s.quotes.length, 0);
  const soon = !replay && view.compute.state !== "todo";
  useEffect(() => { if (panel === "session" || (wide && soon)) setSessionSeen(true); }, [panel, wide, soon]);   // loaded early, so it is ready when you are needed
  useEffect(() => { if (asked && wide && !own.current) setPanel("session"); }, [asked, wide]);
  const running = !replay && !["done", "stopped", "failed", "idle"].includes(view.phase);
  const year = brief?.config?.tax_year?.end;

  const tabs: { id: Panel; label: string; count?: number | null }[] = [
    { id: "found", label: "Evidence", count: quotes || null },
    ...(pick ? [{ id: "agent" as const, label: picked && !supplier ? "Main agent" : "Supplier" }] : []),
    ...(replay ? [] : [{ id: "session" as const, label: "TrueForge" }]),
  ];
  const side = (
    <>
      <div hidden={panel !== "found"}><Found view={view} onPick={(id) => choose({ supplier: id })} /></div>
      <div hidden={panel !== "agent"}>{(supplier || picked) && <Inspector view={view} supplier={supplier} agent={picked} />}</div>
      {!replay && (sessionSeen || panel === "session") && <div hidden={panel !== "session"} className="sess-slot"><Session session={session} agent={agent} asked={asked} /></div>}
    </>
  );

  const aside = (
    <aside className={`cc-side ${replay ? "" : "pinned"}`} aria-label="Details">
      <div className="cc-panel">
        <div className="side-h"><Tabs label="Details" tabs={tabs} value={panel} onChange={show} className="seg" item="" /></div>
        <div className="side-b">{side}</div>
      </div>
    </aside>
  );

  return (
    <Sources run={activity?.active ? null : activity?.run}>
      <Clock skew={skew} running={running} at={replayAt}>
        <div className={`cc ${wide && !idle ? "split" : ""}`} ref={box} data-tour="review-live-run">
          <header className={`cc-top ${idle ? "idle" : ""}`}>
            <div className="cc-bar">
              {idle ? leave : <b>{company}</b>}{year && <span>Year to {day(year)}</span>}{replay && <span className="tag">Replay of a recorded review</span>}
              {!idle && (
                <span className="cc-bar-end no-print">
                  {view.started && !replay && <span className="cc-clock" title={view.ended ? "From start to finish" : "Since the start"}><Timer size={15} aria-hidden="true" /><span className="sr">{view.ended ? "From start to finish: " : "Since the start: "}</span><Elapsed from={view.started} to={view.ended ?? (running || replay ? undefined : view.last)} /></span>}
                  {tools}
                </span>
              )}
            </div>
            <div className="cc-say">
              <h1 className={tone ? `t-${tone}` : ""}>
                <AnimatePresence mode="wait" initial={false}>
                  <motion.span key={words.title} className="cc-line" initial={{ clipPath: "inset(0 0 100% 0)", y: 14 }} animate={{ clipPath: "inset(-10% 0 -20% 0)", y: 0 }}
                    exit={{ clipPath: "inset(100% 0 0 0)", y: -10, transition: { duration: 0.16 } }}>{words.title}</motion.span>
                </AnimatePresence>
              </h1>
              <p>{words.sub}</p>
              <span className="sr" role="status">{words.title}. {words.sub}</span>
            </div>
            {idle ? <div className="cc-tools no-print">{idle.tools}</div> : !replay && (asked ? !wide || panel !== "session" : !wide) && (
              <div className="cc-tools no-print">
                {asked ? <button type="button" className="btn person" onClick={() => show("session")}><PenLine size={16} aria-hidden="true" />Approve in TrueForge</button>
                  : <button type="button" className="btn" onClick={() => show("session")}><PanelRight size={16} aria-hidden="true" />TrueForge session</button>}
              </div>
            )}
          </header>

          {offline && <div className="cc-wide"><Note tone="hold" live title="The desk lost touch with its server">{`${offline} What you see is the last picture received. It tries again by itself.`}</Note></div>}

          {intake ?? <Money live={live} />}

          <div className="cc-main">
            <Flow live={live} flow={flow} pick={pick} onPick={choose} onSession={() => show("session")} asked={asked} replay={replay} seen={seen} wire={!wide && <Wire view={view} total={quotes} onAll={() => show("found")} />} />
            {!idle && (
              <AgentFlowGraph
                live={live}
                title="How it ran — Verification Process"
                onOpenSession={() => show("session")}
              />
            )}
            {!idle && <div className="cc-more">
              <More label={`Who worked when${view.peak > 1 ? `: up to ${view.peak} agents at the same time` : ""}`}><Lanes view={view} onPick={(thread) => choose({ thread })} /></More>
              <More label="Developer view"><DevLog events={events} view={view} activity={activity} /></More>
            </div>}
          </div>

          {/* TrueForge scrolls its chat as messages arrive, and the browser lets that scroll the page around it too, unless
              the frame stands in a fixed box of its own. */}
          {wide && !idle && (replay ? aside : createPortal(aside, document.body))}
        </div>

        <Dialog open={!wide && drawer} onClose={() => { setDrawer(false); setPick(null); }} width={520} flush
          title={panel === "found" ? "Evidence" : panel === "session" ? "TrueForge session" : supplier ? "Supplier" : "Main agent"} className={panel === "session" ? "sess-dlg" : ""}>
          <Sources run={activity?.active ? null : activity?.run}>{side}</Sources>
        </Dialog>
      </Clock>
    </Sources>
  );
}

// ---- Money: in pencil until code has checked it, then written over in ink ----

function Money({ live: { view, activity, brief, run } }: { live: Live }) {
  const first = brief?.first_pass;
  const inked = !!activity && (activity.stage === "verified" || activity.stage === "released");
  const calc = (view.compute.state === "done" ? view.compute.data?.result : undefined) as { disallowed_total?: number; tax_effect?: number; status_counts?: Record<string, number> } | undefined;
  const card = inked ? run?.result?.card : undefined;
  const num = (s?: string) => (s ? Number(s.replace(/[^\d-]/g, "")) : undefined);
  const total = num(card?.kpis["Disallowed total"]) ?? calc?.disallowed_total ?? first?.disallowed_total;
  const tax = num(card?.kpis["Tax effect"]) ?? calc?.tax_effect ?? first?.tax_effect;
  const held = (card?.status_counts ?? calc?.status_counts ?? first?.status_counts)?.HELD ?? (first ? 0 : undefined);
  const interest = num(card?.kpis["s.16 interest owed (memo)"]);
  const ink = inked && !!(card || calc);
  const was = (_now?: number, _then?: number) => null;
  return (
    <section className="cc-money" aria-label="Result so far">
      <Fig label="Cannot be deducted this year" help="disallowed" value={total} ink={ink} big note={ink ? <>Checked by code{was(total, first?.disallowed_total)}</> : calc ? "Calculated, not checked yet" : first ? "An estimate from the accounts" : undefined} />
      <Fig label="Extra tax this year" help="tax_effect" value={tax} ink={ink} note={ink ? was(tax, first?.tax_effect) : undefined} />
      <Fig label="Interest owed" help="s16_interest" value={interest} ink={ink} note={ink ? "To suppliers paid late" : "Known after the check"} />
      <Fig label="Bills held" help="held" value={held} ink={ink} plain note={held ? "Waiting for a document" : undefined} />
    </section>
  );
}

function Fig({ label, help, value, ink, note, big, plain }: {
  label: string; help: GlossaryKey; value?: number; ink: boolean; note?: React.ReactNode; big?: boolean; plain?: boolean;
}) {
  const [now, setNow] = useState({ value, ink, n: 0 });
  const [old, setOld] = useState<{ value?: number; ink: boolean } | null>(null);
  useEffect(() => {
    if (value === now.value && ink === now.ink) return;
    setOld(now.value === undefined ? null : { value: now.value, ink: now.ink });
    setNow({ value, ink, n: now.n + 1 });
    const t = setTimeout(() => setOld(null), 900);
    return () => clearTimeout(t);
  }, [value, ink]);                                                         // eslint-disable-line react-hooks/exhaustive-deps
  const text = (v?: number) => (v === undefined ? "–" : plain ? v.toLocaleString("en-IN") : inr(v));
  return (
    <div className={`fig ${big ? "big" : ""}`}>
      <span className="fig-l">{label}<HelpTip glossary={help} /></span>
      <span className="cc-sum">
        {old && <span className={`cc-rub ${old.ink ? "" : "pencil"}`} aria-hidden="true">{text(old.value)}</span>}
        <span key={now.n} className={`${now.n ? "cc-write" : ""} ${now.value === undefined ? "none" : now.ink ? (plain ? "" : "inked") : "pencil"}`}>{text(now.value)}</span>
      </span>
      {note && <span className="fig-n">{note}</span>}
    </div>
  );
}

// ---- The thread and its five places ----

const STILL = { duration: 0 };
const ORDER = ["open", "read", "sum", "you", "end"] as const;

function Flow({ live, flow, pick, onPick, onSession, asked, replay, seen, wire }: {
  wire: React.ReactNode; live: Live; flow: React.RefObject<HTMLDivElement | null>; pick: Pick; onPick: (p: Pick) => void; onSession: () => void; asked: boolean; replay: boolean; seen: number;
}) {
  const { view, activity, brief, run, events } = live;
  const { phase } = view;
  const reached = phase === "done" ? 4 : phase === "approval" || (["stopped", "failed"].includes(phase) && ["verified", "released"].includes(activity?.stage ?? "")) ? 3
    : view.compute.state !== "todo" || phase === "calculating" || phase === "verifying" ? 2 : view.loaded.state === "done" || (activity?.stage ?? "new") !== "new" ? 1 : 0;
  const over = ["done", "stopped", "failed"].includes(phase);
  const ready = phase === "done" || (over && ["verified", "released"].includes(activity?.stage ?? ""));      // a declined request leaves the verified result in place
  const state = (i: number) => (phase === "idle" ? "plan" : i < reached || (over && i <= reached) ? "past" : i === reached ? "now" : "todo");
  const flagged = view.suppliers.length, settled = brief?.settled ?? [];
  const t = activity?.timings ?? {}, g = brief?.graph;
  const read = view.suppliers.filter((s) => s.state === "recorded").length;
  const working = view.agents.filter((a) => a.state === "working" && !a.queued).length;

  // once everyone has been read, the sheets fold to one line each and the calculation moves up
  const [own, setOwn] = useState<boolean | null>(null);
  const fold = flagged + view.agents.length > 0 && (own ?? reached >= 2);
  const strung = !fold && flagged + view.agents.length <= 6;                // a strand to each supplier only while there are few

  const [settledIn, setSettledIn] = useState(false);
  useEffect(() => { if (!live.ready) return; const id = setTimeout(() => setSettledIn(true), 900); return () => clearTimeout(id); }, [live.ready]);

  // how far the thread has been drawn
  const [line, setLine] = useState({ top: 0, to: 0, end: 0 });
  const key = `${reached}|${flagged}|${view.agents.length}|${phase}`;
  useLayoutEffect(() => {
    const el = flow.current;
    if (!el) return;
    const measure = () => {
      const at = (id: string) => { const n = el.querySelector<HTMLElement>(`[data-node="${id}"]`); return n ? n.offsetTop + (n.querySelector<HTMLElement>(".st-node")?.offsetHeight ?? 44) / 2 : 0; };
      const next = { top: at("open"), to: at(ORDER[reached]), end: at("end") };
      setLine((p) => (p.top === next.top && p.to === next.to && p.end === next.end ? p : next));
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    el.querySelectorAll(".st").forEach((n) => ro.observe(n));
    return () => ro.disconnect();
  }, [flow, key, reached, fold]);

  return (
    <Glides.Provider value={settledIn ? GLIDE : STILL}>
    <div className={`cc-flow ${strung ? "strung" : ""}`} ref={flow}>
      <span className="cc-trunk plan" style={{ top: line.top, height: Math.max(0, line.end - line.top) }} aria-hidden="true" />
      <span className="cc-trunk sewn" style={{ top: line.top, height: Math.max(0, line.to - line.top) }} aria-hidden="true" />
      {strung && <Threads view={view} events={events} seen={seen} fold={fold} />}

      <Stage id="open" actor="code" fold={fold} state={state(0)} title="Code prepares the case"
        note={t.total_ms ? `${plural(Number(t.rows ?? 0), "row")} and ${plural(Number(t.pdfs ?? 0) + Number(t.images ?? 0) + Number(t.emails ?? 0), "document")} read, linked and calculated once, in ${t.total_ms.toLocaleString("en-IN")} milliseconds.` : "Reads every row, ties each document to its supplier, and applies the rules once."}>
        {settled.length > 0 && (
          <More label={flagged ? `${count(settled.length, true)} of ${settled.length + flagged} suppliers settled without AI` : `All ${settled.length} suppliers settled without AI`}>
            <ul className="settled-list">
              {settled.slice(0, 60).map((s) => {
                const kinds = [...new Set(s.records.map((r) => r.status))];
                return <li key={s.id}>{kinds.slice(0, 3).map((k) => <StatusIcon key={k} status={k} size={15} />)}<span>{s.row.vendor_name || s.id}</span></li>;
              })}
            </ul>
            {settled.length > 60 && <p className="dim">and {settled.length - 60} more</p>}
            {g && <p className="dim" style={{ fontSize: "var(--t-xs)", paddingTop: 8 }}>{plural(g.links, "link")} between {plural(g.documents, "document")} and the accounts{g.unlinked_documents ? `. ${plural(g.unlinked_documents, "document")} named no supplier and went to no agent` : ""}.</p>}
          </More>
        )}
      </Stage>

      <Stage id="read" actor="ai" fold={fold} state={state(1)} title="AI reads the documents"
        note={!brief ? "Only the suppliers that code could not settle." : !flagged ? "Nothing needed reading." : view.agents.length ? working || reached < 2 ? `${count(flagged, true)} supplier${flagged === 1 ? "" : "s"} need${flagged === 1 ? "s" : ""} a reader. ${working ? `${count(working, true)} agent${working === 1 ? " is" : "s are"} at work, ${read} done.` : `${read} done.`}` : `${count(view.agents.length, true)} agent${view.agents.length === 1 ? "" : "s"} read ${read === flagged ? "" : `${read} of `}${count(flagged)} supplier${flagged === 1 ? "" : "s"}${view.agents.length > view.peak && view.peak > 1 ? `, up to ${count(view.peak)} at a time` : view.peak > 1 ? " at the same time" : ""}.` : `${count(flagged, true)} supplier${flagged === 1 ? "" : "s"} need${flagged === 1 ? "s" : ""} a reader. ${read ? `${count(read, true)} done.` : ""}`}
        act={view.main && <>{reached >= 2 && flagged > 0 && <button type="button" className="btn quiet sm" onClick={() => setOwn(!fold)}>{fold ? "Show details" : "Hide details"}</button>}<button type="button" className="btn quiet sm" aria-pressed={pick?.thread === "main"} onClick={() => onPick(pick?.thread === "main" ? null : { thread: "main" })}><ActorIcon actor="ai" size={15} />Main agent</button></>}>
        {view.main && state(1) === "now" && view.main.said && <p className="said main-said">{view.main.said}</p>}
        {flagged > 0 || view.agents.length > 0 ? <SupplierGrid view={view} pick={pick} onPick={onPick} fold={fold} /> : null}
        {wire}
      </Stage>

      <Stage id="sum" actor="code" fold={fold} state={state(2)} title="Code calculates and checks" note="No AI takes part. The same facts always give the same result.">
        <div className="sums">
          <Sum step={view.compute} title="Calculate" tool="compute_review" todo="Applies the payment rules to every bill, using the facts the agents recorded." busy="Applying the rules to every bill" ok={(s) => `Every bill worked out${s.ms !== undefined ? ` in ${s.ms} milliseconds` : ""}.`} />
          <Sum step={view.verify} title="Check" tool="verify_findings" todo="Looks up every quote again, and has a second, separate calculation agree on every bill." busy="Looking up every quote and recalculating" ok={(s) => `Both calculations agree, and every quote was found again${s.ms !== undefined ? `. ${s.ms} milliseconds` : ""}.`} />
        </div>
      </Stage>

      <Stage id="you" actor="person" fold={fold} state={state(3)} title="You approve" note="Two separate approvals, given in TrueForge. Both are simulated: no money moves and nothing is filed.">
        <div className="slips">
          <Slip d={view.pay} name="Payment batch" tool="release_payment_batch" asked={asked} onSession={onSession} later="Comes after the check" at={activity?.released?.at} seen={live}
            detail={run?.result?.card ? (run.result.card.payment_batch.items ? `${plural(run.result.card.payment_batch.items, "overdue bill")}, ${run.result.card.payment_batch.total}` : "No overdue bill is left to pay") : undefined} />
          <Slip d={view.file} name="Form MSME-1" tool="file_return" asked={asked} onSession={onSession} later={view.pay.state === "done" ? "Being prepared" : view.pay.state === "declined" ? "Not asked for" : "Comes after the payment batch"} at={activity?.filed?.at} seen={live}
            detail={run?.result?.card?.statutory_return ? `${run.result.card.statutory_return.items ? `${plural(run.result.card.statutory_return.items, "bill")}, ${inr(run.result.card.statutory_return.total_due)} due to suppliers` : "No bill has to be listed"}. Due by ${day(run.result.card.statutory_return.due_by)}` : undefined} />
        </div>
        {activity?.hash && reached >= 3 && <p className="seal-line">Your approval is tied to the seal <span className="code">{activity.hash}</span><HelpTip glossary="findings_hash" /></p>}
      </Stage>

      <Stage id="end" actor="code" last fold={fold} state={ready ? "past" : phase === "idle" ? "plan" : "todo"} title={ready ? "The result is ready" : "Result and audit pack"} note={ready ? undefined : "Every figure with its proof, ready to print."}>
        {ready && activity?.run && !replay && (
          <div className="row" style={{ paddingTop: 4 }}>
            <Link className="btn primary lg" href={`/report?run=${encodeURIComponent(activity.run)}`}>See the result</Link>
            <Link className="btn lg" href={`/report?run=${encodeURIComponent(activity.run)}&tab=audit`}>Open the audit pack</Link>
          </div>
        )}
      </Stage>
    </div>
    </Glides.Provider>
  );
}

function Stage({ id, actor, state, title, note, act, children, last, fold }: {
  id: string; actor: Actor; state: string; title: string; note?: React.ReactNode; act?: React.ReactNode; children?: React.ReactNode; last?: boolean; fold: boolean;
}) {
  return (
    <motion.section layout="position" layoutDependency={fold} transition={{ layout: useContext(Glides) }} className={`st ${state} by-${actor} ${last ? "last" : ""}`} data-node={id} aria-label={title}>
      <span className={`st-node ${actor === "code" ? "ink" : ""}`}>{last ? <svg viewBox="0 0 28 28" aria-hidden="true"><circle cx="14" cy="14" r="11" fill="none" stroke="var(--ink)" strokeWidth="2" /><path d="m9 14.4 3.4 3.4L19.2 10.6" fill="none" stroke="var(--ink)" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" /></svg> : <ActorIcon actor={actor} size={28} />}</span>
      <div className="st-h"><div><h2>{title}</h2>{note && <p>{note}</p>}</div>{act && <span className="st-act">{act}</span>}</div>
      {children}
    </motion.section>
  );
}

function Sum({ step, title, tool, todo, busy, ok }: { step: CodeStep; title: string; tool: string; todo: string; busy: string; ok: (s: CodeStep) => string }) {
  return (
    <div className={`sum ${step.state}`}>
      <h3>{title}<span className="code">{tool}</span>{step.state === "running" && <span className="spin" aria-hidden="true" />}</h3>
      {step.state === "refused" ? refusalLines(step.said).slice(0, 3).map((l) => <p key={l}>{l}</p>)
        : <p>{step.state === "done" ? ok(step) : step.state === "running" ? busy : todo}{step.state === "done" && step.tries > 1 ? ` It took ${step.tries} tries.` : ""}</p>}
    </div>
  );
}

function Slip({ d, name, tool, detail, later, at, asked, onSession, seen }: {
  d: Decision; name: string; tool: string; detail?: string; later: string; at?: string; asked: boolean; onSession: () => void; seen: Live;
}) {
  const fresh = !!d.at && seen.events.some((e) => e.n > seen.seen && Math.abs(Date.parse(e.at) - d.at!) < 1500);
  const line = d.state === "later" ? later : d.state === "asked" ? "Waiting for you" : d.state === "approved" ? "Approved. The harness is recording it" : d.state === "done" ? "Approved and recorded"
    : d.state === "declined" ? `Declined${d.said ? `: ${d.said}` : ""}` : `The harness refused it. ${refusalLines(d.said)[0]}`;
  return (
    <div className={`slip ${d.state}`}>
      <h3>{name}</h3>
      {detail && <p>{detail}</p>}
      <p className="slip-s">{line} {d.state !== "later" && <span className="code dim">{tool}</span>}</p>
      {d.state === "asked" && asked && (
        <button type="button" className="btn person sm" onClick={onSession}>Approve in TrueForge</button>
      )}
      {d.state === "done" || d.state === "approved" ? <Stamp word="Approved" at={at} fresh={fresh} /> : d.state === "declined" ? <Stamp word="Declined" at={undefined} no fresh={fresh} />
        : null}
    </div>
  );
}

/** A rubber stamp: uneven ink, a little crooked. Only ever drawn for a decision TrueForge has recorded. */
export function Stamp({ word, at, no, fresh }: { word: string; at?: string; no?: boolean; fresh?: boolean }) {
  return (
    <svg className={`stamp ${no ? "no" : ""} ${fresh ? "press" : ""}`} viewBox="0 0 92 92" role="img" aria-label={`${word}${at ? ` at ${clock(at)}` : ""}`}>
      <g fill="none" stroke="currentColor" filter="url(#ink-worn)">
        <circle cx="46" cy="46" r="42" strokeWidth="2.6" /><circle cx="46" cy="46" r="37.5" strokeWidth="1" />
        <text x="46" y={at ? 45 : 51} textAnchor="middle" fill="currentColor" stroke="none" fontSize="15" fontWeight="700">{word}</text>
        {at && <text x="46" y="60" textAnchor="middle" fill="currentColor" stroke="none" fontSize="10.5" fontWeight="560">{day(at, { day: "numeric", month: "short" })}, {clock(at)}</text>}
        <path d="M22 30h48M22 67h48" strokeWidth="1.2" />
      </g>
      <defs><filter id="ink-worn" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" seed="7" result="n" /><feColorMatrix in="n" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -3.2 2.75" result="m" /><feComposite in="SourceGraphic" in2="m" operator="in" /></filter></defs>
    </svg>
  );
}

