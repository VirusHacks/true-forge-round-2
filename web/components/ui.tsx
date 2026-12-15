"use client";

// Small building blocks shared by every page: header, cards, KPI tiles, status badges, tabs, loading states.
import { useEffect, useState } from "react";
import { HelpTip, type GlossaryKey } from "@/components/Guide";

export function PageHeader({ eyebrow, title, sub, actions }: {
  eyebrow?: React.ReactNode; title: React.ReactNode; sub?: React.ReactNode; actions?: React.ReactNode;
}) {
  return (
    <header className="ph">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {sub && <p className="sub">{sub}</p>}
      </div>
      {actions && <div className="ph-actions">{actions}</div>}
    </header>
  );
}

export function Card({ title, sub, actions, children, className = "", bodyClass = "card-b" }: {
  title?: React.ReactNode; sub?: React.ReactNode; actions?: React.ReactNode; children: React.ReactNode;
  className?: string; bodyClass?: string;
}) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <div className="card-h">
          <div>{title && <h3>{title}</h3>}{sub && <p className="sub">{sub}</p>}</div>
          {actions}
        </div>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  );
}

export function Kpi({ label, value, hint, tone, info, glossary }: {
  label: string; value: React.ReactNode; hint?: React.ReactNode; tone?: "bad" | "ok" | "hold" | "brand";
  info?: string; glossary?: GlossaryKey;
}) {
  return (
    <div className={`kpi ${tone ? `t-${tone}` : ""}`}>
      <span className="k-label">
        {label}
        {(glossary || info) && <HelpTip glossary={glossary} title={label} text={info} />}
      </span>
      <span className="k-value">{value}</span>
      {hint && <span className="k-hint">{hint}</span>}
    </div>
  );
}

/** Every status: one colour, one icon, one plain word. Colour never carries the meaning alone. */
export const STATUS: Record<string, { label: string; cls: string; icon: string; color: string; plain: string }> = {
  ALLOWED: { label: "Allowed", cls: "b-ok", icon: "✓", color: "var(--ok)", plain: "Paid on time, or paid within the year" },
  DISALLOWED: { label: "Disallowed", cls: "b-bad", icon: "✕", color: "var(--bad)", plain: "Paid late and not by year end: deduction moves to the year it is paid" },
  PARTLY_DISALLOWED: { label: "Partly disallowed", cls: "b-part", icon: "◐", color: "var(--part)", plain: "Part paid in time, the rest is disallowed" },
  HELD: { label: "Held", cls: "b-hold", icon: "⏸", color: "var(--hold)", plain: "Cannot be decided until a document arrives" },
  CAPITAL: { label: "Capital purchase", cls: "b-cap", icon: "▣", color: "var(--cap)", plain: "Capital asset: outside s.37(2)(g)" },
  OUT_OF_SCOPE: { label: "Not MSME", cls: "b-out", icon: "–", color: "var(--out)", plain: "Supplier is not micro/small (or a trader): rule does not apply" },
};

export function StatusBadge({ status, reason }: { status: string; reason?: string | null }) {
  const s = STATUS[status] ?? { label: status, cls: "b-out", icon: "•" };
  return (
    <span className={`badge ${s.cls}`} title={reason ? reason.replace(/_/g, " ").toLowerCase() : undefined}>
      <i aria-hidden="true">{s.icon}</i>{s.label}
    </span>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: {
  tabs: { id: T; label: string; count?: number | string }[]; value: T; onChange: (t: T) => void;
}) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.id} role="tab" className="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}>
          {t.label}{t.count != null && t.count !== "" && <small>{t.count}</small>}
        </button>
      ))}
    </div>
  );
}

export function Loading({ label, hint }: { label: string; hint?: string }) {
  return (
    <div className="loading-block" role="status">
      <span className="spinner lg" />
      <b style={{ color: "var(--ink)" }}>{label}</b>
      {hint && <small>{hint}</small>}
    </div>
  );
}

export function Skeleton({ h = 16, w = "100%" }: { h?: number; w?: number | string }) {
  return <div className="skel" style={{ height: h, width: w }} />;
}

/** Shows children only after a short pause, so a fast load still reads as a deliberate step. */
export function useMinDelay(ready: boolean, ms = 450) {
  const [ok, setOk] = useState(false);
  useEffect(() => {
    if (!ready) { setOk(false); return; }
    const t = setTimeout(() => setOk(true), ms);
    return () => clearTimeout(t);
  }, [ready, ms]);
  return ok;
}

export const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Short Indian-style money: ₹1.44 Cr, ₹3.6 L, ₹45,000. */
export function short(n: number | null | undefined) {
  if (n == null) return "—";
  const a = Math.abs(n);
  const sign = n < 0 ? "-" : "";
  if (a >= 1e7) return `${sign}₹${(a / 1e7).toFixed(a >= 1e8 ? 1 : 2)} Cr`;
  if (a >= 1e5) return `${sign}₹${(a / 1e5).toFixed(a >= 1e6 ? 1 : 2)} L`;
  return `${sign}₹${Math.round(a).toLocaleString("en-IN")}`;
}

export function initials(s: string) {
  return s.split(/[\s@.]+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join("");
}
