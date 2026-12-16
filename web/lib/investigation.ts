// From TrueForge's event log and the harness's own state to what the investigation screen shows. Pure functions: the
// same events always give the same picture, live or replayed, and nothing appears that did not happen.
import type { Activity, BriefEntity, Citation, Facts, FeedEvent, Investigation, ToolCall, TraceLine } from "@/lib/api";
import { fileName, parseChange } from "@/lib/plain";

export type Step = {
  n: number; at: number; end?: number; kind: "call" | "said"; tool?: string; call?: ToolCall; text?: string;
  ok?: boolean; answer?: string; data?: Record<string, unknown>;
};
export type Agent = {
  thread: string; main: boolean; title: string; task: string; started: number; began?: number; ended?: number;
  state: "working" | "done" | "failed" | "stopped"; said: string; suppliers: string[]; steps: Step[];
  refusals: number; quotes: number; tokens: number; models: string[]; now: string; queued?: boolean; compacted: number;
};
export type Quote = { quote: string; doc_id: string; page?: number; fact: string };
export type SupplierState = "waiting" | "reading" | "corrected" | "recorded" | "failed";
export type Supplier = {
  id: string; name: string; brief: BriefEntity; state: SupplierState; agent?: Agent; refusals: string[];
  changes: NonNullable<ReturnType<typeof parseChange>>[]; quotes: Quote[]; quoted: Set<string>;
};
export type CodeStep = { state: "todo" | "running" | "done" | "refused"; at?: number; ms?: number; tries: number; said?: string; data?: Record<string, unknown> };
export type Decision = {
  tool: string; state: "later" | "asked" | "approved" | "done" | "declined" | "failed"; at?: number; asked?: number; said?: string;
};
export type Phase = "idle" | "starting" | "reading" | "calculating" | "verifying" | "approval" | "done" | "stopped" | "failed";
export type View = {
  phase: Phase; main?: Agent; agents: Agent[]; suppliers: Supplier[]; loaded: CodeStep; compute: CodeStep; verify: CodeStep;
  pay: Decision; file: Decision; started?: number; ready?: number; ended?: number; last?: number; question: boolean;
  stop?: string; tokens: number; cost: number | null; models: string[]; peak: number; hasLog: boolean;
};

const ms = (iso: string) => Date.parse(iso);
export const PAY = "release_payment_batch", FILE = "file_return", SPAWN = "create_sub_agent";
const PLUMBING = new Set(["list_tools", "get_tool_info", "get_tool_output_schema", "get_current_datetime", "get_openui_instructions"]);
export const isPlumbing = (tool?: string) => !!tool && PLUMBING.has(tool);

/** How many agents TrueForge runs at the same time. */
const PLACES = 10;

/** Adds new events to the ones already held. A changed epoch means the server started counting again. */
export function mergeFeed(prev: { epoch: string | null; events: FeedEvent[] }, feed: Activity["feed"]) {
  if (feed.epoch !== prev.epoch || feed.from === 0) return { epoch: feed.epoch, events: feed.events };
  if (!feed.events.length) return prev;
  const have = prev.events.length ? prev.events[prev.events.length - 1].n : 0;
  const fresh = feed.events.filter((e) => e.n > have);
  return fresh.length ? { epoch: feed.epoch, events: [...prev.events, ...fresh] } : prev;
}

/** Every quote behind a supplier's recorded facts, with the fact each one proves. */
export function quotesOf(f: Facts | null | undefined): Quote[] {
  if (!f) return [];
  const out: Quote[] = [];
  const put = (cite: Citation | Citation[] | undefined | null, fact: string) => {
    for (const c of Array.isArray(cite) ? cite : cite ? [cite] : []) {
      if (c.quote && !out.some((q) => q.quote === c.quote && q.doc_id === c.doc_id)) out.push({ quote: c.quote, doc_id: c.doc_id, page: c.page, fact });
    }
  };
  for (const o of f.objections ?? []) {
    put(o.cite_raised, `${o.invoice_no} was rejected in writing`);
    put(o.cite_removed, `${o.invoice_no} was put right`);
  }
  for (const a of f.amendments ?? []) put(a.cite, `Order ${a.po_no} changed to ${a.credit_days} days`);
  for (const p of f.purchase_orders ?? []) put(p.cite, p.signed ? `Order ${p.po_no}: ${p.credit_days} days, signed` : `Order ${p.po_no} is not signed`);
  put(f.certificate?.cite, f.certificate?.present ? `${f.certificate.category ?? "Registered"} enterprise` : "Certificate");
  return out;
}

function agentNow(a: Agent, waitingFor: number, names: Map<string, BriefEntity>): string {
  if (a.state === "done") return a.main ? "Finished" : "Finished and reported back";
  if (a.state === "failed") return "Stopped with an error";
  if (a.state === "stopped") return "Stopped";
  const last = a.steps.filter((s) => s.kind === "call" && !isPlumbing(s.tool)).at(-1);
  if (!last) return a.main ? "Reading its instructions" : "Starting";
  const who = String(last.call?.args.entity_id ?? "");
  if (last.end === undefined) {                             // the call has been made, its answer is not back yet
    switch (last.tool) {
      case SPAWN: return waitingFor === 1 ? "Waiting for its agent" : `Waiting for ${waitingFor} agents`;
      case "start_case": return "Opening the case";
      case "get_context_pack": return "Fetching its evidence pack";
      case "record_facts": return "Handing in the facts";
      case "compute_review": return "Code is calculating";
      case "verify_findings": return "Code is checking every figure";
      case PAY: case FILE: return "Waiting for your approval";
      default: return `Using ${last.tool}`;
    }
  }
  if (last.ok === false) return last.tool === "record_facts" ? "Correcting what the harness sent back" : "Working out what went wrong";
  switch (last.tool) {
    case "start_case": return "Reading the case summary";
    case "get_context_pack": { const n = names.get(who)?.documents.length; return n ? `Reading ${n} ${n === 1 ? "file" : "files"}` : "Reading its evidence"; }
    case "expand": return `Looking closely at ${fileName(String(last.call?.args.doc_id ?? "a page"))}`;
    case "record_facts": return a.main ? "Facts recorded" : "Reporting back";
    case SPAWN: return "Reading what its agents found";
    case "compute_review": return "Asking for an independent check";
    case "verify_findings": return "Preparing the evidence card";
    case PAY: return "Preparing the Form MSME-1 filing";
    case FILE: return "Closing the review";
    case "trace_figure": return "Tracing a figure to its source";
    default: return "Thinking";
  }
}

export function buildView(activity: Activity | null, events: FeedEvent[], brief: Investigation | null, loading = false): View {
  const names = new Map((brief?.entities ?? []).map((e) => [e.id, e]));
  const agents = new Map<string, Agent>();
  const calls = new Map<string, { agent: Agent; step: Step }>();
  const decisions: Record<string, Decision> = { [PAY]: { tool: PAY, state: "later" }, [FILE]: { tool: FILE, state: "later" } };
  const blank = (): CodeStep => ({ state: "todo", tries: 0 });
  const code: Record<string, CodeStep> = { start_case: blank(), compute_review: blank(), verify_findings: blank() };
  let question = false, turn: { status: string; text: string } | null = null, started: number | undefined, last: number | undefined;
  let tokens = 0, cost: number | null = null, ended: number | undefined;
  const models = new Set<string>();

  const agent = (thread: string, at: number): Agent => {
    let a = agents.get(thread);
    if (!a) {
      a = { thread, main: thread === "main", title: thread === "main" ? "Main agent" : "Agent", task: "", started: at, state: "working", said: "",
        suppliers: [], steps: [], refusals: 0, quotes: 0, tokens: 0, models: [], now: "", compacted: 0 };
      agents.set(thread, a);
    }
    return a;
  };
  const serves = (a: Agent, id: unknown) => {
    const s = id == null ? "" : String(id);
    if (s && !a.suppliers.includes(s)) a.suppliers.push(s);
  };

  for (const e of [...events].sort((x, y) => ms(x.at) - ms(y.at) || x.n - y.n)) {
    const at = ms(e.at);
    last = Math.max(last ?? at, at);
    if (e.kind === "turn") {
      started ??= at;
      turn = { status: e.status, text: e.text };
      if (e.status === "running") ended = undefined;
      else if (e.status !== "paused") ended = at;
      if (e.tokens != null) tokens = e.tokens;
      if (e.cost_usd != null) cost = e.cost_usd;
      continue;
    }
    const a = agent(e.thread ?? "main", at);
    switch (e.kind) {
      case "agent":
        if (e.status === "created") { a.title = e.title || a.title; a.task = e.task; a.started = at; }
        else { a.ended = at; a.state = e.status === "error" ? "failed" : "done"; a.said = e.text; }
        break;
      case "message":
        if (e.model) { models.add(e.model); if (!a.models.includes(e.model)) a.models.push(e.model); }
        a.tokens += (e.tokens_in ?? 0) + (e.tokens_out ?? 0);
        if (e.text) { a.said = e.text; a.steps.push({ n: e.n, at, kind: "said", text: e.text }); }
        for (const c of e.calls) {
          const step: Step = { n: e.n, at, kind: "call", tool: c.tool, call: c };
          a.steps.push(step);
          calls.set(c.id, { agent: a, step });
          if (c.args.entity_id) serves(a, c.args.entity_id);
          if (code[c.tool]) { code[c.tool].state = "running"; code[c.tool].at = at; code[c.tool].tries++; }
          if (decisions[c.tool]) decisions[c.tool] = { tool: c.tool, state: "later", at };
        }
        break;
      case "result": {
        const hit = calls.get(e.call);
        if (!hit) break;
        const { step } = hit;
        step.end = at; step.ok = e.ok; step.answer = e.text; step.data = e.data;
        if (!e.ok && step.tool === "record_facts") hit.agent.refusals++;
        if (e.ok && step.tool === "record_facts") hit.agent.quotes += step.call?.quotes ?? 0;
        if (step.tool && code[step.tool]) Object.assign(code[step.tool], { state: e.ok ? "done" : "refused", at, said: e.text, data: e.data });
        if (step.tool && decisions[step.tool]) {
          const d = decisions[step.tool];
          decisions[step.tool] = d.state === "declined" ? d : { ...d, state: e.ok ? "done" : "failed", at, said: e.text };
        }
        break;
      }
      case "approval":
        if (e.status === "waiting") {
          for (const id of e.calls) { const t = calls.get(id)?.step.tool; if (t && decisions[t]) decisions[t] = { ...decisions[t], state: "asked", asked: at }; }
        } else {
          const t = calls.get(e.call)?.step.tool;
          if (t && decisions[t]) decisions[t] = { ...decisions[t], state: e.status === "allow" ? "approved" : "declined", at, said: e.text };
        }
        break;
      case "question": question = true; break;
      case "compaction": if (e.status === "finished") a.compacted++; break;
      default: break;
    }
  }

  // What the harness itself knows wins over the log: it is the side that records, calculates and releases.
  const trace = activity?.trace ?? [];
  const lastLine = (tool: string) => trace.filter((l) => l.tool === tool).at(-1);
  const stage = activity?.stage ?? "new";
  for (const [tool, step] of Object.entries(code)) {
    const line = lastLine(tool);
    if (!line) continue;
    step.ms = line.ms;
    step.tries = Math.max(step.tries, trace.filter((l) => l.tool === tool).length);
    if (step.state === "todo" || step.state === "running") { step.state = line.args?.ok === false ? "refused" : "done"; step.at = localMs(line.at); step.said = line.note; }
  }
  const reached = (s: string) => ["new", "started", "computed", "verified", "released"].indexOf(stage) >= ["new", "started", "computed", "verified", "released"].indexOf(s);
  if (code.compute_review.state === "done" && !reached("computed")) code.compute_review.state = "todo";     // new facts reopened it
  if (code.verify_findings.state === "done" && !reached("verified")) code.verify_findings.state = "todo";
  if (activity?.released) decisions[PAY] = { ...decisions[PAY], state: "done" };
  if (activity?.filed) decisions[FILE] = { ...decisions[FILE], state: "done" };

  const recorded = new Set(activity?.recorded ?? []);
  const list = [...agents.values()];
  for (const a of list) {
    if (!a.suppliers.length && !a.main) for (const id of names.keys()) if (new RegExp(`(^|[^\\w-])${id.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}($|[^\\w-])`).test(`${a.title} ${a.task}`)) serves(a, id);
    if (a.state === "working" && turn && ["done", "cancelled", "error"].includes(turn.status)) a.state = turn.status === "done" ? "done" : "stopped";
  }
  const subs = list.filter((a) => !a.main).sort((x, y) => x.started - y.started);
  // TrueForge lets ten agents work at once, in the order they were created: the eleventh begins when the first one ends.
  const ends = subs.flatMap((a) => (a.ended ? [a.ended] : [])).sort((x, y) => x - y);
  subs.forEach((a, i) => {
    const first = a.steps[0]?.at ?? (a.models.length ? a.started : undefined), place = i < PLACES ? a.started : ends[i - PLACES];
    a.began = place === undefined ? first : Math.max(a.started, Math.min(place, first ?? place));
  });
  const open = subs.filter((a) => a.state === "working").length;
  for (const a of list) {
    a.now = agentNow(a, open, names);
    a.queued = !a.main && a.state === "working" && a.began === undefined;
    if (a.queued) a.now = "Waiting for a free place";
  }

  const suppliers: Supplier[] = (brief?.entities ?? []).map((b) => {
    const mine = list.filter((a) => a.suppliers.includes(b.id));
    const a = mine.filter((x) => !x.main).at(-1) ?? mine.at(-1);
    const refusals = a ? a.steps.filter((s) => s.tool === "record_facts" && s.ok === false && String(s.call?.args.entity_id ?? b.id) === b.id).map((s) => s.answer ?? "")
      : trace.filter((l) => l.tool === "record_facts" && l.args?.entity_id === b.id && l.args?.ok === false).map((l) => l.note ?? "");
    const final = a?.steps.filter((s) => s.tool === "record_facts" && s.ok && String(s.call?.args.entity_id ?? b.id) === b.id).at(-1);
    const moved = final?.data?.changes_from_first_pass;                  // a list, or the words "none"
    const changes = (Array.isArray(moved) ? moved.map(String) : []).map(parseChange).filter((c) => c !== null);
    const opened = a ? a.steps.some((s) => s.tool === "get_context_pack") : trace.some((l) => l.tool === "get_context_pack" && l.args?.entity_id === b.id);
    const lastTry = a?.steps.filter((s) => s.tool === "record_facts").at(-1);
    const state: SupplierState = recorded.has(b.id) ? "recorded"
      : a && (a.state === "failed" || a.state === "stopped" || (a.state === "done" && !a.main)) ? "failed"
      : lastTry?.ok === false || (!a && refusals.length) ? "corrected"
      : a || opened ? "reading" : "waiting";
    const about = (q: Quote) => Number(changes.some((c) => q.fact.startsWith(`${c.id} `)));          // what changed an answer comes first
    const quotes = quotesOf(recorded.has(b.id) ? b.facts : null).sort((x, y) => about(y) - about(x));
    return { id: b.id, name: b.row.vendor_name || b.id, brief: b, state, agent: a, refusals, changes, quotes, quoted: new Set(quotes.map((q) => q.doc_id)) };
  });

  const asked = [decisions[PAY], decisions[FILE]].some((d) => d.state === "asked");
  const bad = turn?.status === "error" ? "failed" : turn?.status === "cancelled" ? "stopped" : null;
  const complete = decisions[PAY].state === "done" && decisions[FILE].state === "done";
  const phase: Phase = activity?.start_error ? "failed"
    : complete ? "done"
    : bad ? bad
    : asked ? "approval"
    : turn?.status === "done" && stage !== "new" ? "stopped"
    : loading || activity?.starting || (stage === "new" && !!turn) ? "starting"
    : stage === "new" ? "idle"
    : stage === "verified" || stage === "released" ? "approval"
    : stage === "computed" || code.verify_findings.state === "running" || code.verify_findings.state === "refused" ? "verifying"
    : code.compute_review.state === "running" ? "calculating" : "reading";

  const started2 = started ?? (activity?.started ? activity.started * 1000 : undefined);
  return {
    phase, main: agents.get("main"), agents: subs, suppliers, loaded: code.start_case, compute: code.compute_review, verify: code.verify_findings,
    pay: decisions[PAY], file: decisions[FILE], started: started2, last, question,
    ready: code.verify_findings.state === "done" ? code.verify_findings.at : undefined,
    ended: ended ?? (complete ? Math.max(decisions[FILE].at ?? 0, decisions[PAY].at ?? 0) || undefined : undefined),
    stop: activity?.start_error ?? (bad ? turn?.text || undefined : undefined),
    tokens, cost, models: [...models], peak: peakParallel(subs), hasLog: events.length > 0,
  };
}

/** Most agents at work at the same moment, from their own start and end times. */
export function peakParallel(agents: Agent[], now = Infinity): number {
  const marks = agents.filter((a) => !a.queued).flatMap((a) => [[a.began ?? a.started, 1], [a.ended ?? now, -1]] as [number, number][]).sort((x, y) => x[0] - y[0] || x[1] - y[1]);
  let n = 0, peak = 0;
  for (const [, d] of marks) peak = Math.max(peak, (n += d));
  return peak;
}

/** The harness writes its own log in local time without a zone. */
export function localMs(at?: string): number | undefined {
  const t = at ? Date.parse(at) : NaN;
  return Number.isNaN(t) ? undefined : t;
}

/** The log as it stood at one moment, for replaying a finished review at its real pace. */
export function upTo(events: FeedEvent[], at: number): FeedEvent[] {
  return events.filter((e) => ms(e.at) <= at);
}
export function activityAt(a: Activity, at: number): Activity {
  const trace = a.trace.filter((l) => (localMs(l.at) ?? 0) <= at);
  const did = (tool: string) => trace.some((l) => l.tool === tool && l.args?.ok !== false);
  const stage = did(PAY) ? "released" : did("verify_findings") ? "verified" : did("compute_review") ? "computed" : did("start_case") ? "started" : "new";
  return { ...a, trace, stage, recorded: [...new Set(trace.filter((l) => l.tool === "record_facts" && l.args?.ok !== false).map((l) => String(l.args.entity_id)))],
    released: did(PAY) ? a.released : null, filed: did(FILE) ? a.filed : null };
}
export const traceMark = (l: TraceLine) => `${l.tool}:${l.at}`;
