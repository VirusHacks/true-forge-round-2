"use client";

// Home: plain-English entry into the two core workflows + live guided walkthrough + recent activity.
import { ArrowRight, Building2, FileArchive } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { GuideButton, HelpTip } from "@/components/Guide";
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
  const attention = (cl ?? [])
    .filter((c) => (c.headline?.overdue_amount ?? 0) + (c.headline?.due_soon_amount ?? 0) + (c.headline?.needs_evidence ?? 0) > 0)
    .sort((a, b) => (b.headline?.overdue_amount ?? 0) - (a.headline?.overdue_amount ?? 0));

  return (
    <main className="page">
      <div className="ph" style={{ marginBottom: 22 }}>
        <div>
          <div className="greet">
            Good {hour < 12 ? "morning" : hour < 17 ? "afternoon" : "evening"}
            {user ? `, ${user.name.split(" ")[0]}` : ""}.
          </div>
          <p className="muted" style={{ marginTop: 4, maxWidth: 680 }}>
            Track payments to Micro &amp; Small suppliers all year, scan or update monthly bills in seconds, and run a
            verified year-end tax audit review — with every rupee traced back to its PDF or ledger row.
          </p>
        </div>
        <div className="ph-actions">
          <GuideButton tour="home" label="Show me around" variant="primary" />
        </div>
      </div>

      <div className="hero-cards">
        <Link href="/review" className="card entry" data-tour="home-review-card">
          <span className="e-icon" style={{ background: "var(--brand-soft)", color: "var(--brand)" }}>
            <FileArchive size={22} aria-hidden="true" />
          </span>
          <h2 className="row" style={{ gap: 6 }}>
            Year-end review
            <HelpTip glossary="zip_contents" />
          </h2>
          <p>
            Upload a client&apos;s whole year as one ZIP (or click a ready-made sample). AI reads PDFs, scanned bills,
            POs and emails; deterministic code computes exact s.37(2)(g) disallowance; you approve every action.
          </p>
          <ul>
            <li>Tax-audit schedule (Form 3CD cl. 22 / Form 26)</li>
            <li>MCA Form MSME-1 V3 (4 buckets) &amp; payment batch</li>
            <li>Every figure linked to its exact source page or row</li>
          </ul>
          <span className="go row" style={{ gap: 6 }}>Start a review <ArrowRight size={15} /></span>
        </Link>

        <Link href="/clients" className="card entry" data-tour="home-clients-card">
          <span className="e-icon" style={{ background: "var(--ok-soft)", color: "var(--ok)" }}>
            <Building2 size={22} aria-hidden="true" />
          </span>
          <h2 className="row" style={{ gap: 6 }}>
            Clients, all year
            <HelpTip glossary="monthly_bar" />
          </h2>
          <p>
            Keep every client&apos;s bills up to date daily or monthly: scan a bill photo with Vision OCR, mark invoices
            paid in 1 click, sync Tally, and send automatic overdue &amp; 3-day warnings before deadlines pass.
          </p>
          <ul>
            <li>1-click Mark Paid &amp; Vision OCR invoice scanning</li>
            <li>12-month Apr–Mar compliance tracker &amp; MSME-1 readiness</li>
            <li>Automated Alerts Bell + Email (Resend/SMTP) &amp; Slack/WhatsApp</li>
          </ul>
          <span className="go row" style={{ gap: 6 }}>Open clients <ArrowRight size={15} /></span>
        </Link>
      </div>

      <div className="grid2" style={{ marginTop: 18 }} data-tour="home-recent">
        <section className="card">
          <div className="card-h">
            <div>
              <h3>Latest year-end results</h3>
              <p className="sub">Verified reviews ready to open or print</p>
            </div>
            <Link className="btn sm" href="/reports">All results</Link>
          </div>
          <div className="card-b">
            {!runs ? (
              <div className="stack" style={{ gap: 8 }}>{[0, 1, 2].map((i) => <div key={i} className="skel" style={{ height: 38 }} />)}</div>
            ) : runs.length === 0 ? (
              <p className="empty">No reviews yet. Click &ldquo;Year-end review&rdquo; above to run your first one.</p>
            ) : (
              <table className="tbl">
                <tbody>
                  {runs.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <Link href={`/report?run=${encodeURIComponent(r.id)}`} style={{ color: "var(--ink)", fontWeight: 600, textDecoration: "none" }}>
                          {r.case_id}
                        </Link>
                        <small>{day(r.updated_at)} {r.updated_at?.slice(11, 16)}</small>
                      </td>
                      <td className="num">
                        <b className={r.totals.disallowed_total ? "neg" : ""}>{short(r.totals.disallowed_total)}</b>
                        <small>disallowed</small>
                      </td>
                      <td>
                        {r.stage === "released" ? <span className="badge b-ok">✓ Approved</span> : <span className="badge b-hold">⏸ Waiting</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </section>

        <section className="card">
          <div className="card-h">
            <div>
              <h3>Clients needing attention</h3>
              <p className="sub">Overdue bills, upcoming deadlines, or missing Udyam docs</p>
            </div>
            <Link className="btn sm" href="/clients">All clients</Link>
          </div>
          <div className="card-b">
            {!cl ? (
              <div className="stack" style={{ gap: 8 }}>{[0, 1, 2].map((i) => <div key={i} className="skel" style={{ height: 38 }} />)}</div>
            ) : attention.length === 0 ? (
              <p className="empty">{cl.length ? "✓ Nothing urgent across your clients today." : "No clients yet — add one in Clients."}</p>
            ) : (
              <table className="tbl">
                <tbody>
                  {attention.slice(0, 6).map((c) => (
                    <tr key={c.id}>
                      <td>
                        <Link href={`/clients/view?id=${encodeURIComponent(c.id)}`} style={{ color: "var(--ink)", fontWeight: 600, textDecoration: "none" }}>
                          {c.name}
                        </Link>
                        <small>{c.gstin || "no GSTIN"}</small>
                      </td>
                      <td className="num">
                        {c.headline?.overdue_amount ? (
                          <><b className="neg">{short(c.headline.overdue_amount)}</b><small>overdue</small></>
                        ) : (
                          <><b>{short(c.headline?.due_soon_amount)}</b><small>due soon</small></>
                        )}
                      </td>
                      <td>{c.headline?.needs_evidence ? <span className="badge b-cap">{c.headline.needs_evidence} docs</span> : null}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </section>
      </div>
    </main>
  );
}
