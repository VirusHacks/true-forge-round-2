"use client";

// The building blocks every page is made of: the ledger page and its margin, figures, status seals, tabs, messages.
import { AlertTriangle, ArrowLeft, Check, ChevronRight, CircleAlert, Info, PenLine, Search } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef } from "react";
import { HelpTip, type GlossaryKey } from "@/components/Guide";
import { StatusIcon } from "@/components/icons";
import { inr } from "@/lib/api";

export function Page({ children, plain, className = "" }: { children: React.ReactNode; plain?: boolean; className?: string }) {
  return <main id="main" tabIndex={-1} className={`page ${plain ? "plain" : ""} ${className}`}>{children}</main>;
}

/** Page title. The margin holds where you came from; the actions sit on the title's baseline. */
export function Head({ back, margin, title, children, actions }: {
  back?: { href: string; label: string }; margin?: React.ReactNode; title: React.ReactNode; children?: React.ReactNode; actions?: React.ReactNode;
}) {
  return (
    <header className="head">
      {(back || margin) ? (
        <div className="head-margin">
          {back && <Link href={back.href} className="crumb"><ArrowLeft size={14} aria-hidden="true" />{back.label}</Link>}
          {margin}
        </div>
      ) : <span className="head-none" />}
      <div className="head-main">
        <div className="head-text"><h1>{title}</h1>{children}</div>
        {actions && <div className="head-actions no-print">{actions}</div>}
      </div>
    </header>
  );
}

/** A ruled section: its name and a note in the margin, its content on the page. */
export function Section({ title, note, help, action, children, id, tour, className = "" }: {
  title: React.ReactNode; note?: React.ReactNode; help?: GlossaryKey; action?: React.ReactNode; children: React.ReactNode;
  id?: string; tour?: string; className?: string;
}) {
  const label = useId();
  return (
    <section className={`sec ${className}`} id={id} data-tour={tour} aria-labelledby={label}>
      <div className="sec-h">
        <h2 id={label}>{title}{help && <> <HelpTip glossary={help} /></>}</h2>
        {note && <p>{note}</p>}
        {action && <div className="sec-act no-print">{action}</div>}
      </div>
      <div className="sec-b">{children}</div>
    </section>
  );
}

export function Fig({ label, value, note, help, tone }: {
  label: string; value: React.ReactNode; note?: React.ReactNode; help?: GlossaryKey; tone?: "bad" | "ok" | "hold" | "person";
}) {
  return (
    <div className="fig">
      <span className="fig-l">{label}{help && <HelpTip glossary={help} />}</span>
      <span className="fig-v" style={tone ? { color: `var(--${tone})` } : undefined}>{value}</span>
      {note && <span className="fig-n">{note}</span>}
    </div>
  );
}

/** Every outcome: one seal, one plain word, one sentence. */
export const STATUS: Record<string, { label: string; plain: string; color: string; tag: string }> = {
  ALLOWED: { label: "Allowed", plain: "Paid in time, or paid before the year closed. The expense counts this year.", color: "var(--ok-mark)", tag: "ok" },
  DISALLOWED: { label: "Disallowed", plain: "Not paid by its due date, and still unpaid when the year closed. The expense counts in the year it is paid.", color: "var(--bad-mark)", tag: "bad" },
  PARTLY_DISALLOWED: { label: "Partly disallowed", plain: "Part was paid before the year closed. Only the rest waits.", color: "var(--part)", tag: "part" },
  HELD: { label: "Held", plain: "Cannot be decided until a missing or doubtful document is settled.", color: "var(--hold-mark)", tag: "" },
  CAPITAL: { label: "Capital purchase", plain: "Buying an asset is not a yearly expense, so this rule does not apply.", color: "var(--cap-mark)", tag: "cap" },
  OUT_OF_SCOPE: { label: "Not covered", plain: "The supplier is not a micro or small manufacturer or service provider, so this rule does not apply.", color: "var(--out-mark)", tag: "" },
};

export function Mark({ status, short: compact, size }: { status: string; short?: boolean; size?: number }) {
  const s = STATUS[status];
  return (
    <span className={`mark s-${status}`} title={s?.plain}>
      <StatusIcon status={status} size={size} />
      {compact ? <span className="sr">{s?.label ?? status}</span> : s?.label ?? status.replace(/_/g, " ").toLowerCase()}
    </span>
  );
}

/** Money in pencil is provisional. Money in ink, with the double rule, has been calculated and checked by code. */
export function Money({ value, state, exact = true }: { value: number | null | undefined; state?: "pencil" | "settled"; exact?: boolean }) {
  return <span className={`money ${state ?? ""}`} title={exact ? undefined : inr(value)}>{exact ? inr(value) : short(value)}</span>;
}

export function Tabs<T extends string>({ tabs, value, onChange, label, className = "tabs", item = "tab", panel }: {
  tabs: { id: T; label: string; count?: number | string | null }[]; value: T; onChange: (t: T) => void; label: string;
  className?: string; item?: string; panel?: string;
}) {
  const list = useRef<HTMLDivElement>(null);
  const move = (e: React.KeyboardEvent) => {
    const i = tabs.findIndex((t) => t.id === value);
    const to = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : null;
    if (to === null) return;
    e.preventDefault();
    const next = tabs[(to + tabs.length) % tabs.length];
    onChange(next.id);
    list.current?.querySelector<HTMLElement>(`[data-tab="${next.id}"]`)?.focus();
  };
  useEffect(() => {                                                         // on a narrow screen the open tab may sit past the edge
    const el = list.current, tab = el?.querySelector<HTMLElement>(`[data-tab="${value}"]`);
    if (el && tab && el.scrollWidth > el.clientWidth) el.scrollTo({ left: tab.offsetLeft - el.offsetLeft - (el.clientWidth - tab.offsetWidth) / 2 });
  }, [value]);
  return (
    <div className={className} role="tablist" aria-label={label} ref={list} onKeyDown={move}>
      {tabs.map((t) => (
        <button key={t.id} type="button" role="tab" data-tab={t.id} id={`tab-${t.id}`} className={item} aria-selected={value === t.id}
          aria-controls={panel} tabIndex={value === t.id ? 0 : -1} onClick={() => onChange(t.id)}>
          {t.label}{t.count != null && t.count !== "" && <small>{t.count}</small>}
        </button>
      ))}
    </div>
  );
}

/** A few filters over the same list. */
export function Seg<T extends string>({ items, value, onChange, label }: {
  items: { id: T; label: string; count?: number }[]; value: T; onChange: (t: T) => void; label: string;
}) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {items.map((i) => (
        <button key={i.id} type="button" aria-pressed={value === i.id} onClick={() => onChange(i.id)}>
          {i.label}{i.count != null && <small>{i.count.toLocaleString("en-IN")}</small>}
        </button>
      ))}
    </div>
  );
}

export function SearchBox({ value, onChange, label, placeholder }: { value: string; onChange: (v: string) => void; label: string; placeholder?: string }) {
  return (
    <label className="search">
      <span className="sr">{label}</span>
      <Search size={16} aria-hidden="true" />
      <input className="input" type="search" value={value} placeholder={placeholder ?? label} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

export function Loading({ label, hint, mid }: { label: string; hint?: string; mid?: boolean }) {
  return (
    <div className={`loading ${mid ? "mid" : ""}`} role="status">
      <span className="sewing" aria-hidden="true" />
      <span>{label}</span>
      {hint && <small>{hint}</small>}
    </div>
  );
}

export function Skeleton({ h = 18, w = "100%", n = 1 }: { h?: number; w?: number | string; n?: number }) {
  return (
    <div className="stack" style={{ gap: 10 }} aria-hidden="true">
      {Array.from({ length: n }, (_, i) => <div key={i} className="skel" style={{ height: h, width: w }} />)}
    </div>
  );
}

export function Empty({ title, children, action }: { title: string; children?: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      {children && <p>{children}</p>}
      {action && <div className="row">{action}</div>}
    </div>
  );
}

const NOTE_ICON = { info: Info, bad: CircleAlert, hold: AlertTriangle, ok: Check, person: PenLine } as const;

export function Note({ tone = "info", title, children, action, live }: {
  tone?: keyof typeof NOTE_ICON; title: React.ReactNode; children?: React.ReactNode; action?: React.ReactNode; live?: boolean;
}) {
  const Icon = NOTE_ICON[tone];
  return (
    <div className={`note ${tone}`} role={tone === "bad" ? "alert" : live ? "status" : undefined}>
      <Icon size={18} aria-hidden="true" />
      <div><b>{title}</b>{children && (typeof children === "string" ? <p>{children}</p> : children)}</div>
      {action && <div className="note-act">{action}</div>}
    </div>
  );
}

/** A request that failed is never shown as an empty list: say so, and offer the retry. */
export function Failed({ what, error, retry }: { what: string; error: string; retry?: () => void }) {
  return (
    <Note tone="bad" title={`${what} could not be loaded`} action={retry && <button type="button" className="btn sm" onClick={retry}>Try again</button>}>
      <p>{error}</p>
    </Note>
  );
}

export function More({ label, children, open }: { label: React.ReactNode; children: React.ReactNode; open?: boolean }) {
  return (
    <details className="more" open={open}>
      <summary><ChevronRight size={15} aria-hidden="true" />{label}</summary>
      {children}
    </details>
  );
}

/** Short Indian money for charts and tiles: ₹1.44 Cr, ₹3.6 L, ₹45,000. The exact amount is always one hover or click away. */
export function short(n: number | null | undefined) {
  if (n == null) return "–";
  const a = Math.abs(n), sign = n < 0 ? "-" : "";
  const trim = (x: string) => x.replace(/\.?0+$/, "");
  if (a >= 1e7) return `${sign}₹${trim((a / 1e7).toFixed(2))} crore`;
  if (a >= 1e5) return `${sign}₹${trim((a / 1e5).toFixed(2))} lakh`;
  return `${sign}₹${Math.round(a).toLocaleString("en-IN")}`;
}

export const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;

/** "₹3,50,000 of three" reads badly with a bare code: MIXED_ACTIVITY becomes "mixed activity". */
export const words = (code: string | null | undefined) => (code ? code.replace(/_/g, " ").toLowerCase() : "");

export function initials(s: string) {
  return s.split(/[\s@.]+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join("");
}
