"use client";

// Small pieces shared by the client list and one client's file.
import { clock, day } from "@/lib/api";

export type Got<T> = { data?: T; error?: string };
export const got = <T,>(p: Promise<T>): Promise<Got<T>> => p.then((data) => ({ data }), (e) => ({ error: (e as Error).message }));

/** Addresses typed into one box, separated by commas, spaces or new lines. */
export const split = (s: string) => s.split(/[\s,;]+/).map((x) => x.trim()).filter(Boolean);

// The same checks the server makes, so a mistake is shown beside its field before anything is sent.
export const GSTIN = /^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]$/;
export const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
export const SENDER = /^(?:[^@\s]+@[^@\s]+\.[^@\s]+|@[^@\s]+\.[^@\s]+)$/;

export const badGstin = (v: string) => (v && !GSTIN.test(v.trim().toUpperCase()) ? "A GSTIN has 15 characters, such as 27AAACZ1234B1Z5." : "");
export const badSenders = (v: string) => {
  const wrong = split(v).filter((x) => !SENDER.test(x));
  return wrong.length ? `${wrong.map((w) => `“${w}”`).join(", ")} ${wrong.length === 1 ? "is" : "are"} not an address or @domain.` : "";
};
export const badEmails = (v: string) => {
  const wrong = split(v).filter((x) => !EMAIL.test(x));
  return wrong.length ? `${wrong.map((w) => `“${w}”`).join(", ")} ${wrong.length === 1 ? "is" : "are"} not an email address.` : "";
};

/** "15 Dec 2026, 6:48 pm" */
export const stamp = (iso?: string | null) => (iso ? `${day(iso)}, ${clock(iso)}` : "–");

/** Days from a due date, in words: "5 days late", "today", "in 3 days". */
export function when(days?: number | null) {
  if (days == null) return "";
  if (days < 0) return `${-days} ${days === -1 ? "day" : "days"} late`;
  if (days === 0) return "due today";
  return `in ${days} ${days === 1 ? "day" : "days"}`;
}

export const sentence = (s: string) => {
  const t = s.trim();
  return t ? `${t[0].toUpperCase()}${t.slice(1)}${/[.?]$/.test(t) ? "" : "."}` : "";
};

/** A field with its label, its hint and its error tied together for screen readers. */
export function Field({ id, label, hint, error, children, wide }: {
  id: string; label: React.ReactNode; hint?: React.ReactNode; error?: string; children: React.ReactNode; wide?: boolean;
}) {
  return (
    <div className={`field cl-field ${wide ? "wide" : ""}`}>
      <label className="lbl" htmlFor={id}>{label}</label>
      {children}
      {hint && <small id={`${id}-hint`}>{hint}</small>}
      {error && <span className="err" id={`${id}-err`}>{error}</span>}
    </div>
  );
}

/** aria props for an input inside Field */
export const tie = (id: string, error?: string, hint?: boolean) => ({
  id, "aria-invalid": error ? true : undefined,
  "aria-describedby": [error ? `${id}-err` : "", hint ? `${id}-hint` : ""].filter(Boolean).join(" ") || undefined,
});
