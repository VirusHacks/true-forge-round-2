"use client";

// The suppliers that need their documents read, and the thread that ties each one to the main agent. A strand is drawn
// when TrueForge reports that a sub-agent was created; a bead runs along it when something really passed between them.
import { Check, CircleAlert } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { createContext, memo, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useSource } from "@/components/Evidence";
import { StatusIcon } from "@/components/icons";
import { STATUS } from "@/components/ui";
import type { FeedEvent } from "@/lib/api";
import type { Agent, Supplier, View } from "@/lib/investigation";
import { flagReasons, refusalLines } from "@/lib/plain";
import { Elapsed, FileDots, FileRow, Moves, tally, tallyText } from "./parts";

export type Pick = { supplier?: string; thread?: string } | null;
type Size = "one" | "few" | "some" | "many";
export const sizeFor = (n: number): Size => (n <= 1 ? "one" : n <= 4 ? "few" : n <= 12 ? "some" : "many");
const MIN: Record<Size, string> = { one: "100%", few: "290px", some: "232px", many: "166px" };
const FOLD: Record<Size, string> = { one: "100%", few: "196px", some: "188px", many: "150px" };
export const GLIDE = { duration: 0.54, ease: [0.65, 0, 0.2, 1] } as const;
/** A page opened in the middle of a review is already in place: nothing glides until it has been on screen for a moment. */
export const Glides = createContext<{ duration: number; ease?: readonly [number, number, number, number] }>({ duration: 0 });

export function SupplierGrid({ view, pick, onPick, fold }: { view: View; pick: Pick; onPick: (p: Pick) => void; fold: boolean }) {
  const loose = view.agents.filter((a) => !view.suppliers.some((s) => s.agent === a || a.suppliers.includes(s.id)));
  const size = sizeFor(view.suppliers.length + loose.length);
  return (
    <div className={`sup-grid ${fold ? "folded" : ""}`} style={{ "--min": (fold ? FOLD : MIN)[size] } as React.CSSProperties}>
      {view.suppliers.map((s) => (
        <Sheet key={s.id} s={s} size={size} fold={fold} idle={view.phase !== "reading" && view.phase !== "starting"} on={pick?.supplier === s.id} onPick={onPick} />
      ))}
      {loose.map((a) => <LooseAgent key={a.thread} a={a} on={pick?.thread === a.thread} onPick={onPick} />)}
    </div>
  );
}

function stateLine(s: Supplier, idle: boolean): { tone: "" | "no" | "ok"; run?: boolean; text: string; tool?: string } {
  const last = s.agent?.steps.filter((x) => x.kind === "call").at(-1);
  switch (s.state) {
    case "waiting": return { tone: "", text: idle ? "Its documents were not read" : "Waiting for an agent" };
    case "reading": return { tone: "", run: !s.agent?.queued, text: s.agent?.now ?? "Reading its evidence", tool: last && last.end === undefined ? last.tool : undefined };
    case "corrected": return { tone: "no", run: true, text: refusalLines(s.refusals.at(-1))[0] };
    case "failed": return { tone: "no", text: s.agent?.state === "failed" ? "The agent stopped with an error" : "Ended without recording facts" };
    case "recorded": return { tone: "ok", text: s.quotes.length ? `${s.quotes.length} quote${s.quotes.length === 1 ? "" : "s"} checked against the files` : "Facts recorded and checked" };
  }
}

/** What reading a supplier came to, once it is folded away: one line. */
function Outcome({ s }: { s: Supplier }) {
  const c = s.changes[0];
  if (s.state !== "recorded") return <p className="sup-end no">{s.state === "failed" ? "No facts were recorded" : "Not read"}</p>;
  if (!c) return <p className="sup-end">The first pass was right</p>;
  if (s.changes.length > 1) return (
    <p className="sup-end" title={tallyText(s.changes)}>
      {tally(s.changes).slice(0, 3).map(([k, n]) => <span className={`s-${k} tally`} key={k}><StatusIcon status={k} size={15} />{n}<span className="sr"> {STATUS[k]?.label ?? k}</span></span>)}<span>of its bills</span>
    </p>
  );
  return <p className={`sup-end s-${c.now}`}><StatusIcon status={c.now} size={15} /><span><span className="inv">{c.id}</span> {(STATUS[c.now]?.label ?? c.now).toLowerCase()}</span></p>;
}

const Sheet = memo(function Sheet({ s, size, fold, idle, on, onPick }: { s: Supplier; size: Size; fold: boolean; idle: boolean; on: boolean; onPick: (p: Pick) => void }) {
  const why = flagReasons(s.brief), a = s.agent;
  const opened = s.state === "recorded" || !!a?.steps.some((x) => x.tool === "get_context_pack" && x.ok);
  const line = stateLine(s, idle);
  const tiny = size === "many";
  const glide = { layoutDependency: fold, transition: { layout: useContext(Glides) } } as const;
  const open = <button type="button" className="sup-open" aria-pressed={on} onClick={() => onPick(on ? null : { supplier: s.id })}>{s.name}</button>;
  if (fold) {
    return (
      <motion.article layout {...glide} className={`sup fold ${tiny ? "chip" : ""} ${s.state} ${a ? "on" : ""}`} data-sup={s.id} data-on={on || undefined}>
        <motion.div key="fold" layout="position" {...glide} className="sup-main">
          {tiny && (s.state !== "recorded" ? <CircleAlert size={14} color="var(--bad)" aria-label="No facts recorded" /> : s.changes.length ? <StatusIcon status={tally(s.changes)[0][0]} size={14} /> : <Check size={14} color="var(--ink-3)" aria-label="The first pass was right" />)}
          <h3 title={tiny ? `${s.name}. ${s.changes.length ? tallyText(s.changes) : "The first pass was right"}` : undefined}>{open}</h3>
          {!tiny && <Outcome s={s} />}
        </motion.div>
      </motion.article>
    );
  }
  return (
    <motion.article layout {...glide} className={`sup ${s.state} ${a ? "on" : ""} ${size} ${tiny ? "tiny" : ""}`} data-sup={s.id} data-on={on || undefined}>
      <motion.div key="full" layout="position" {...glide} className="sup-main">
        <div className="sup-top">
          <h3>{open}</h3>
          {a && !a.main && !tiny && !a.queued && <span className="sup-t"><Elapsed from={a.began ?? a.started} to={a.ended} /></span>}
        </div>
        {!tiny && <p className="sup-why">{why[0]?.text}{why.length > 1 && size !== "one" ? `, and ${why.length - 1} more` : ""}</p>}
        {size === "one" && why.slice(1).map((w) => <p className="sup-why" key={w.code}>{w.text}</p>)}
        {!tiny && size !== "one" && <FileDots docs={s.brief.documents} opened={opened} quoted={s.quoted} />}
        <div className={`sup-now ${line.tone}`} aria-live={size === "one" ? "polite" : undefined}>
          {line.run && <span className="sewing" aria-hidden="true" />}
          <span>{tiny && s.state === "recorded" ? line.text.replace(" against the files", "") : line.text}</span>
          {line.tool && !tiny && <span className="code dim">{line.tool}</span>}
        </div>
        {!tiny && s.changes.length > 0 && <Moves s={s} />}
        {!tiny && s.state === "recorded" && !s.changes.length && <span className="move"><span className="inv">The documents confirm the first pass</span></span>}
        {tiny && s.changes.length > 0 && <span className="sup-now" title={tallyText(s.changes)}>{tally(s.changes).slice(0, 3).map(([k, n]) => <span className={`s-${k} tally`} key={k}><StatusIcon status={k} size={14} />{n}</span>)}</span>}
      </motion.div>
      {size === "one" && (
        <motion.div key="files" layout="position" {...glide} className="sup-files">
          {s.brief.documents.map((d) => <FileRow key={d.doc_id} d={d} opened={opened} quotes={s.quotes.filter((q) => q.doc_id === d.doc_id)} />)}
        </motion.div>
      )}
    </motion.article>
  );
});

function LooseAgent({ a, on, onPick }: { a: Agent; on: boolean; onPick: (p: Pick) => void }) {
  return (
    <article className={`sup on ${a.state === "working" ? "reading" : "recorded"}`} data-sup={a.thread} data-on={on || undefined}>
      <div className="sup-main">
        <div className="sup-top">
          <h3><button type="button" className="sup-open" aria-pressed={on} onClick={() => onPick(on ? null : { thread: a.thread })}>{a.title}</button></h3>
          {!a.queued && <span className="sup-t"><Elapsed from={a.began ?? a.started} to={a.ended} /></span>}
        </div>
        <p className="sup-why">{a.task.slice(0, 140)}</p>
        <div className={`sup-now ${a.state === "failed" ? "no" : ""}`}>{a.state === "working" && <span className="sewing" aria-hidden="true" />}<span>{a.now}</span></div>
      </div>
    </article>
  );
}

/** The newest words an agent quoted, for screens with no room for the side panel. */
export function Wire({ view, total, onAll }: { view: View; total: number; onAll: () => void }) {
  const open = useSource();
  const s = [...view.suppliers].filter((x) => x.quotes.length).sort((a, b) => (b.agent?.ended ?? 0) - (a.agent?.ended ?? 0))[0];
  if (!s) return null;
  const q = s.quotes[0];
  return (
    <div className="wire">
      <button type="button" className="wire-q" onClick={() => open({ ...q })}><span className="lbl">{s.name}. {q.fact}</span><span className="wire-t"><q className="quote-mark">{q.quote}</q></span></button>
      <button type="button" className="btn sm" onClick={onAll}>All {total} quotes</button>
    </div>
  );
}

// ---- The threads ----

type Geo = { w: number; h: number; cards: Record<string, { x: number; y: number; col: number }> };
const X0 = 22;                                                              // the middle of the main thread

function offset(el: HTMLElement, root: HTMLElement) {
  let x = 0, y = 0;
  for (let e: HTMLElement | null = el; e && e !== root; e = e.offsetParent as HTMLElement | null) { x += e.offsetLeft; y += e.offsetTop; }
  return { x, y };
}

function path(c: { x: number; y: number; col: number }, x0: number) {
  const ex = c.x + 26.5, ey = c.y + 0.5, lane = c.y - 11 - Math.min(c.col, 5) * 3.2, r = Math.min(12, ey - lane);
  return `M${x0} ${lane - 26} C${x0} ${lane - 8} ${x0 + 6} ${lane} ${x0 + 24} ${lane} H${ex - r} Q${ex} ${lane} ${ex} ${ey}`;
}

export function Threads({ view, events, seen, fold }: { view: View; events: FeedEvent[]; seen: number; fold: boolean }) {
  const [geo, setGeo] = useState<Geo | null>(null);
  const svg = useRef<SVGSVGElement>(null), was = useRef(fold);
  const calm = useReducedMotion();
  const tied = useMemo(() => {
    const m = new Map<string, string>();                                    // thread id -> the sheet it is tied to
    for (const s of view.suppliers) if (s.agent && !s.agent.main) m.set(s.agent.thread, s.id);
    for (const a of view.agents) if (!m.has(a.thread)) m.set(a.thread, view.suppliers.find((s) => a.suppliers.includes(s.id))?.id ?? a.thread);
    return m;
  }, [view]);
  const key = `${view.suppliers.length}|${view.agents.length}|${view.suppliers.map((s) => s.state[0] + s.changes.length).join("")}`;

  useLayoutEffect(() => {
    const el = svg.current?.parentElement;                                  // the parent's own ref is not set yet when this first runs
    if (!el) return;
    if (was.current !== fold) {                                              // the strands travel with the sheets when they fold
      was.current = fold;
      svg.current?.classList.add("glide");
      setTimeout(() => svg.current?.classList.remove("glide"), GLIDE.duration * 1000 + 60);
    }
    const measure = () => {
      const cards: Geo["cards"] = {};
      let row = -1, col = 0;
      el.querySelectorAll<HTMLElement>("[data-sup]").forEach((c) => {
        const p = offset(c, el);
        col = p.y === row ? col + 1 : 0; row = p.y;
        cards[c.dataset.sup!] = { ...p, col };
      });
      setGeo((g) => { const next = { w: el.clientWidth, h: el.clientHeight, cards }; return g && JSON.stringify(g) === JSON.stringify(next) ? g : next; });
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    const grid = el.querySelector(".sup-grid");
    if (grid) ro.observe(grid);
    return () => ro.disconnect();
  }, [key, fold]);

  const beads = useBeads(events, view, tied, seen, !!calm);
  const x0 = geo && geo.w < 560 ? 17 : X0;
  const made = new Map(events.filter((e) => e.kind === "agent" && e.status === "created").map((e) => [e.thread!, e.n]));
  return (
    <svg className="cc-threads" ref={svg} aria-hidden="true">
      {[...tied].map(([thread, id], i) => {
        const c = geo?.cards[id];
        if (!c) return null;
        const d = path(c, x0), grow = (made.get(thread) ?? 0) > seen;
        const late = { animationDelay: `${Math.min(i, 12) * 45}ms` };
        return (
          <g key={thread} className={`strand ${grow ? "grow" : ""}`}>
            <path className="th-shade" d={d} pathLength={1} style={late} />
            <path className="th-base" d={d} pathLength={1} style={late} />
            <path className="th-twist" d={d} />
          </g>
        );
      })}
      {beads.map((b) => {
        const c = geo?.cards[b.to];
        return c && <circle key={b.key} r={5.5} className={`bead ${b.back ? "back" : ""} ${b.no ? "no" : ""}`} style={{ offsetPath: `path("${path(c, x0)}")`, animationDelay: `${b.wait}ms` }} />;
      })}
    </svg>
  );
}

type Bead = { key: string; to: string; back?: boolean; no?: boolean; wait: number };

/** One bead per thing that passed: a pack or a refusal to the agent; facts or its reply back to the main thread. */
function useBeads(events: FeedEvent[], view: View, tied: Map<string, string>, seen: number, calm: boolean) {
  const [beads, setBeads] = useState<Bead[]>([]);
  const last = useRef<number | null>(null);
  const timers = useRef(new Set<ReturnType<typeof setTimeout>>());
  useEffect(() => {
    const top = events.length ? events[events.length - 1].n : 0;
    const from = last.current ?? seen;
    if (seen === Infinity) return;
    last.current = top;
    const fresh = events.filter((e) => e.n > from);
    if (calm || !fresh.length) return;
    const tool = new Map<string, string>();
    for (const e of events) if (e.kind === "message") for (const c of e.calls) tool.set(c.id, c.tool);
    const t0 = Math.min(...fresh.map((e) => Date.parse(e.at)));
    const out: Bead[] = [];
    for (const e of fresh) {
      const to = e.thread ? tied.get(e.thread) : undefined;
      if (!to) continue;
      const b = (x: Omit<Bead, "key" | "to" | "wait">) => out.push({ key: `${e.n}`, to, wait: Math.min(900, Date.parse(e.at) - t0), ...x });
      if (e.kind === "result" && tool.get(e.call) === "get_context_pack" && e.ok) b({});
      else if (e.kind === "result" && tool.get(e.call) === "record_facts" && !e.ok) b({ no: true });
      else if (e.kind === "message" && e.calls.some((c) => c.tool === "record_facts")) b({ back: true });
      else if (e.kind === "agent" && e.status === "done") b({ back: true });
    }
    if (!out.length) return;
    setBeads((x) => [...x, ...out]);
    const keys = new Set(out.map((b) => b.key));
    const id = setTimeout(() => { timers.current.delete(id); setBeads((x) => x.filter((b) => !keys.has(b.key))); }, 1900);
    timers.current.add(id);
  }, [events, seen, calm, tied, view]);
  useEffect(() => { const t = timers.current; return () => t.forEach(clearTimeout); }, []);
  return beads;
}
