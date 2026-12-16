"use client";

// Every client's year at a glance, the most urgent first: what is late, what is close, what is waiting for a document.
import { ChevronRight, Link2, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { Dialog } from "@/components/Dialog";
import { Empty, Failed, Head, Note, Page, plural, SearchBox, Section, short, Skeleton } from "@/components/ui";
import { inr } from "@/lib/api";
import { clients, type ClientSummary } from "@/lib/clients";
import { badEmails, badGstin, badSenders, Field, got, split, stamp, tie, type Got } from "./parts";

type Sort = "urgent" | "name" | "checked";
const SORTS: { id: Sort; label: string }[] = [
  { id: "urgent", label: "Most urgent first" },
  { id: "name", label: "Name, A to Z" },
  { id: "checked", label: "Checked longest ago" },
];
const h = (c: ClientSummary, k: keyof NonNullable<ClientSummary["headline"]>) => c.headline?.[k] ?? 0;
const byName = (a: ClientSummary, b: ClientSummary) => a.name.localeCompare(b.name, "en-IN");
const ORDER: Record<Sort, (a: ClientSummary, b: ClientSummary) => number> = {
  urgent: (a, b) => h(b, "overdue_amount") - h(a, "overdue_amount") || h(b, "due_soon_amount") - h(a, "due_soon_amount")
    || h(b, "needs_evidence") - h(a, "needs_evidence") || byName(a, b),
  name: byName,
  checked: (a, b) => (a.checked_at ?? "").localeCompare(b.checked_at ?? "") || byName(a, b),
};

export default function ClientList() {
  const params = useSearchParams();
  const [rows, setRows] = useState<Got<ClientSummary[]> | null>(null);
  const q = params.get("q") ?? "";
  const sort = (SORTS.find((s) => s.id === params.get("sort"))?.id ?? "urgent") as Sort;
  const adding = params.get("add") === "1";

  const load = useCallback(() => { setRows(null); got(clients.list()).then(setRows); }, []);
  useEffect(load, [load]);

  /** The address keeps the search, the order and the open dialog, so Back and reload show the same thing. */
  const put = (changes: Record<string, string | null>) => {
    const u = new URLSearchParams(window.location.search);
    for (const [k, v] of Object.entries(changes)) if (v) u.set(k, v); else u.delete(k);
    const s = u.toString();
    window.history.replaceState(null, "", `${window.location.pathname}${s ? `?${s}` : ""}`);
  };

  const all = useMemo(() => rows?.data ?? [], [rows]);
  const shown = useMemo(() => {
    const t = q.trim().toLowerCase();
    return all.filter((c) => !t || `${c.name} ${c.gstin}`.toLowerCase().includes(t)).sort(ORDER[sort]);
  }, [all, q, sort]);
  const sum = (k: keyof NonNullable<ClientSummary["headline"]>) => all.reduce((n, c) => n + h(c, k), 0);
  const late = all.filter((c) => h(c, "overdue_amount") > 0).length;

  const [title, sub] = !rows || rows.error ? ["Clients", "Each client's bills are watched all year, so a payment is made before it turns late."]
    : !all.length ? ["No client yet", "Add a client and their bills can arrive all year by upload, email or Tally. Every due date is then watched for you."]
    : sum("overdue_amount") ? [`${short(sum("overdue_amount"))} is overdue for ${plural(late, "client")}${late < all.length ? ` of ${all.length}` : ""}`, tail()]
    : sum("due_soon_amount") ? [`${short(sum("due_soon_amount"))} falls due soon`, tail()]
    : sum("needs_evidence") ? [`${plural(sum("needs_evidence"), "bill")} ${sum("needs_evidence") === 1 ? "waits" : "wait"} for a document`, tail()]
    : ["Nothing is late at any client", `${plural(all.length, "client")} checked. No bill is overdue, due soon or waiting for a document.`];
  function tail() {
    const due = sum("due_soon_amount"), docs = sum("needs_evidence"), interest = sum("interest_accrued");
    return [
      sum("overdue_amount") ? `${plural(sum("overdue_count"), "bill")} past the legal due date.` : "",
      sum("overdue_amount") && due ? `Another ${short(due)} falls due soon.` : !sum("overdue_amount") && due ? `${plural(sum("due_soon_count"), "bill")}, paid by the due date, keep their deduction and owe no interest.` : "",
      docs && (sum("overdue_amount") || due) ? `${plural(docs, "bill")} ${docs === 1 ? "waits" : "wait"} for a document.` : !sum("overdue_amount") && !due && docs ? "Each needs a certificate or order before its due date can be worked out." : "",
      interest ? `Interest so far is ${inr(interest)}, and it grows every day.` : "",
    ].filter(Boolean).join(" ");
  }

  return (
    <Page className="cl">
      <Head title={title} actions={<button type="button" className="btn primary" onClick={() => put({ add: "1" })}><Plus size={16} aria-hidden="true" />Add a client</button>}>
        <p>{sub}</p>
      </Head>

      <Section title="All clients" note={all.length ? "The most urgent first. Open a client to pay, ask for a document or add a bill." : undefined}>
        {!rows ? <Skeleton n={3} h={64} />
          : rows.error ? <Failed what="Your clients" error={rows.error} retry={load} />
          : !all.length ? (
            <Empty title="Your clients appear here">
              Add a client with its name, and its GSTIN if you have it. Then send its monthly files, forward its emails or link its Tally, and Close Desk warns its accounts team before a bill turns late.
            </Empty>
          ) : (
            <>
              <div className="cl-tools">
                <SearchBox value={q} onChange={(v) => put({ q: v || null })} label="Search by name or GSTIN" />
                <label className="cl-sort">
                  <span>Sort</span>
                  <select className="select" value={sort} onChange={(e) => put({ sort: e.target.value === "urgent" ? null : e.target.value })}>
                    {SORTS.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
                  </select>
                </label>
                <span className="cl-count" role="status">{q ? `${shown.length} of ${plural(all.length, "client")}` : plural(all.length, "client")}</span>
              </div>
              {shown.length ? <Rows list={shown} /> : (
                <Empty title={`No client matches “${q.trim()}”`} action={<button type="button" className="btn" onClick={() => put({ q: null })}>Clear the search</button>}>
                  Search looks at the client&apos;s name and GSTIN.
                </Empty>
              )}
            </>
          )}
      </Section>

      <AddClient open={adding} onClose={() => put({ add: null })} />
    </Page>
  );
}

function Rows({ list }: { list: ClientSummary[] }) {
  return (
    <div className="cl-rows sheet">
      <div className="cl-rows-h" aria-hidden="true"><span>Client</span><span>Overdue</span><span>Due soon</span><span>Documents missing</span><span>Interest so far</span><span>Last checked</span><span /></div>
      <ul>
        {list.map((c) => {
          const x = c.headline;
          return (
            <li key={c.id}>
              <Link href={`/clients/view?id=${encodeURIComponent(c.id)}`}>
                <span className="who"><b>{c.name}</b><small>{c.gstin ? <>GSTIN <span className="code">{c.gstin}</span></> : "No GSTIN yet"}</small></span>
                <Cell k="Overdue" v={x ? (x.overdue_amount ? inr(x.overdue_amount) : null) : undefined} n={x?.overdue_count ? plural(x.overdue_count, "bill") : ""} tone="bad" />
                <Cell k="Due soon" v={x ? (x.due_soon_amount ? inr(x.due_soon_amount) : null) : undefined} n={x?.due_soon_count ? plural(x.due_soon_count, "bill") : ""} />
                <Cell k="Documents missing" v={x ? (x.needs_evidence ? String(x.needs_evidence) : null) : undefined} n={x?.needs_evidence ? (x.needs_evidence === 1 ? "bill waits" : "bills wait") : ""} />
                <Cell k="Interest so far" v={x ? (x.interest_accrued ? inr(x.interest_accrued) : null) : undefined} n="" />
                <span className="cell when"><i className="k">Last checked</i>
                  {c.checked_at ? <span>{stamp(c.checked_at)}</span> : <span className="dim">Not checked yet</span>}
                  <small className={c.tally ? "cl-tally on" : "cl-tally"}>{c.tally ? <><Link2 size={13} aria-hidden="true" />Tally linked</> : "Tally not linked"}</small>
                </span>
                <ChevronRight className="go" size={18} aria-hidden="true" />
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** v: the figure, null when there is none, undefined when the client has never been checked. */
function Cell({ k, v, n, tone }: { k: string; v: string | null | undefined; n: string; tone?: "bad" }) {
  return (
    <span className={`cell ${v ? tone ?? "" : "none"}`}>
      <i className="k">{k}</i>
      {v ? <b className="num">{v}</b> : <span className="dim">{v === null ? "None" : "–"}</span>}
      {n && <small>{n}</small>}
    </span>
  );
}

const BLANK = { name: "", gstin: "", senders: "", recipients: "" };

function AddClient({ open, onClose }: { open: boolean; onClose: () => void }) {
  const router = useRouter();
  const [f, setF] = useState(BLANK);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [fail, setFail] = useState<string | null>(null);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => { if (open) { setTried(false); setFail(null); } }, [open]);

  const errors = {
    name: f.name.trim() ? "" : "Give the client's name.",
    gstin: badGstin(f.gstin),
    senders: badSenders(f.senders),
    recipients: badEmails(f.recipients),
  };
  const show = (k: keyof typeof errors) => (tried ? errors[k] : "");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setTried(true);
    const first = (Object.keys(errors) as (keyof typeof errors)[]).find((k) => errors[k]);
    if (first) { form.current?.querySelector<HTMLElement>(`#ac-${first}`)?.focus(); return; }
    setBusy(true); setFail(null);
    try {
      const c = await clients.create({ name: f.name.trim(), gstin: f.gstin.trim().toUpperCase(), allowed_senders: split(f.senders), recipients: split(f.recipients) });
      toast.success("Client added", { description: c.settings.name });
      setF(BLANK);
      router.push(`/clients/view?id=${encodeURIComponent(c.id)}`);
    } catch (err) {
      setFail((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onClose={onClose} kind="mid" width={600} title="Add a client"
      sub="Only the name is needed now. Everything else can be changed later in the client's settings. Nobody is emailed when you add a client."
      footer={<>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
        <button type="submit" form="add-client" className="btn primary" disabled={busy}>{busy ? <><span className="spin" aria-hidden="true" />Adding the client</> : "Add the client"}</button>
      </>}>
      <form id="add-client" ref={form} className="cl-form" onSubmit={submit} noValidate>
        {fail && <Note tone="bad" title="The client was not added">{`${fail} Your entries are kept, so you can correct them and try again.`}</Note>}
        <Field id="ac-name" label="Company name" error={show("name")}>
          <input className="input" {...tie("ac-name", show("name"))} autoComplete="organization" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Zenith Auto Components Pvt Ltd" />
        </Field>
        <Field id="ac-gstin" label="GSTIN, if you have it" error={show("gstin")}>
          <input className="input code" {...tie("ac-gstin", show("gstin"))} maxLength={15} value={f.gstin} onChange={(e) => setF({ ...f, gstin: e.target.value.toUpperCase() })} placeholder="27AAACZ1234B1Z5" spellCheck={false} />
        </Field>
        <Field id="ac-senders" label="Whose emails are accepted" hint="Addresses or a whole domain such as @zenith-auto.in, separated by commas. Mail from anyone else waits until you accept it." error={show("senders")}>
          <input className="input" {...tie("ac-senders", show("senders"), true)} value={f.senders} onChange={(e) => setF({ ...f, senders: e.target.value })} placeholder="@zenith-auto.in, partner@yourfirm.in" spellCheck={false} />
        </Field>
        <Field id="ac-recipients" label="Who gets the alerts" hint="They hear about a bill before it turns late, and get a summary once a week." error={show("recipients")}>
          <input className="input" {...tie("ac-recipients", show("recipients"), true)} value={f.recipients} onChange={(e) => setF({ ...f, recipients: e.target.value })} placeholder="accounts@zenith-auto.in" spellCheck={false} />
        </Field>
      </form>
    </Dialog>
  );
}
