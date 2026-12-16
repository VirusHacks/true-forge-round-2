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
export type Cite = Citation;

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

export type TraceNode = { id: string; kind: "evidence" | "fact" | "rule" | "figure"; label: string; cite: Citation[] };
export type Trace = {
  record: string;
  nodes: TraceNode[];
  edges: { from: string; to: string; rule: string }[];
  steps: string[];
};

/** One tool call the agent made through our MCP server (runs/<id>/trace.jsonl). */
export type TraceLine = { tool: string; args: Record<string, unknown>; chars_out: number; ms: number; at?: string; note?: string };

export type Stage = "new" | "started" | "computed" | "verified" | "released";

export type RunState = {
  case: string | null;
  stage: Stage;
  flagged: string[];
  recorded: string[];
  trace: TraceLine[];
  session?: string | null;
  timings?: Record<string, number>;
  result: { card: EvidenceCard | null; invoices: InvoiceRow[]; findings_hash: string } | null;
  filed?: { filed: boolean; form: string; at: string } | null;
  usage?: { session_id: string; seconds: number; input_tokens: number; cost_usd: number } | null;
  starting?: boolean;
  start_error?: string | null;
  busy?: boolean;
};

/** Errors keep the HTTP status and body, so a screen can tell "busy" from "broken" without reading the words. */
export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly body: Record<string, unknown> = {}) { super(message); }
}

export async function json<T>(res: Response): Promise<T> {
  const body = await res.json().catch(() => null);
  if (!res.ok || body === null) {
    throw new ApiError(body?.error ?? (res.status >= 500 ? "The desk's server is not answering. Check that the harness is running." : `The request failed (${res.status})`), res.status, body ?? {});
  }
  return body as T;
}

const get = <T>(url: string, signal?: AbortSignal) => fetch(url, { cache: "no-store", signal }).then((r) => json<T>(r));
const post = <T>(url: string, body: unknown) =>
  fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then((r) => json<T>(r));
const q = (params: Record<string, string | number | null | undefined>) => {
  const s = Object.entries(params).filter(([, v]) => v != null && v !== "").map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
  return s ? `?${s}` : "";
};

export const api = {
  cases: () => get<CaseInfo[]>("/api/cases"),
  active: () => get<{ case: string | null; stage: Stage; busy: boolean }>("/api/active-case"),
  load: (c: string, force = false) => post<{ case: string; stage: Stage }>("/api/active-case", { case: c, force }),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return fetch("/api/cases/upload", { method: "POST", body: form }).then((r) => json<{ case: string; fatal: string[]; held: string[] }>(r));
  },
  /** The verified result and the cost of the review under way. The tool log itself comes from `activity`. */
  run: (signal?: AbortSignal) => get<RunState>("/api/run?since=1000000", signal),
  startReview: (agent: string) => post<{ session_id: string }>("/api/start-review", { agent }),
  activity: (p: { run?: string | null; since?: number; epoch?: string | null }, signal?: AbortSignal) => get<Activity>(`/api/activity${q(p)}`, signal),
  investigation: (run?: string | null, signal?: AbortSignal) => get<Investigation>(`/api/investigation${q({ run })}`, signal),
  /** A document of the case that is open now, before any review has a run id. */
  docUrl: (path: string) => `/api/doc${q({ path })}`,
};

// ---- The live investigation: TrueForge's own event log beside the harness's own state (harness/telemetry.py) ----

export type ToolCall = { id: string; tool: string; server: string | null; args: Record<string, string | number | boolean>; quotes: number };
type Base = { n: number; id: string; at: string; thread: string | null; turn: string | null };
export type FeedEvent = Base & (
  | { kind: "turn"; status: "running" | "paused" | "done" | "cancelled" | "error" | string; text: string; tokens?: number | null; cost_usd?: number | null }
  | { kind: "agent"; status: "created"; title: string; task: string; parent: string | null; call: string | null }
  | { kind: "agent"; status: "done" | "error"; text: string }
  | { kind: "message"; text: string; calls: ToolCall[]; model: string | null; tokens_in: number | null; tokens_out: number | null }
  | { kind: "result"; call: string; ok: boolean; text?: string; chars: number; data?: Record<string, unknown> }
  | { kind: "approval"; status: "waiting"; calls: string[] }
  | { kind: "approval"; status: "allow" | "deny"; call: string; text: string }
  | { kind: "question"; status: "waiting" }
  | { kind: "compaction"; status: "started" | "finished" }
  | { kind: "model"; model: string | null }
);

export type Activity = {
  run: string | null; active: boolean; case: string | null; stage: Stage; busy?: boolean;
  starting: boolean; start_error: string | null;
  /** Seconds since 1970, like `now`: when the review was started from the app, or its run folder was created. */
  started: number | null;
  recorded: string[]; timings: Record<string, number>; hash: string | null;
  released: ({ released?: boolean; at?: string; total?: number } & Record<string, unknown>) | null;
  filed: ({ filed?: boolean; at?: string; form?: string } & Record<string, unknown>) | null;
  feed: { state: "none" | "live" | "error" | "gone"; error: string | null; session: string | null; epoch: string | null; from: number; next: number; events: FeedEvent[] };
  trace: TraceLine[];
  now: number;
};

export type LinkedDoc = { doc_id: string; label: string | null; kind: string; title: string; date: string | null; ocr: boolean;
  links: { via: string; value: string | null; record: string | null; page: number }[] };
export type BriefRecord = { id: string; status?: string; reason?: string | null; amount?: number; disallowed_amount?: number; due_date?: string | null; acceptance_date?: string | null };
export type BriefEntity = {
  id: string; row: Record<string, string>; flags: { code: string; text: string }[]; documents: LinkedDoc[]; records: BriefRecord[];
  profile: { score: number; band: number; reasons: string[]; risk_class: string; requires_vision: boolean; near_boundary: boolean;
    materiality?: { level?: string; amount?: number | null } & Record<string, unknown> } | null;
  recorded: boolean; facts: Facts | null;
};
export type Investigation = {
  run: string | null; stage: Stage; config?: Report["config"];
  graph?: { documents: number; links: number; linked_documents: number; unlinked_documents: number; shared_documents: number; build_ms: number; prefilter_skips: number };
  first_pass?: { disallowed_total: number; tax_effect: number; status_counts: Record<string, number>; disallowed: string[]; held: string[]; warnings: string[] } & Record<string, unknown>;
  entities: BriefEntity[];
  settled?: { id: string; row: Record<string, string>; documents: number; records: { id: string; status: string; reason: string | null }[] }[];
  entity_key?: string; records?: number; held_rows?: Record<string, unknown> | unknown[];
};

// ---- Past reviews ----

export type RunSummary = {
  id: string;
  case: string | null;
  case_id: string | null;
  company?: string | null;
  stage: string | null;
  updated_at: string | null;
  hash: string | null;
  totals: Record<string, number>;
  actions: string[];
  session: string | null;
};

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
    v3_buckets?: Record<"paid_within_45_days" | "paid_after_45_days" | "outstanding_within_45_days" | "outstanding_over_45_days", { count: number; amount: number }>;
    items: { supplier: string; vendor_id: string; pan: string | null; invoice_no: string; amount_due: number; due_since: string; reason_for_delay?: string; cite?: Cite[] }[];
    late_paid_items?: { supplier: string; vendor_id: string; pan: string | null; invoice_no: string; amount_paid: number; paid_on: string; days_from_acceptance: number; cite?: Cite[] }[] } | null;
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
  runs: (limit = 30) => get<RunSummary[]>(`/api/runs${q({ limit })}`),
  report: (run?: string | null) => get<Report>(`/api/report${q({ run })}`),
  trace: (run: string, id: string) => get<Trace>(`/api/trace${q({ run, id })}`),
  exportUrl: (run: string) => `/api/export${q({ run })}`,
  docUrl: (run: string, path: string) => `/api/doc${q({ run, path })}`,
};

// ---- Money and dates as people in India write them ----

export const inr = (n: number | null | undefined) =>
  n == null ? "–" : `${n < 0 ? "-" : ""}₹${Math.abs(Math.round(n)).toLocaleString("en-IN")}`;

const asDate = (iso: string) => new Date(iso.length <= 10 ? `${iso}T00:00:00` : iso);
export const day = (iso?: string | null, opts: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" }) => {
  if (!iso) return "–";
  const d = asDate(iso);
  return isNaN(+d) ? iso : d.toLocaleDateString("en-IN", opts);
};
export const dayShort = (iso?: string | null) => day(iso, { day: "numeric", month: "short" });
export const clock = (iso?: string | null) => {
  if (!iso) return "";
  const d = asDate(iso);
  return isNaN(+d) ? "" : d.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
};
export const daysBetween = (a: string, b: string) => Math.round((+asDate(b.slice(0, 10)) - +asDate(a.slice(0, 10))) / 86400000);
