"use client";

// Who worked when, drawn from each agent's own start and end; and the complete event log for developers.
import { useMemo, useState } from "react";
import { Seg } from "@/components/ui";
import type { Activity, FeedEvent } from "@/lib/api";
import { FILE, isPlumbing, PAY, type Agent, type View } from "@/lib/investigation";
import { seconds } from "@/lib/plain";
import { sessionUrl } from "@/lib/trueforge";
import { useClock } from "./parts";

const CODE = new Set(["start_case", "compute_review", "verify_findings"]);

export function Lanes({ view, onPick, all }: { view: View; onPick: (thread: string) => void; all?: boolean }) {
  const clock = useClock();
  const t0 = view.started ?? 0, end = view.ended ?? (view.phase === "stopped" || view.phase === "failed" ? view.last ?? clock : Math.max(clock, view.last ?? 0));
  // The minutes a person takes to approve would squeeze the seconds the agents took, so each wait gets one narrow, marked strip.
  const waits = [view.pay, view.file].flatMap((d) => (d.asked && (d.at ?? end) > d.asked ? [[d.asked, d.at ?? end] as const] : []));
  const work = Math.max(end - t0 - waits.reduce((n, [a, b]) => n + b - a, 0), 1000), strip = waits.length ? 8 : 0;
  const pct = (t: number) => {
    let ms = t - t0, w = 0;
    for (const [a, b] of waits) { const inside = Math.min(Math.max(t - a, 0), b - a); ms -= inside; w += (inside / (b - a)) * strip; }
    return Math.min(100, Math.max(0, (ms / work) * (100 - strip * waits.length) + w));
  };
  const x = (t: number) => `${pct(t)}%`;
  const rows: Agent[] = [...(view.main ? [view.main] : []), ...view.agents];
  if (!rows.length) return <p className="muted">No agent has started yet.</p>;
  const name = (a: Agent) => (a.main ? "Main agent" : view.suppliers.find((s) => a.suppliers.includes(s.id))?.name ?? a.title);
  const from = (a: Agent) => a.began ?? (a.queued ? end : a.started), queued = rows.some((a) => from(a) - a.started > 400);
  const asking = rows.some((a) => a.main && a.steps.some((s) => (s.tool === PAY || s.tool === FILE) && !s.end && s.ok !== false));
  const until = (waits[0]?.[0] ?? end) - t0;
  const step = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600].find((s) => until / 1000 / s <= 7) ?? 900;
  const ticks = Array.from({ length: Math.floor(until / 1000 / step) + 1 }, (_, i) => i * step);
  return (
    <div>
      <div className="lanes" style={all ? undefined : { maxHeight: 430, overflowY: "auto" }}>
        {rows.map((a) => (
          <div className="lane" key={a.thread}>
            <button type="button" onClick={() => onPick(a.thread)}>{name(a)}</button>
            <div className="lane-t">
              {a.main && waits.map(([s, e]) => <i key={s} className="lane-w" style={{ left: x(s), width: `${strip}%` }} title={`Waited ${seconds(e - s)} for your approval`} />)}
              {from(a) - a.started > 400 && <i className="lane-q" style={{ left: x(a.started), width: `calc(${x(from(a))} - ${x(a.started)})` }} title={`Waited ${seconds(from(a) - a.started)} for a free place`} />}
              {!a.queued && <span className={`lane-b ${a.main ? "main" : ""} ${a.state === "failed" ? "fail" : ""}`} style={{ left: x(from(a)), width: `calc(${x(a.ended ?? end)} - ${x(from(a))})` }} title={`${name(a)}: ${seconds((a.ended ?? end) - from(a))}`} />}
              {a.steps.filter((s) => s.kind === "call" && !isPlumbing(s.tool) && s.tool !== "create_sub_agent").map((s, i) => (
                <i key={i} className={`lane-k ${s.ok === false ? "no" : s.tool && CODE.has(s.tool) ? "code" : s.tool === PAY || s.tool === FILE ? s.end ? "person" : "person ask" : ""}`}
                  style={{ left: x(s.end ?? s.at) }} title={`${s.tool}, ${seconds((s.end ?? s.at) - t0)}${s.ok === false ? ", sent back" : !s.end && (s.tool === PAY || s.tool === FILE) ? ", waiting for your approval" : ""}`} />
              ))}
            </div>
          </div>
        ))}
      </div>
      <div className="lane" style={{ fontSize: "var(--t-xs)" }}>
        <span />
        <div className="lane-x">{ticks.map((t) => <span key={t} style={{ left: x(t0 + t * 1000) }}>{t}{t === 0 ? " s" : ""}</span>)}</div>
      </div>
      <div className="key">
        <span><i style={{ width: 22, height: 8, background: "var(--thread)" }} />An agent at work</span>
        {queued && <span><i className="lane-qk" />Waiting for a free place</span>}
        <span><i style={{ width: 3, height: 13, background: "var(--ink)" }} />Tool call</span>
        <span><i style={{ width: 4, height: 13, background: "var(--bad-mark)" }} />Sent back</span>
        <span><i style={{ width: 9, height: 13, background: "var(--ink)" }} />Code</span>
        <span><i style={{ width: 11, height: 11, borderRadius: 11, background: "var(--person)" }} />Your approval</span>
        {asking && <span><i style={{ width: 11, height: 11, borderRadius: 11, boxShadow: "inset 0 0 0 2px var(--person)" }} />Waiting for your approval</span>}
        {waits.length > 0 && <span><i className="lane-wk" />Waiting for you (not to scale)</span>}
      </div>
    </div>
  );
}

const what = (e: FeedEvent): [string, string, boolean?] => {
  switch (e.kind) {
    case "turn": return [`turn ${e.status}`, e.text || (e.tokens ? `${e.tokens.toLocaleString("en-IN")} tokens` : "")];
    case "agent": return [`agent ${e.status}`, e.status === "created" ? `${e.title}. ${e.task}` : e.text, e.status === "error"];
    case "message": return [e.calls.length ? e.calls.map((c) => c.tool).join(", ") : "message", e.calls.length ? e.calls.map((c) => JSON.stringify(c.args)).join(" ") + (e.text ? ` ${e.text}` : "") : e.text];
    case "result": return [e.ok ? "result" : "refused", e.text ?? (e.data ? JSON.stringify(e.data) : `${e.chars.toLocaleString("en-IN")} characters`), !e.ok];
    case "approval": return [`approval ${e.status}`, "text" in e ? e.text : e.calls.join(", "), e.status === "deny"];
    case "model": return ["model", e.model ?? ""];
    default: return [e.kind, "status" in e ? String(e.status) : ""];
  }
};

function Long({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  if (text.length < 260) return <>{text}</>;
  return <>{open ? text : `${text.slice(0, 220)}\u2026`} <button type="button" className="link" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Show less" : "Show all"}</button></>;
}

/** Raw, complete, and out of the way. */
export function DevLog({ events, view, activity }: { events: FeedEvent[]; view: View; activity: Activity | null }) {
  const [tab, setTab] = useState<"events" | "tools">(events.length ? "events" : "tools");
  const names = useMemo(() => new Map([["main", "main"], ...view.agents.map((a) => [a.thread, a.title] as [string, string])]), [view.agents]);
  const t0 = view.started ?? 0;
  return (
    <div className="stack" style={{ paddingTop: 10 }}>
      <dl className="facts">
        <div><dt>Review</dt><dd className="code">{activity?.run ?? "none"}</dd></div>
        <div><dt>TrueForge session</dt><dd className="code">{activity?.feed.session ? <a className="link" href={sessionUrl(activity.feed.session)} target="_blank" rel="noreferrer">{activity.feed.session}</a> : "not known"}</dd></div>
        <div><dt>Models</dt><dd className="code">{view.models.join(", ") || "not reported"}</dd></div>
        <div><dt>Tokens</dt><dd className="num">{view.tokens ? view.tokens.toLocaleString("en-IN") : "not reported yet"}</dd></div>
        {view.cost != null && <div><dt>Model cost</dt><dd className="num">${view.cost.toFixed(4)}</dd></div>}
        <div><dt>Event log</dt><dd>{activity?.feed.state === "live" ? "connected" : activity?.feed.state === "gone" ? "the session no longer exists in TrueForge" : activity?.feed.error ?? "no session yet"}</dd></div>
      </dl>
      <Seg label="Log" value={tab} onChange={setTab} items={[{ id: "events", label: "TrueForge events", count: events.length }, { id: "tools", label: "Harness tool log", count: activity?.trace.length ?? 0 }]} />
      <div className="tbl-wrap" style={{ maxHeight: 460, overflow: "auto" }}>
        {tab === "events" ? (
          <table className="tbl dev">
            <colgroup><col style={{ width: 78 }} /><col style={{ width: 168 }} /><col style={{ width: 172 }} /><col /><col style={{ width: 92 }} /></colgroup>
            <thead><tr><th className="r">Time</th><th>Thread</th><th>Event</th><th>Detail</th><th className="r">Tokens in</th></tr></thead>
            <tbody>
              {events.map((e) => { const [k, d, no] = what(e); return (
                <tr key={e.n} className={no ? "no" : ""}><td className="r">{seconds(Date.parse(e.at) - t0)}</td><td className="cut">{e.thread ? names.get(e.thread) ?? e.thread.slice(0, 8) : "session"}</td><td className="code">{k}</td><td className="what"><Long text={d} /></td><td className="r">{"tokens_in" in e && e.tokens_in ? e.tokens_in.toLocaleString("en-IN") : ""}</td></tr>); })}
            </tbody>
          </table>
        ) : (
          <table className="tbl dev">
            <colgroup><col style={{ width: 86 }} /><col style={{ width: 176 }} /><col /><col style={{ width: 76 }} /><col style={{ width: 118 }} /></colgroup>
            <thead><tr><th>Time</th><th>Tool</th><th>Detail</th><th className="r">Took</th><th className="r">Characters out</th></tr></thead>
            <tbody>
              {(activity?.trace ?? []).map((l, i) => (
                <tr key={i} className={l.args?.ok === false ? "no" : ""}><td className="num">{l.at?.slice(11, 19)}</td><td className="code nowrap">{l.tool}</td><td className="what"><Long text={`${JSON.stringify(l.args)}${l.note ? ` ${l.note}` : ""}`} /></td><td className="r">{l.ms} ms</td><td className="r">{l.chars_out.toLocaleString("en-IN")}</td></tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
