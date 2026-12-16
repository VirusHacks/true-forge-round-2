"use client";

// One client's file, kept all year: where it stands, what to do next, how papers arrive, what to file, and its settings.
import { Database, RefreshCw, ScanLine } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Confirm } from "@/components/Dialog";
import { Sources } from "@/components/Evidence";
import { GuideButton } from "@/components/Guide";
import { Failed, Fig, Head, Loading, Page, plural, Section, Tabs } from "@/components/ui";
import { dayShort, inr } from "@/lib/api";
import { clients, type Client, type MonthlySummary } from "@/lib/clients";
import AddBill from "./AddBill";
import Attention from "./Attention";
import Books from "./Books";
import Filing from "./Filing";
import { got, stamp, type Got } from "./parts";
import Settings from "./Settings";
import TallyExtract from "./TallyExtract";

type Tab = "attention" | "books" | "filing" | "settings";
const TABS: Tab[] = ["attention", "books", "filing", "settings"];

export default function ClientView() {
  const id = useSearchParams().get("id");
  if (!id) return (
    <Page>
      <Head back={{ href: "/clients", label: "Clients" }} title="No client is chosen"><p>The address does not say which client to open. Choose one from the list.</p></Head>
      <Section title="Next"><Link className="btn" href="/clients">See all clients</Link></Section>
    </Page>
  );
  return <Workspace key={id} id={id} />;
}

function Workspace({ id }: { id: string }) {
  const params = useSearchParams(), router = useRouter();
  const tab = (TABS.find((t) => t === params.get("tab")) ?? "attention") as Tab;
  const month = /^\d{4}-\d\d$/.test(params.get("month") ?? "") ? params.get("month") : null;
  const [c, setC] = useState<Got<Client> | null>(null);
  const [mo, setMo] = useState<Got<MonthlySummary> | null>(null);
  const [checking, setChecking] = useState(false);
  const [adding, setAdding] = useState(false);
  const [extractingTally, setExtractingTally] = useState(false);
  const [leave, setLeave] = useState<(() => void) | null>(null);
  const dirty = useRef(false);
  const onDirty = useCallback((d: boolean) => { dirty.current = d; }, []);

  const loadClient = useCallback(() => { setC(null); got(clients.get(id)).then(setC); }, [id]);
  const loadMonthly = useCallback(() => { setMo(null); got(clients.monthly(id)).then(setMo); }, [id]);
  useEffect(() => { loadClient(); loadMonthly(); }, [loadClient, loadMonthly]);
  /** After a change: read both again from the server, keeping what is shown until the new answer arrives. */
  const refresh = useCallback(async () => {
    const [a, b] = await Promise.all([got(clients.get(id)), got(clients.monthly(id))]);
    if (a.data) setC(a); else if (a.error) toast.error("The client could not be read again", { description: a.error });
    setMo(b);
  }, [id]);

  const put = (changes: Record<string, string | null>, push = false) => {
    const u = new URLSearchParams(window.location.search);
    for (const [k, v] of Object.entries(changes)) if (v) u.set(k, v); else u.delete(k);
    window.history[push ? "pushState" : "replaceState"](null, "", `${window.location.pathname}?${u.toString()}`);
  };
  const guard = (go: () => void) => (dirty.current ? setLeave(() => go) : go());
  const setTab = (t: Tab) => guard(() => put({ tab: t === "attention" ? null : t }, true));
  const setMonth = (m: string | null) => put({ month: m, tab: null });

  useEffect(() => {                                          // a link away from unsaved settings asks first
    const click = (e: MouseEvent) => {
      const a = (e.target as HTMLElement).closest?.("a[href]") as HTMLAnchorElement | null;
      if (!dirty.current || !a || a.target === "_blank" || e.defaultPrevented || e.metaKey || e.ctrlKey) return;
      const to = new URL(a.href, window.location.href);
      if (to.origin !== window.location.origin || a.closest("dialog")) return;
      e.preventDefault(); e.stopPropagation();
      setLeave(() => () => { dirty.current = false; router.push(to.pathname + to.search); });
    };
    document.addEventListener("click", click, true);
    return () => document.removeEventListener("click", click, true);
  }, [router]);

  async function check() {
    setChecking(true);
    try {
      const s = await clients.check(id);
      await refresh();
      window.dispatchEvent(new Event("cd:notifications-refresh"));
      toast.success("Checked again", { description: `${plural(s.invoices, "bill")} against ${plural(s.suppliers, "supplier")}, as of ${stamp(s.checked_at)}.` });
    } catch (e) { toast.error("The check did not run", { description: (e as Error).message }); }
    finally { setChecking(false); }
  }

  if (!c) return <Page><Loading label="Opening the client's file" hint="Every bill is checked against its due date." mid /></Page>;
  if (c.error || !c.data) return (
    <Page>
      <Head back={{ href: "/clients", label: "Clients" }} title="This client's file did not open"><p>Nothing was changed. Try again, or go back to the list.</p></Head>
      <Section title="What happened"><Failed what="The client" error={c.error ?? "No answer"} retry={loadClient} /></Section>
    </Page>
  );

  const cl = c.data, s = cl.status, h = s?.headline, lead = cl.settings.alerts.lead_days, end = s?.tax_year.end;
  const behind = s && s.as_of < cl.today;
  const heldMail = cl.ingests.filter((g) => g.status === "held_sender" && !g.accepted).length;
  const words = !s || !h ? "This client has not been checked yet."
    : h.overdue_amount + h.due_soon_amount > 0 ? `${inr(h.overdue_amount + h.due_soon_amount)} is owed to small suppliers within ${plural(lead, "day")}. ${h.overdue_amount ? `${inr(h.overdue_amount)} of it is already late.` : "None of it is late yet."}`
    : h.needs_evidence ? `Nothing falls due within ${plural(lead, "day")}. ${plural(h.needs_evidence, "bill")} ${h.needs_evidence === 1 ? "waits" : "wait"} for a document.`
    : s.invoices ? `Nothing is owed to small suppliers within ${plural(lead, "day")}, and no document is missing.`
    : "No bills yet. Add a bill, upload monthly files or link Tally to start.";

  return (
    <Sources url={(p) => clients.docUrl(id, p)}>
      <Page className="cl cl-view">
        <Head back={{ href: "/clients", label: "Clients" }} title={cl.settings.name}
          actions={
            <span className="cl-acts" data-tour="client-quick-actions">
              <GuideButton tour="client" label="Show me around" />
              <button type="button" className="btn" disabled={checking} onClick={check}>{checking ? <><span className="spin" aria-hidden="true" />Checking</> : <><RefreshCw size={15} aria-hidden="true" />Check now</>}</button>
              <button type="button" className="btn" onClick={() => setExtractingTally(true)}><Database size={15} aria-hidden="true" />Extract from Tally</button>
              <button type="button" className="btn primary" onClick={() => setAdding(true)}><ScanLine size={16} aria-hidden="true" />Add a bill</button>
            </span>
          }>
          <p className="cl-facts">
            <span>{cl.settings.gstin ? <>GSTIN <span className="code">{cl.settings.gstin}</span></> : "No GSTIN yet"}</span>
            {s && <span>Tax year to {dayShort(s.tax_year.end)} {s.tax_year.end.slice(0, 4)}</span>}
            <span>{s ? `Last checked ${stamp(s.checked_at)}` : "Not checked yet"}</span>
          </p>
        </Head>

        <Section title="Where it stands" tour="client-headline" className="cl-stand"
          note={s ? <>As the books stood on {dayShort(s.as_of)}.{behind ? " Check now to bring the figures up to today." : ""}</> : "Check now to work out every due date."}>
          <p className="cl-words">{words}</p>
          {h && s.invoices > 0 && (
            <div className="figs cl-figs">
              <Fig label="Overdue" help="overdue_client" value={inr(h.overdue_amount)} tone={h.overdue_amount ? "bad" : undefined} note={h.overdue_count ? `${plural(h.overdue_count, "bill")} past the legal due date` : "No bill is past its due date"} />
              <Fig label="Due soon" help="due_soon_client" value={inr(h.due_soon_amount)} note={h.due_soon_count ? `${plural(h.due_soon_count, "bill")} due within ${plural(lead, "day")}` : `Nothing due within ${plural(lead, "day")}`} />
              <Fig label="Interest so far" help="s16_interest" value={inr(h.interest_accrued)} note="Grows every day a late bill stays unpaid. It can never be deducted." />
              <Fig label={`Tax at risk on ${dayShort(end)}`} help="year_end_risk" value={inr(h.tax_at_risk)} note={h.at_risk_year_end ? `Extra tax if ${inr(h.at_risk_year_end)} is still unpaid when the year closes` : "No unpaid bill puts tax at risk"} />
              <Fig label="Documents missing" help="held" value={String(h.needs_evidence)} note={h.needs_evidence ? `${h.needs_evidence === 1 ? "Bill waits" : "Bills wait"} until it arrives` : "Every bill can be decided"} />
            </div>
          )}
        </Section>

        <div className="cl-tabs" data-tour="client-tabs">
          <Tabs label="Parts of the client's file" value={tab} onChange={setTab} panel="cl-panel"
            tabs={[
              { id: "attention", label: "Needs attention", count: s ? s.items.length : null },
              { id: "books", label: "Books and intake", count: heldMail || null },
              { id: "filing", label: "Filing readiness" },
              { id: "settings", label: "Settings" },
            ]} />
        </div>

        <div id="cl-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="cl-panel" key={tab}>
          {tab === "attention" && <Attention c={cl} mo={mo} month={month} setMonth={setMonth} retryMonthly={loadMonthly} refresh={refresh} />}
          {tab === "books" && <Books c={cl} refresh={refresh} onExtractTally={() => setExtractingTally(true)} />}
          {tab === "filing" && <Filing c={cl} mo={mo} retryMonthly={loadMonthly} />}
          {tab === "settings" && <Settings c={cl} onDirty={onDirty} onSaved={async (next) => { setC({ data: next }); await refresh(); }} />}
        </div>

        <AddBill open={adding} onClose={() => setAdding(false)} id={id} today={cl.today} vendors={mo?.data?.vendors ?? null} onSaved={refresh} />
        <TallyExtract open={extractingTally} onClose={() => setExtractingTally(false)} c={cl} onExtracted={refresh} />
        <Confirm open={!!leave} onClose={() => setLeave(null)} title="Leave without saving?" action="Leave without saving" danger
          onConfirm={() => { const go = leave; dirty.current = false; setLeave(null); go?.(); }}>
          The changes to this client&apos;s settings have not been saved. Leaving now throws them away.
        </Confirm>
      </Page>
    </Sources>
  );
}
