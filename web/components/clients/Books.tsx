"use client";

// How the client's papers arrive: files you upload, emails they forward, and their Tally books. Then what came in.
import { Check, CircleAlert, CircleCheck, CircleDashed, Copy, Database, Mail, PauseCircle, RefreshCw, Upload } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { SourceIcon, useSource } from "@/components/Evidence";
import { Note, plural, Section, Seg } from "@/components/ui";
import { day } from "@/lib/api";
import { clients, type Client, type Ingest } from "@/lib/clients";
import { stamp } from "./parts";

const SOURCE: Record<Ingest["source"], string> = { email: "Email", upload: "Upload", tally: "Tally", app: "Added in the app" };
const STATE: Record<Ingest["status"], { word: string; tone: string; icon: typeof Check }> = {
  added: { word: "Taken in", tone: "ok", icon: CircleCheck },
  accepted: { word: "Accepted", tone: "ok", icon: CircleCheck },
  needs_attention: { word: "Needs a look", tone: "hold", icon: CircleAlert },
  held_sender: { word: "Held: sender not on the list", tone: "hold", icon: PauseCircle },
  nothing_new: { word: "Nothing new", tone: "none", icon: CircleDashed },
  failed: { word: "Failed", tone: "bad", icon: CircleAlert },
  rejected: { word: "Refused", tone: "bad", icon: CircleAlert },
};
const TABLE: Record<string, string> = { "ledger.csv": "ledger rows", "grn.csv": "goods receipts", "vendor_master.csv": "suppliers" };
const needsYou = (g: Ingest) => (g.status === "held_sender" && !g.accepted) || g.status === "needs_attention" || g.status === "failed";
const kb = (n: number) => (n < 1024 ? `${n} bytes` : n < 1048576 ? `${Math.round(n / 1024)} KB` : `${(n / 1048576).toFixed(1)} MB`);

export default function Books({ c, refresh, onExtractTally }: { c: Client; refresh: () => Promise<void>; onExtractTally?: () => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [got, setGot] = useState<{ tone: "ok" | "bad" | "hold"; title: string; text: string } | null>(null);
  const [drag, setDrag] = useState(false);
  const [show, setShow] = useState<"all" | "you">("all");
  const [many, setMany] = useState(false);
  const pick = useRef<HTMLInputElement>(null);
  const t = c.settings.tally, heldMail = c.ingests.filter(needsYou);
  const list = show === "you" ? heldMail : c.ingests, shown = many ? list : list.slice(0, 8);

  async function run<T>(key: string, fn: () => Promise<T>, ok: (r: T) => { tone?: "ok" | "hold"; title: string; text: string }, what: string) {
    setBusy(key); setGot(null);
    try {
      const r = await fn();
      await refresh();
      window.dispatchEvent(new Event("cd:notifications-refresh"));
      const m = ok(r);
      setGot({ tone: m.tone ?? "ok", title: m.title, text: m.text });
      toast.success(m.title, { description: m.text });
    } catch (e) {
      const msg = (e as Error).message;
      setGot({ tone: "bad", title: what, text: `${msg} Nothing was taken in.` });
      toast.error(what, { description: msg });
    } finally { setBusy(null); }
  }

  const upload = (files: File[]) => files.length > 0 && run("upload", () => clients.upload(c.id, files), (r) => {
    const docs = r.ingests.reduce((n, g) => n + g.added.filter((a) => !a.duplicate).length, 0);
    const same = r.ingests.reduce((n, g) => n + g.added.filter((a) => a.duplicate).length, 0);
    const rows = r.ingests.reduce((n, g) => n + Object.values(g.rows ?? {}).reduce((m, x) => m + x.added + x.updated, 0), 0);
    const look = r.ingests.flatMap((g) => g.attention);
    return { tone: look.length ? "hold" : "ok", title: `Took in ${plural(files.length, "file")}`,
      text: `${plural(docs, "new document")}, ${plural(rows, "new or changed row")}${same ? `, ${same} already on file` : ""}. Due dates were checked again.${look.length ? ` ${plural(look.length, "thing")} needs a look below.` : ""}` };
  }, "The files were not taken in");

  const copy = async () => {
    try { await navigator.clipboard.writeText(c.intake_address!); toast.success("Address copied", { description: c.intake_address! }); }
    catch { toast.error("The browser did not allow copying", { description: "Select the address and copy it yourself." }); }
  };

  return (
    <>
      <Section title="Add monthly files" note="Each file is read, added to the client's books, and every due date is worked out again.">
        <div className="stack">
          <button type="button" className={`cl-drop ${drag ? "over" : ""}`} disabled={busy === "upload"}
            onClick={() => pick.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); upload(Array.from(e.dataTransfer.files)); }}>
            {busy === "upload" ? <><span className="spin" aria-hidden="true" /><b>Reading the files</b></>
              : <><Upload size={22} aria-hidden="true" /><b>Choose files, or drop them here</b><small>Bills and certificates as PDF or photos, ledger and goods-receipt CSV files, saved emails (.eml) and Tally XML exports</small></>}
          </button>
          <input ref={pick} type="file" multiple hidden accept=".eml,.pdf,.csv,.xml,.png,.jpg,.jpeg,.webp" onChange={(e) => { upload(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
          {got && <Note tone={got.tone} title={got.title} live action={<button type="button" className="btn sm quiet" onClick={() => setGot(null)}>Dismiss</button>}>{got.text}</Note>}
        </div>
      </Section>

      <Section title="Documents by email" note="Forwarded bills, orders, certificates and supplier emails are added on their own.">
        <dl className="cl-dl">
          <div>
            <dt>Send to</dt>
            <dd>{c.intake_address ? <span className="cl-addr"><span className="code">{c.intake_address}</span><button type="button" className="btn sm" onClick={copy}><Copy size={15} aria-hidden="true" />Copy the address</button></span>
              : <span className="muted">No intake address. Email intake is not set up on this server, so upload files above instead.</span>}</dd>
          </div>
          <div>
            <dt>Accepted from</dt>
            <dd>{c.settings.intake.allowed_senders.length ? <span className="code">{c.settings.intake.allowed_senders.join(", ")}</span> : <span className="muted">Nobody yet. Every email waits for you to accept it.</span>}
              <small>Mail from anyone else is held below until you accept it. Change the list in <Link className="link" href={`/clients/view?id=${encodeURIComponent(c.id)}&tab=settings`}>Settings</Link>.</small></dd>
          </div>
        </dl>
      </Section>

      <Section title="What arrived" note={c.ingests.length ? `${plural(c.ingests.length, "delivery", "deliveries")}, the newest first.` : undefined}
>
        {c.ingests.length === 0 ? <p className="muted">Nothing has arrived yet. Upload files above, forward an email, or link Tally in Settings.</p> : (
          <div className="stack">
            {heldMail.length > 0 && <Seg label="Show" value={show} onChange={(v) => { setShow(v); setMany(false); }} items={[{ id: "all", label: "Everything", count: c.ingests.length }, { id: "you", label: "Needs you", count: heldMail.length }]} />}
            <ol className="cl-arrived sheet">
              {shown.map((g) => <Arrived key={g.id} g={g} busy={busy === `accept-${g.id}`} onAccept={() => run(`accept-${g.id}`, () => clients.accept(c.id, g.id), () => ({ title: "Accepted and taken in", text: `The email from ${g.from ?? "this sender"} was added, and due dates were checked again.` }), "The email was not accepted")} />)}
            </ol>
            {list.length > 8 && <div><button type="button" className="btn sm" onClick={() => setMany(!many)}>{many ? "Show fewer" : `Show all ${list.length}`}</button></div>}
          </div>
        )}
      </Section>

      <Section title="Tally" help="tally_sync" note="Read only. Close Desk never writes to the books.">
        {t.enabled ? (
          <div className="stack">
            <dl className="cl-dl">
              <div><dt>Company</dt><dd>{t.company || "The company open in Tally"}</dd></div>
              <div><dt>Address</dt><dd className="code">{t.url}</dd></div>
              <div><dt>Read</dt><dd>Every {plural(t.every_hours, "hour")}</dd></div>
              <div><dt>Last read</dt><dd>{t.last_sync ? stamp(t.last_sync) : "Not read yet"}{t.last_attempt && t.last_attempt !== t.last_sync ? <small>Last tried {stamp(t.last_attempt)}</small> : null}</dd></div>
            </dl>
            {t.last_error && <Note tone="bad" title="The last sync failed">{t.last_error}</Note>}
            <div className="row">
              <button type="button" className="btn primary" disabled={!!busy} onClick={() => run("sync", () => clients.sync(c.id), (g) => g.status === "failed"
                ? { tone: "hold", title: "Tally could not be read", text: g.attention.join(" ") || "See the last error above." }
                : { title: "Synced with Tally", text: `${g.subject ?? "Books read"}. Due dates were checked again.` }, "Tally could not be read")}>
                {busy === "sync" ? <><span className="spin" aria-hidden="true" />Syncing</> : <><RefreshCw size={15} aria-hidden="true" />Sync now</>}
              </button>
              {onExtractTally && (
                <button type="button" className="btn" disabled={!!busy} onClick={onExtractTally}>
                  <Database size={15} aria-hidden="true" />Inspect or change server
                </button>
              )}
            </div>
          </div>
        ) : (
          <div className="stack">
            <p className="muted">Not linked yet. Connect to a Windows TallyPrime server or public tunnel to extract read-only, or upload a Tally XML export above.</p>
            <div className="row">
              {onExtractTally && (
                <button type="button" className="btn primary" onClick={onExtractTally}>
                  <Database size={15} aria-hidden="true" />Extract from Tally
                </button>
              )}
              <Link className="btn" href={`/clients/view?id=${encodeURIComponent(c.id)}&tab=settings`}>Configure in Settings</Link>
            </div>
          </div>
        )}
      </Section>

      <Section title="Documents on file" note={c.documents.length ? `${plural(c.documents.length, "document")} and emails kept for this client.` : undefined}>
        {c.documents.length === 0 ? <p className="muted">No documents yet.</p> : <Docs c={c} />}
      </Section>
    </>
  );
}

function Arrived({ g, busy, onAccept }: { g: Ingest; busy: boolean; onAccept: () => void }) {
  const open = useSource();
  const s = STATE[g.status] ?? { word: g.status, tone: "none", icon: CircleDashed };
  const rows = Object.entries(g.rows ?? {}).filter(([, r]) => r.added || r.updated);
  const docs = g.added.filter((a) => !a.duplicate), same = g.added.length - docs.length;
  return (
    <li>
      <div className="when"><b>{day(g.at)}</b><small>{SOURCE[g.source]}</small></div>
      <div className="body">
        <p className="subj"><b>{g.subject || "No subject"}</b>{g.from && <small>from {g.from}</small>}</p>
        <span className={`cl-st ${s.tone}`}><s.icon size={15} aria-hidden="true" />{g.status === "held_sender" && g.accepted ? "Accepted" : s.word}</span>
        {(docs.length > 0 || rows.length > 0) && (
          <div className="got">
            {docs.map((a) => <button key={a.path} type="button" className="cite" onClick={() => open({ doc_id: a.path })} title={a.what}><SourceIcon id={a.path} size={13} /><span>{a.original}</span></button>)}
            {rows.map(([t, r]) => <span key={t} className="cl-rowsum">{[r.added ? `${r.added} new` : "", r.updated ? `${r.updated} changed` : ""].filter(Boolean).join(", ")} {TABLE[t] ?? t}</span>)}
          </div>
        )}
        {same > 0 && <small className="dim">{plural(same, "file")} already on file, not added again.</small>}
        {g.attention.length > 0 && <ul className="cl-list look">{g.attention.map((a, i) => <li key={i}>{a}</li>)}</ul>}
        {(g.notes ?? []).length > 0 && <ul className="cl-list dim">{g.notes!.map((a, i) => <li key={i}>{a}</li>)}</ul>}
        {g.status === "held_sender" && !g.accepted && (
          <div><button type="button" className="btn sm" disabled={busy} onClick={onAccept}>{busy ? <><span className="spin" aria-hidden="true" />Accepting</> : <><Mail size={15} aria-hidden="true" />Accept and take it in</>}</button></div>
        )}
      </div>
    </li>
  );
}

function Docs({ c }: { c: Client }) {
  const open = useSource();
  const [all, setAll] = useState(false);
  const when = new Map(c.ingests.map((g) => [g.id, g.at]));
  const list = [...c.documents].sort((a, b) => a.original.localeCompare(b.original)), shown = all ? list : list.slice(0, 10);
  return (
    <div className="tbl-wrap">
      <table className="tbl">
        <thead><tr><th>Document</th><th>Kind</th><th>Arrived</th><th className="r">Size</th></tr></thead>
        <tbody>
          {shown.map((d) => (
            <tr key={d.path}>
              <td><button type="button" className="link cl-doc" onClick={() => open({ doc_id: d.path })}><SourceIcon id={d.path} size={14} />{d.original}</button></td>
              <td>{d.kind === "email" ? "Email" : "PDF"}</td>
              <td className="nowrap">{d.ingest && when.get(d.ingest) ? day(when.get(d.ingest)) : "–"}</td>
              <td className="r">{kb(d.bytes)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {list.length > 10 && <div className="cl-more"><button type="button" className="btn sm" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${list.length}`}</button></div>}
    </div>
  );
}
