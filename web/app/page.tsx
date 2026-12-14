"use client";

// Home: the two jobs side by side, then what needs attention across them.
import Link from "next/link";
import { useEffect, useState } from "react";
import { short } from "@/components/ui";
import { day, reports, type RunSummary } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { clients, type ClientSummary } from "@/lib/clients";

export default function Home() {
  const { user } = useAuth();
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [cl, setCl] = useState<ClientSummary[] | null>(null);
  useEffect(() => {
    reports.runs(6).then(setRuns).catch(() => setRuns([]));
    clients.list().then(setCl).catch(() => setCl([]));
  }, []);
  const hour = new Date().getHours();
  const attention = (cl ?? []).filter((c) => (c.headline?.overdue_amount ?? 0) + (c.headline?.due_soon_amount ?? 0) + (c.headline?.needs_evidence ?? 0) > 0)
    .sort((a, b) => (b.headline?.overdue_amount ?? 0) - (a.headline?.overdue_amount ?? 0));

  return (
    <main className="page">
      <div style={{ marginBottom: 22 }}>
        <div className="greet">Good {hour < 12 ? "morning" : hour < 17 ? "afternoon" : "evening"}{user ? `, ${user.name.split(" ")[0]}` : ""}.</div>
        <p className="muted" style={{ marginTop: 4 }}>Payments to micro and small suppliers: checked all year, reviewed at year end, every figure traced to its source.</p>
      </div>

      <div className="hero-cards">
        <Link href="/review" className="card entry">
          <span className="e-icon" style={{ background: "var(--brand-soft)" }}>📦</span>
          <h2>Year-end review</h2>
          <p>Upload a client&apos;s whole year as one ZIP. The agent reads the documents, code computes the s.37(2)(g) disallowance, you approve.</p>
          <ul><li>Tax-audit schedule (3CD cl. 22 / Form 26)</li><li>MSME-1 return and payment batch</li><li>Every rupee linked to a page or row</li></ul>
          <span className="go">Start a review →</span>
        </Link>
        <Link href="/clients" className="card entry">
          <span className="e-icon" style={{ background: "var(--ok-soft)" }}>👥</span>
          <h2>Clients, all year</h2>
          <p>Each client keeps one file that grows all year from email, uploads and Tally. It is checked daily, and their accounts team hears before a due date passes.</p>
          <ul><li>Overdue and due-soon payments</li><li>Missing Udyam certificates and POs</li><li>Weekly summary by email</li></ul>
          <span className="go">Open clients →</span>
        </Link>
      </div>

      <div className="grid2" style={{ marginTop: 18 }}>
        <section className="card">
          <div className="card-h"><div><h3>Latest results</h3><p className="sub">Verified year-end reviews</p></div><Link className="btn sm" href="/reports">All results</Link></div>
          <div className="card-b">
            {!runs ? <div className="stack" style={{ gap: 8 }}>{[0, 1, 2].map((i) => <div key={i} className="skel" style={{ height: 38 }} />)}</div>
              : runs.length === 0 ? <p className="empty">No reviews yet.</p> : (
                <table className="tbl"><tbody>
                  {runs.map((r) => (
                    <tr key={r.id}>
                      <td><Link href={`/report?run=${encodeURIComponent(r.id)}`} style={{ color: "var(--ink)", fontWeight: 600, textDecoration: "none" }}>{r.case_id}</Link>
                        <small>{day(r.updated_at)} {r.updated_at?.slice(11, 16)}</small></td>
                      <td className="num"><b className={r.totals.disallowed_total ? "neg" : ""}>{short(r.totals.disallowed_total)}</b><small>disallowed</small></td>
                      <td>{r.stage === "released" ? <span className="badge b-ok">✓</span> : <span className="badge b-hold">⏸</span>}</td>
                    </tr>
                  ))}
                </tbody></table>
              )}
          </div>
        </section>
        <section className="card">
          <div className="card-h"><div><h3>Clients needing attention</h3><p className="sub">Overdue, due soon, or waiting for a document</p></div><Link className="btn sm" href="/clients">All clients</Link></div>
          <div className="card-b">
            {!cl ? <div className="stack" style={{ gap: 8 }}>{[0, 1, 2].map((i) => <div key={i} className="skel" style={{ height: 38 }} />)}</div>
              : attention.length === 0 ? <p className="empty">{cl.length ? "✓ Nothing needs attention today." : "No clients yet."}</p> : (
                <table className="tbl"><tbody>
                  {attention.slice(0, 6).map((c) => (
                    <tr key={c.id}>
                      <td><Link href={`/clients/view?id=${encodeURIComponent(c.id)}`} style={{ color: "var(--ink)", fontWeight: 600, textDecoration: "none" }}>{c.name}</Link><small>{c.gstin || "no GSTIN"}</small></td>
                      <td className="num">{c.headline?.overdue_amount ? <><b className="neg">{short(c.headline.overdue_amount)}</b><small>overdue</small></> : <><b>{short(c.headline?.due_soon_amount)}</b><small>due soon</small></>}</td>
                      <td>{c.headline?.needs_evidence ? <span className="badge b-cap">{c.headline.needs_evidence} docs</span> : null}</td>
                    </tr>
                  ))}
                </tbody></table>
              )}
          </div>
        </section>
      </div>
    </main>
  );
}
