"use client";

// The rule, tried on one real bill. Every answer is looked up in RULE_TABLE, which the rules engine itself wrote,
// so the law lives in one place only. This file only reads the table and puts it into words.
import { useLayoutEffect, useRef, useState } from "react";
import { HelpTip } from "@/components/Guide";
import { StatusIcon } from "@/components/icons";
import { Money, plural } from "@/components/ui";
import { day, dayShort, daysBetween, inr } from "@/lib/api";
import { RULE_TABLE as T, type Rejected, type Terms } from "@/lib/rule-table";

const LAST = T.days - 1;                 // 31 May, the last day drawn on the line
const NEVER = T.days;                    // each answer has one more slot: never paid
const at = (iso: string) => daysBetween(T.bill.received, iso);
const dateOf = (i: number) => {
  const d = new Date(`${T.bill.received}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + i);
  return d.toISOString().slice(0, 10);
};
const pct = (i: number) => (i / LAST) * 100;
const YEAR = at(T.yearEnd);
const MONTHS = [{ x: 0, name: "March" }, { x: at("2027-04-01"), name: "April" }, { x: at("2027-05-01"), name: "May" }];

const TERMS: { id: Terms; label: string }[] = [
  { id: "none", label: "Nothing" }, { id: "30", label: "30 days" }, { id: "45", label: "45 days" }, { id: "60", label: "60 days" },
];
const REJECTED: { id: Rejected; label: string; hint?: string }[] = [
  { id: "no", label: "No" },
  { id: "in_time", label: "Yes, in time", hint: `Sent ${dayShort(T.rejected.in_time.sent)}, fixed ${dayShort(T.rejected.in_time.fixed)}` },
  { id: "late", label: "Yes, too late", hint: `Sent ${dayShort(T.rejected.late.sent)}` },
];
const TRY: { label: string; terms: Terms; rej: Rejected; paid: number }[] = [
  { label: "The order says 60 days", terms: "60", rej: "no", paid: at("2027-04-20") },
  { label: "A rejection sent too late", terms: "45", rej: "late", paid: at("2027-04-25") },
  { label: "A rejection in time", terms: "45", rej: "in_time", paid: at("2027-04-25") },
  { label: "Paid late, before 31 March", terms: "none", rej: "no", paid: at("2027-03-26") },
];

type Lab = { key: string; x: number; b: string; s: string; tone?: string };

/** Sits each label over its day, then moves neighbours apart just enough to be read. */
function place(items: Lab[], w: number) {
  const box = items.map((l) => {
    const width = Math.max(l.b.length * 8.4, l.s.length * 6.9) + 8;
    return { ...l, width, left: Math.min(w + 12 - width, Math.max(-12, (pct(l.x) / 100) * w - width / 2)) };
  });
  for (let k = 1; k < box.length; k++) {
    const over = box[k - 1].left + box[k - 1].width + 10 - box[k].left;
    if (over <= 0) continue;
    const room = Math.max(0, w + 12 - box[k].width - box[k].left);
    const right = Math.min(over, room);
    box[k].left += right;
    for (let j = k - 1, push = over - right; j >= 0 && push > 0; j--) {      // whatever is left pushes back to the left
      box[j].left -= push;
      push = j > 0 ? box[j - 1].left + box[j - 1].width + 10 - box[j].left : 0;
    }
  }
  return box;
}

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [w, setW] = useState(0);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(el.clientWidth));
    ro.observe(el);
    setW(el.clientWidth);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

function Lane({ items, w, side }: { items: Lab[]; w: number; side: "up" | "down" }) {
  const box = place([...items].sort((a, b) => a.x - b.x), w);
  return (
    <div className={`hw-lane ${side}`} aria-hidden="true">
      {box.map((l) => (
        <span key={l.key} className={`hw-lab ${l.tone ?? ""}`} style={w ? { left: l.left } : { left: `${pct(l.x)}%` }}>
          <b>{l.b}</b>{l.s}
          <i style={{ left: w ? Math.max(4, Math.min(l.width - 4, (pct(l.x) / 100) * w - l.left)) : 0 }} />
        </span>
      ))}
    </div>
  );
}

function Choice<V extends string>({ legend, value, onChange, items, name }: {
  legend: React.ReactNode; value: V; onChange: (v: V) => void; items: { id: V; label: string; hint?: string }[]; name: string;
}) {
  return (
    <fieldset className="hw-choice">
      <legend>{legend}</legend>
      <div className="hw-opts">
        {items.map((i) => (
          <label key={i.id} className="hw-opt">
            <input type="radio" name={name} value={i.id} checked={value === i.id} onChange={() => onChange(i.id)} />
            <span><b>{i.label}</b>{i.hint && <small>{i.hint}</small>}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export default function DayLine() {
  const [terms, setTerms] = useState<Terms>("45");
  const [rej, setRej] = useState<Rejected>("no");
  const [paid, setPaid] = useState(at("2027-04-25"));
  const [never, setNever] = useState(false);
  const [drag, setDrag] = useState(false);
  const [lane, w] = useWidth<HTMLDivElement>();

  const o = T.outcomes[`${terms}/${rej}`];
  const slot = never ? NEVER : paid;
  const ok = o.status[slot] === "A";
  const interest = o.interest[slot];
  const due = at(o.due), acc = at(o.accepted);
  const payDate = dateOf(paid);
  const late = never ? null : daysBetween(o.due, payDate);
  const end = never ? LAST : paid;
  const amount = inr(T.bill.amount);

  const up: Lab[] = [{ key: "rec", x: 0, b: dayShort(T.bill.received), s: rej === "in_time" ? "Goods arrive" : "Goods arrive, count starts", tone: "book" }];
  if (rej === "in_time") up.push(
    { key: "sent", x: at(T.rejected.in_time.sent), b: dayShort(T.rejected.in_time.sent), s: "Rejected in writing", tone: "quote" },
    { key: "fixed", x: acc, b: dayShort(o.accepted), s: "Fixed, count starts", tone: "quote" });
  if (rej === "late") up.push({ key: "sent", x: at(T.rejected.late.sent), b: dayShort(T.rejected.late.sent), s: "Rejected, too late", tone: "quote" });
  const down: Lab[] = due === YEAR
    ? [{ key: "due", x: due, b: dayShort(o.due), s: "Due, and the year closes", tone: "due" }]
    : [{ key: "year", x: YEAR, b: dayShort(T.yearEnd), s: "Year closes", tone: "year" }, { key: "due", x: due, b: dayShort(o.due), s: "Due", tone: "due" }];

  const flagW = never ? 132 : 118;
  const flagX = w ? ((never ? 100 : pct(paid)) / 100) * w : 0;
  const flagLeft = Math.min(w + 12 - flagW, Math.max(-12, flagX - flagW / 2));

  let title: string, why: string;
  if (never) {
    title = `${amount} cannot be deducted this year`;
    why = `Due on ${day(o.due)} and still unpaid on ${day(T.asOf)}, the day of the review. The expense counts in the year it is finally paid, so this year's tax is higher. Interest is owed for every late day and grows each month.`;
  } else if (!ok) {
    title = `${amount} cannot be deducted this year`;
    why = `Due on ${day(o.due)}, still unpaid when the year closed on ${day(T.yearEnd)}, and paid on ${day(payDate)}, ${plural(late ?? 0, "day")} late. The expense moves to next year, the year it was paid, so this year's tax is ${inr(T.taxIfDisallowed)} higher. The supplier is owed interest for the late days.`;
  } else if (interest > 0) {
    title = "Can be deducted this year, but interest is owed";
    why = `Paid on ${day(payDate)}, ${plural(late ?? 0, "day")} after the due date of ${day(o.due)}, but before the year closed on ${day(T.yearEnd)}. A bill paid within the year keeps its deduction. Paying late still costs interest, which the law adds to every late payment and which can never be deducted.`;
  } else if (paid > YEAR) {
    title = "Can be deducted this year";
    why = `Paid on ${day(payDate)}, after the year closed but ${late === 0 ? "on" : "before"} its due date of ${day(o.due)}. A bill paid by its due date counts this year, whenever the year closes. No interest is owed.`;
  } else {
    title = "Can be deducted this year";
    why = `Paid on ${day(payDate)}, ${late === 0 ? "on" : "before"} its due date of ${day(o.due)}. The expense counts this year and no interest is owed.`;
  }

  const notes: string[] = [];
  if (terms === "none") notes.push(`Nothing was agreed in writing, so the law allows ${o.days} days.`);
  else if (Number(terms) > o.days) notes.push(`The order says ${terms} days, but the law never allows more than ${o.days}. The bill is due ${o.days} days after the goods are accepted, whatever the order says.`);
  else notes.push(`The order says ${terms} days, which the law allows, so the bill is due ${o.days} days after the goods are accepted.`);
  if (rej === "in_time") notes.push(`The goods were rejected in writing on ${dayShort(T.rejected.in_time.sent)}, within 15 days of arriving, and fixed on ${dayShort(T.rejected.in_time.fixed)}. The count starts again on the day they were fixed.`);
  if (rej === "late") notes.push(`The rejection was sent on ${dayShort(T.rejected.late.sent)}, more than 15 days after the goods arrived. A rejection that late does not move the count, so it still starts on ${dayShort(o.accepted)}.`);

  const pick = (t: (typeof TRY)[number]) => {
    setTerms(t.terms); setRej(t.rej);
    setPaid(t.paid); setNever(false);
  };
  const valueText = never ? "Never paid" : `Paid ${day(payDate)}${late !== null && late > 0 ? `, ${plural(late, "day")} late` : ""}`;

  return (
    <div className="hw-rule">
      <p className="hw-bill">
        Bill {T.bill.no} from <b>{T.bill.supplier}</b>, registered as a small enterprise, for <Money value={T.bill.amount} />. The goods arrived on {day(T.bill.received)}.
        The tax year closes on {day(T.yearEnd)}.
      </p>

      <div className="hw-controls">
        <Choice name="hw-terms" legend={<>What was agreed in writing <HelpTip glossary="due_date" /></>} value={terms} onChange={setTerms} items={TERMS} />
        <Choice name="hw-rej" legend="Were the goods rejected?" value={rej} onChange={setRej} items={REJECTED} />
      </div>

      <div className="hw-try">
        <span id="hw-try-l">Try</span>
        <div className="hw-try-b" role="group" aria-labelledby="hw-try-l">
          {TRY.map((t) => <button key={t.label} type="button" onClick={() => pick(t)}>{t.label}</button>)}
        </div>
      </div>

      <div className="hw-pay">
        <label htmlFor="hw-paid" className="hw-pay-l">Day the bill was paid</label>
        <output htmlFor="hw-paid" className="hw-pay-v">{never ? "Never paid" : day(payDate, { day: "numeric", month: "long", year: "numeric" })}</output>
        <button type="button" className="btn sm" aria-pressed={never} onClick={() => setNever((n) => !n)}>Never paid</button>
      </div>

      <div className={`hw-line ${ok ? "is-ok" : "is-bad"} ${never ? "is-never" : ""}`} data-drag={drag ? "" : undefined}>
        <Lane items={up} w={w} side="up" />
        <div className="hw-flags" aria-hidden="true">
          <span className="hw-flag" style={w ? { left: flagLeft, width: flagW } : { left: `${never ? 100 : pct(paid)}%` }}>
            <StatusIcon status={ok ? "ALLOWED" : "DISALLOWED"} size={15} />
            {never ? "Not paid" : `Paid ${dayShort(payDate)}`}
            <i style={{ left: w ? Math.max(8, Math.min(flagW - 8, flagX - flagLeft)) : 0 }} />
          </span>
        </div>
        <div className="hw-track">
          <div className="hw-inner" ref={lane} aria-hidden="true">
            <i className="hw-bar" />
            {rej === "in_time" && <i className="hw-zone fix" style={{ clipPath: `inset(0 ${100 - pct(acc)}% 0 ${pct(at(T.rejected.in_time.sent))}%)` }} />}
            <i className="hw-zone ok" style={{ clipPath: `inset(0 ${100 - pct(due)}% 0 ${pct(acc)}%)` }}>
              <span style={{ left: `calc(${pct(acc)}% + 6px)` }}>{o.days} days</span>
            </i>
            <i className="hw-zone late" style={{ clipPath: `inset(0 ${100 - pct(Math.max(end, due))}% 0 ${pct(due)}%)` }} />
            <i className="hw-days" />
            {MONTHS.map((m) => <i key={m.name} className="hw-at month" style={{ transform: `translateX(${pct(m.x)}%)` }} />)}
            <i className="hw-at year" style={{ transform: `translateX(${pct(YEAR)}%)` }} />
            <i className="hw-at book" style={{ transform: "translateX(0%)" }} />
            {rej !== "no" && <i className="hw-at quote" style={{ transform: `translateX(${pct(at(T.rejected[rej].sent))}%)` }} />}
            {rej === "in_time" && <i className="hw-at quote" style={{ transform: `translateX(${pct(acc)}%)` }} />}
            <i className="hw-at due" style={{ transform: `translateX(${pct(due)}%)` }} />
            <i className="hw-at knob" style={{ transform: `translateX(${never ? 100 : pct(paid)}%)` }} />
          </div>
          <input
            id="hw-paid" className="hw-range" type="range" min={0} max={LAST} step={1} value={paid}
            aria-valuetext={valueText} aria-describedby="hw-pay-hint"
            onChange={(e) => { setPaid(Number(e.target.value)); setNever(false); }}
            onPointerDown={() => setDrag(true)} onPointerUp={() => setDrag(false)} onPointerCancel={() => setDrag(false)}
            onKeyDown={() => setDrag(true)} onKeyUp={() => setDrag(false)} onBlur={() => setDrag(false)}
          />
        </div>
        <div className="hw-months" aria-hidden="true">
          {MONTHS.map((m) => <span key={m.name} style={{ left: `${pct(m.x)}%` }}>{m.name}</span>)}
        </div>
        <Lane items={down} w={w} side="down" />
      </div>
      <p id="hw-pay-hint" className="hw-hint">Drag the dot along the line, or focus it and use the arrow keys. Each step is one day, from {dayShort(T.bill.received)} to {dayShort(dateOf(LAST))}.</p>

      <div className="hw-verdict">
        <h3 aria-live="polite" aria-atomic="true">
          <StatusIcon status={ok ? "ALLOWED" : "DISALLOWED"} size={26} />
          <span>{title}</span>
        </h3>
        <p className="hw-why">{why}</p>
        <div className="figs hw-figs">
          <div className="fig">
            <span className="fig-l">Due date <HelpTip glossary="due_date" /></span>
            <span className="fig-v">{day(o.due)}</span>
            <span className="fig-n">{plural(o.days, "day")} from {dayShort(o.accepted)}</span>
          </div>
          <div className="fig">
            <span className="fig-l">Extra tax this year <HelpTip glossary="tax_effect" /></span>
            <span className="fig-v">{ok ? "None" : <Money value={T.taxIfDisallowed} state="settled" />}</span>
            <span className="fig-n">{ok ? "The bill counts this year" : "It comes back as lower tax in the year the bill is paid"}</span>
          </div>
          <div className="fig">
            <span className="fig-l">Interest owed to the supplier <HelpTip glossary="s16_interest" /></span>
            <span className="fig-v">{interest > 0 ? <Money value={interest} state="settled" /> : "None"}</span>
            <span className="fig-n">{interest === 0 ? "Paid by the due date" : never ? `By ${day(T.asOf)}, and growing` : `For ${plural(late ?? 0, "day")} late. It can never be deducted`}</span>
          </div>
        </div>
        <ul className="hw-notes">{notes.map((n) => <li key={n}>{n}</li>)}</ul>
        <p className="hw-source">
          This page does not work out the law. Every answer is looked up in a table the rules engine produced for this bill,
          one answer for each day it could have been paid, so the rule is written once, in code.
        </p>
      </div>
    </div>
  );
}
