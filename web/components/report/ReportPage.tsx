"use client";

// One finished review in five views. The address holds everything that is open, so a link always shows the same thing.
import { ArrowLeft, Download, Printer } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Sources } from "@/components/Evidence";
import { GuideButton } from "@/components/Guide";
import { ActorIcon } from "@/components/icons";
import { Empty, Failed, Loading, Money, Page, Tabs } from "@/components/ui";
import { ApiError, clock, day, reports, type Report, type RunSummary } from "@/lib/api";
import { entry } from "@/lib/derive";
import { count } from "@/lib/plain";
import AuditPack from "./AuditPack";
import HowItRan from "./HowItRan";
import Summary from "./Summary";
import Suppliers from "./Suppliers";
import ToDo from "./ToDo";

const TABS = [{ id: "summary", label: "Summary" }, { id: "suppliers", label: "Suppliers" }, { id: "actions", label: "To do" }, { id: "audit", label: "Audit pack" }, { id: "trail", label: "How it ran" }] as const;
export type TabId = (typeof TABS)[number]["id"];
type Patch = { tab?: TabId; supplier?: string | null; bill?: string | null; show?: string | null; run?: string; print?: string | null };
export type Go = (p: Patch) => void;

export default function ReportPage() {
  const sp = useSearchParams(), run = sp.get("run");
  const tab = (TABS.find((t) => t.id === sp.get("tab"))?.id ?? "summary") as TabId;
  const [r, setR] = useState<Report | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [error, setError] = useState<ApiError | Error | null>(null);

  const go = useCallback<Go>((p) => {
    const u = new URL(window.location.href);
    for (const [k, v] of Object.entries(p)) { if (v == null) u.searchParams.delete(k); else u.searchParams.set(k, v); }
    const top = p.tab && p.tab !== (u.searchParams.get("tab") && new URL(window.location.href).searchParams.get("tab") || "summary");
    window.history[p.print === null ? "replaceState" : "pushState"](null, "", u);
    if (top || p.run) window.scrollTo({ top: 0 });
  }, []);

  const load = useCallback(() => {
    setError(null);
    reports.report(run).then((x) => {
      setR(x);
      if (!run) { const u = new URL(window.location.href); u.searchParams.set("run", x.id); window.history.replaceState(null, "", u); }     // the newest review: the address says which
    }).catch((e) => { setR(null); setError(e as Error); });
  }, [run]);
  useEffect(() => { if (!r || r.id !== run) load(); }, [run]);             // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { reports.runs(60).then(setRuns).catch(() => {}); }, []);
  useEffect(() => { if (r) document.title = `${r.config.company?.name ?? r.case_id} | Close Desk`; }, [r]);
  const printed = useCallback(() => go({ print: null }), [go]);

  if (error) return (
    <Page plain>
      {error instanceof ApiError && error.status === 404 && !run ? <div style={{ paddingTop: 40 }}><Empty title="No result yet" action={<Link className="btn primary" href="/review">Start a review</Link>}>When a review has been checked by code, its result appears here.</Empty></div>
        : <div style={{ paddingTop: 40 }}><Failed what="This result" error={error instanceof ApiError && error.status === 404 ? `${error.message[0].toUpperCase()}${error.message.slice(1)}. The files of its case may have been removed from this desk.` : error.message} retry={load} /><p style={{ marginTop: 16 }}><Link className="link" href="/reports">See every result</Link></p></div>}
    </Page>
  );
  if (!r || (run && r.id !== run)) return <Page plain><Loading mid label="Opening the result" hint="Bills, facts, sources and the record of the run" /></Page>;

  const dis = r.result.invoices.filter((i) => i.disallowed_amount > 0), from = new Set(dis.map((i) => i.vendor_id)).size;
  const held = r.result.invoices.filter((i) => i.status === "HELD").length;
  const pay = entry(r, "release_payment_batch"), file = entry(r, "file_return");
  const open = r.ui.card.held.length + (pay ? 0 : 1) + (r.filing && !file ? 1 : 0);
  return (
    <Page className={`rp ${tab === "summary" ? "" : "calm"} ${tab === "suppliers" || tab === "audit" ? "free" : ""}`}>
      <header className="head">
        <div className="head-margin"><Link href="/reports" className="crumb"><ArrowLeft size={14} aria-hidden="true" />All results</Link></div>
        <div className="rp-bar">
          <p><b>{r.config.company?.name ?? r.case_id}</b>{r.config.tax_year && <span>Year to {day(r.config.tax_year.end)}</span>}</p>
          <span className="rp-tools no-print">
          {runs.length > 1 && (
            <select className="select" value={r.id} onChange={(e) => go({ run: e.target.value, supplier: null, bill: null, show: null })} aria-label="Choose another result">
              {!runs.some((x) => x.id === r.id) && <option value={r.id}>{r.config.company?.name ?? r.case_id}, {day(r.updated_at)}</option>}
              {runs.map((x) => <option key={x.id} value={x.id}>{x.id === r.id ? "Reviewed" : x.company ?? x.case_id} {day(x.updated_at, { day: "numeric", month: "short" })}, {clock(x.updated_at)}</option>)}
            </select>
          )}
          {tab === "summary" && <GuideButton tour="report" label="Explain this page" className="btn sm quiet" />}
          {tab !== "audit" && <span className="row" style={{ gap: 6, flexWrap: "nowrap" }} data-tour="report-export">
            <a className="btn sm" href={reports.exportUrl(r.id)}><Download size={15} aria-hidden="true" />CSV</a>
            <button type="button" className="btn sm" onClick={() => go({ tab: "audit", print: "1" })}><Printer size={15} aria-hidden="true" />Print</button>
          </span>}
          </span>
        </div>
        <div className="head-text" data-tour="report-verdict">
          <h1>{r.result.disallowed_total > 0 ? <><Money value={r.result.disallowed_total} state="settled" /> cannot be deducted this year</> : held ? "Nothing is disallowed so far" : "Nothing is disallowed this year"}</h1>
          {tab === "summary" && (
            <p>
              {dis.length ? `${count(dis.length, true)} ${dis.length === 1 ? "bill" : "bills"} from ${count(from)} small ${from === 1 ? "supplier" : "suppliers"} ${dis.length === 1 ? "was" : "were"} not paid by the legal due date, nor before the year closed. The expense is not lost: it counts in the year the supplier is paid.` : held ? "" : "Every covered bill was paid in time, or before the year closed."}
              {held ? ` ${count(held, true)} ${held === 1 ? "bill waits" : "bills wait"} for a document, so the total can still move.` : ""}
            </p>
          )}
          {tab === "summary" && (
            <div className="rp-signs">
              <Sign yes={!!pay} at={pay?.at} name="Payment batch" /><Sign yes={!!file} at={file?.at} name="Form MSME-1" none={!r.filing} />
            </div>
          )}
        </div>
      </header>
      <div className="rp-tabs no-print" data-tour="report-tabs">
        <Tabs label="Views of this result" panel="report-view" value={tab} onChange={(t) => go({ tab: t, supplier: null, bill: null, show: null })}
          tabs={TABS.map((t) => ({ ...t, count: t.id === "suppliers" ? r.entities.length : t.id === "actions" ? open || null : null }))} />
      </div>
      <Sources run={r.id}>
        <div key={`${r.id}-${tab}`} className="rp-in" role="tabpanel" id="report-view" aria-labelledby={`tab-${tab}`}>
          {tab === "summary" && <Summary r={r} go={go} />}
          {tab === "suppliers" && <Suppliers r={r} go={go} supplier={sp.get("supplier")} show={sp.get("show")} bill={sp.get("bill")} />}
          {tab === "actions" && <ToDo r={r} go={go} />}
          {tab === "audit" && <AuditPack r={r} print={sp.get("print") === "1"} printed={printed} />}
          {tab === "trail" && <HowItRan r={r} />}
        </div>
      </Sources>
    </Page>
  );
}

/** A person's decision on one action. The harness records approvals only, so anything else is "no approval". */
export function Sign({ yes, at, name, none }: { yes: boolean; at?: string; name: string; none?: boolean }) {
  return (
    <span className={`sign ${yes ? "yes" : ""}`}>
      {yes ? <ActorIcon actor="person" size={19} /> : <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><circle cx="9" cy="9" r="7.6" fill="none" stroke="var(--hold)" strokeWidth="1.6" strokeDasharray="2.7 2.07" /></svg>}
      <span><b>{name} {yes ? "approved" : none ? "not needed" : "not approved"}</b>{yes && at ? `, ${day(at, { day: "numeric", month: "short" })}, ${clock(at)}` : ""}</span>
    </span>
  );
}
