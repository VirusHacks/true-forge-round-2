"use client";

// The first page after the landing: what needs a person today, then the latest results.
import { ChevronRight, Compass, FileSearch, LoaderCircle, Plus } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { GuideButton } from "@/components/Guide";
import { ActorIcon } from "@/components/icons";
import { ResultRows } from "@/components/Results";
import { Empty, Failed, Head, Page, plural, Section, short, Skeleton } from "@/components/ui";
import { api, reports, type RunSummary, type Stage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { clients, type ClientSummary } from "@/lib/clients";
import { count } from "@/lib/plain";

type Got<T> = { data?: T; error?: string };
const got = <T,>(p: Promise<T>): Promise<Got<T>> => p.then((data) => ({ data }), (e) => ({ error: (e as Error).message }));
const needs = (c: ClientSummary) => (c.headline?.overdue_amount ?? 0) + (c.headline?.due_soon_amount ?? 0) + (c.headline?.needs_evidence ?? 0) > 0;

export default function Overview() {
  const { user } = useAuth();
  const [runs, setRuns] = useState<Got<RunSummary[]> | null>(null);
  const [firms, setFirms] = useState<Got<ClientSummary[]> | null>(null);
  const [live, setLive] = useState<{ stage: Stage; case: string } | null>(null);

  const load = useCallback(() => {
    got(reports.runs(6)).then(setRuns);
    got(clients.list()).then(setFirms);
  }, []);
  useEffect(load, [load]);
  useEffect(() => {                                                          // a review can start or reach its approval while this page is open
    let alive = true, id: ReturnType<typeof setTimeout>;
    const look = async () => {
      const a = await api.active().catch(() => null);
      if (!alive) return;
      setLive(a?.case && ["started", "computed", "verified"].includes(a.stage) ? { stage: a.stage, case: a.case } : null);
      id = setTimeout(look, 5000);
    };
    look();
    return () => { alive = false; clearTimeout(id); };
  }, []);

  const list = (firms?.data ?? []).filter(needs).sort((a, b) => (b.headline?.overdue_amount ?? 0) - (a.headline?.overdue_amount ?? 0) || (b.headline?.due_soon_amount ?? 0) - (a.headline?.due_soon_amount ?? 0));
  const all = (k: "overdue_amount" | "overdue_count" | "due_soon_amount" | "needs_evidence" | "interest_accrued") => list.reduce((n, c) => n + (c.headline?.[k] ?? 0), 0);
  const asks = live?.stage === "verified", who = runs?.data?.find((r) => r.case === live?.case)?.company, ready = !!runs && !!firms;
  const fresh = ready && !runs.error && !firms.error && !runs.data?.length && !firms.data?.length;

  const [title, sub] = asks ? ["An approval is waiting for you", `The result${who ? ` for ${who}` : ""} is checked. Approve or decline the payment batch and the form in TrueForge.`]
    : live ? ["A review is running now", "Watch the agents read, or carry on here. The band at the top tells you when it needs you."]
    : !ready ? ["What needs you today", "Looking at your clients and results."]
    : all("overdue_amount") ? [`${short(all("overdue_amount"))} is overdue to small suppliers`, `${plural(all("overdue_count"), "bill")} past the legal due date. ${all("interest_accrued") ? `Interest so far is ${short(all("interest_accrued"))}, and it grows every day.` : "Interest is added every day."}`]
    : all("due_soon_amount") ? [`${short(all("due_soon_amount"))} falls due soon`, "Paid by its due date, a bill keeps its deduction and owes no interest."]
    : all("needs_evidence") ? [`${count(all("needs_evidence"), true)} ${all("needs_evidence") === 1 ? "document is" : "documents are"} missing`, "Without them, nobody can say which bills the rule covers."]
    : fresh ? ["Start with one year of bills", "Close Desk reads the bills, orders, certificates and emails of a year, works out what cannot be deducted, and shows the proof for every rupee."]
    : ["Nothing needs you today", firms?.data?.length ? "No client has an overdue bill, a bill falling due soon, or a missing document." : "Add a client to be warned before a payment turns late."];
  const hour = new Date().getHours(), hello = user ? `Good ${hour < 12 ? "morning" : hour < 17 ? "afternoon" : "evening"}, ${user.name.split(" ")[0]}. ` : "";

  return (
    <Page>
      <Head title={title} actions={<>
        <Link className="btn primary" href="/review" data-tour="home-start">Start a review</Link>
        <Link className="btn" href="/clients?add=1"><Plus size={16} aria-hidden="true" />Add a client</Link>
      </>}><p>{hello}{sub}</p></Head>

      <Section title="Needs you" tour="home-today" note={list.length ? "Clients with a late bill, a bill due within days, or a missing document." : undefined}
        action={firms?.data?.length ? <Link className="btn sm" href="/clients">All clients</Link> : undefined}>
        <div className="stack">
          {live && (
            <Link href="/review" className={`need-now ${asks ? "ask" : ""}`}>
              {asks ? <ActorIcon actor="person" size={26} /> : <LoaderCircle className="spin" size={24} aria-hidden="true" />}
              <span><b>{asks ? "Approve the result" : "Watch the review"}{who ? ` for ${who}` : ""}</b><small>{asks ? "Every figure is checked. Nothing is paid or filed until you say so." : live.stage === "started" ? "Agents are reading the documents." : "Code has calculated the result and is checking it."}</small></span>
              <ChevronRight className="go" size={20} aria-hidden="true" />
            </Link>
          )}
          {!firms ? <Skeleton n={2} h={58} /> : firms.error ? <Failed what="Your clients" error={firms.error} retry={load} />
            : list.length ? <Firms list={list.slice(0, 8)} />
            : !live && <Empty title={firms.data?.length ? "Nothing is late, due or missing" : "No client yet"} action={firms.data?.length ? undefined : <Link className="btn" href="/clients?add=1">Add a client</Link>}>
                {firms.data?.length ? `${plural(firms.data.length, "client")} checked.` : "With a client added, bills can arrive all year by upload, email or Tally, and each due date is watched."}
              </Empty>}
        </div>
      </Section>

      <Section title="Latest results" action={(runs?.data?.length ?? 0) > 5 ? <Link className="btn sm" href="/reports">All results</Link> : undefined}>
        {!runs ? <Skeleton n={3} h={58} /> : runs.error ? <Failed what="The latest results" error={runs.error} retry={load} />
          : runs.data?.length ? <ResultRows runs={runs.data.slice(0, 5)} dated />
          : <Empty title="No result yet" action={<Link className="btn" href="/review">Start a review</Link>}>A result appears here once code has checked every figure of a review.</Empty>}
      </Section>

      <Section title="New here?">
        <ul className="start-with">
          <li><FileSearch size={22} aria-hidden="true" /><div><h3><Link className="link" href="/sample-audit">See a finished review</Link></h3><p>One real result with its quotes, its rules and its approvals. Nothing to set up.</p></div></li>
          <li><Compass size={22} aria-hidden="true" /><div><h3><GuideButton tour="home" label="Show me around" className="link" plain /></h3><p>A short tour of this desk, one thing at a time.</p></div></li>
        </ul>
      </Section>
    </Page>
  );
}

/** One line for each client: what is late, what is close, what is missing. */
export function Firms({ list }: { list: ClientSummary[] }) {
  return (
    <div className="firms sheet">
      <div className="firms-h" aria-hidden="true"><span>Client</span><span>Overdue</span><span>Due soon</span><span>Documents missing</span><span /></div>
      <ul>
        {list.map((c) => {
          const h = c.headline;
          return (
            <li key={c.id}>
              <Link href={`/clients/view?id=${encodeURIComponent(c.id)}`}>
                <span className="who"><b>{c.name}</b><small>{c.gstin ? <>GSTIN <span className="code">{c.gstin}</span></> : "No GSTIN yet"}</small></span>
                <Cell k="Overdue" v={h?.overdue_amount ? short(h.overdue_amount) : null} n={h?.overdue_count ? plural(h.overdue_count, "bill") : ""} tone="bad" />
                <Cell k="Due soon" v={h?.due_soon_amount ? short(h.due_soon_amount) : null} n={h?.due_soon_count ? plural(h.due_soon_count, "bill") : ""} />
                <Cell k="Documents missing" v={h?.needs_evidence ? String(h.needs_evidence) : null} n="" />
                <ChevronRight className="go" size={18} aria-hidden="true" />
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function Cell({ k, v, n, tone }: { k: string; v: string | null; n: string; tone?: "bad" }) {
  return <span className={`cell ${v ? tone ?? "" : "none"}`}><i className="k">{k}</i>{v ? <b className="num">{v}</b> : <span className="dim">None</span>}{n && <small>{n}</small>}</span>;
}
