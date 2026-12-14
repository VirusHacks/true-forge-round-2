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
  note: string; items?: number; skipped?: string };

export type Settings = {
  id: string; name: string; gstin: string; created: string; tax_rate: string; bank_rate: string;
  intake: { allowed_senders: string[] };
  alerts: { recipients: string[]; lead_days: number; send_hour: number; weekly_day: string; paused: boolean };
  tally: { enabled: boolean; url: string; company: string; every_hours: number; receipt_date_from: string;
    unmarked_suppliers: string; last_sync?: string; last_attempt?: string; last_error?: string };
};

export type Client = {
  id: string;
  settings: Settings;
  intake_address: string | null;
  mailbox: boolean;
  smtp: boolean;
  status: Status | null;
  ingests: Ingest[];
  documents: { path: string; kind: "pdf" | "email"; ingest: string | null; original: string; bytes: number }[];
  outbox: Sent[];
  reviews: string[];
  review_years: { end: string; label: string; invoices: number }[];
  today: string;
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
  sync: (id: string) => post(`${base(id)}/tally/sync`).then((r) => json<Ingest>(r)),
  notMsme: (id: string, vendor: string, why: string) =>
    post(`${base(id)}/suppliers/${encodeURIComponent(vendor)}`, { msme_flag: "N", why }).then((r) => json<Ingest>(r)),
  review: (id: string, taxYearEnd: string) => post(`${base(id)}/review`, { tax_year_end: taxYearEnd }).then((r) => json<{ case: string }>(r)),
  mail: (id: string, name: string) =>
    fetch(`${base(id)}/outbox/${encodeURIComponent(name)}`).then((r) => json<{ subject: string; to: string; date: string; text: string; html: string }>(r)),
  docUrl: (id: string, path: string) => `${base(id)}/doc?path=${encodeURIComponent(path)}`,
};
