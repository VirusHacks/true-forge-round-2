"use client";

// Every checked review, kept like a day book: the date in the margin, that day's results beside it.
import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Sign } from "@/components/report/ReportPage";
import { Empty, Failed, Head, Money, Page, plural, SearchBox, Section, Skeleton } from "@/components/ui";
import { clock, day, inr, reports, type RunSummary } from "@/lib/api";

export function ResultRows({ runs, dated }: { runs: RunSummary[]; dated?: boolean }) {
  const did = (r: RunSummary, action: string) => r.actions.includes(action);
  return (
    <ul className="res sheet">
      {runs.map((r) => (
        <li key={r.id}>
          <Link href={`/report?run=${encodeURIComponent(r.id)}`}>
            <span className="who"><b>{r.company ?? r.case_id ?? "Unnamed review"}</b><small>Reviewed {dated ? `${day(r.updated_at, { day: "numeric", month: "short" })}, ` : "at "}{clock(r.updated_at)}{r.case_id ? `. Case ${r.case_id}` : ""}</small></span>
            <span className="amt"><Money value={r.totals.disallowed_total ?? null} state="settled" /><small>cannot be deducted</small></span>
            <span className="tax"><b className="num">{inr(r.totals.tax_effect)}</b><small>extra tax</small></span>
            <span className="signs"><Sign yes={did(r, "release_payment_batch")} name="Payment batch" /><Sign yes={did(r, "file_return")} name="Form MSME-1" /></span>
            <ChevronRight className="go" size={18} aria-hidden="true" />
          </Link>
        </li>
      ))}
    </ul>
  );
}

export default function Results() {
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState(""), [most, setMost] = useState(25);
  const load = useCallback(() => {
    setError(null);
    reports.runs(200).then(setRuns).catch((e) => setError((e as Error).message));
  }, []);
  useEffect(load, [load]);

  const found = (runs ?? []).filter((r) => !q.trim() || `${r.company ?? ""} ${r.case_id} ${r.case} ${r.id}`.toLowerCase().includes(q.trim().toLowerCase()));
  const days = new Map<string, RunSummary[]>();
  for (const r of found.slice(0, most)) { const d = r.updated_at?.slice(0, 10) ?? ""; days.set(d, [...(days.get(d) ?? []), r]); }
  return (
    <Page>
      <Head title="Results" actions={<Link className="btn primary" href="/review">Start a review</Link>}>
        <p>Every review that code has checked. Open one for its proof, its to-do list and its audit pack.</p>
      </Head>
      {error ? <Failed what="The list of results" error={error} retry={load} />
        : !runs ? <Section title="Loading"><Skeleton n={5} h={58} /></Section>
        : !runs.length ? <Empty title="No result yet" action={<Link className="btn primary" href="/review">Start a review</Link>}>A result appears here once code has checked every figure of a review.</Empty>
        : <>
            {runs.length > 5 && <Section title="Find" className="find"><SearchBox value={q} onChange={setQ} label="Search by company or case" /></Section>}
            {!found.length && <Empty title="No result matches" action={<button type="button" className="btn" onClick={() => setQ("")}>Clear the search</button>}>Nothing here is called “{q}”.</Empty>}
            {[...days].map(([d, list]) => <Section key={d} title={d ? day(d) : "No date"} note={plural(list.length, "result")}><ResultRows runs={list} /></Section>)}
            {found.length > most && <div className="more-rows"><button type="button" className="btn" onClick={() => setMost(most + 25)}>Show {Math.min(25, found.length - most)} more</button><span className="muted">{most} of {found.length} shown</span></div>}
          </>}
    </Page>
  );
}
