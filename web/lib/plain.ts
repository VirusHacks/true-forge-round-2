// The engine's codes in words a person outside finance can follow. Every code it can emit has an entry; an unknown one
// falls back to its own name, so nothing is ever hidden.
import type { BriefEntity, Citation, LinkedDoc } from "@/lib/api";

export const REASON: Record<string, string> = {
  NOT_MICRO_SMALL: "The supplier is not a micro or small enterprise",
  TRADER: "The supplier buys and resells; the rule covers makers and service providers",
  REGISTERED_AFTER_ACCEPTANCE: "The supplier registered as an MSME after this delivery",
  MIXED_ACTIVITY: "The certificate lists both making and trading, so it is unclear which this was",
  MISSING_CERTIFICATE: "There is no MSME certificate on file",
  ID_MISMATCH: "The certificate does not match the supplier in the books",
  CONFLICTING_TERMS: "Two documents disagree on the payment days",
  OBJECTION_UNRESOLVED: "The goods were rejected, and nothing shows the problem was fixed",
  QUARANTINED_DOCUMENT: "A document was set aside as unsafe to rely on",
  MISSING_ACCEPTANCE_DATE: "The books have no delivery date",
  DUPLICATE_RECEIPT: "The books have two delivery rows for one bill",
  DUPLICATE_INVOICE: "The same bill number appears twice",
  UNKNOWN_VENDOR: "The supplier is missing from the supplier list",
  INVALID_ROW: "The bill's row in the ledger cannot be read",
  PAYMENT_ROW_INVALID: "A payment row for this bill cannot be read",
  PAYMENT_UNPLACEABLE: "A payment to this supplier cannot be matched to a bill",
  INVALID_VENDOR_RECORD: "The supplier's row cannot be read",
  IMPLAUSIBLE_DATE: "A date is later than the day of the review",
  CREDIT_EXCEEDS_INVOICE: "The credit notes are larger than the bill",
  DUPLICATE_PAYMENT: "The same payment appears twice",
  PAYMENT_WRONG_VENDOR: "A payment names another supplier's bill",
};
export const reasonText = (code: string | null | undefined) =>
  !code ? "" : REASON[code] ?? code.replace(/_/g, " ").toLowerCase().replace(/^./, (c) => c.toUpperCase());

/** Why code could not settle a supplier by itself. */
const FLAG: Record<string, string> = {
  OBJECTION_CANDIDATE: "An email may be a written rejection, which changes when the clock starts",
  TERMS_CANDIDATE: "An email may change the agreed payment days",
  CORRESPONDENCE: "An email about one of its bills has to be read",
  MISSING_CERTIFICATE: "No MSME certificate was found",
  CONFLICTING_TERMS: "Two orders with the same number disagree",
  UNREAD_PO: "An order's payment terms are in words code could not read",
  UNREAD_AMENDMENT: "An amendment's terms are in words code could not read",
  UNREAD_FIELDS: "Its certificate has details code could not read",
  SCANNED_DOCUMENT: "A page is a scan and has to be read by eye",
  DOCUMENT_NOTE: "A document carries a note that has to be read",
  PAYMENT_CLAIM: "An email claims a payment the books do not show",
  INJECTION: "A document contains instructions aimed at the AI",
  CERTIFICATE_HISTORY: "Its certificate lists more than one size or year",
};
export function flagReasons(e: Pick<BriefEntity, "flags">): { code: string; text: string; n: number }[] {
  const seen = new Map<string, { code: string; text: string; n: number }>();
  for (const f of e.flags) {
    const x = seen.get(f.code);
    if (x) x.n++;
    else seen.set(f.code, { code: f.code, n: 1, text: FLAG[f.code] ?? f.text });
  }
  return [...seen.values()];
}

export const fileName = (id: string) => id.split("/").pop() ?? id;
export const isDocument = (id: string) => id.includes("/");

/** The few words that tie a file to a supplier. */
export const LINK: Record<string, string> = {
  gstin: "GSTIN", po_no: "order number", doc_no: "bill number", udyam_number: "Udyam number", vendor_name: "supplier name", pan: "PAN",
};

export function docTitle(d: Pick<LinkedDoc, "doc_id" | "kind" | "label" | "title">) {
  if (d.kind === "email") return d.title || fileName(d.doc_id);
  const label = d.label?.replace(/\(.*\)/, "").trim();
  return label ? label.replace(/^PO\b/, "Order").replace(/^Purchase order$/i, "Order") : fileName(d.doc_id);
}

const TABLE: Record<string, string> = { "ledger.csv": "Ledger", "grn.csv": "Goods receipts", "vendor_master.csv": "Supplier list" };
export const tableName = (id: string) => TABLE[fileName(id)] ?? fileName(id);
export const citeLabel = (c: Citation) =>
  c.row ? `${tableName(c.doc_id)}, ${c.row}` : `${fileName(c.doc_id)}${c.page && c.page > 1 ? `, page ${c.page}` : ""}`;

/** "D1: DISALLOWED → ALLOWED" from the harness, as parts. */
export function parseChange(s: string): { id: string; was: string; wasReason?: string; now: string; nowReason?: string } | null {
  const m = /^(.*?):\s*([A-Z_]+)(?:\/([A-Z_]+))?\s*(?:→|->)\s*([A-Z_]+)(?:\/([A-Z_]+))?/.exec(s);
  return m ? { id: m[1], was: m[2], wasReason: m[3], now: m[4], nowReason: m[5] } : null;
}

export const seconds = (ms: number) => {
  const s = Math.max(0, ms / 1000);
  if (s < 10) return `${s.toFixed(1)} s`;
  if (s < 60) return `${Math.round(s)} s`;
  return `${Math.floor(s / 60)} min ${String(Math.round(s % 60)).padStart(2, "0")} s`;
};

/** Why the harness sent an agent's answer back, one plain line per problem. The exact reply stays in the developer view. */
export function refusalLines(answer: string | undefined): string[] {
  const lines = (answer ?? "").split("\n").map((l) => l.trim());
  const items = lines.filter((l) => l.startsWith("- ")).map((l) => l.slice(2));
  const say = (l: string): string => {
    const quote = /quote not found on the cited page: ['"](.*?)['"]?$/.exec(l)?.[1];
    if (quote) return `These words are not on the page it named: \u201C${quote.slice(0, 70)}${quote.length > 70 ? "\u2026" : ""}\u201D`;
    if (/is not a file in this case/.test(l)) return "It named a file that is not in this case";
    if (/quote the exact text/.test(l)) return "It gave no quote for a fact";
    if (/belongs to another supplier/.test(l)) return "It quoted another supplier's document";
    if (/so it is not missing/.test(l)) return "It called the certificate missing, but the certificate is on file";
    if (/is a purchase order, not an amendment/.test(l)) return "It recorded an order as an amendment";
    if (/instructions addressed to an AI/.test(l)) return "It did not set aside a document that gives orders to the AI";
    if (/cite_raised and cite_removed have the same sender|\(the supplier\)/.test(l)) return "It took the supplier's own email for the buyer's rejection";
    if (/recorded as not agreed/.test(l)) return "It has to decide whether both sides agreed to the new terms";
    if (/must be a date/.test(l)) return "It wrote a date in a form that cannot be read";
    if (/quarantine is only for/.test(l)) return "It set aside a document that is safe to use";
    if (/is not an invoice of/.test(l)) return "It named a bill that is not this supplier's";
    if (/is required when the certificate is present|needs at least one citation|needs cite_raised/.test(l)) return "It left out a detail or a quote that is required";
    if (/page \d+ does not exist/.test(l)) return "It named a page that does not exist";
    return l.length > 170 ? `${l.slice(0, 168)}\u2026` : l;
  };
  const out = [...new Set((items.length ? items : lines.filter(Boolean).slice(0, 2)).map(say))];
  return out.length ? out : ["The harness refused the answer"];
}

const ONES = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];
export const count = (n: number, cap = false) => {
  const w = ONES[n] ?? n.toLocaleString("en-IN");
  return cap ? w[0].toUpperCase() + w.slice(1) : w;
};
