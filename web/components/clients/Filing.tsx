"use client";

// What has to be filed and when: the dates the law sets, the two Form MSME-1 halves, and the year-end review.
import { ExternalLink, Lock } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Confirm } from "@/components/Dialog";
import { Failed, Note, plural, Section, Skeleton } from "@/components/ui";
import { day, inr } from "@/lib/api";
import { clients, type Client, type MonthlySummary } from "@/lib/clients";
import type { Got } from "./parts";
import { dueIn, halfName, halfState } from "./Year";

export default function Filing({ c, mo, retryMonthly }: { c: Client; mo: Got<MonthlySummary> | null; retryMonthly: () => void }) {
  const router = useRouter();
  const s = c.status;
  const [ask, setAsk] = useState<Client["review_years"][number] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [fail, setFail] = useState<string | null>(null);

  async function freeze(y: Client["review_years"][number]) {
    setBusy(y.end); setFail(null);
    try {
      const r = await clients.review(c.id, y.end);
      toast.success(`${y.label} frozen`, { description: "Opening it in Review." });
      router.push(`/review?case=${encodeURIComponent(r.case)}`);
    } catch (e) { setFail(`${(e as Error).message} The year was not frozen.`); setBusy(null); }
  }

  return (
    <>
      <Section title="Dates ahead" note="Dates the law sets for this client, the nearest first.">
        {!s ? <p className="muted">Check this client first to see its dates.</p> : s.deadlines.length === 0 ? <p className="muted">No dates ahead.</p> : (
          <ol className="cl-dates sheet">
            {s.deadlines.map((d) => (
              <li key={d.name + d.date} className={d.days < 0 ? "past" : d.days <= 15 ? "near" : ""}>
                <span className="d"><b>{day(d.date)}</b><small>{d.days === 0 ? "Today" : d.days < 0 ? `${plural(-d.days, "day")} ago` : `In ${plural(d.days, "day")}`}</small></span>
                <span>{d.name}</span>
              </li>
            ))}
          </ol>
        )}
      </Section>

      <Section title="Form MSME-1" help="msme1_v3" note="A return for each half of the year. It lists the small suppliers who were not paid within 45 days.">
        {!mo ? <Skeleton n={2} h={70} /> : mo.error ? <Failed what="The two halves of the year" error={mo.error} retry={retryMonthly} /> : mo.data && (
          <ul className="cl-half-rows">
            {[mo.data.msme1.h1, mo.data.msme1.h2].map((h) => {
              const st = halfState(h);
              return (
                <li key={h.half} className="sheet">
                  <div>
                    <h3>{halfName(h)}</h3>
                    <span className={`cl-st ${st.tone}`}>{st.icon}{st.word}</span>
                    <p>{st.text}</p>
                  </div>
                  <dl className="cl-dl tight">
                    <div><dt>Due</dt><dd>{day(h.due_date)}<small>{dueIn(h.days_to_due)}</small></dd></div>
                    <div><dt>Bills in this half</dt><dd>{h.invoices}</dd></div>
                    <div><dt>Late</dt><dd>{h.overdue_count ? `${plural(h.overdue_count, "bill")}, ${inr(h.overdue_amount)}` : "None"}</dd></div>
                    <div><dt>Held</dt><dd>{h.held_count ? plural(h.held_count, "bill") : "None"}</dd></div>
                  </dl>
                </li>
              );
            })}
          </ul>
        )}
      </Section>

      <Section title="Year-end review" note="Freeze everything on file for a closed tax year, then let the full review read every document and work out what cannot be deducted.">
        <div className="stack">
          {fail && <Note tone="bad" title="The review did not start">{fail}</Note>}
          {c.review_years.length ? (
            <ul className="cl-years">
              {c.review_years.map((y) => (
                <li key={y.end}>
                  <span><b>{y.label}</b><small>Closed {day(y.end)}. {plural(y.invoices, "bill")} on file.</small></span>
                  <button type="button" className="btn" disabled={!!busy} onClick={() => setAsk(y)}>
                    {busy === y.end ? <><span className="spin" aria-hidden="true" />Freezing</> : <><Lock size={15} aria-hidden="true" />Freeze and review</>}
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <Note title={s ? `${s.tax_year.label} can be frozen once it closes on ${day(s.tax_year.end)}` : "No closed year yet"}>
              Until then the bills are watched day by day here. A year that has closed appears here with its own button.
            </Note>
          )}
          {c.reviews.length > 0 && (
            <div>
              <h3 className="cl-h3">Frozen earlier</h3>
              <ul className="cl-years">
                {c.reviews.map((r) => (
                  <li key={r}><span className="code">{r}</span><Link className="btn sm" href={`/review?case=${encodeURIComponent(r)}`}><ExternalLink size={15} aria-hidden="true" />Open in Review</Link></li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </Section>

      <Confirm open={!!ask} onClose={() => setAsk(null)} title={ask ? `Freeze ${ask.label}?` : "Freeze the year?"} action="Freeze and review"
        onConfirm={() => ask && freeze(ask)}>
        {ask && `A copy of the ${plural(ask.invoices, "bill")}, documents and emails on file for the year to ${day(ask.end)} is made and opened in Review. Files that arrive later are not in the copy. Nothing here is changed.`}
      </Confirm>
    </>
  );
}
