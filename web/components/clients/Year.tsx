"use client";

// The tax year month by month: what was billed, how much of it is still unpaid, and how much is late.
import { CircleAlert, CircleCheck, CircleDashed, Clock, PauseCircle } from "lucide-react";
import { More, plural, short } from "@/components/ui";
import { day, inr } from "@/lib/api";
import type { HalfSummary, MonthBucket } from "@/lib/clients";

const MONTH = (m: MonthBucket) => new Date(`${m.month}-01T00:00:00`).toLocaleDateString("en-IN", { month: "long", year: "numeric" });
export const monthName = (key: string) => new Date(`${key}-01T00:00:00`).toLocaleDateString("en-IN", { month: "long", year: "numeric" });

function state(m: MonthBucket): { icon: React.ReactNode; word: string; tone: string } {
  if (!m.invoices) return { icon: null, word: m.is_future ? "" : "No bills", tone: "none" };
  if (m.status === "overdue") return { icon: <CircleAlert size={14} aria-hidden="true" />, word: `${m.overdue_count} late`, tone: "bad" };
  if (m.status === "due_soon") return { icon: <Clock size={14} aria-hidden="true" />, word: `${m.due_soon_count} due soon`, tone: "soon" };
  if (m.status === "held") return { icon: <PauseCircle size={14} aria-hidden="true" />, word: `${m.held_count} held`, tone: "hold" };
  return { icon: <CircleCheck size={14} aria-hidden="true" />, word: m.unpaid ? "On time" : "Paid", tone: "ok" };
}

export function Year({ months, month, onPick }: { months: MonthBucket[]; month: string | null; onPick: (m: string | null) => void }) {
  const top = Math.max(...months.map((m) => m.billed), 1);
  const billed = months.reduce((n, m) => n + m.billed, 0);
  return (
    <div className="cl-year-wrap">
      <ul className="cl-key" aria-label="What the bars show">
        <li><i className="sw paid" aria-hidden="true" />Paid</li>
        <li><i className="sw unpaid" aria-hidden="true" />Unpaid, not yet due</li>
        <li><i className="sw late" aria-hidden="true" />Unpaid and late</li>
      </ul>
      <ol className="cl-year">
        {months.map((m) => {
          const s = state(m), on = month === m.month;
          const late = Math.min(m.overdue_amount, m.unpaid), rest = Math.max(0, m.unpaid - late);
          const label = `${MONTH(m)}: ${m.invoices ? `${plural(m.invoices, "bill")}, ${inr(m.billed)} billed, ${inr(m.unpaid)} unpaid${late ? `, ${inr(late)} late` : ""}` : "no bills"}.`;
          return (
            <li key={m.month} className={`${m.is_future ? "future" : ""} ${m.is_current ? "now" : ""}`}>
              <button type="button" aria-pressed={on} disabled={!m.invoices} title={label}
                aria-label={`${label}${m.invoices ? (on ? " Showing only its bills." : " Show only its bills.") : ""}`}
                onClick={() => onPick(on ? null : m.month)}>
                <span className="v num">{m.invoices ? short(m.billed) : ""}</span>
                <span className="track" aria-hidden="true">
                  <span className="bar" style={{ "--b": m.billed / top } as React.CSSProperties}>
                    {late > 0 && <i className="late" style={{ flexGrow: late }} />}
                    {rest > 0 && <i className="unpaid" style={{ flexGrow: rest }} />}
                    {m.billed - m.unpaid > 0 && <i className="paid" style={{ flexGrow: m.billed - m.unpaid }} />}
                  </span>
                </span>
                <span className="m">{m.label}{m.is_current && <small>now</small>}</span>
                <span className={`cl-mst ${s.tone}`}>{s.icon}{s.word}</span>
              </button>
            </li>
          );
        })}
      </ol>
      <More label="See the figures">
        <div className="tbl-wrap cl-flat">
          <table className="tbl">
            <thead><tr><th>Month</th><th className="r">Bills</th><th className="r">Billed</th><th className="r">Unpaid</th><th className="r">Late</th></tr></thead>
            <tbody>{months.filter((m) => m.invoices).map((m) => (
              <tr key={m.month}><td>{MONTH(m)}</td><td className="r">{m.invoices}</td><td className="r">{inr(m.billed)}</td><td className="r">{inr(m.unpaid)}</td><td className="r">{m.overdue_amount ? inr(m.overdue_amount) : "None"}</td></tr>
            ))}</tbody>
            <tfoot><tr><td>The year so far</td><td className="r">{months.reduce((n, m) => n + m.invoices, 0)}</td><td className="r">{inr(billed)}</td><td className="r">{inr(months.reduce((n, m) => n + m.unpaid, 0))}</td><td className="r">{inr(months.reduce((n, m) => n + m.overdue_amount, 0))}</td></tr></tfoot>
          </table>
        </div>
      </More>
    </div>
  );
}

const PERIOD = (h: HalfSummary) => h.period.replace(/\s*[–-]\s*/, " to ").replace(/^Apr\b/, "April").replace(/\bSep\b/, "September").replace(/^Oct\b/, "October").replace(/\bMar\b/, "March");
export const halfName = (h: HalfSummary) => PERIOD(h);
export const dueIn = (days: number) => days < 0 ? `${plural(-days, "day")} ago` : days === 0 ? "today" : `in ${plural(days, "day")}`;

export function halfState(h: HalfSummary): { icon: React.ReactNode; word: string; tone: string; text: string } {
  if (h.state === "action_needed") return { icon: <CircleAlert size={16} aria-hidden="true" />, word: "Action needed", tone: "bad",
    text: `${plural(h.overdue_count, "bill")} unpaid past the due date, ${inr(h.overdue_amount)}. The form lists small suppliers who were not paid within 45 days.` };
  if (h.state === "verify_docs") return { icon: <PauseCircle size={16} aria-hidden="true" />, word: "Documents missing", tone: "hold",
    text: `${plural(h.held_count, "bill")} cannot be placed until a document arrives.` };
  if (h.state === "clear") return { icon: <CircleCheck size={16} aria-hidden="true" />, word: "Clear", tone: "ok", text: "No bill in this half is late so far." };
  return { icon: <CircleDashed size={16} aria-hidden="true" />, word: "No bills yet", tone: "none", text: "No bill on file is dated in this half." };
}

/** The two halves of the year, each with its Form MSME-1 date. */
export function Halves({ h1, h2 }: { h1: HalfSummary; h2: HalfSummary }) {
  return (
    <ul className="cl-halves">
      {[h1, h2].map((h) => {
        const s = halfState(h);
        return (
          <li key={h.half}>
            <b>{halfName(h)}</b>
            <span className={`cl-st ${s.tone}`}>{s.icon}{s.word}{h.state === "action_needed" ? `, ${inr(h.overdue_amount)}` : h.state === "verify_docs" ? `, ${h.held_count} held` : ""}</span>
            <small>Form MSME-1 due {day(h.due_date)}, {dueIn(h.days_to_due)}</small>
          </li>
        );
      })}
    </ul>
  );
}
