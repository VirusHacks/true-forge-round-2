"use client";

// The review as it happens, at a pace a person can follow. Tool calls arrive in bursts; they are revealed one at a
// time with a short pause, and each stage holds for a moment before the next one starts. The same view replays a
// finished review from its saved trace.
import { useEffect, useMemo, useRef, useState } from "react";
import type { TraceLine } from "@/lib/api";
import { narrate, STAGES, tiles, withFirstPass, type Event } from "@/lib/narrate";

const SPEEDS = { calm: 900, normal: 420, fast: 110 } as const;
type Speed = keyof typeof SPEEDS;

/** How many of `total` items are shown; grows one at a time with a pause, quicker when far behind. */
function usePaced(total: number, speed: Speed, holdAt: (i: number) => boolean, skip: boolean, steady: boolean) {
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if (skip) { setShown(total); return; }
    if (shown >= total) return;
    const behind = total - shown;
    let wait: number = SPEEDS[speed];
    // Live: catch up gently when a burst of calls arrives, so the view never falls minutes behind the agent.
    if (!steady) { if (behind > 60) wait /= 4; else if (behind > 25) wait /= 2; }
    if (shown > 0 && holdAt(shown)) wait += speed === "fast" ? 250 : 1100;   // a stage change: let it sink in
    const t = setTimeout(() => setShown((n) => Math.min(total, n + 1)), wait);
    return () => clearTimeout(t);
  }, [total, shown, speed, holdAt, skip]);
  return shown;
}

function since(a?: string, b?: string) {
  if (!a || !b) return "";
  const s = (new Date(b).getTime() - new Date(a).getTime()) / 1000;
  return s < 0 ? "" : s < 60 ? `${s.toFixed(s < 10 ? 1 : 0)} s` : `${Math.floor(s / 60)} m ${Math.round(s % 60)} s`;
}

export default function LiveRun({ lines, flagged, suppliers, serverStage, replay = false, onApprove, onFinished }: {
  lines: TraceLine[]; flagged: string[]; suppliers?: number; serverStage: string; replay?: boolean;
  onApprove?: () => void; onFinished?: () => void;
}) {
  const [speed, setSpeed] = useState<Speed>("normal");
  const [skip, setSkip] = useState(false);
  const all = useMemo(() => withFirstPass(lines).map((l, i) => narrate(l, i, { flagged: flagged.length, suppliers })),
    [lines, flagged.length, suppliers]);
  const holdAt = useMemo(() => {
    const changes = new Set<number>();
    all.forEach((e, i) => { if (i > 0 && e.stage !== all[i - 1].stage) changes.add(i); });
    return (i: number) => changes.has(i);
  }, [all]);
  const shown = usePaced(all.length, speed, holdAt, skip, replay);
  const events = all.slice(0, shown);
  const caughtUp = shown >= all.length;

  // Where we are: from what has been shown, never ahead of it.
  const verified = events.some((e) => e.line.tool === "verify_findings" && e.line.args?.ok !== false);
  const released = events.some((e) => e.line.tool === "release_payment_batch");
  const serverReleased = serverStage === "released";
  let stage = events.length ? Math.max(...events.map((e) => e.stage)) : 0;
  if (verified && !released) stage = 4;
  const waiting = verified && !released && !(caughtUp && serverReleased && replay);
  const finished = released || (caughtUp && serverReleased);
  const tileList = tiles(flagged, events);
  const readCount = tileList.filter((t) => t.state === "done").length;
  const refusals = events.filter((e) => e.tone === "refused").length;

  const fired = useRef(false);
  useEffect(() => { if (finished && !fired.current) { fired.current = true; onFinished?.(); } }, [finished, onFinished]);

  const firstAt = (s: number) => events.find((e) => e.stage === s)?.at;
  const lastAt = (s: number) => [...events].reverse().find((e) => e.stage === s)?.at;

  return (
    <div className="stack">
      <div className="stepper" aria-live="polite">
        {STAGES.map((s, i) => {
          const done = i < stage || (i === 4 && finished) || (i === stage && i < 4 && finished);
          const state = done ? "done" : i === stage ? (i === 4 && waiting ? "wait" : "active") : "";
          const skipped = i === 2 && !flagged.length && stage > 2;
          return (
            <div key={s.title} className={`st ${state}`}>
              <span className="st-n">{done ? <span className="tick">✓</span> : state === "active" ? <span className="spinner" /> : state === "wait" ? "⏸" : `${i + 1}`} Step {i + 1}</span>
              <b>{s.title}</b>
              <small>
                {skipped ? "Nothing needed reading"
                  : i === 2 && flagged.length && stage >= 2 ? `${readCount} of ${flagged.length} suppliers`
                  : i === 4 && waiting ? "Waiting for you in TrueForge"
                  : done ? since(firstAt(i), lastAt(i)) || "done" : state ? "working…" : ""}
              </small>
            </div>
          );
        })}
      </div>

      <div className="alert info fade-in" key={stage + (waiting ? "w" : "")}>
        <span aria-hidden="true">💡</span>
        <span><b>{waiting ? "Ready for your approval." : finished ? "Review complete." : `Step ${stage + 1}: ${STAGES[stage].title}.`}</b>{" "}
          {waiting ? "The figures are verified and locked by a hash. Approve the payment batch and the MSME-1 filing in the TrueForge session; nothing moves without you."
            : finished ? "Every figure is traceable to a page or a row. Open the results to see them."
            : STAGES[stage].what}
        </span>
        {waiting && onApprove && <button className="btn sm dark" style={{ marginLeft: "auto" }} onClick={onApprove}>Open TrueForge to approve →</button>}
      </div>

      <div className="grid-7-5">
        <section className="card">
          <div className="card-h">
            <div>
              <h3>Suppliers</h3>
              <p className="sub">
                {suppliers ? `${suppliers} in the case · ` : ""}{flagged.length
                  ? `${flagged.length} unclear from the records, so a subagent reads their documents`
                  : "all settled by the rules"}
              </p>
            </div>
            {flagged.length > 0 && <span className="badge b-brand">{readCount}/{flagged.length} read</span>}
          </div>
          <div className="card-b">
            <div className="tiles">
              {suppliers != null && suppliers > flagged.length && (
                <div className={`tile ${stage >= 1 ? "settled" : ""}`}>
                  <b>{suppliers - flagged.length} <span aria-hidden="true">⚖</span></b>
                  <small>{stage >= 1 ? "settled by rules, no model needed" : "waiting for the first pass"}</small>
                </div>
              )}
              {tileList.map((t) => (
                <div key={t.id} className={`tile ${t.state}`} title={`${t.packs} pack read · ${t.zooms} zoom · ${t.refusals} refused`}>
                  <b>{t.id}<span aria-hidden="true">{t.state === "done" ? "✓" : t.state === "retry" ? "↻" : t.state === "reading" ? "" : ""}</span>
                    {t.state === "reading" && <span className="spinner" style={{ width: 12, height: 12 }} />}</b>
                  <small>{t.state === "waiting" ? "queued" : t.state === "reading" ? "reading documents…"
                    : t.state === "retry" ? "quote refused, re-reading" : t.refusals ? `recorded after ${t.refusals} correction${t.refusals > 1 ? "s" : ""}` : "facts recorded"}</small>
                </div>
              ))}
            </div>
            <div className="row" style={{ marginTop: 14, fontSize: "0.8rem", color: "var(--ink-3)", gap: 16 }}>
              <span>📑 {events.filter((e) => e.line.tool === "get_context_pack").length} evidence packs</span>
              <span>🔍 {events.filter((e) => e.line.tool === "expand").length} page zooms</span>
              <span style={{ color: refusals ? "var(--hold)" : undefined }}>⛔ {refusals} refused &amp; corrected</span>
            </div>
          </div>
        </section>

        <section className="card">
          <div className="card-h feed-head">
            <div>
              <h3>{!caughtUp && !replay ? <><span className="live-dot" /> </> : null}What the agent is doing</h3>
              <p className="sub">Each call to our MCP harness, in plain words · {events.length} of {all.length}</p>
            </div>
            <div className="row" style={{ gap: 6 }}>
              <div className="speed" role="group" aria-label="Pace">
                {(Object.keys(SPEEDS) as Speed[]).map((s) => (
                  <button key={s} aria-pressed={speed === s && !skip} onClick={() => { setSkip(false); setSpeed(s); }}>{s[0].toUpperCase() + s.slice(1)}</button>
                ))}
              </div>
              {!caughtUp && <button className="btn sm ghost" onClick={() => setSkip(true)}>Skip ⏭</button>}
            </div>
          </div>
          <div className="card-b">
            {events.length === 0 ? (
              <div className="loading-block" style={{ padding: 30 }}><span className="spinner" /><small>Waiting for the agent's first call…</small></div>
            ) : (
              <ul className="feed">
                {[...events].reverse().slice(0, 80).map((e: Event) => (
                  <li key={e.i}>
                    <span className={`f-ic ${e.tone}`} aria-hidden="true">{e.icon}</span>
                    <span className="f-t"><b>{e.title}</b>{e.detail && <small>{e.detail}</small>}
                      {e.note && <span className="note">{e.note.length > 180 ? `${e.note.slice(0, 178)}…` : e.note}</span>}</span>
                    <span className="f-meta">{e.at ? e.at.slice(11, 19) : ""}{e.ms ? <><br />{e.ms} ms</> : null}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
