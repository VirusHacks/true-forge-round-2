// Client workspaces: the year-round side of the app (harness/workspace, proxied under /api/clients).

export type Cite = { doc_id: string; page?: number; row?: string; quote?: string };

export type Item = {
  kind: "overdue" | "due_soon" | "needs_evidence" | "review_email" | "upcoming";
  key: string;
  vendor_id: string;
  vendor: string;
  year: string;
  invoice_no?: string;
  invoices?: string[];
  invoice_date?: string;
  amount: number;
  unpaid?: number;
  due_date?: string;
  days?: number;
  interest?: number;
  why: string;
  action: string;
  provisional?: boolean;
  reason?: string;
  can_mark_not_msme?: boolean;
  cite: Cite[];
};

export type Status = {
  as_of: string;
  checked_at: string;
  seconds: number;
  tax_year: { start: string; end: string; label: string };
  headline: {
    overdue_amount: number; overdue_count: number; due_soon_amount: number; due_soon_count: number;
    at_risk_year_end: number; tax_at_risk: number; interest_accrued: number; needs_evidence: number;
    unpaid_total: number; provisional: number;
  };
  items: Item[];
  upcoming: Item[];
  deadlines: { name: string; date: string; days: number }[];
  invoices: number;
  suppliers: number;
  documents: number;
  problems: string[];
  fatal: string[];
};

export type Ingest = {
  id: string;
  at: string;
  source: "email" | "upload" | "tally" | "app";
  status: "added" | "needs_attention" | "held_sender" | "nothing_new" | "failed" | "rejected" | "accepted";
  from?: string;
  subject?: string;
  accepts?: string;
  accepted?: boolean;
  added: { kind: "document" | "email"; path: string; original: string; duplicate: boolean; what: string }[];
  rows?: Record<string, { added: number; updated: number; unchanged: number }>;
  attention: string[];
  notes?: string[];
};

export type Sent = { name: string; at: string; kind: "alert" | "weekly"; to: string; subject: string; sent: boolean;
  note: string; provider?: string; webhook_sent?: boolean; webhook_note?: string; items?: number; skipped?: string };

export type Settings = {
  id: string; name: string; gstin: string; created: string; tax_rate: string; bank_rate: string;
  intake: { allowed_senders: string[] };
  alerts: { recipients: string[]; lead_days: number; send_hour: number; weekly_day: string; paused: boolean;
    webhook_url?: string };
  tally: { enabled: boolean; url: string; company: string; every_hours: number; receipt_date_from: string;
    unmarked_suppliers: string; last_sync?: string; last_attempt?: string; last_error?: string };
};

export type Client = {
  id: string;
  settings: Settings;
  intake_address: string | null;
  mailbox: boolean;
  smtp: boolean;
  mail_provider?: "resend" | "smtp" | null;
  status: Status | null;
  ingests: Ingest[];
  documents: { path: string; kind: "pdf" | "email"; ingest: string | null; original: string; bytes: number }[];
  outbox: Sent[];
  reviews: string[];
  review_years: { end: string; label: string; invoices: number }[];
  today: string;
};

export type NotificationItem = {
  id: string;
  client_id: string;
  client_name: string;
  rule_key: string;
  kind: "overdue" | "due_soon_3" | "due_soon_10" | "missing_doc" | "review_email" | "stale_books" | "msme1_window";
  severity: "critical" | "warning" | "info";
  invoice_no: string;
  vendor_id: string;
  vendor_name: string;
  title: string;
  body: string;
  amount: number;
  interest_daily: number;
  due_date: string;
  status: "unread" | "acked" | "snoozed" | "resolved";
  snooze_until: string | null;
  meta: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type NotificationsFeed = {
  unread: number;
  critical: number;
  total: number;
  storage: "neon" | "sqlite" | "local";
  items: NotificationItem[];
};

export type MonthBucket = {
  month: string;
  label: string;
  year: number;
  half: "H1" | "H2";
  invoices: number;
  billed: number;
  unpaid: number;
  overdue_count: number;
  overdue_amount: number;
  due_soon_count: number;
  held_count: number;
  status: "overdue" | "due_soon" | "held" | "clear" | "empty";
  is_current: boolean;
  is_future: boolean;
};

export type HalfSummary = {
  half: "H1" | "H2";
  period: string;
  due_date: string;
  days_to_due: number;
  invoices: number;
  overdue_count: number;
  overdue_amount: number;
  held_count: number;
  state: "action_needed" | "verify_docs" | "no_bills_yet" | "clear";
};

export type MonthlySummary = {
  tax_year: { start: string; end: string; label: string };
  as_of: string;
  months: MonthBucket[];
  msme1: { h1: HalfSummary; h2: HalfSummary };
  vendors: { vendor_id: string; vendor_name: string; gstin: string; udyam_number: string; msme_flag: string; msme_category: string }[];
};

export type ScanResult = {
  filename: string;
  ocr_used: boolean;
  ocr_meta: { engine?: string; agent?: string; model?: string; session_id?: string; cached?: boolean; cost_usd?: number } | null;
  extracted: {
    vendor_id: string; vendor_name: string; gstin: string; udyam_number: string; msme_flag: string;
    invoice_no: string; invoice_date: string; received_on: string; amount: number | ""; po_no: string; expense_type: string;
  };
  raw_text: string;
  warnings: string[];
};

export type TallyCompany = {
  name: string;
  guid: string;
  starting_from: string;
  books_from: string;
  ending_at: string;
  last_voucher_date: string;
};

export type TallyProbeResult = {
  ok: boolean;
  read_only: boolean;
  url: string;
  mode: "tally_xml" | "shared_folder" | "http_json" | "http_xml_get";
  voucher_method: string;
  files?: string[];
  latency_ms: number;
  company: string;
  companies: TallyCompany[];
  window: { start: string; end: string };
  voucher_dates: { earliest: string; latest: string } | null;
  counts: {
    ledgers: number;
    suppliers: number;
    suppliers_with_gstin: number;
    suppliers_with_msme: number;
    vouchers: number;
    purchases: number;
    payments: number;
    debit_notes: number;
    other_vouchers: number;
  };
  voucher_types: Record<string, number>;
  sample_suppliers: { name: string; gstin: string; udyam: string; msme_type: string }[];
  sample_vouchers: { type: string; number: string; date: string; party: string; reference: string }[];
  warnings: string[];
  notes: string[];
};

export type TallyExtractOptions = {
  url?: string;
  company?: string;
  start?: string;
  end?: string;
  save_connection?: boolean;
};

export type ClientSummary = {
  id: string; name: string; gstin: string; intake_address: string | null; checked_at: string | null;
  headline: Status["headline"] | null; last_ingest: string | null; tally: boolean;
};

async function json<T>(res: Response): Promise<T> {
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error ?? `Request failed (${res.status})`);
  return body as T;
}

const post = (url: string, body?: unknown, method = "POST") =>
  fetch(url, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });

const base = (id: string) => `/api/clients/${encodeURIComponent(id)}`;

export const clients = {
  list: () => fetch("/api/clients", { cache: "no-store" }).then((r) => json<ClientSummary[]>(r)),
  create: (b: { name: string; gstin: string; allowed_senders: string[]; recipients: string[] }) =>
    post("/api/clients", b).then((r) => json<Client>(r)),
  get: (id: string) => fetch(base(id), { cache: "no-store" }).then((r) => json<Client>(r)),
  save: (id: string, changes: Record<string, unknown>) => post(base(id), changes, "PATCH").then((r) => json<Client>(r)),
  upload: (id: string, files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append("file", f));
    return fetch(`${base(id)}/upload`, { method: "POST", body: form })
      .then((r) => json<{ ingests: Ingest[]; status: Status }>(r));
  },
  accept: (id: string, ingest: string) => post(`${base(id)}/ingests/${encodeURIComponent(ingest)}/accept`).then((r) => json<Ingest>(r)),
  check: (id: string) => post(`${base(id)}/check`).then((r) => json<Status>(r)),
  notify: (id: string, kind: "alerts" | "weekly") => post(`${base(id)}/notify`, { kind }).then((r) => json<{ sent: Sent[] }>(r)),
  tallyProbe: (id: string, opts?: Omit<TallyExtractOptions, "save_connection">) =>
    post(`${base(id)}/tally/probe`, opts ?? {}).then((r) => json<TallyProbeResult>(r)),
  sync: (id: string, opts?: TallyExtractOptions) =>
    post(`${base(id)}/tally/sync`, opts ?? {}).then((r) => json<Ingest>(r)),
  notMsme: (id: string, vendor: string, why: string) =>
    post(`${base(id)}/suppliers/${encodeURIComponent(vendor)}`, { msme_flag: "N", why }).then((r) => json<Ingest>(r)),
  review: (id: string, taxYearEnd: string) => post(`${base(id)}/review`, { tax_year_end: taxYearEnd }).then((r) => json<{ case: string }>(r)),
  mail: (id: string, name: string) =>
    fetch(`${base(id)}/outbox/${encodeURIComponent(name)}`).then((r) => json<{ subject: string; to: string; date: string; text: string; html: string }>(r)),
  docUrl: (id: string, path: string) => `${base(id)}/doc?path=${encodeURIComponent(path)}`,
  monthly: (id: string) => fetch(`${base(id)}/monthly`, { cache: "no-store" }).then((r) => json<MonthlySummary>(r)),
  markPaid: (id: string, body: { invoice_no: string; vendor_id?: string; paid_date?: string; amount?: number; reference_utr?: string }) =>
    post(`${base(id)}/invoices/mark-paid`, body).then((r) => json<{ entry_id: string; invoice_no: string; amount: number; status: Status }>(r)),
  addInvoice: (id: string, body: Record<string, unknown>) =>
    post(`${base(id)}/invoices/add`, body).then((r) => json<{ entry_id: string; vendor_id: string; invoice_no: string; status: Status }>(r)),
  scanInvoice: (id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return fetch(`${base(id)}/invoices/scan`, { method: "POST", body: form }).then((r) => json<ScanResult>(r));
  },
  notifications: (all = false) =>
    fetch(`/api/notifications${all ? "?all=1" : ""}`, { cache: "no-store" }).then((r) => json<NotificationsFeed>(r)),
  actNotification: (cid: string, nid: string, action: "ack" | "snooze" | "resolve" | "unread", days = 2) =>
    post(`/api/notifications/${encodeURIComponent(cid)}/${encodeURIComponent(nid)}`, { action, days }).then((r) => json<NotificationItem>(r)),
};
