"use client";

// Plain SVG/HTML charts, no library: donut, bar list, columns, segmented bar. Each mark has a hover tooltip, and each
// chart sits beside a legend or labels, so no value depends on colour alone.
import { useEffect, useState } from "react";

type Tip = { x: number; y: number; title: string; body?: string } | null;

export function useTip() {
  const [tip, setTip] = useState<Tip>(null);
  const bind = (title: string, body?: string) => ({
    onMouseMove: (e: React.MouseEvent) => setTip({ x: e.clientX + 14, y: e.clientY + 14, title, body }),
    onMouseLeave: () => setTip(null),
  });
  const el = tip ? (
    <div className="tip" style={{ left: Math.min(tip.x, window.innerWidth - 300), top: tip.y }}>
      <b>{tip.title}</b>{tip.body}
    </div>
  ) : null;
  return { bind, el };
}

/** Grows from 0 on first paint so a chart arrives rather than appears. */
function useGrow() {
  const [on, setOn] = useState(false);
  useEffect(() => { const t = setTimeout(() => setOn(true), 60); return () => clearTimeout(t); }, []);
  return on;
}

export type Slice = { key: string; label: string; value: number; color: string; sub?: string };

export function Donut({ data, center, centerSub, size = 180, hot, onHot }: {
  data: Slice[]; center: string; centerSub: string; size?: number; hot?: string | null; onHot?: (k: string | null) => void;
}) {
  const { bind, el } = useTip();
  const on = useGrow();
  const total = data.reduce((a, d) => a + d.value, 0) || 1;
  const r = size / 2 - 14;
  const c = 2 * Math.PI * r;
  const gap = data.filter((d) => d.value > 0).length > 1 ? 2 : 0;
  let acc = 0;
  return (
    <><svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={`${center} ${centerSub}`}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--sunk)" strokeWidth={22} />
      {data.filter((d) => d.value > 0).map((d) => {
        const len = (d.value / total) * c;
        const dash = Math.max(0, len - gap);
        const off = -acc;
        acc += len;
        return (
          <circle key={d.key} cx={size / 2} cy={size / 2} r={r} fill="none" stroke={d.color}
            strokeWidth={hot === d.key ? 28 : 22} strokeDasharray={`${on ? dash : 0} ${c}`} strokeDashoffset={off}
            transform={`rotate(-90 ${size / 2} ${size / 2})`}
            style={{ transition: "stroke-dasharray 0.9s cubic-bezier(.2,.7,.2,1), stroke-width 0.15s", cursor: "pointer",
              opacity: hot && hot !== d.key ? 0.35 : 1 }}
            {...bind(d.label, `${d.value.toLocaleString("en-IN")} (${Math.round((100 * d.value) / total)}%)${d.sub ? ` · ${d.sub}` : ""}`)}
            onMouseEnter={() => onHot?.(d.key)} onMouseOut={() => onHot?.(null)} />
        );
      })}
      <text x="50%" y="48%" textAnchor="middle" className="donut-center" fill="var(--ink)">{center}</text>
      <text x="50%" y="60%" textAnchor="middle" className="donut-center-sub">{centerSub}</text>
    </svg>{el}</>
  );
}

export function BarList({ items, format, onPick }: {
  items: { key: string; label: string; sub?: string; value: number; color?: string; tip?: string }[];
  format: (n: number) => string; onPick?: (key: string) => void;
}) {
  const { bind, el } = useTip();
  const on = useGrow();
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <>
      <ul className="barlist">
        {items.map((i) => (
          <li key={i.key} className={onPick ? "click" : ""} onClick={() => onPick?.(i.key)} {...bind(i.label, i.tip ?? format(i.value))}>
            <span className="bl-name">{i.label}{i.sub && <small>{i.sub}</small>}</span>
            <span className="bl-val">{format(i.value)}</span>
            <span className="bl-track"><span className="bl-fill" style={{ width: on ? `${(100 * i.value) / max}%` : 0,
              background: i.color ?? "var(--brand)" }} /></span>
          </li>
        ))}
      </ul>
      {el}
    </>
  );
}

export function Columns({ cols, format, height = 170 }: {
  cols: { key: string; label: string; value: number; color: string; tip?: string }[]; format: (n: number) => string; height?: number;
}) {
  const { bind, el } = useTip();
  const on = useGrow();
  const max = Math.max(1, ...cols.map((c) => c.value));
  return (
    <div>
      <div className="cols" style={{ height }}>
        {cols.map((c) => (
          <div key={c.key} className="col" {...bind(c.label, c.tip ?? format(c.value))}>
            {c.value > 0 && (cols.length <= 8 || c.value === max) && <span className="c-val">{format(c.value)}</span>}
            <span className="c-bar" style={{ height: on ? `${Math.max(1.5, (88 * c.value) / max)}%` : 0, background: c.color }} />
          </div>
        ))}
      </div>
      <div className="cols-labels">{cols.map((c) => <span key={c.key}>{c.label}</span>)}</div>
      {el}
    </div>
  );
}

/** One 100% bar split into parts, with a hover tooltip per part. */
export function Segmented({ parts, height = 14 }: { parts: Slice[]; height?: number }) {
  const { bind, el } = useTip();
  const total = parts.reduce((a, p) => a + p.value, 0) || 1;
  return (
    <>
      <div className="hbar" style={{ height }} role="img" aria-label={parts.map((p) => `${p.label} ${p.value}`).join(", ")}>
        {parts.filter((p) => p.value > 0).map((p) => (
          <span key={p.key} style={{ flex: p.value, background: p.color }}
            {...bind(p.label, `${p.value.toLocaleString("en-IN")} (${Math.round((100 * p.value) / total)}%)${p.sub ? ` · ${p.sub}` : ""}`)} />
        ))}
      </div>
      {el}
    </>
  );
}

/** A small ring for "x of y done". */
export function Ring({ value, total, size = 46, color = "var(--ok)" }: { value: number; total: number; size?: number; color?: string }) {
  const on = useGrow();
  const r = size / 2 - 5;
  const c = 2 * Math.PI * r;
  const pct = total ? value / total : 0;
  return (
    <svg width={size} height={size} aria-hidden="true">
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--sunk)" strokeWidth={6} />
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={6} strokeLinecap="round"
        strokeDasharray={`${on ? pct * c : 0} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`}
        style={{ transition: "stroke-dasharray 0.9s ease" }} />
    </svg>
  );
}
