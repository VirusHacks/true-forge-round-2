"use client";

// One bill on a line of days: accepted, due, the close of the year, paid. The whole rule is in this picture.
import { day, daysBetween, dayShort, inr, type Invoice, type Report } from "@/lib/api";
import { lateBy, lastPaid } from "@/lib/derive";
import { reasonText } from "@/lib/plain";
import { plural } from "@/components/ui";
import { Width } from "./charts";

export const yearEnd = (r: Pick<Report, "config">) => r.config.tax_year?.end;

/** What happened to this bill, and why, in a sentence. */
export function explain(i: Invoice, end?: string, asOf?: string): string {
  if (i.status === "HELD") return `${reasonText(i.reason)}. Nothing is decided for this bill until that is settled.`;
  if (i.status === "OUT_OF_SCOPE") return `${reasonText(i.reason) || "The rule does not cover this supplier"}, so paying it late does not change the tax.`;
  if (i.status === "CAPITAL") return "This bill bought an asset. An asset is not a yearly expense, so the rule does not apply to its deduction.";
  const late = lateBy(i), paid = lastPaid(i), due = dayShort(i.due_date);
  if (i.status === "PARTLY_DISALLOWED") return `${inr(i.allowed_amount)} was paid in time to count this year. The other ${inr(i.disallowed_amount)} was not paid by ${due}, and the year had closed, so it counts in the year it is paid.`;
  if (i.status === "DISALLOWED") return paid && late !== null
    ? `Due on ${due} and paid on ${dayShort(paid)}: ${plural(late, "day")} late, after the year had closed. It counts as an expense in the year it was paid.`
    : `Due on ${due} and still unpaid${asOf ? ` on ${day(asOf)}` : ""}. It will count as an expense in the year it is paid.`;
  if (paid && late !== null && late > 0) return `Paid ${plural(late, "day")} late, but before the year closed${end ? ` on ${dayShort(end)}` : ""}. It counts this year, and interest is owed for the late days.`;
  if (paid && late !== null) return late === 0 ? "Paid on the day it was due, so it counts this year." : `Paid ${plural(-late, "day")} before it was due, so it counts this year.`;
  return "It counts as an expense this year.";
}

export function Ruler({ inv, end, asOf, mini }: { inv: Invoice; end?: string; asOf?: string; mini?: boolean }) {
  if (!inv.acceptance_date || !inv.due_date) return null;
  const from = inv.acceptance_date, at = (d: string) => daysBetween(from, d);
  const limit = at(inv.due_date), pays = (inv.allocations ?? []).map(([, d, amount]) => ({ d, x: at(d), amount })).sort((a, b) => a.x - b.x);
  const unpaid = inv.unpaid_amount > 0 && asOf && at(asOf) > 0 ? at(asOf) : null, year = end ? at(end) : null;
  const last = Math.max(limit, pays.at(-1)?.x ?? 0, unpaid ?? 0, 1), pct = (x: number) => `${Math.min(100, Math.max(0, (x / last) * 100))}%`;
  const showYear = year !== null && year > 0 && year <= last, stop = Math.max(pays.at(-1)?.x ?? 0, unpaid ?? 0);
  const track = (
    <div className="rul-t">
      <span className="rul-ok" style={{ width: pct(limit) }} />
      {stop > limit && <span className="rul-late" style={{ left: pct(limit), right: `calc(100% - ${pct(stop)})` }} />}
      {showYear && <span className="rul-k year" style={{ left: pct(year) }} />}
      <span className="rul-k" style={{ left: 0 }} /><span className="rul-k" style={{ left: pct(limit) }} />
      {pays.map((p, i) => <span key={i} className="rul-k paid" style={{ left: pct(p.x) }} />)}
      {unpaid !== null && <span className="rul-k unpaid" style={{ left: pct(unpaid) }} />}
    </div>
  );
  if (mini) return <div className="rul mini" title={explain(inv, end, asOf)} aria-hidden="true">{track}</div>;
  const paidText = pays.length > 1 ? `Paid ${dayShort(pays[0].d)} and ${dayShort(pays.at(-1)!.d)}` : pays.length ? `Paid ${dayShort(pays[0].d)}` : null;
  const up = [{ x: 0, b: `Accepted ${dayShort(from)}`, s: "The count starts" },
    ...(unpaid !== null ? [{ x: unpaid, b: "Not paid yet", s: `${day(asOf)}, the day of the review` }] : paidText ? [{ x: pays.at(-1)!.x, b: paidText, s: pays.at(-1)!.x > limit ? `${plural(pays.at(-1)!.x - limit, "day")} late` : pays.at(-1)!.x === limit ? "On the last day" : `${plural(limit - pays.at(-1)!.x, "day")} early` }] : [])];
  const down = [...(showYear ? [{ x: year, b: `Year closes ${dayShort(end)}`, s: "" }] : []), { x: limit, b: `Due ${dayShort(inv.due_date)}`, s: `${plural(inv.credit_days ?? limit, "day")} allowed` }].sort((a, b) => a.x - b.x);
  return (
    <div role="img" aria-label={`Accepted ${day(from)}, due ${day(inv.due_date)}. ${explain(inv, end, asOf)}`}>
      <Width>{(w) => (
        <div className="rul">
          <Labels items={up} w={w} last={last} side="up" />
          {track}
          <Labels items={down} w={w} last={last} side="down" />
        </div>
      )}</Width>
    </div>
  );
}

/** Sits each label at its mark, then moves neighbours apart just enough to be read. */
function Labels({ items, w, last, side }: { items: { x: number; b: string; s: string }[]; w: number; last: number; side: "up" | "down" }) {
  const box = items.map((i) => { const width = Math.max(i.b.length * 7.6, i.s.length * 6.5) + 4; return { ...i, width, left: Math.min(w - width, Math.max(0, (i.x / last) * w - width / 2)) }; });
  for (let k = 1; k < box.length; k++) {
    const over = box[k - 1].left + box[k - 1].width + 14 - box[k].left;
    if (over <= 0) continue;
    const right = Math.min(over, w - box[k].width - box[k].left);
    box[k].left += right;
    box[k - 1].left = Math.max(0, box[k - 1].left - (over - right));
  }
  const two = items.some((i) => i.s);
  return <div className={`rul-x ${side}`} style={{ height: two ? 38 : 20 }}>{box.map((b) => <span key={b.b} style={{ left: b.left }}><b>{b.b}</b>{b.s}</span>)}</div>;
}
