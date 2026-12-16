// What the sample page derives from the case (lib/sample.ts) and the recorded review (record.ts). No figure is typed in here.
import type { Invoice, Trace } from "@/lib/api";
import { day, daysBetween } from "@/lib/api";
import { SAMPLE, type SampleBill, type SampleFile } from "@/lib/sample";
import { CHAIN, RECORD } from "./record";

export type BillNo = "D1" | "D2" | "E1" | "F1";
export const BILLS = SAMPLE.bills as (SampleBill & { no: BillNo })[];
export const isBill = (s: string | null): s is BillNo => BILLS.some((b) => b.no === s);
export const bill = (no: BillNo) => BILLS.find((b) => b.no === no)!;
export const supplier = (id: string) => SAMPLE.suppliers.find((s) => s.id === id)!;
export const fileById = (id: string | null) => SAMPLE.files.find((f) => f.id === id);
export const objection = (no: string) => Object.values(RECORD.facts).flatMap((f) => f.objections ?? []).find((o) => o.invoice_no === no);

/** The file each bill turns on, opened first when that bill is chosen. */
export const KEY_FILE: Record<BillNo, string> = {
  D1: "correspondence/EM-0004.txt", D2: "correspondence/EM-0005.txt", E1: "documents/PO_P-501.pdf", F1: "documents/UDYAM_V06.pdf",
};

export const KINDS = [
  { id: "all", label: "All" }, { id: "order", label: "Orders" }, { id: "amendment", label: "Amendment" },
  { id: "certificate", label: "Certificates" }, { id: "invoice", label: "Invoices" }, { id: "email", label: "Emails" },
] as const;
export type Kind = (typeof KINDS)[number]["id"];

/** A name a person can read: "Purchase order P-401", not PO_P-401.pdf. */
export function fileTitle(f: SampleFile) {
  const base = f.id.split("/").pop()!.replace(/\.\w+$/, "");
  if (f.kind === "order") return `Purchase order ${base.replace(/^PO_/, "")}`;
  if (f.kind === "amendment") { const [, po, n] = /^AMD_(.+)_(\d+)$/.exec(base) ?? []; return `Amendment ${n} to order ${po}`; }
  if (f.kind === "certificate") return "Udyam certificate";
  if (f.kind === "invoice") return `Invoice ${base.replace(/^INV_/, "")}`;
  return f.title;
}
export const fileName = (id: string) => id.split("/").pop() ?? id;

/** The engine writes 2027-03-15 and its own words for an outcome; people read 15 Mar 2027 (as in report/Proof.tsx). */
export const read = (s: string) => s.replace(/\b\d{4}-\d\d-\d\d\b/g, (d) => day(d))
  .replace(/\(written agreement \((.*?)\)\)/, "from the written agreement, $1").replace(/\(no signed written agreement \((.*?)\)\)/, "as no agreement was signed: $1")
  .replace(/^ALLOWED: ₹0 disallowed/, "The whole bill can be deducted this year").replace(/^DISALLOWED: (₹[\d,]+) disallowed; s\.16 interest (₹[\d,]+)/, "$1 cannot be deducted this year, and $2 interest is owed")
  .replace(/^HELD: mixed activity\. Needs/, "Held. It needs").replace(/^(?!s\.\d)./, (c) => c.toUpperCase());

/** Causes before what follows from them: the rejection is read before the acceptance date it moves (as in report/Proof.tsx). */
export function inOrder(t: Pick<Trace, "nodes" | "edges">) {
  const left = [...t.nodes], done = new Set<string>(), out: Trace["nodes"] = [];
  while (left.length) {
    const k = left.findIndex((n) => t.edges.every((e) => e.to !== n.id || done.has(e.from) || !left.some((x) => x.id === e.from)));
    const [n] = left.splice(Math.max(0, k), 1);
    done.add(n.id); out.push(n);
  }
  return out;
}

export type Use = { quote: string; fact: string; bills: BillNo[] };
/** Every quote that was recorded as evidence, by file: the fact it supports and the bills whose answer rests on it. */
export const USES: Record<string, Use[]> = (() => {
  const out: Record<string, Use[]> = {};
  const add = (doc: string, quote: string, fact: string, b?: BillNo) => {
    const list = (out[doc] ??= []), u = list.find((x) => x.quote === quote);
    if (!u) list.push({ quote, fact, bills: b ? [b] : [] });
    else if (b && !u.bills.includes(b)) u.bills.push(b);
  };
  for (const [no, t] of Object.entries(CHAIN) as [BillNo, Trace][]) for (const n of t.nodes) for (const c of n.cite) if (c.quote) add(c.doc_id, c.quote, read(n.label), no);
  for (const f of Object.values(RECORD.facts)) for (const po of f.purchase_orders ?? []) for (const c of po.cite ?? [])
    if (c.quote) add(c.doc_id, c.quote, `Order ${po.po_no}: ${po.credit_days} days, ${po.signed ? "signed by the supplier" : "not signed by the supplier"}`);
  return out;
})();
export const billsOf = (doc: string) => [...new Set((USES[doc] ?? []).flatMap((u) => u.bills))].sort() as BillNo[];

/** The bill as the day line draws it, once from the accounts alone and once after the documents were read. */
export function asInvoice(b: SampleBill, pass: "first" | "final"): Invoice {
  const allocations = RECORD.allocations[b.no] ?? [], f = b.final;
  const first = pass === "first";
  const due = first ? b.first.due : f.due, accepted = first ? (b.first.due ? b.received : null) : f.accepted;
  const status = first ? b.first.status : f.status, disallowed = first ? (status === "DISALLOWED" ? b.amount : 0) : f.disallowed;
  return {
    invoice_no: b.no, vendor_id: b.supplier, status, reason: first ? null : f.reason, acceptance_date: accepted, due_date: due,
    disallowed_amount: disallowed, citations: [], amount: b.amount, credit_days: first ? (due ? daysBetween(b.received, due) : null) : f.days,
    allowed_amount: b.amount - disallowed, msmed_late: !!(due && b.paid && b.paid > due), unpaid_amount: b.paid ? 0 : b.amount,
    s16_interest: first ? 0 : f.interest, allocations,
  };
}
