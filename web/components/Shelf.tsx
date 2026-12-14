"use client";

import { useEffect, useState } from "react";
import { api, type CaseInfo } from "@/lib/api";

const GROUPS: [string, string][] = [
  ["samples", "Worked examples"],
  ["judge", "Judge-style edits"],
  ["base", "Base case"],
  ["hard", "Hard case"],
  ["hard-2", "Held-out case (written outside our generator)"],
  ["uploads", "Uploaded"],
  ["workspaces", "Client year-end reviews"],
];

export default function Shelf({ onLoaded }: { onLoaded: (c: CaseInfo) => void }) {
  const [cases, setCases] = useState<CaseInfo[]>([]);
  const [active, setActive] = useState<CaseInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notes, setNotes] = useState<string[]>([]);

  const refresh = () => api.cases().then(setCases).catch((e) => setError(e.message));
  useEffect(() => { refresh(); }, []);

  async function load(c: CaseInfo, force = false) {
    setError(null);
    try {
      await api.load(c.case, force);
      setActive(c);
      onLoaded(c);
    } catch (e) {
      const msg = (e as Error).message;
      if (msg.startsWith("A review of") && window.confirm(`${msg}\n\nReset it and load ${c.case_id}?`)) {
        return load(c, true);
      }
      setError(msg);
    }
  }

  async function upload(file: File) {
    setError(null);
    setNotes([]);
    try {
      const res = await api.upload(file);
      if (res.fatal.length) {
        setError(`This case can't be read: ${res.fatal[0]}`);
        return;
      }
      setNotes(res.held.length ? [`${res.held.length} row problem(s); those invoices will be held:`, ...res.held.slice(0, 4)] : []);
      const all = await api.cases();
      setCases(all);
      const added = all.find((c) => c.case === res.case);
      if (added) await load(added);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <nav className="shelf" aria-label="Cases">
      <h1>Cases</h1>
      <p className="lede">Year-end review of supplier payments under s.37(2)(g). Load a case, then run the review.</p>

      {GROUPS.map(([kind, title]) => {
        const items = cases.filter((c) => c.kind === kind);
        if (!items.length) return null;
        return (
          <section key={kind}>
            <h2>{title}</h2>
            {items.map((c) => (
              <button key={c.case} className="case-btn" aria-pressed={active?.case === c.case} onClick={() => load(c)}>
                {c.kind === "judge" ? c.case.split("/")[1] : c.case_id}
                <small>
                  {c.edit
                    ? (c.edit.match(/\*\*Edit:\*\* (.*)/)?.[1] ?? "")
                    : `${c.vendors} suppliers, ${c.invoices.toLocaleString("en-IN")} invoices`}
                </small>
              </button>
            ))}
          </section>
        );
      })}

      <label className="upload">
        Upload your own case as a ZIP (a folder with case.yaml, the CSVs, documents/ and correspondence/).
        <input type="file" accept=".zip" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
      </label>

      {error && <p className="error" role="alert">{error}</p>}
      {notes.map((n) => <p key={n} className="error">{n}</p>)}

      {active && (
        <div className="loaded" aria-live="polite">
          <p><strong>{active.case_id}</strong> is loaded.</p>
          <p>{active.documents} documents and {active.emails} emails for {active.vendors} suppliers.</p>
          {active.edit && <p>{active.edit.replace(/^#.*\n/, "").replace(/\*\*/g, "").trim()}</p>}
        </div>
      )}
    </nav>
  );
}
