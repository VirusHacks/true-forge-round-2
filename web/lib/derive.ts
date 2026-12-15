// Views over one review, shared by the results pages.
import type { Invoice, Report } from "@/lib/api";

export type Supplier = {
  id: string;
  name: string;
  gstin: string;
  udyam: string;
  category: string;
  invoices: Invoice[];
  amount: number;
  disallowed: number;
  held: number;
  interest: number;
  investigated: boolean;
  worst: string;
};

const RANK = ["DISALLOWED", "PARTLY_DISALLOWED", "HELD", "ALLOWED", "CAPITAL", "OUT_OF_SCOPE"];

export function suppliers(r: Report): Supplier[] {
  const byVendor = new Map<string, Invoice[]>();
  for (const inv of r.result.invoices) byVendor.set(inv.vendor_id, [...(byVendor.get(inv.vendor_id) ?? []), inv]);
  return r.entities.map((e) => {
    const id = e[r.entity_key];
    const invs = byVendor.get(id) ?? [];
    const f = r.facts[id];
    const worst = RANK.find((s) => invs.some((i) => i.status === s)) ?? "OUT_OF_SCOPE";
    return {
      id,
      name: e.vendor_name ?? id,
      gstin: e.gstin ?? "",
      udyam: f?.certificate?.udyam_number ?? e.udyam_number ?? "",
      category: f?.certificate?.present ? f.certificate.category ?? "" : (e.msme_category || (e.msme_flag === "Y" ? "MSME (no certificate)" : "Not MSME")),
      invoices: invs,
      amount: invs.reduce((a, i) => a + (i.amount || 0), 0),
      disallowed: invs.reduce((a, i) => a + (i.disallowed_amount || 0), 0),
      held: invs.filter((i) => i.status === "HELD").length,
      interest: invs.reduce((a, i) => a + (i.s16_interest || 0), 0),
      investigated: f?.source === "agent",
      worst,
    };
  });
}

export const names = (r: Report) => new Map(r.entities.map((e) => [e[r.entity_key], e.vendor_name ?? e[r.entity_key]]));

/** Count and value of invoices per status. */
export function statusMix(r: Report) {
  const m = new Map<string, { count: number; amount: number }>();
  for (const i of r.result.invoices) {
    const x = m.get(i.status) ?? { count: 0, amount: 0 };
    x.count++; x.amount += i.amount || 0;
    m.set(i.status, x);
  }
  return RANK.filter((s) => m.has(s)).map((s) => ({ status: s, ...m.get(s)! }));
}

const DAY = 86400000;
const days = (a: string, b: string) => Math.round((new Date(b).getTime() - new Date(a).getTime()) / DAY);

/** How late MSME payments were, by value: what was paid on time, late by how much, and what is still unpaid. */
export function timing(r: Report) {
  const asOf = r.config.as_of ?? r.config.tax_year?.end ?? new Date().toISOString().slice(0, 10);
  const b = [
    { key: "ontime", label: "On time", value: 0, count: 0, color: "var(--ok)" },
    { key: "l15", label: "1–15 days late", value: 0, count: 0, color: "#e3a33b" },
    { key: "l45", label: "16–45 days late", value: 0, count: 0, color: "var(--part)" },
    { key: "l90", label: "46–90 days late", value: 0, count: 0, color: "#c9512d" },
    { key: "l90p", label: "90+ days late", value: 0, count: 0, color: "var(--bad)" },
    { key: "unpaid", label: "Unpaid, past due", value: 0, count: 0, color: "#8f2323" },
  ];
  const put = (k: string, v: number) => { const x = b.find((y) => y.key === k)!; x.value += v; x.count++; };
  for (const i of r.result.invoices) {
    if (!i.due_date || i.status === "OUT_OF_SCOPE" || i.status === "CAPITAL") continue;
    for (const [, paid, amt] of i.allocations ?? []) {
      const d = days(i.due_date, paid);
      put(d <= 0 ? "ontime" : d <= 15 ? "l15" : d <= 45 ? "l45" : d <= 90 ? "l90" : "l90p", amt);
    }
    if (i.unpaid_amount > 0 && i.due_date < asOf) put("unpaid", i.unpaid_amount);
  }
  return b;
}

/** Disallowed value by the month the payment fell due, across the tax year. */
export function byMonth(r: Report) {
  const start = r.config.tax_year?.start;
  const out: { key: string; label: string; value: number; count: number }[] = [];
  if (start) {
    const d0 = new Date(`${start}T00:00:00`);
    for (let k = 0; k < 12; k++) {
      const d = new Date(d0.getFullYear(), d0.getMonth() + k, 1);
      out.push({ key: `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`,
        label: d.toLocaleDateString("en-IN", { month: "short" }), value: 0, count: 0 });
    }
  }
  for (const i of r.result.invoices) {
    if (!i.disallowed_amount || !i.due_date) continue;
    const key = i.due_date.slice(0, 7);
    let m = out.find((x) => x.key === key);
    if (!m) {
      const d = new Date(`${key}-01T00:00:00`);
      m = { key, label: `${d.toLocaleDateString("en-IN", { month: "short" })} '${key.slice(2, 4)}`, value: 0, count: 0 };
      out.push(m);
    }
    m.value += i.disallowed_amount; m.count++;
  }
  return out;
}

/** The invoices the investigation moved, from changed.json (newer harness) or the evidence card. */
export function changedList(r: Report): { invoice_no: string; vendor_id: string; was: string; status: string; reason: string | null; disallowed_amount: number }[] {
  if (r.changed) return r.changed.map((c) => ({ invoice_no: c.invoice_no, vendor_id: c.vendor_id, was: c.was, status: c.status, reason: c.reason, disallowed_amount: c.disallowed_amount }));
  return (r.ui.card.changed ?? []).map((c) => {
    const [status, reason] = c.now.split("/");
    return { invoice_no: c.invoice, vendor_id: c.vendor, was: c.was, status, reason: reason ?? null,
      disallowed_amount: Number(String(c.disallowed).replace(/[^\d.]/g, "")) || 0 };
  });
}

/** Status of each invoice before the documents were read (first pass) and after. */
export function beforeAfter(r: Report) {
  const list = changedList(r);
  const changed = new Map(list.map((c) => [c.invoice_no, c.was.split("/")[0]]));
  const before = new Map<string, number>();
  const after = new Map<string, number>();
  for (const i of r.result.invoices) {
    const was = changed.get(i.invoice_no) ?? i.status;
    before.set(was, (before.get(was) ?? 0) + 1);
    after.set(i.status, (after.get(i.status) ?? 0) + 1);
  }
  const moves = new Map<string, number>();
  for (const c of list) {
    const k = `${c.was.split("/")[0]}→${c.status}`;
    moves.set(k, (moves.get(k) ?? 0) + 1);
  }
  return { before, after, list, moves: [...moves.entries()].sort((a, b) => b[1] - a[1]) };
}

/** "2: A1, A2" from the evidence card becomes "A1, A2". */
export const invoiceList = (s: string) => s.replace(/^\d+:\s*/, "");

export const released = (r: Report, action: string) => r.ledger.find((l) => l.action === action);

export const fyLabel = (r: Report) =>
  r.config.tax_year ? `FY ${r.config.tax_year.start.slice(0, 4)}-${r.config.tax_year.end.slice(2, 4)}` : "";

export function daysTo(iso?: string | null, from?: string) {
  if (!iso) return null;
  return days(from ?? new Date().toISOString().slice(0, 10), iso);
}
