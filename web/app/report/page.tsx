"use client";

// One finished review, in five views: the answer, the suppliers, what to do next, the audit pack, and the agent trail.
import Link from "next/link";
import { useEffect, useState } from "react";
import ActionsTab from "@/components/report/ActionsTab";
import AuditTab from "@/components/report/AuditTab";
import SuppliersTab from "@/components/report/SuppliersTab";
import Summary from "@/components/report/Summary";
import TrailTab from "@/components/report/TrailTab";
import type { TabId } from "@/components/report/types";
import { GuideButton } from "@/components/Guide";
import { useViewer } from "@/components/Sources";
import { Loading, PageHeader, Tabs, useMinDelay } from "@/components/ui";
import { day, reports } from "@/lib/api";
import { fyLabel, released } from "@/lib/derive";
import { useReport } from "@/lib/report";

const TABS: TabId[] = ["summary", "suppliers", "actions", "audit", "trail"];

function param(name: string) {
  return typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get(name);
}

export default function ReportPage() {
  const { report: r, runs, loading, error, pick } = useReport();
  const [tab, setTabState] = useState<TabId>("summary");
  const [sel, setSel] = useState<string | null>(null);
  const { open, viewer } = useViewer(r?.id);
  const settled = useMinDelay(!!r && !loading, 350);

  useEffect(() => {
    const t = param("tab") as TabId | null;
    if (t && TABS.includes(t)) setTabState(t);
    const run = param("run");
    if (run && run !== r?.id) pick(run);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const setTab = (t: TabId) => {
    setTabState(t);
    const u = new URL(window.location.href);
    u.searchParams.set("tab", t);
    if (r) u.searchParams.set("run", r.id);
    window.history.replaceState(null, "", u.toString());
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  if (!r && !loading) {
    return (
      <main className="page">
        <div className="card empty-state">
          <h3>No results yet</h3>
          <p>{error ? `${error}. ` : ""}Run a year-end review and its results appear here.</p>
          <Link className="btn primary" href="/review" style={{ marginTop: 14 }}>Start a review</Link>
        </div>
      </main>
    );
  }
  if (!r || !settled) return <main className="page"><Loading label="Loading the results…" hint="Gathering invoices, facts, sources and the agent trail" /></main>;

  const pay = released(r, "release_payment_batch");
  const counts = {
    suppliers: r.entities.length,
    actions: r.ui.card.held.length + (pay ? 0 : 1) + (r.filing && !released(r, "file_return") ? 1 : 0),
    trail: (r.trace ?? []).length,
  };

  return (
    <main className="page">
      <PageHeader
        eyebrow={<><Link href="/reports">Results</Link><span>/</span><span>{r.case_id}</span></>}
        title={r.config.company?.name ?? r.case_id}
        sub={<>{fyLabel(r)} · reviewed {day(r.updated_at)} {r.updated_at?.slice(11, 16)} ·{" "}
          {r.stage === "released" ? <span className="badge b-ok">✓ approved</span> : <span className="badge b-hold">⏸ awaiting approval</span>}</>}
        actions={<>
          <GuideButton tour="report" label="Explain these results" variant="primary" onBeforeStart={() => { if (tab !== "summary") setTab("summary"); }} />
          {runs.length > 1 && (
            <select className="select" style={{ width: "auto", maxWidth: 280 }} value={r.id} onChange={(e) => pick(e.target.value)} aria-label="Choose a review">
              {!runs.some((x) => x.id === r.id) && <option value={r.id}>{r.case_id} · {day(r.updated_at)}</option>}
              {runs.map((x) => <option key={x.id} value={x.id}>{x.case_id} · {day(x.updated_at)} {x.updated_at?.slice(11, 16)}</option>)}
            </select>
          )}
          <span className="row" style={{ gap: 8 }} data-tour="report-export">
            <a className="btn" href={reports.exportUrl(r.id)}>⬇ CSV</a>
            <button className="btn dark" onClick={() => { setTab("audit"); setTimeout(() => window.print(), 400); }}>Print audit pack</button>
          </span>
        </>}
      />
      <div data-tour="report-tabs">
        <Tabs value={tab} onChange={setTab} tabs={[
          { id: "summary", label: "Summary" },
          { id: "suppliers", label: "Suppliers", count: counts.suppliers },
          { id: "actions", label: "Action list", count: counts.actions || "" },
          { id: "audit", label: "Audit pack" },
          { id: "trail", label: "Agent trail", count: counts.trail || "" },
        ]} />
      </div>
      <div key={`${r.id}-${tab}`} className="fade-in">
        {tab === "summary" && <Summary r={r} go={setTab} open={open} pickSupplier={(id) => { setSel(id); setTab("suppliers"); }} />}
        {tab === "suppliers" && <SuppliersTab r={r} open={open} sel={sel} setSel={setSel} />}
        {tab === "actions" && <ActionsTab r={r} />}
        {tab === "audit" && <AuditTab r={r} open={open} />}
        {tab === "trail" && <TrailTab r={r} />}
      </div>
      {viewer}
    </main>
  );
}
