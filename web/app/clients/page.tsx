"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { day, inr } from "@/lib/api";
import { clients, type ClientSummary } from "@/lib/clients";

const list = (s: string) => s.split(/[\s,;]+/).map((x) => x.trim()).filter(Boolean);

export default function Clients() {
  const router = useRouter();
  const [rows, setRows] = useState<ClientSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ name: "", gstin: "", senders: "", recipients: "" });

  useEffect(() => { clients.list().then(setRows).catch((e) => setError((e as Error).message)); }, []);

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

  return (
    <main className="page">
      <h1>Clients</h1>
      <p className="lead">
        Each client keeps one file that grows all year: documents they forward by email, files you upload, and their
        Tally books. It is checked every day; their accounts team hears about a deadline before it passes.
      </p>

      {error && <p className="error" role="alert">{error}</p>}

      {rows && rows.length > 0 && (
        <table className="grid clients-table">
          <thead>
            <tr><th>Client</th><th className="num">Overdue</th><th className="num">Due soon</th>
              <th className="num">Waiting for a document</th><th>Last delivery</th><th>Checked</th></tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.id}>
                <td><Link href={`/clients/view?id=${encodeURIComponent(c.id)}`}><b>{c.name}</b></Link>
                  <small>{c.gstin || "no GSTIN"}{c.tally ? " · Tally connected" : ""}</small></td>
                <td className={`num fig ${c.headline?.overdue_amount ? "neg" : ""}`}>{inr(c.headline?.overdue_amount ?? 0)}</td>
                <td className="num fig">{inr(c.headline?.due_soon_amount ?? 0)}</td>
                <td className={`num fig ${c.headline?.needs_evidence ? "held" : ""}`}>{c.headline?.needs_evidence ?? 0}</td>
                <td>{c.last_ingest ? day(c.last_ingest) : "nothing yet"}</td>
                <td>{c.checked_at ? `${day(c.checked_at)} ${c.checked_at.slice(11, 16)}` : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {rows && rows.length === 0 && !adding && (
        <p className="note">No clients yet. Add the first one: it takes a name and, if you have it, a GSTIN.</p>
      )}

      {!adding ? (
        <button className="primary big" onClick={() => setAdding(true)}>Add a client</button>
      ) : (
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
            <button className="primary" disabled={busy}>{busy ? "Adding…" : "Add client"}</button>
            <button type="button" className="secondary" onClick={() => setAdding(false)}>Cancel</button>
          </div>
        </form>
      )}
    </main>
  );
}
