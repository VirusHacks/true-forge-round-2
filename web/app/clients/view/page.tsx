"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { day, inr } from "@/lib/api";
import { Card, Kpi, Loading, PageHeader, short } from "@/components/ui";
import { clients, type Cite, type Client, type Ingest, type Item, type Settings } from "@/lib/clients";

const SOURCE: Record<Ingest["source"], string> = { email: "Email", upload: "Upload", tally: "Tally", app: "In the app" };
const STATE: Record<Ingest["status"], [string, string]> = {
  added: ["Added", "ok"], needs_attention: ["Needs a look", "warn"], held_sender: ["Held: sender not on the list", "warn"],
  nothing_new: ["Nothing new", "quiet"], failed: ["Failed", "bad"], rejected: ["Refused", "bad"], accepted: ["Accepted", "ok"],
};
const TABLE: Record<string, string> = { "ledger.csv": "ledger rows", "grn.csv": "goods receipts",
  "vendor_master.csv": "suppliers" };
const WEEKDAYS: [string, string][] = [["mon", "Monday"], ["tue", "Tuesday"], ["wed", "Wednesday"], ["thu", "Thursday"],
  ["fri", "Friday"], ["sat", "Saturday"], ["sun", "Sunday"]];

function when(days?: number) {
  if (days == null) return "";
  if (days < 0) return `${-days} day${days === -1 ? "" : "s"} late`;
  if (days === 0) return "today";
  return `in ${days} day${days === 1 ? "" : "s"}`;
}

function DocViewer({ id, cite, close }: { id: string; cite: Cite; close: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close]);
  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-label={cite.doc_id} onClick={close}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <header><span><strong>{cite.doc_id}</strong>{cite.row ? `, row ${cite.row}` : ""}</span>
          <button className="btn sm" onClick={close} autoFocus>Close</button></header>
        <iframe src={clients.docUrl(id, cite.doc_id)} title={cite.doc_id} />
      </div>
    </div>
  );
}

function MailViewer({ id, name, close }: { id: string; name: string; close: () => void }) {
  const [mail, setMail] = useState<{ subject: string; to: string; date: string; html: string; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { clients.mail(id, name).then(setMail).catch((e) => setError((e as Error).message)); }, [id, name]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close]);
  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-label="Email" onClick={close}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <header><span><strong>{mail?.subject ?? "Email"}</strong>{mail ? ` · to ${mail.to}` : ""}</span>
          <button className="btn sm" onClick={close} autoFocus>Close</button></header>
        {error ? <p className="error">{error}</p> : mail && (
          <iframe sandbox="" srcDoc={mail.html || `<pre style="white-space:pre-wrap;font:14px system-ui">${mail.text
            .replace(/&/g, "&amp;").replace(/</g, "&lt;")}</pre>`} title="Email" />
        )}
      </div>
    </div>
  );
}

function ItemRow({ item, open, onNotMsme }: { item: Item; open: (c: Cite) => void; onNotMsme: (i: Item, why: string) => void }) {
  const money = item.unpaid ?? item.amount;
  const [asking, setAsking] = useState(false);
  const [why, setWhy] = useState("");
  return (
    <li className={`todo k-${item.kind}`}>
      <div className="todo-main">
        <b>{item.vendor}</b>
        <small>
          {item.invoice_no ? `invoice ${item.invoice_no}`
            : `${item.invoices?.length === 1 ? "invoice" : `${item.invoices?.length ?? 0} invoices:`} ${(item.invoices ?? []).slice(0, 4).join(", ")}${(item.invoices?.length ?? 0) > 4 ? "…" : ""}`}
        </small>
        <p>{item.action.replace(/\.$/, "")}{item.kind === "overdue" && item.interest ? `. Interest so far ${inr(item.interest)}` : ""}.</p>
        {(item.kind === "overdue" || item.kind === "due_soon") && (
          <small className="why">{item.provisional ? <span className="flag">Earliest date</span> : null} {item.why}</small>)}
        <span className="chips-inline">
          {item.cite.filter((c) => c.doc_id).slice(0, 4).map((c, i) => (
            <button key={i} className="cite" onClick={() => open(c)}>{c.doc_id.split("/").pop()}{c.row ? ` ${c.row}` : ""}</button>
          ))}
          {item.can_mark_not_msme && !asking && (
            <button className="btn sm" onClick={() => setAsking(true)}>They are not an MSME</button>
          )}
        </span>
        {asking && (
          <form className="confirm" onSubmit={(e) => { e.preventDefault(); if (why.trim()) onNotMsme(item, why.trim()); }}>
            <label>How do you know {item.vendor} has no Udyam registration? <small>Kept on record. Their invoices then fall outside the MSME rules.</small>
              <input autoFocus required value={why} onChange={(e) => setWhy(e.target.value)} placeholder="Confirmed by their accounts team on 14 Dec" /></label>
            <span className="btns"><button className="btn primary">Mark not MSME</button>
              <button type="button" className="btn" onClick={() => setAsking(false)}>Cancel</button></span>
          </form>
        )}
      </div>
      <div className="todo-fig">
        {money ? <b className={`fig ${item.kind === "overdue" ? "neg" : ""}`}>{inr(money)}</b> : null}
        {item.due_date && <small>due {day(item.due_date)}<br /><span className={item.kind === "overdue" ? "neg" : ""}>{when(item.days)}</span></small>}
      </div>
    </li>
  );
}

function IngestRow({ g, open, accept }: { g: Ingest; open: (c: Cite) => void; accept: (g: Ingest) => void }) {
  const [label, tone] = STATE[g.status] ?? [g.status, "quiet"];
  const rows = Object.entries(g.rows ?? {}).filter(([, r]) => r.added || r.updated);
  const docs = g.added.filter((a) => !a.duplicate);
  return (
    <li className="ingest">
      <div className="ingest-when">{day(g.at)}<small>{g.at.slice(11, 16)}</small></div>
      <div className="ingest-body">
        <p><span className="source">{SOURCE[g.source]}</span> <b>{g.subject || "(no subject)"}</b>
          {g.from ? <small> from {g.from}</small> : null} <span className={`pill ${tone}`}>{label}</span></p>
        {(docs.length > 0 || rows.length > 0) && (
          <p className="added">
            {docs.map((a) => (
              <button key={a.path} className="cite" onClick={() => open({ doc_id: a.path })} title={a.original}>
                {a.what}: {a.original.length > 34 ? `${a.original.slice(0, 32)}…` : a.original}
              </button>
            ))}
            {rows.map(([t, r]) => (
              <span key={t} className="chip">{r.added ? `+${r.added}` : ""}{r.added && r.updated ? ", " : ""}{r.updated ? `${r.updated} updated` : ""} {TABLE[t] ?? t}</span>
            ))}
          </p>
        )}
        {g.added.some((a) => a.duplicate) && <small>{g.added.filter((a) => a.duplicate).length} already on file</small>}
        {g.attention.length > 0 && <ul className="attention">{g.attention.map((a, i) => <li key={i}>{a}</li>)}</ul>}
        {(g.notes ?? []).length > 0 && <ul className="notes">{g.notes!.map((a, i) => <li key={i}>{a}</li>)}</ul>}
        {g.status === "held_sender" && (g.accepted
          ? <small>Accepted and taken in.</small>
          : <button className="btn sm" onClick={() => accept(g)}>Accept and take it in</button>)}
      </div>
    </li>
  );
}

function SettingsForm({ s, save, close }: { s: Settings; save: (c: Record<string, unknown>) => Promise<string | null>; close: () => void }) {
  const [f, setF] = useState({
    name: s.name, gstin: s.gstin, tax_rate: s.tax_rate,
    senders: s.intake.allowed_senders.join(", "), recipients: s.alerts.recipients.join(", "),
    lead_days: s.alerts.lead_days, send_hour: s.alerts.send_hour, weekly_day: s.alerts.weekly_day, paused: s.alerts.paused,
    tally: s.tally.enabled, url: s.tally.url, company: s.tally.company, every: s.tally.every_hours,
    receipt: s.tally.receipt_date_from, unmarked: s.tally.unmarked_suppliers,
  });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const list = (x: string) => x.split(/[\s,;]+/).map((v) => v.trim()).filter(Boolean);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      const err = await save({ name: f.name, gstin: f.gstin.toUpperCase(), tax_rate: f.tax_rate,
        intake: { allowed_senders: list(f.senders) },
        alerts: { recipients: list(f.recipients), lead_days: Number(f.lead_days), send_hour: Number(f.send_hour),
          weekly_day: f.weekly_day, paused: f.paused },
        tally: { enabled: f.tally, url: f.url, company: f.company, every_hours: Number(f.every),
          receipt_date_from: f.receipt, unmarked_suppliers: f.unmarked } });
      if (err) setProblem(err); else close();
    } finally { setBusy(false); }
  }
  return (
    <form className="sheet-form" onSubmit={submit}>
      <h2>Settings</h2>
      <fieldset><legend>Client</legend>
        <label>Company name<input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
        <label>GSTIN<input value={f.gstin} maxLength={15} onChange={(e) => setF({ ...f, gstin: e.target.value })} /></label>
        <label>Tax rate <small>as a fraction; 0.25168 is 22% with surcharge and cess</small>
          <input value={f.tax_rate} onChange={(e) => setF({ ...f, tax_rate: e.target.value })} /></label>
      </fieldset>
      <fieldset><legend>Documents by email</legend>
        <label>Who may send documents <small>addresses or @domain; anything else waits for you to accept it</small>
          <input value={f.senders} onChange={(e) => setF({ ...f, senders: e.target.value })} /></label>
      </fieldset>
      <fieldset><legend>Alerts and the weekly summary</legend>
        <label>Send to<input value={f.recipients} onChange={(e) => setF({ ...f, recipients: e.target.value })} /></label>
        <div className="row3">
          <label>Warn this many days before<input type="number" min={1} max={45} value={f.lead_days}
            onChange={(e) => setF({ ...f, lead_days: Number(e.target.value) })} /></label>
          <label>At this hour (IST)<input type="number" min={0} max={23} value={f.send_hour}
            onChange={(e) => setF({ ...f, send_hour: Number(e.target.value) })} /></label>
          <label>Weekly summary on<select value={f.weekly_day} onChange={(e) => setF({ ...f, weekly_day: e.target.value })}>
            {WEEKDAYS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        </div>
        <label className="check"><input type="checkbox" checked={f.paused} onChange={(e) => setF({ ...f, paused: e.target.checked })} /> Pause emails</label>
      </fieldset>
      <fieldset><legend>Tally (read only)</legend>
        <label className="check"><input type="checkbox" checked={f.tally} onChange={(e) => setF({ ...f, tally: e.target.checked })} /> Read this client&apos;s books from TallyPrime</label>
        {f.tally && <>
          <div className="row3">
            <label>Tally address<input value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} /></label>
            <label>Company name in Tally<input value={f.company} onChange={(e) => setF({ ...f, company: e.target.value })} /></label>
            <label>Read every (hours)<input type="number" min={1} max={168} value={f.every}
              onChange={(e) => setF({ ...f, every: Number(e.target.value) })} /></label>
          </div>
          <label>When did goods arrive?<select value={f.receipt} onChange={(e) => setF({ ...f, receipt: e.target.value })}>
            <option value="voucher_date">On the purchase voucher date (bills are booked when goods arrive)</option>
            <option value="none">Unknown until a goods-receipt file is sent (invoices wait on hold)</option></select></label>
          <label>Suppliers with no MSME details in Tally<select value={f.unmarked} onChange={(e) => setF({ ...f, unmarked: e.target.value })}>
            <option value="unknown">Ask for their Udyam certificate (on hold until it arrives)</option>
            <option value="not_msme">Treat them as not MSME</option></select></label>
        </>}
      </fieldset>
      {problem && <p className="error" role="alert">{problem}</p>}
      <div className="form-actions">
        <button className="btn primary" disabled={busy}>{busy ? "Saving…" : "Save"}</button>
        <button type="button" className="btn" onClick={close}>Cancel</button>
      </div>
    </form>
  );
}

// The client is named in the query (/clients/view?id=zenith-auto), so the app can be served as static files.
export default function ClientPage() {
  const [id, setId] = useState<string | null>(null);
  useEffect(() => { setId(new URLSearchParams(window.location.search).get("id")); }, []);
  if (id === null) return <main className="page"><Loading label="Opening the client file…" /></main>;
  if (!id) return <main className="page"><p className="error">No client named in the address.</p><Link href="/clients">All clients</Link></main>;
  return <Client id={id} />;
}

function Client({ id }: { id: string }) {
  const router = useRouter();
  const [c, setC] = useState<Client | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [cite, setCite] = useState<Cite | null>(null);
  const [mail, setMail] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [drag, setDrag] = useState(false);
  const [copied, setCopied] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const refresh = useCallback(() => clients.get(id).then(setC).catch((e) => setError((e as Error).message)), [id]);
  useEffect(() => { refresh(); }, [refresh]);

  async function act(label: string, fn: () => Promise<unknown>, done?: (r: unknown) => string | null) {
    setBusy(label);
    setError(null);
    setFlash(null);
    try {
      const r = await fn();
      await refresh();
      setFlash(done ? done(r) : null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const upload = (files: File[]) => files.length && act("upload", () => clients.upload(id, files), (r) => {
    const ing = (r as { ingests: Ingest[] }).ingests;
    const added = ing.reduce((n, g) => n + g.added.filter((a) => !a.duplicate).length, 0);
    const rows = ing.reduce((n, g) => n + Object.values(g.rows ?? {}).reduce((m, x) => m + x.added + x.updated, 0), 0);
    return `Took in ${files.length} file${files.length > 1 ? "s" : ""}: ${added} document${added === 1 ? "" : "s"}, ${rows} table row${rows === 1 ? "" : "s"}. Checked again.`;
  });

  if (error && !c) return <main className="page"><div className="alert bad"><span>⚠</span>{error}</div><Link href="/clients">All clients</Link></main>;
  if (!c) return <main className="page"><Loading label="Opening the client file…" hint="Checking every invoice against its due date" /></main>;
  const s = c.status;
  const h = s?.headline;
  const groups: [string, Item[], string][] = s ? [
    ["Overdue", s.items.filter((i) => i.kind === "overdue"), "Late already. Interest is building up for the supplier."],
    ["Due soon", s.items.filter((i) => i.kind === "due_soon"), `Falling due in the next ${c.settings.alerts.lead_days} days.`],
    ["Waiting for a document", s.items.filter((i) => i.kind === "needs_evidence"), "The deadline can't be worked out until this arrives."],
    ["Emails to read", s.items.filter((i) => i.kind === "review_email"), "These may move a due date; the dates above are the earliest."],
  ] : [];
  const heldMail = c.ingests.filter((g) => g.status === "held_sender" && !g.accepted).length;
  const notMsme = (i: Item, why: string) =>
    act("override", () => clients.notMsme(id, i.vendor_id, why), () => `${i.vendor} marked not MSME. Checked again.`);

  return (
    <main className="page client">
      <PageHeader
        eyebrow={<><Link href="/clients">Clients</Link><span>/</span><span>{c.settings.gstin || "no GSTIN"}</span>{s ? <><span>·</span><span>{s.tax_year.label}</span><span>·</span><span>checked {day(s.checked_at)} {s.checked_at.slice(11, 16)}</span></> : null}</>}
        title={c.settings.name}
        actions={<>
          <button className="btn" disabled={!!busy} onClick={() => act("check", () => clients.check(id), () => "Checked again.")}>{busy === "check" ? <><span className="spinner" /> Checking…</> : "↻ Check now"}</button>
          <button className="btn" onClick={() => setEditing(true)}>⚙ Settings</button>
        </>}
      />
      {s && h && (
        <div className="stack" style={{ marginBottom: 18 }}>
          <section className="card pad" style={{ fontSize: "1.2rem", fontWeight: 700, lineHeight: 1.4 }}>
            {h.overdue_amount + h.due_soon_amount > 0 ? (
              <>Pay <span>{inr(h.overdue_amount + h.due_soon_amount)}</span> to MSME suppliers
                {h.overdue_amount > 0 ? <>; <span className="neg">{inr(h.overdue_amount)}</span> of it is already late.</> : <> in the next {c.settings.alerts.lead_days} days.</>}</>
            ) : h.needs_evidence > 0 ? (
              <>Nothing is due this week. <span className="held">{h.needs_evidence} invoice{h.needs_evidence > 1 ? "s wait" : " waits"}</span> for a document.</>
            ) : s.invoices ? <>✓ Nothing is due to MSME suppliers in the next {c.settings.alerts.lead_days} days.</>
              : <>No invoices yet. Forward documents or connect Tally to begin.</>}
          </section>
          <div className="kpis">
            <Kpi label="Already late" value={short(h.overdue_amount)} tone={h.overdue_amount ? "bad" : "ok"} hint={`${h.overdue_count} invoice${h.overdue_count === 1 ? "" : "s"}`} />
            <Kpi label={`Due in ${c.settings.alerts.lead_days} days`} value={short(h.due_soon_amount)} tone="hold" hint={`${h.due_soon_count} invoice${h.due_soon_count === 1 ? "" : "s"}`} />
            <Kpi label="Interest so far" value={short(h.interest_accrued)} hint="MSMED s.16 · owed to suppliers, never deductible" />
            <Kpi label={`Not deductible if unpaid on ${day(s.tax_year.end)}`} value={short(h.at_risk_year_end)} tone="brand" hint={`tax ${inr(h.tax_at_risk)}`} />
          </div>
        </div>
      )}

      {error && <div className="alert bad" role="alert" style={{ marginBottom: 14 }}><span>⚠</span>{error}</div>}
      {flash && <div className="alert ok fade-in" role="status" style={{ marginBottom: 14 }}><span>✓</span>{flash}</div>}

      <div className="client-grid">
        <section className="stack">
          {s && s.fatal.length > 0 && <div className="alert bad"><span>⚠</span><span><b>The file can&apos;t be read:</b><ul>{s.fatal.map((p, i) => <li key={i}>{p}</li>)}</ul></span></div>}
          {groups.map(([title, items, lead]) => items.length > 0 && (
            <Card key={title} title={<>{title} <span className="chip" style={{ marginLeft: 6 }}>{items.length}</span></>} sub={lead} bodyClass="">
              <ul className="todos" style={{ marginTop: 10 }}>{items.map((i) => <ItemRow key={i.key} item={i} open={setCite} onNotMsme={notMsme} />)}</ul>
            </Card>
          ))}
          {s && groups.every(([, items]) => items.length === 0) && s.invoices > 0 && (
            <div className="card pad"><span className="badge b-ok">✓ All clear</span> <span className="muted">Nothing needs doing today. Every invoice is paid or due later.</span></div>
          )}

          {s && s.upcoming.length > 0 && <Card title="Coming up" sub="Unpaid, due later" bodyClass="">
            <div className="table-wrap" style={{ marginTop: 10 }}><table className="tbl flush">
              <thead><tr><th>Due</th><th>Supplier</th><th>Invoice</th><th className="num">Unpaid</th></tr></thead>
              <tbody>{s.upcoming.slice(0, 12).map((u) => (
                <tr key={u.key ?? u.invoice_no}><td>{day(u.due_date)}<small>{when(u.days)}</small></td><td>{u.vendor}</td>
                  <td>{u.invoice_no}{u.provisional ? <small>earliest date</small> : null}</td><td className="num fig">{inr(u.unpaid)}</td></tr>
              ))}</tbody>
            </table></div>
          </Card>}

          <Card title="Everything that came in" sub={`${c.ingests.length} deliver${c.ingests.length === 1 ? "y" : "ies"}${heldMail ? `, ${heldMail} waiting for you` : ""}`} bodyClass="">
            {c.ingests.length === 0 ? <p className="empty" style={{ padding: 18 }}>Nothing yet. Forward an email, drop files on the right, or connect Tally.</p> : (
              <ul className="ingests" style={{ marginTop: 10 }}>{c.ingests.map((g) => (
                <IngestRow key={g.id} g={g} open={setCite} accept={(x) => act("accept", () => clients.accept(id, x.id), () => "Accepted and taken in. Checked again.")} />
              ))}</ul>
            )}
          </Card>
        </section>

        <aside className="client-side">
          <div className="card side-card">
            <h3>Send documents</h3>
            {c.intake_address ? (
              <p>Forward invoices, purchase orders, Udyam certificates and supplier emails to
                <button className="address" onClick={() => { navigator.clipboard.writeText(c.intake_address!); setCopied(true); setTimeout(() => setCopied(false), 1600); }}
                  title="Copy">{c.intake_address}</button>{copied ? <small> copied</small> : null}</p>
            ) : <p className="note">No intake mailbox is set up (INTAKE_ADDRESS). Upload files here instead.</p>}
            <small>Accepted from {c.settings.intake.allowed_senders.length ? c.settings.intake.allowed_senders.join(", ") : "no one yet (every email waits for you)"}.</small>
            <div className={`drop ${drag ? "over" : ""}`}
              onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
              onDrop={(e) => { e.preventDefault(); setDrag(false); upload(Array.from(e.dataTransfer.files)); }}
              onClick={() => fileInput.current?.click()} role="button" tabIndex={0}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && fileInput.current?.click()}>
              {busy === "upload" ? <><span className="spinner" /> Taking it in…</> : <>Drop files here, or choose<br /><small>.eml emails, PDFs, CSV exports, Tally XML</small></>}
              <input ref={fileInput} type="file" multiple hidden accept=".eml,.pdf,.csv,.xml"
                onChange={(e) => { upload(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
            </div>
          </div>

          <div className="card side-card">
            <h3>Tally</h3>
            {c.settings.tally.enabled ? <>
              <p>Reading <b>{c.settings.tally.company || "the loaded company"}</b> at {c.settings.tally.url}, every {c.settings.tally.every_hours} h. Read only: nothing is written to the books.</p>
              <small>{c.settings.tally.last_sync ? `Last read ${day(c.settings.tally.last_sync)} ${c.settings.tally.last_sync.slice(11, 16)}` : "Not read yet"}</small>
              {c.settings.tally.last_error ? <p className="error">{c.settings.tally.last_error}</p> : null}
              <button className="btn" disabled={!!busy} onClick={() => act("sync", () => clients.sync(id), (r) => {
                const g = r as Ingest; return g.status === "failed" ? null : `Read Tally: ${g.subject}. Checked again.`; })}>
                {busy === "sync" ? "Reading…" : "Read Tally now"}</button>
            </> : <p className="note">Not connected. Turn it on in settings, or upload a Tally XML export.</p>}
          </div>

          <div className="card side-card">
            <h3>Emails to the client</h3>
            <p>{c.settings.alerts.recipients.length ? c.settings.alerts.recipients.join(", ") : <span className="warn">No one yet: add recipients in settings.</span>}</p>
            <small>Alerts at {c.settings.alerts.send_hour}:00 when something is new, {c.settings.alerts.lead_days} days ahead; a summary every {WEEKDAYS.find(([v]) => v === c.settings.alerts.weekly_day)?.[1]}.{c.settings.alerts.paused ? " Paused." : ""}{!c.smtp ? " No mail server is set up, so emails are kept below." : ""}</small>
            <div className="btns">
              <button className="btn" disabled={!!busy || !c.settings.alerts.recipients.length} onClick={() => act("weekly", () => clients.notify(id, "weekly"), () => "Weekly summary sent.")}>{busy === "weekly" ? "Sending…" : "Send this week's summary"}</button>
              <button className="btn" disabled={!!busy || !c.settings.alerts.recipients.length} onClick={() => act("alerts", () => clients.notify(id, "alerts"), (r) => (r as { sent: { skipped?: string }[] }).sent[0]?.skipped ?? "Alert sent.")}>Send new alerts</button>
            </div>
            {c.outbox.length > 0 && <ul className="outbox">{c.outbox.slice(0, 8).map((m) => (
              <li key={m.name}><button className="linkish" onClick={() => setMail(m.name)}>{m.subject.replace(`${c.settings.name}: `, "")}</button>
                <small>{day(m.at)} {m.at.slice(11, 16)} · {m.kind === "weekly" ? "weekly" : "alert"} · {m.sent ? "sent" : "kept"}</small></li>
            ))}</ul>}
          </div>

          {s && s.deadlines.length > 0 && (
            <div className="card side-card">
              <h3>Dates ahead</h3>
              <ul className="dates">{s.deadlines.slice(0, 4).map((d) => (
                <li key={d.name}><b>{day(d.date)}</b><span>{d.name}</span></li>
              ))}</ul>
            </div>
          )}

          <div className="card side-card">
            <h3>Year-end review</h3>
            <p>Freeze a copy of everything on file for a tax year and review it in TrueForge: the agent settles the flagged evidence and you approve the payment batch and the filing.</p>
            {c.review_years.length ? c.review_years.map((y) => (
              <button key={y.end} className="btn primary" disabled={!!busy} onClick={() => act("review", async () => {
                await clients.review(id, y.end);
                router.push("/review");
              })}>Review {y.label} <small>({y.invoices} invoices)</small></button>
            )) : <small>{s ? `Opens once ${s.tax_year.label} ends on ${day(s.tax_year.end)}.` : ""}</small>}
            {c.reviews.length > 0 && <small>{c.reviews.length} earlier snapshot{c.reviews.length > 1 ? "s" : ""}.</small>}
          </div>

          <div className="card side-card">
            <p>{s ? `${s.suppliers} suppliers · ${s.invoices} invoices · ${s.documents} documents and emails on file.` : ""}</p>

          </div>
        </aside>
      </div>

      {editing && (
        <div className="overlay" role="dialog" aria-modal="true" aria-label="Settings" onClick={() => setEditing(false)}>
          <div className="modal auto" style={{ width: "min(760px, 94vw)" }} onClick={(e) => e.stopPropagation()}>
            <SettingsForm s={c.settings} close={() => setEditing(false)}
              save={async (changes) => {
                try { setC(await clients.save(id, changes)); setFlash("Settings saved. Checked again."); return null; }
                catch (e) { return (e as Error).message; }
              }} />
          </div>
        </div>
      )}
      {cite && <DocViewer id={id} cite={cite} close={() => setCite(null)} />}
      {mail && <MailViewer id={id} name={mail} close={() => setMail(null)} />}
    </main>
  );
}
