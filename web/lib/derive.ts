// Small views over one review, shared by the client pages.
import type { Invoice, Report } from "@/lib/api";

export type Supplier = {
  id: string;
  name: string;
  gstin: string;
  udyam: string;
  category: string;
  invoices: Invoice[];
  disallowed: number;
  held: number;
  interest: number;
  investigated: boolean;
};

export function suppliers(r: Report): Supplier[] {
  const byVendor = new Map<string, Invoice[]>();
  for (const inv of r.result.invoices) byVendor.set(inv.vendor_id, [...(byVendor.get(inv.vendor_id) ?? []), inv]);
  return r.entities.map((e) => {
    const id = e[r.entity_key];
    const invs = byVendor.get(id) ?? [];
    const f = r.facts[id];
    return {
      id,
      name: e.vendor_name ?? id,
      gstin: e.gstin ?? "",
      udyam: f?.certificate?.udyam_number ?? e.udyam_number ?? "",
      category: f?.certificate?.present ? f.certificate.category ?? "" : (e.msme_category || (e.msme_flag === "Y" ? "MSME (no certificate)" : "Not MSME")),
      invoices: invs,
      disallowed: invs.reduce((a, i) => a + (i.disallowed_amount || 0), 0),
      held: invs.filter((i) => i.status === "HELD").length,
      interest: invs.reduce((a, i) => a + (i.s16_interest || 0), 0),
      investigated: f?.source === "agent",
    };
  });
}

export const names = (r: Report) => new Map(r.entities.map((e) => [e[r.entity_key], e.vendor_name ?? e[r.entity_key]]));

export const STATUS: Record<string, [string, string]> = {
  ALLOWED: ["Allowed", "var(--allowed)"],
  PARTLY_DISALLOWED: ["Partly disallowed", "#d9822b"],
  DISALLOWED: ["Disallowed", "var(--margin)"],
  HELD: ["Held for a document", "var(--held)"],
  CAPITAL: ["Capital purchase", "#5b6b9a"],
  OUT_OF_SCOPE: ["Not an MSME purchase", "#9aa7b2"],
};

/** "2: A1, A2" from the evidence card becomes "A1, A2". */
export const invoiceList = (s: string) => s.replace(/^\d+:\s*/, "");

export const released = (r: Report, action: string) => r.ledger.find((l) => l.action === action);
