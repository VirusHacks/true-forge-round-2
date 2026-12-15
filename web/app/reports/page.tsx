"use client";

// Every verified review, newest first.
import Link from "next/link";
import { useEffect, useState } from "react";
import { Loading, PageHeader, short } from "@/components/ui";
import { day, reports, type RunSummary } from "@/lib/api";
import { useReport } from "@/lib/report";

export default function Reports() {
  const { pick } = useReport();
  const [rows, setRows] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  useEffect(() => { reports.runs(200).then(setRows).catch((e) => setError((e as Error).message)); }, []);
  const shown = (rows ?? []).filter((r) => !q || `${r.case_id} ${r.case} ${r.id}`.toLowerCase().includes(q.toLowerCase()));
  const max = Math.max(1, ...shown.map((r) => r.totals.disallowed_total ?? 0));

  return (
    <main className="page">
      <PageHeader eyebrow="Year-end review" title="Results"
        sub="Every review that reached verified findings. Open one for its charts, suppliers, action list, audit pack and agent trail."
        actions={<Link className="btn primary" href="/review">+ New review</Link>} />
      {error && <div className="alert bad"><span>⚠</span>{error}</div>}
      {!rows ? <Loading label="Loading reviews…" /> : rows.length === 0 ? (
        <div className="card empty-state"><h3>No reviews yet</h3><p>Run your first year-end review.</p>
          <Link className="btn primary" href="/review" style={{ marginTop: 12 }}>Start a review</Link></div>
      ) : (
        <section className="card">
          <div className="card-b" style={{ paddingBottom: 0 }}>
            <input className="input" style={{ maxWidth: 320 }} placeholder="Search by case" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <div className="table-wrap" style={{ marginTop: 12 }}>
            <table className="tbl flush">
              <thead><tr><th>Reviewed</th><th>Case</th><th style={{ width: "28%" }}>Disallowed</th><th className="num">Tax effect</th><th className="num">s.16 interest</th><th>Status</th><th /></tr></thead>
              <tbody>
                {shown.map((r) => (
                  <tr key={r.id}>
                    <td>{day(r.updated_at)}<small>{r.updated_at?.slice(11, 16)}</small></td>
                    <td><b>{r.case_id}</b><small>{r.case?.replace(/\/case$/, "")}</small></td>
                    <td>
                      <div className="row" style={{ gap: 10, flexWrap: "nowrap" }}>
                        <div className="hbar" style={{ flex: 1, height: 8 }}><span style={{ flex: (r.totals.disallowed_total ?? 0) / max, background: "var(--bad)" }} /><span style={{ flex: 1 - (r.totals.disallowed_total ?? 0) / max, background: "transparent" }} /></div>
                        <b className="num" style={{ minWidth: 76, textAlign: "right" }}>{short(r.totals.disallowed_total)}</b>
                      </div>
                    </td>
                    <td className="num">{short(r.totals.tax_effect)}</td>
                    <td className="num">{short(r.totals.s16_interest_total)}</td>
                    <td>{r.stage === "released" ? <span className="badge b-ok">✓ approved</span> : <span className="badge b-hold">⏸ awaiting approval</span>}</td>
                    <td><Link className="btn sm" href={`/report?run=${encodeURIComponent(r.id)}`} onClick={() => pick(r.id)}>Open →</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </main>
  );
}
