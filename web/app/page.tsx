"use client";

import { useState } from "react";
import Register from "@/components/Register";
import Session from "@/components/Session";
import Shelf from "@/components/Shelf";
import { api, type CaseInfo } from "@/lib/api";

const AGENTS = [
  ["msme-review", "Standard"],
  ["msme-review-skills", "With the rulebook skill (sandbox, slower)"],
] as const;

export default function Desk() {
  const [loaded, setLoaded] = useState<CaseInfo | null>(null);
  const [agent, setAgent] = useState<string>("msme-review");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setError(null);
    setStarting(true);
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
      <Shelf onLoaded={(c) => { setLoaded(c); setSessionId(null); }} />
      <section className="session" aria-label="Review session">
        <div className="hint">
          {!loaded ? "Load a case on the left first." : sessionId ? (
            <>The review is running in TrueForge below. Approve the payment batch there when the evidence card appears.</>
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
      <Register caseKey={`${loaded?.case ?? ""}:${sessionId ?? ""}`} />
    </main>
  );
}
