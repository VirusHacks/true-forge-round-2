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

/** One tool call the agent made through our MCP server (runs/<id>/trace.jsonl). */
export type TraceLine = { tool: string; args: Record<string, unknown>; chars_out: number; ms: number; at?: string; note?: string };

export type RunState = {
  case: string;
  stage: "new" | "started" | "computed" | "verified" | "released";
  flagged: string[];
  recorded: string[];
  trace: TraceLine[];
  trace_total?: number;
  trace_from?: number;
  session?: string | null;
  timings?: Record<string, number>;
  result: { card: EvidenceCard | null; invoices: InvoiceRow[]; findings_hash: string } | null;
  filed?: { filed: boolean; form: string; at: string } | null;
  usage?: { session_id: string; seconds: number; input_tokens: number; cost_usd: number } | null;
  starting?: boolean;
  start_error?: string | null;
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
  run: (since?: number) =>
    fetch(`/api/run${since != null ? `?since=${since}` : ""}`, { cache: "no-store" }).then((r) => json<RunState>(r)),
  active: () => fetch("/api/active-case", { cache: "no-store" }).then((r) => json<{ case: string | null; stage: string; busy: boolean }>(r)),
  startReview: (agent: string) =>
    fetch("/api/start-review", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ agent }),
    }).then((r) => json<{ session_id: string }>(r)),
  trace: (id: string) => fetch(`/api/trace?id=${encodeURIComponent(id)}`, { cache: "no-store" }).then((r) => json<Trace>(r)),
  docUrl: (path: string) => `/api/doc?path=${encodeURIComponent(path)}`,
};

// ---- Past reviews (the client-facing pages read one verified review at a time) ----

export type RunSummary = {
  id: string;
  case: string | null;
  case_id: string | null;
  stage: string | null;
  updated_at: string | null;
  hash: string | null;
  totals: Record<string, number>;
  actions: string[];
  session: string | null;
};

export type Cite = Citation;
export type Invoice = InvoiceRow & {
  amount: number;
  credit_days: number | null;
  allowed_amount: number;
  msmed_late: boolean;
  unpaid_amount: number;
  s16_interest: number;
  allocations: [string, string, number][];
};

export type Facts = {
  vendor_id: string;
  source: "agent" | "deterministic";
  certificate?: { present: boolean; udyam_number?: string; category?: string; registered_on?: string;
    nic_codes?: string[]; cite?: Cite[] };
  purchase_orders?: { po_no: string; credit_days: number; signed: boolean; cite?: Cite[] }[];
  amendments?: { po_no: string; effective: string; credit_days: number; signed: boolean; cite?: Cite[] }[];
  objections?: { invoice_no: string; raised_on: string; removed_on?: string | null; cite_raised?: Cite; cite_removed?: Cite }[];
  quarantine?: { doc_id: string; reason: string } | null;
};

export type Report = RunSummary & {
  active: boolean;
  config: { case_id?: string; company?: { name?: string; gstin?: string }; tax_year?: { start: string; end: string };
    as_of?: string; tax_rate?: number };
  result: { disallowed_total: number; tax_effect: number; s16_interest_total: number; invoices: Invoice[] };
  ui: { card: EvidenceCard; invoices: InvoiceRow[]; findings_hash: string };
  batch: { items: { invoice_no: string; vendor_id: string; amount: number; due_date: string }[]; total: number;
    tax_audit_schedule?: { section: string; disallowed_invoices: number; disallowed_total: number; tax_effect: number;
      s16_interest_memo: number } };
  filing: { form: string; version?: string; title: string; period: string; due_by: string; late_at_review: boolean;
    filing_required?: boolean; total_due: number; not_included_held_invoices: number;
    v3_buckets?: Record<string, { count: number; total_amount: number }>;
    items: { supplier: string; vendor_id: string; pan: string | null;
      invoice_no: string; amount_due: number; due_since: string }[] } | null;
  ledger: { action: string; at: string; hash: string; total?: number; form?: string }[];
  facts: Record<string, Facts>;
  entities: Record<string, string>[];
  entity_key: string;
  routing: RouteDecision[];
  trace?: TraceLine[];
  timings?: Record<string, number>;
  changed?: (InvoiceRow & { was: string })[];
};

export type RouteDecision = {
  at: string; thread: "main" | "subagent" | "vision"; entity: string | null; difficulty: number | null; band: number | null;
  tier: number; model: string; provider?: string | null; risk_class?: string; materiality?: string;
  exposure_amount?: number | null; requires_vision?: boolean;
  served_by: string | null; refusals: number; reasons: string[]; attempts: string[];
  prompt_tokens: number | null; completion_tokens: number | null; cost_usd: number | null; seconds: number;
};

export const reports = {
  runs: (limit = 30) => fetch(`/api/runs?limit=${limit}`, { cache: "no-store" }).then((r) => json<RunSummary[]>(r)),
  report: (run?: string) =>
    fetch(`/api/report${run ? `?run=${encodeURIComponent(run)}` : ""}`, { cache: "no-store" }).then((r) => json<Report>(r)),
  exportUrl: (run: string) => `/api/export?run=${encodeURIComponent(run)}`,
  docUrl: (run: string, path: string) => `/api/doc?run=${encodeURIComponent(run)}&path=${encodeURIComponent(path)}`,
  trace: (run: string, id: string) =>
    fetch(`/api/trace?run=${encodeURIComponent(run)}&id=${encodeURIComponent(id)}`, { cache: "no-store" }).then((r) => json<Trace>(r)),
};

export const inr = (n: number | null | undefined) =>
  n == null ? "—" : `₹${Math.round(n).toLocaleString("en-IN")}`;

export const day = (iso?: string | null) => {
  if (!iso) return "—";
  const d = new Date(iso.length <= 10 ? `${iso}T00:00:00` : iso);
  return isNaN(+d) ? iso : d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
};
