// Types and calls for the harness API (served by the MCP server process, proxied under /api).

export type CaseInfo = {
  case: string;
  case_id: string;
  kind: string;
  company: string;
  vendors: number;
  invoices: number;
  documents: number;
  emails: number;
  edit: string | null;
};

export type Citation = { doc_id: string; page?: number; row?: string; quote?: string };

export type InvoiceRow = {
  invoice_no: string;
  vendor_id: string;
  status: string;
  reason: string | null;
  acceptance_date: string | null;
  due_date: string | null;
  disallowed_amount: number;
  citations: Citation[];
};

export type EvidenceCard = {
  kpis: Record<string, string>;
  status_counts: Record<string, number>;
  changed: { invoice: string; vendor: string; was: string; now: string; disallowed: string; sources: string }[];
  held: { vendor: string; reason: string; invoices: string; resolve_with: string }[];
  payment_batch: { items: number; total: string };
  statutory_return?: { form: string; title: string; period: string; due_by: string; late_at_review: boolean;
    items: number; total_due: number; not_included_held_invoices: number };
};

export type Trace = {
  record: string;
  nodes: { id: string; kind: "evidence" | "fact" | "rule" | "figure"; label: string; cite: Citation[] }[];
  edges: { from: string; to: string; rule: string }[];
  steps: string[];
};

export type RunState = {
  case: string;
  stage: "new" | "started" | "computed" | "verified" | "released";
  flagged: string[];
  recorded: string[];
  trace: { tool: string; args: Record<string, unknown>; chars_out: number; ms: number }[];
  result: { card: EvidenceCard | null; invoices: InvoiceRow[]; findings_hash: string } | null;
  filed?: { filed: boolean; form: string; at: string } | null;
  usage?: { session_id: string; seconds: number; input_tokens: number; cost_usd: number } | null;
};

async function json<T>(res: Response): Promise<T> {
  const body = await res.json();
  if (!res.ok) throw new Error(body.error ?? `Request failed (${res.status})`);
  return body as T;
}

export const api = {
  cases: () => fetch("/api/cases").then((r) => json<CaseInfo[]>(r)),
  load: (c: string, force = false) =>
    fetch("/api/active-case", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ case: c, force }),
    }).then((r) => json<{ case: string; stage: string }>(r)),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return fetch("/api/cases/upload", { method: "POST", body: form }).then((r) =>
      json<{ case: string; fatal: string[]; held: string[] }>(r),
    );
  },
  run: () => fetch("/api/run", { cache: "no-store" }).then((r) => json<RunState>(r)),
  startReview: (agent: string) =>
    fetch("/api/start-review", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ agent }),
    }).then((r) => json<{ session_id: string }>(r)),
  trace: (id: string) => fetch(`/api/trace?id=${encodeURIComponent(id)}`, { cache: "no-store" }).then((r) => json<Trace>(r)),
  docUrl: (path: string) => `/api/doc?path=${encodeURIComponent(path)}`,
};
