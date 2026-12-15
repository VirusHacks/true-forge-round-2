"use client";

// Every client's year-round file at a glance: who owes what, what is late, what is waiting for a document.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Kpi, Loading, PageHeader, short } from "@/components/ui";
import { day } from "@/lib/api";
import { clients, type ClientSummary } from "@/lib/clients";

const list = (s: string) => s.split(/[\s,;]+/).map((x) => x.trim()).filter(Boolean);

export default function Clients() {
  const router = useRouter();
  const [rows, setRows] = useState<ClientSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState(false);
  const [q, setQ] = useState("");
  const [form, setForm] = useState({ name: "", gstin: "", senders: "", recipients: "" });

  useEffect(() => { clients.list().then(setRows).catch((e) => { setError((e as Error).message); setRows([]); }); }, []);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const c = await clients.create({ name: form.name, gstin: form.gstin.toUpperCase(),
        allowed_senders: list(form.senders), recipients: list(form.recipients) });
      router.push(`/clients/view?id=${encodeURIComponent(c.id)}`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  const all = rows ?? [];
  const tot = (k: "overdue_amount" | "due_soon_amount" | "needs_evidence" | "interest_accrued") => all.reduce((a, c) => a + (c.headline?.[k] ?? 0), 0);
  const shown = all.filter((c) => !q || `${c.name} ${c.gstin}`.toLowerCase().includes(q.toLowerCase()))
    .sort((a, b) => (b.headline?.overdue_amount ?? 0) - (a.headline?.overdue_amount ?? 0) || (b.headline?.due_soon_amount ?? 0) - (a.headline?.due_soon_amount ?? 0));

  return (
    <main className="page">
      <PageHeader eyebrow="All year" title="Clients"
        sub="Each client keeps one file that grows all year: documents forwarded by email, files you upload, and their Tally books. It is checked every day, and their accounts team hears about a due date before it passes."
        actions={<button className="btn primary" onClick={() => setAdding(true)}>+ Add a client</button>} />

      {error && <div className="alert bad" role="alert" style={{ marginBottom: 14 }}><span>⚠</span>{error}</div>}

      {!rows ? <Loading label="Loading clients…" /> : (
        <div className="stack">
          {all.length > 0 && (
            <div className="kpis">
              <Kpi label="Overdue to MSME suppliers" value={short(tot("overdue_amount"))} tone={tot("overdue_amount") ? "bad" : "ok"} hint={`across ${all.length} client${all.length === 1 ? "" : "s"}`} glossary="overdue_client" />
              <Kpi label="Due in the next days" value={short(tot("due_soon_amount"))} tone="hold" glossary="due_soon_client" />
              <Kpi label="s.16 interest so far" value={short(tot("interest_accrued"))} hint="owed to suppliers, never deductible" glossary="s16_interest" />
              <Kpi label="Waiting for a document" value={tot("needs_evidence")} tone="brand" hint="invoices" glossary="held" />
            </div>
          )}

          {all.length > 0 ? (
            <section className="card">
              <div className="card-b" style={{ paddingBottom: 0 }}>
                <input className="input" style={{ maxWidth: 320 }} placeholder="Search clients" value={q} onChange={(e) => setQ(e.target.value)} />
              </div>
              <div className="table-wrap" style={{ marginTop: 12 }}>
                <table className="tbl flush">
                  <thead>
                    <tr><th>Client</th><th className="num">Overdue</th><th className="num">Due soon</th>
                      <th className="num">Waiting for a document</th><th>Last delivery</th><th>Checked</th><th /></tr>
                  </thead>
                  <tbody>
                    {shown.map((c) => (
                      <tr key={c.id} className="click" onClick={() => router.push(`/clients/view?id=${encodeURIComponent(c.id)}`)}>
                        <td><b>{c.name}</b><small>{c.gstin || "no GSTIN"}{c.tally ? " · Tally connected" : ""}</small></td>
                        <td className="num">{c.headline?.overdue_amount ? <b className="neg">{short(c.headline.overdue_amount)}</b> : "—"}</td>
                        <td className="num">{c.headline?.due_soon_amount ? short(c.headline.due_soon_amount) : "—"}</td>
                        <td className="num">{c.headline?.needs_evidence ? <span className="badge b-cap">{c.headline.needs_evidence}</span> : "—"}</td>
                        <td>{c.last_ingest ? day(c.last_ingest) : <span className="muted">nothing yet</span>}</td>
                        <td>{c.checked_at ? `${day(c.checked_at)} ${c.checked_at.slice(11, 16)}` : "—"}</td>
                        <td><Link className="btn sm" href={`/clients/view?id=${encodeURIComponent(c.id)}`} onClick={(e) => e.stopPropagation()}>Open →</Link></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ) : !adding && (
            <div className="card empty-state">
              <h3>No clients yet</h3>
              <p>Add the first one: it takes a name and, if you have it, a GSTIN.</p>
              <button className="btn primary" style={{ marginTop: 14 }} onClick={() => setAdding(true)}>+ Add a client</button>
            </div>
          )}
        </div>
      )}

      {adding && (
        <div className="overlay" role="dialog" aria-modal="true" aria-label="Add a client" onClick={() => setAdding(false)}>
          <div className="modal auto" style={{ width: "min(620px, 94vw)" }} onClick={(e) => e.stopPropagation()}>
            <form className="sheet-form" onSubmit={create}>
              <h2>Add a client</h2>
              <label>Company name<input required value={form.name} autoFocus
                onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Zenith Auto Components Pvt Ltd" /></label>
              <label>GSTIN <small>optional</small><input value={form.gstin} maxLength={15}
                onChange={(e) => setForm({ ...form, gstin: e.target.value })} placeholder="27AAACZ1234B1Z5" /></label>
              <label>Who may send documents <small>addresses or @domain, separated by commas</small>
                <input value={form.senders} onChange={(e) => setForm({ ...form, senders: e.target.value })}
                  placeholder="@zenith-auto.example, ca.partner@firm.example" /></label>
              <label>Who gets the alerts and the weekly summary
                <input value={form.recipients} onChange={(e) => setForm({ ...form, recipients: e.target.value })}
                  placeholder="accounts@zenith-auto.example, cfo@zenith-auto.example" /></label>
              <div className="form-actions">
                <button className="btn primary" disabled={busy}>{busy ? "Adding…" : "Add client"}</button>
                <button type="button" className="btn" onClick={() => setAdding(false)}>Cancel</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </main>
  );
}
