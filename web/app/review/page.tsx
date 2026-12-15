"use client";

import { useState } from "react";
import Register from "@/components/Register";
import Session from "@/components/Session";
import Shelf from "@/components/Shelf";
import { api, type CaseInfo } from "@/lib/api";

const AGENTS = [
  ["msme-review", "Standard (DeepSeek V4.1 Flash)"],
  ["msme-review-routed", "Finance Router (SA 320 Multi-Model)"],
  ["msme-review-skills", "With the rulebook skill (Daytona sandbox)"],
] as const;

export default function ReviewDesk() {
  const [loaded, setLoaded] = useState<CaseInfo | null>(null);
  const [agent, setAgent] = useState<string>("msme-review");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setError(null);
    setStarting(true);
    window.localStorage.removeItem("msme-review");     // the other pages follow this new review once it is verified
    try {
      setSessionId((await api.startReview(agent)).session_id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setStarting(false);
    }
  }

  return (
    <main className="desk">
      <Shelf onLoaded={(c) => { setLoaded(c); setSessionId(null); setError(null); }} />
      <section className="session" aria-label="Review session">
        <div className="hint">
          {!loaded ? "Load a case on the left first." : sessionId ? (
            <>The review is running in TrueForge below. Approve the payment batch and the MSME-1 filing there when the
              evidence card appears; then <a href="/">Overview</a>, <a href="/todo">To do</a> and <a href="/audit">Audit pack</a> show it.</>
          ) : (
            <span className="start">
              <button className="primary" onClick={start} disabled={starting}>
                {starting ? "Starting…" : `Start review of ${loaded.case_id}`}
              </button>
              <label>
                Agent{" "}
                <select value={agent} onChange={(e) => setAgent(e.target.value)}>
                  {AGENTS.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
                </select>
              </label>
            </span>
          )}
          {error && <span className="error" role="alert"> {error}</span>}
        </div>
        <div className="chat"><Session sessionId={sessionId} agent={agent} /></div>
      </section>
      <Register caseKey={`${loaded?.case ?? ""}:${sessionId ?? ""}`} title={loaded?.case_id ?? undefined} />
    </main>
  );
}
