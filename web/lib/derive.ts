// Views over one finished review, shared by the results pages. Pure functions over what the harness returned: no figure
// is worked out here that decides anything, only sums and groups of figures code has already settled.
import { daysBetween, type Facts, type Invoice, type Report } from "@/lib/api";
import { quotesOf, type Quote } from "@/lib/investigation";

export const RANK = ["DISALLOWED", "PARTLY_DISALLOWED", "HELD", "ALLOWED", "CAPITAL", "OUT_OF_SCOPE"];
const rank = (s: string) => (RANK.indexOf(s) + 1 || 99);

export type Supplier = {
  id: string; name: string; gstin: string; udyam: string; category: string; invoices: Invoice[];
  amount: number; disallowed: number; held: number; interest: number; read: boolean; worst: string;
};

export function suppliers(r: Report): Supplier[] {
  const byVendor = new Map<string, Invoice[]>();
  for (const inv of r.result.invoices) byVendor.set(inv.vendor_id, [...(byVendor.get(inv.vendor_id) ?? []), inv]);
  return r.entities.map((e) => {
    const id = e[r.entity_key], invs = byVendor.get(id) ?? [], f = r.facts[id];
    const sum = (k: "amount" | "disallowed_amount" | "s16_interest") => invs.reduce((a, i) => a + (i[k] || 0), 0);
    return {
      id, name: e.vendor_name || id, gstin: e.gstin ?? "", udyam: f?.certificate?.udyam_number ?? e.udyam_number ?? "",
      category: f?.certificate?.present ? `${f.certificate.category ?? "Registered"} enterprise` : e.msme_category ? `${e.msme_category} in the books, no certificate` : e.msme_flag === "Y" ? "MSME in the books, no certificate" : "Not an MSME",
      invoices: invs, amount: sum("amount"), disallowed: sum("disallowed_amount"), interest: sum("s16_interest"),
      held: invs.filter((i) => i.status === "HELD").length, read: f?.source === "agent",
      worst: [...invs].sort((a, b) => rank(a.status) - rank(b.status))[0]?.status ?? "OUT_OF_SCOPE",
    };
  }).sort((a, b) => b.disallowed - a.disallowed || b.held - a.held || Number(b.read) - Number(a.read) || b.amount - a.amount);
}

export const names = (r: Report) => new Map(r.entities.map((e) => [e[r.entity_key], e.vendor_name || e[r.entity_key]]));

export type Share = { status: string; count: number; amount: number };
export function statusMix(r: Report): Share[] {
  const m = new Map<string, Share>();
  for (const i of r.result.invoices) {
    const x = m.get(i.status) ?? { status: i.status, count: 0, amount: 0 };
    x.count++; x.amount += i.amount || 0;
    m.set(i.status, x);
  }
  return [...m.values()].sort((a, b) => rank(a.status) - rank(b.status));
}

/** How late covered bills were paid, by value, and what was still unpaid on the day of the review. */
export function lateness(r: Report) {
  const asOf = r.config.as_of ?? r.config.tax_year?.end ?? "";
  const b = [["In time", 0], ["1 to 15 days", 15], ["16 to 45 days", 45], ["46 to 90 days", 90], ["Over 90 days", Infinity], ["Still unpaid", -1]]
    .map(([label]) => ({ label: String(label), value: 0, count: 0 }));
  const put = (i: number, v: number) => { b[i].value += v; b[i].count++; };
  for (const i of r.result.invoices) {
    if (!i.due_date || i.status === "OUT_OF_SCOPE" || i.status === "CAPITAL") continue;
    for (const [, paid, amount] of i.allocations ?? []) {
      const d = daysBetween(i.due_date, paid);
      put(d <= 0 ? 0 : d <= 15 ? 1 : d <= 45 ? 2 : d <= 90 ? 3 : 4, amount);
    }
    if (i.unpaid_amount > 0 && i.due_date < asOf) put(5, i.unpaid_amount);
  }
  return b;
}

/** Disallowed value by the month each payment fell due: the twelve months of the year, and any month after it. */
export function byMonth(r: Report) {
  const start = r.config.tax_year?.start;
  if (!start) return [];
  const at = (k: number) => { const d = new Date(Number(start.slice(0, 4)), Number(start.slice(5, 7)) - 1 + k, 1); return { key: `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`, label: d.toLocaleDateString("en-IN", { month: "short" }), year: d.getFullYear() }; };
  const out = Array.from({ length: 12 }, (_, k) => ({ ...at(k), value: 0, count: 0 }));
  for (const i of r.result.invoices) {
    if (!i.disallowed_amount || !i.due_date) continue;
    const key = i.due_date.slice(0, 7);
    while (out.at(-1)!.key < key) out.push({ ...at(out.length), value: 0, count: 0 });
    const m = out.find((x) => x.key === key);
    if (m) { m.value += i.disallowed_amount; m.count++; }
  }
  return out;
}

export type Change = { invoice_no: string; vendor_id: string; was: string; wasReason?: string; now: string; nowReason?: string | null; amount: number; disallowed: number };
/** The bills whose outcome moved once the documents had been read. */
export function changes(r: Report): Change[] {
  const amount = new Map(r.result.invoices.map((i) => [i.invoice_no, i.amount]));
  const list = r.changed ? r.changed.map((c) => ({ invoice_no: c.invoice_no, vendor_id: c.vendor_id, was: c.was, now: c.status, nowReason: c.reason, disallowed: c.disallowed_amount }))
    : (r.ui.card.changed ?? []).map((c) => { const [now, nowReason] = c.now.split("/"); return { invoice_no: c.invoice, vendor_id: c.vendor, was: c.was, now, nowReason, disallowed: Number(String(c.disallowed).replace(/[^\d.]/g, "")) || 0 }; });
  return list.map((c) => { const [was, wasReason] = c.was.split("/"); return { ...c, was, wasReason, amount: amount.get(c.invoice_no) ?? 0 }; });
}

export type Band = { from: string; to: string; amount: number; count: number; bills: string[] };
/** Every bill as a band from its outcome on the accounts alone to its final outcome. */
export function flows(r: Report): Band[] {
  const was = new Map(changes(r).map((c) => [c.invoice_no, c.was]));
  const m = new Map<string, Band>();
  for (const i of r.result.invoices) {
    const from = was.get(i.invoice_no) ?? i.status, k = `${from}>${i.status}`;
    const b = m.get(k) ?? { from, to: i.status, amount: 0, count: 0, bills: [] };
    b.amount += i.amount || 0; b.count++; b.bills.push(i.invoice_no);
    m.set(k, b);
  }
  return [...m.values()].sort((a, b) => rank(a.from) - rank(b.from) || rank(a.to) - rank(b.to));
}

/** The quoted words that moved one bill, the ones that name it first. */
export function reasonsFor(c: Change, f: Facts | undefined): Quote[] {
  const all = quotesOf(f), own = all.filter((q) => q.fact.startsWith(`${c.invoice_no} `));
  if (own.length) return own.slice(0, 2);
  const cert = all.filter((q) => f?.certificate?.cite?.some((x) => x.quote === q.quote));
  const kind = /CERTIFICATE|TRADER|MICRO|REGISTERED|ACTIVITY|MISMATCH/.test(`${c.nowReason ?? ""} ${c.wasReason ?? ""}`) ? cert : all.filter((q) => !cert.includes(q));
  return (kind.length ? kind : all).slice(0, 2);
}

/** "2: A1, A2" from the evidence card becomes "A1, A2". */
/** Every bill held for one reason at one supplier. The server's own list is cut short, and a letter has to name them all. */
export const heldBills = (r: Report, h: { vendor: string; reason: string }) => r.result.invoices.filter((i) => i.vendor_id === h.vendor && i.status === "HELD" && i.reason === h.reason).map((i) => i.invoice_no).sort();

export type Entry = Report["ledger"][number];
export const entry = (r: Report, action: string): Entry | undefined => r.ledger.findLast((l) => l.action === action);

export const lastPaid = (i: Invoice) => (i.allocations ?? []).map(([, d]) => d).sort().at(-1) ?? null;
/** Days after the due date that the last payment was made; below zero when it was early. */
export const lateBy = (i: Invoice) => { const p = lastPaid(i); return p && i.due_date ? daysBetween(i.due_date, p) : null; };
