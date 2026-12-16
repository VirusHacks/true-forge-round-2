"use client";

// Everything that can be set for one client, in plain groups, and the alerts it sends.
import { CircleCheck, CircleDashed, Mail, PlugZap, Send } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Dialog } from "@/components/Dialog";
import { HelpTip } from "@/components/Guide";
import { Failed, Loading, Note, plural, Section } from "@/components/ui";
import { clients, type Client, type Sent, type Settings as S } from "@/lib/clients";
import { badEmails, badGstin, badSenders, Field, split, stamp, tie } from "./parts";

const DAYS: [string, string][] = [["mon", "Monday"], ["tue", "Tuesday"], ["wed", "Wednesday"], ["thu", "Thursday"], ["fri", "Friday"], ["sat", "Saturday"], ["sun", "Sunday"]];
const hour = (h: number) => `${h % 12 || 12}:00 ${h < 12 ? "am" : "pm"}`;
const pct = (v: string) => { const n = Number(v); return v.trim() && Number.isFinite(n) ? `${+(n * 100).toFixed(4)}%` : ""; };

const from = (s: S) => ({
  name: s.name, gstin: s.gstin, tax_rate: s.tax_rate, bank_rate: s.bank_rate,
  senders: s.intake.allowed_senders.join(", "), recipients: s.alerts.recipients.join(", "), webhook_url: s.alerts.webhook_url ?? "",
  lead_days: String(s.alerts.lead_days), send_hour: String(s.alerts.send_hour), weekly_day: s.alerts.weekly_day, paused: s.alerts.paused,
  tally: s.tally.enabled, url: s.tally.url, company: s.tally.company, every: String(s.tally.every_hours),
  receipt: s.tally.receipt_date_from, unmarked: s.tally.unmarked_suppliers,
});
type F = ReturnType<typeof from>;
const whole = (v: string, lo: number, hi: number) => /^\d+$/.test(v.trim()) && +v >= lo && +v <= hi;

function check(f: F) {
  const rate = Number(f.tax_rate), bank = Number(f.bank_rate);
  return {
    name: f.name.trim() ? "" : "The client needs a name.",
    gstin: badGstin(f.gstin),
    tax_rate: f.tax_rate.trim() && Number.isFinite(rate) && rate > 0 && rate < 1 ? "" : "Write the rate as a fraction between 0 and 1, such as 0.25168 for 25.168%.",
    bank_rate: f.bank_rate.trim() && Number.isFinite(bank) && bank > 0 && bank < 0.5 ? "" : "Write the RBI bank rate as a fraction, such as 0.0625 for 6.25%.",
    senders: badSenders(f.senders),
    recipients: badEmails(f.recipients),
    webhook_url: f.webhook_url.trim() && !/^https:\/\/[^\s/]+\.[^\s]+$/.test(f.webhook_url.trim()) ? "Paste the full https address the chat app gave you." : "",
    lead_days: whole(f.lead_days, 1, 45) ? "" : "A whole number of days from 1 to 45.",
    send_hour: whole(f.send_hour, 0, 23) ? "" : "An hour from 0 to 23.",
    url: f.tally && !/^https?:\/\/[^\s/?#]+(:\d+)?(\/[^\s?#]*)?$/.test(f.url.trim()) ? "The Tally address looks like http://192.168.1.20:9000 or https://xxxx.ngrok-free.app." : "",
    every: !f.tally || whole(f.every, 1, 168) ? "" : "A whole number of hours from 1 to 168.",
  };
}

export default function Settings({ c, onSaved, onDirty }: { c: Client; onSaved: (c: Client) => Promise<void>; onDirty: (d: boolean) => void }) {
  const base = useMemo(() => from(c.settings), [c.settings]);
  const [f, setF] = useState<F>(base);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [testingTally, setTestingTally] = useState(false);
  const [tallyNote, setTallyNote] = useState<{ tone: "ok" | "bad"; title: string; text: string } | null>(null);
  const [fail, setFail] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const dirty = JSON.stringify(f) !== JSON.stringify(base);
  const errors = check(f), show = (k: keyof typeof errors) => (tried ? errors[k] : "");
  const set = (k: keyof F) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setF({ ...f, [k]: e.target instanceof HTMLInputElement && e.target.type === "checkbox" ? e.target.checked : e.target.value });

  useEffect(() => { onDirty(dirty); }, [dirty, onDirty]);
  useEffect(() => () => onDirty(false), [onDirty]);
  useEffect(() => {
    if (!dirty) return;
    const stay = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    window.addEventListener("beforeunload", stay);
    return () => window.removeEventListener("beforeunload", stay);
  }, [dirty]);

  async function testTally() {
    if (errors.url) { setTried(true); document.getElementById("st-url")?.focus(); return; }
    setTestingTally(true);
    setTallyNote(null);
    try {
      const res = await clients.tallyProbe(c.id, { url: f.url.trim(), company: f.company.trim() || undefined });
      if (!f.company.trim() && res.company) setF((prev) => ({ ...prev, company: res.company }));
      setTallyNote({
        tone: "ok",
        title: `Connected in ${res.latency_ms} ms (read-only)`,
        text: `${res.company ? `${res.company}: ` : ""}${plural(res.counts.suppliers, "supplier")}, ${plural(res.counts.purchases, "purchase")}, ${plural(res.counts.payments, "payment")} (${res.window.start} to ${res.window.end}).`,
      });
    } catch (e) {
      setTallyNote({ tone: "bad", title: "Could not reach Tally", text: (e as Error).message });
    } finally {
      setTestingTally(false);
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setTried(true);
    const first = (Object.keys(errors) as (keyof typeof errors)[]).find((k) => errors[k]);
    if (first) { document.getElementById(`st-${first}`)?.focus(); return; }
    setBusy(true); setFail(null);
    try {
      const next = await clients.save(c.id, {
        name: f.name.trim(), gstin: f.gstin.trim().toUpperCase(), tax_rate: f.tax_rate.trim(), bank_rate: f.bank_rate.trim(),
        intake: { allowed_senders: split(f.senders) },
        alerts: { recipients: split(f.recipients), webhook_url: f.webhook_url.trim(), lead_days: Number(f.lead_days), send_hour: Number(f.send_hour), weekly_day: f.weekly_day, paused: f.paused },
        tally: { enabled: f.tally, url: f.url.trim(), company: f.company.trim(), every_hours: Number(f.every), receipt_date_from: f.receipt, unmarked_suppliers: f.unmarked },
      });
      setF(from(next.settings)); setTried(false);
      await onSaved(next);
      setSaved(new Date().toISOString());
      toast.success("Settings saved", { description: "Due dates and alerts were checked again with them." });
    } catch (err) { setFail((err as Error).message); }
    finally { setBusy(false); }
  }

  return (
    <>
      <form id="settings" onSubmit={submit} noValidate className="cl-settings">
        {fail && <div className="cl-status"><Note tone="bad" title="The settings were not saved">{`${fail}. Your changes are still here.`}</Note></div>}
        <Section title="The client" note="The name and GSTIN appear on every alert and letter.">
          <div className="cl-grid2">
            <Field id="st-name" label="Company name" error={show("name")}><input className="input" {...tie("st-name", show("name"))} value={f.name} onChange={set("name")} /></Field>
            <Field id="st-gstin" label="GSTIN" error={show("gstin")}><input className="input code" {...tie("st-gstin", show("gstin"))} maxLength={15} value={f.gstin} onChange={(e) => setF({ ...f, gstin: e.target.value.toUpperCase() })} spellCheck={false} /></Field>
            <Field id="st-tax_rate" label={<>Tax rate <HelpTip glossary="tax_effect" /></>} hint={`${pct(f.tax_rate) ? `${pct(f.tax_rate)}. ` : ""}As a fraction. 0.25168 is 22% with surcharge and cess.`} error={show("tax_rate")}>
              <input className="input num" inputMode="decimal" {...tie("st-tax_rate", show("tax_rate"), true)} value={f.tax_rate} onChange={set("tax_rate")} />
            </Field>
            <Field id="st-bank_rate" label={<>RBI bank rate <HelpTip glossary="s16_interest" /></>} hint={`${pct(f.bank_rate) ? `${pct(f.bank_rate)}. Late interest is three times this. ` : ""}As a fraction.`} error={show("bank_rate")}>
              <input className="input num" inputMode="decimal" {...tie("st-bank_rate", show("bank_rate"), true)} value={f.bank_rate} onChange={set("bank_rate")} />
            </Field>
          </div>
        </Section>

        <Section title="Documents by email" note="Mail from anyone else is held until you accept it under Books and intake.">
          <Field id="st-senders" label="Whose emails are accepted" hint="Addresses or a whole domain such as @zenith-auto.in, separated by commas." error={show("senders")}>
            <textarea className="area cl-short" {...tie("st-senders", show("senders"), true)} value={f.senders} onChange={set("senders")} spellCheck={false} />
          </Field>
        </Section>

        <Section title="Alerts" note="Who hears about a bill before it turns late, and when.">
          <div className="stack">
            <Field id="st-recipients" label="Who gets the alerts" hint="Email addresses, separated by commas." error={show("recipients")}>
              <textarea className="area cl-short" {...tie("st-recipients", show("recipients"), true)} value={f.recipients} onChange={set("recipients")} spellCheck={false} />
            </Field>
            <div className="cl-grid3">
              <Field id="st-lead_days" label="Warn this many days before a due date" error={show("lead_days")}><input className="input num" inputMode="numeric" {...tie("st-lead_days", show("lead_days"))} value={f.lead_days} onChange={set("lead_days")} /></Field>
              <Field id="st-send_hour" label="Send at this hour (India time)" hint={whole(f.send_hour, 0, 23) ? hour(+f.send_hour) : undefined} error={show("send_hour")}><input className="input num" inputMode="numeric" {...tie("st-send_hour", show("send_hour"), whole(f.send_hour, 0, 23))} value={f.send_hour} onChange={set("send_hour")} /></Field>
              <Field id="st-weekly_day" label="Weekly summary on"><select className="select" id="st-weekly_day" value={f.weekly_day} onChange={set("weekly_day")}>{DAYS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
            </div>
            <Field id="st-webhook_url" label={<>Team chat address, if you use one <HelpTip glossary="webhook" /></>} hint="An incoming webhook from Slack, Teams or a WhatsApp gateway. Urgent alerts are posted there too." error={show("webhook_url")}>
              <input className="input" {...tie("st-webhook_url", show("webhook_url"), true)} value={f.webhook_url} onChange={set("webhook_url")} placeholder="https://hooks.slack.com/services/…" spellCheck={false} />
            </Field>
            <label className="check"><input type="checkbox" checked={f.paused} onChange={set("paused")} /><span>Pause the alerts<small className="cl-sub">Nothing is sent on its own until you turn this off. You can still send by hand below.</small></span></label>
          </div>
        </Section>

        <Section title="Tally" help="tally_sync" note="Read only. Close Desk never writes to the books.">
          <div className="stack">
            <label className="check"><input type="checkbox" checked={f.tally} onChange={set("tally")} /><span>Read this client&apos;s books from TallyPrime</span></label>
            {f.tally && <>
              <div className="cl-grid3">
                <Field id="st-url" label="Tally address" error={show("url")}><input className="input code" {...tie("st-url", show("url"))} value={f.url} onChange={set("url")} spellCheck={false} /></Field>
                <Field id="st-company" label="Company name in Tally" hint="Leave empty for the company open in Tally."><input className="input" {...tie("st-company", "", true)} value={f.company} onChange={set("company")} /></Field>
                <Field id="st-every" label="Read every this many hours" error={show("every")}><input className="input num" inputMode="numeric" {...tie("st-every", show("every"))} value={f.every} onChange={set("every")} /></Field>
              </div>
              <div className="cl-grid2">
                <Field id="st-receipt" label="When did the goods arrive?">
                  <select className="select" id="st-receipt" value={f.receipt} onChange={set("receipt")}>
                    <option value="voucher_date">On the purchase voucher date</option>
                    <option value="none">Unknown until a goods-receipt file is sent</option>
                  </select>
                </Field>
                <Field id="st-unmarked" label="Suppliers with no MSME details in Tally">
                  <select className="select" id="st-unmarked" value={f.unmarked} onChange={set("unmarked")}>
                    <option value="unknown">Ask for their Udyam certificate</option>
                    <option value="not_msme">Treat them as not small suppliers</option>
                  </select>
                </Field>
              </div>
              <small className="dim">{f.receipt === "none" ? "Bills wait until a goods-receipt file says when the goods arrived." : "Use this when bills are booked in Tally on the day the goods arrive."} {f.unmarked === "unknown" ? "Their bills wait until the certificate arrives." : "Their bills fall outside the rule."}</small>
              <div className="row">
                <button type="button" className="btn sm" disabled={testingTally || busy} onClick={testTally}>
                  {testingTally ? <><span className="spin" aria-hidden="true" />Testing</> : <><PlugZap size={14} aria-hidden="true" />Test connection (read-only)</>}
                </button>
              </div>
              {tallyNote && <Note tone={tallyNote.tone} live title={tallyNote.title}>{tallyNote.text}</Note>}
            </>}
          </div>
        </Section>

        <div className="cl-savebar" role="status">
          <span className={dirty ? "dirty" : ""}>{dirty ? "Unsaved changes" : saved ? `Saved at ${stamp(saved).split(", ")[1]}` : "All changes saved"}</span>
          <button type="button" className="btn" disabled={!dirty || busy} onClick={() => { setF(base); setTried(false); setFail(null); }}>Undo changes</button>
          <button type="submit" className={`btn ${dirty ? "primary" : ""}`} disabled={!dirty || busy}>{busy ? <><span className="spin" aria-hidden="true" />Saving</> : "Save settings"}</button>
        </div>
      </form>

      <Outbox c={c} dirty={dirty} />
    </>
  );
}

function Outbox({ c, dirty }: { c: Client; dirty: boolean }) {
  const a = c.settings.alerts;
  const [busy, setBusy] = useState<string | null>(null);
  const [last, setLast] = useState<{ sent: Sent[] } | { error: string } | null>(null);
  const [mail, setMail] = useState<Sent | null>(null);
  const [box, setBox] = useState(c.outbox);
  useEffect(() => setBox(c.outbox), [c.outbox]);
  const can = a.recipients.length > 0 || !!a.webhook_url;
  const how = c.mail_provider === "resend" ? "Mail goes out through Resend." : c.mail_provider === "smtp" ? "Mail goes out through this server's mail service." : "No mail service is set up on this server, so alerts are written to the list below and not sent.";

  async function send(kind: "alerts" | "weekly") {
    setBusy(kind); setLast(null);
    try {
      const r = await clients.notify(c.id, kind);
      setLast(r);
      const fresh = await clients.get(c.id).catch(() => null);
      if (fresh) setBox(fresh.outbox);
      const out = r.sent.filter((x) => x.sent).length;
      toast.success(r.sent.length === 0 ? "Nothing new to send" : out ? `${plural(out, "email")} sent` : "Written, not sent", { description: r.sent[0]?.skipped ?? r.sent[0]?.note });
    } catch (e) { setLast({ error: (e as Error).message }); }
    finally { setBusy(null); }
  }

  return (
    <Section title="Sent alerts" note={how}>
      <div className="stack">
        <p className="muted">{a.paused ? "Alerts are paused." : `Alerts go out each day at ${hour(a.send_hour)}, ${plural(a.lead_days, "day")} before a due date. The weekly summary goes out every ${DAYS.find(([v]) => v === a.weekly_day)?.[1] ?? a.weekly_day}.`} {a.recipients.length ? `To ${a.recipients.join(", ")}.` : "Nobody gets them yet."}{a.webhook_url ? " Urgent alerts are also posted to the team chat." : ""}</p>
        <div className="row">
          <button type="button" className="btn" disabled={!can || !!busy} onClick={() => send("alerts")}>{busy === "alerts" ? <><span className="spin" aria-hidden="true" />Sending</> : <><Send size={15} aria-hidden="true" />Send new alerts now</>}</button>
          <button type="button" className="btn" disabled={!can || !!busy} onClick={() => send("weekly")}>{busy === "weekly" ? <><span className="spin" aria-hidden="true" />Sending</> : <><Mail size={15} aria-hidden="true" />Send the weekly summary</>}</button>
          {!can && <small className="dim">Add someone under Who gets the alerts, and save, to send.</small>}
          {can && dirty && <small className="dim">Uses the saved settings, not the unsaved changes above.</small>}
        </div>
        {last && ("error" in last ? <Failed what="The alerts" error={last.error} /> : (
          <Note tone={last.sent.some((x) => x.sent) ? "ok" : "hold"} live title={last.sent.length === 0 ? "Nothing new to send" : last.sent.some((x) => x.sent) ? "Sent" : "Written to the list below, not sent"}>
            <ul className="cl-list">{last.sent.length === 0 ? <li>Every open alert has already gone out.</li> : last.sent.map((x) => <li key={x.name}>{x.skipped ?? x.note}{x.webhook_note ? ` ${x.webhook_note}` : ""}</li>)}</ul>
          </Note>
        ))}
        {box.length === 0 ? <p className="muted">Nothing has been written yet.</p> : (
          <ol className="cl-sent sheet">
            {box.map((m) => (
              <li key={m.name}>
                <button type="button" onClick={() => setMail(m)}>
                  <span className="t"><b>{m.subject.replace(`${c.settings.name}: `, "")}</b><small>{m.kind === "weekly" ? "Weekly summary" : "Alert"} to {m.to || "nobody"}, {stamp(m.at)}</small></span>
                  <span className={`cl-st ${m.sent ? "ok" : "none"}`}>{m.sent ? <CircleCheck size={15} aria-hidden="true" /> : <CircleDashed size={15} aria-hidden="true" />}{m.sent ? `Sent${m.provider ? ` by ${m.provider}` : ""}` : "Not sent"}{m.webhook_sent ? ", and to chat" : ""}</span>
                </button>
              </li>
            ))}
          </ol>
        )}
      </div>
      <MailView c={c} m={mail} onClose={() => setMail(null)} />
    </Section>
  );
}

function MailView({ c, m, onClose }: { c: Client; m: Sent | null; onClose: () => void }) {
  const [got, setGot] = useState<{ name: string; data?: { subject: string; to: string; date: string; text: string; html: string }; error?: string } | null>(null);
  const load = (name: string) => { setGot({ name }); clients.mail(c.id, name).then((data) => setGot({ name, data }), (e) => setGot({ name, error: (e as Error).message })); };
  useEffect(() => { if (m) load(m.name); }, [m?.name]); // eslint-disable-line react-hooks/exhaustive-deps
  const d = got?.name === m?.name ? got?.data : undefined;
  return (
    <Dialog open={!!m} onClose={onClose} kind="viewer" flush title={m?.subject ?? "Email"} sub={m ? `To ${m.to || "nobody"}, ${stamp(m.at)}` : undefined}>
      {m && (
        <div className="cl-mail">
          <div className={`cl-mail-n ${m.sent ? "ok" : ""}`}>
            {m.sent ? <CircleCheck size={16} aria-hidden="true" /> : <CircleDashed size={16} aria-hidden="true" />}
            <span><b>{m.sent ? `Sent${m.provider ? ` by ${m.provider}` : ""}` : "This email was not sent"}</b> {m.skipped ?? m.note}{m.webhook_note ? ` ${m.webhook_note}` : ""}</span>
          </div>
          {got?.error ? <div className="cl-pad"><Failed what="This email" error={got.error} retry={() => load(m.name)} /></div>
            : !d ? <div className="cl-pad"><Loading label="Opening the email" /></div>
            : <iframe className="cl-mail-f" sandbox="" title={d.subject} srcDoc={d.html || `<pre style="white-space:pre-wrap;font:15px/1.55 system-ui;margin:24px">${d.text.replace(/&/g, "&amp;").replace(/</g, "&lt;")}</pre>`} />}
        </div>
      )}
    </Dialog>
  );
}
