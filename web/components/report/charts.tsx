"use client";

// The pictures of a result. Each one shows only figures code has already settled, says its values in words for a screen
// reader, and opens what it stands for.
import { ChevronRight } from "lucide-react";
import { motion, useInView, useReducedMotion } from "motion/react";
import { useLayoutEffect, useRef, useState } from "react";
import { StatusIcon } from "@/components/icons";
import { plural, short, STATUS } from "@/components/ui";
import { inr } from "@/lib/api";
import type { Band, Share } from "@/lib/derive";

/** For the few pixels above a column: ₹4.7 L, ₹71 L, ₹13 Cr. The exact amount is in the tip. */
const tiny = (n: number) => { const [unit, of] = n >= 1e7 ? ["Cr", 1e7] as const : n >= 1e5 ? ["L", 1e5] as const : ["", 1] as const, v = n / of; return unit ? `₹${v < 10 ? Number(v.toFixed(1)) : Math.round(v)} ${unit}` : inr(n); };
const label = (s: string) => STATUS[s]?.label ?? s;

export function Width({ children }: { children: (w: number) => React.ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(0);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(Math.round(el.clientWidth)));
    ro.observe(el);
    setW(Math.round(el.clientWidth));
    return () => ro.disconnect();
  }, []);
  return <div ref={ref}>{w > 0 && children(w)}</div>;
}

/** Every bill by outcome: one bar by value, then one row for each outcome with what it means. */
export function Mix({ mix, onPick }: { mix: Share[]; onPick: (status: string) => void }) {
  const [hot, setHot] = useState<string | null>(null);
  const total = mix.reduce((a, m) => a + m.amount, 0) || 1;
  const on = (s: string | null) => ({ onMouseEnter: () => setHot(s), onMouseLeave: () => setHot(null), onFocus: () => setHot(s), onBlur: () => setHot(null) });
  return (
    <>
      <div className={`mix ${hot ? "has-hot" : ""}`} aria-hidden="true">
        {mix.map((m) => (
          <button key={m.status} type="button" tabIndex={-1} className={`fill-${m.status} ${hot === m.status ? "hot" : ""}`} style={{ flexGrow: m.amount || total / 400 }}
            title={`${label(m.status)}: ${inr(m.amount)}, ${plural(m.count, "bill")}`} onClick={() => onPick(m.status)} {...on(m.status)}>
            {m.amount / total > 0.15 && <span>{short(m.amount)}</span>}
          </button>
        ))}
      </div>
      <ul className="mix-rows">
        {mix.map((m) => (
          <li key={m.status}>
            <button type="button" className={hot === m.status ? "hot" : ""} onClick={() => onPick(m.status)} {...on(m.status)}>
              <span className={`mark s-${m.status}`}><StatusIcon status={m.status} />{label(m.status)}</span>
              <p>{STATUS[m.status]?.plain}</p>
              <span className="r n num">{plural(m.count, "bill")}</span>
              <span className="r money">{inr(m.amount)}</span>
              <ChevronRight className="go" size={17} aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

const BAR = 30, GAP = 112, H = BAR * 2 + GAP;
const TINT: Record<string, string> = { ALLOWED: "var(--ok)", DISALLOWED: "var(--bad-mark)", PARTLY_DISALLOWED: "var(--part)", HELD: "var(--hold-mark)", CAPITAL: "var(--cap-mark)", OUT_OF_SCOPE: "var(--out-mark)" };

/** The same bills twice: in pencil as the accounts alone would have it, in ink once the documents were read. */
export function Flow({ bands, children }: { bands: Band[]; children: React.ReactNode }) {
  const [hot, setHot] = useState<Band | null>(null);
  const total = bands.reduce((a, b) => a + b.amount, 0) || 1;
  const box = useRef<HTMLDivElement>(null), seen = useInView(box, { once: true, amount: 0.4 }), still = useReducedMotion();
  return (
    <div className="flow" ref={box}>
      <Width>{(w) => {
        const order = [...new Set([...bands.map((b) => b.from), ...bands.map((b) => b.to)])].sort((a, b) => Object.keys(STATUS).indexOf(a) - Object.keys(STATUS).indexOf(b));
        const side = (key: "from" | "to", other: "from" | "to") => {
          const used = order.filter((s) => bands.some((b) => b[key] === s)), room = w - (used.length - 1) * 2;
          let x = 0;
          const segs: { s: string; x: number; w: number; n: number }[] = [], at = new Map<Band, [number, number]>();
          for (const s of used) {
            const mine = bands.filter((b) => b[key] === s).sort((a, b) => order.indexOf(a[other]) - order.indexOf(b[other]));
            const from = x;
            for (const b of mine) { const bw = Math.max(2, (b.amount / total) * room); at.set(b, [x, x + bw]); x += bw; }
            segs.push({ s, x: from, w: x - from, n: mine.reduce((n, b) => n + b.count, 0) });
            x += 2;
          }
          return { segs, at };
        };
        const a = side("from", "to"), z = side("to", "from"), y0 = BAR + 3, y1 = H - BAR - 3, m = (y0 + y1) / 2;
        const name = (g: { s: string; w: number; n: number }) => (g.w > 190 ? `${label(g.s)}, ${plural(g.n, "bill")}` : g.w > 104 ? label(g.s) : "");
        return (
          <svg viewBox={`0 0 ${w} ${H}`} height={H} role="group" aria-label="How each bill moved from the first result to the final one">
            <defs>
              {Object.entries(TINT).map(([s, c]) => (
                <pattern key={s} id={`pc-${s}`} width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(-38)"><rect width="5" height="5" fill="var(--paper)" /><rect width="1.4" height="5" fill={c} /></pattern>
              ))}
              {/* the bands pour from the pencil bar into the ink bar the first time they are seen */}
              <clipPath id="pour"><motion.rect x={0} y={y0} width={w} initial={{ height: still ? y1 - y0 : 0 }} animate={{ height: seen || still ? y1 - y0 : 0 }} transition={{ duration: 0.9, ease: [0.65, 0, 0.2, 1] }} /></clipPath>
              <pattern id="pc-mix" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(-38)"><rect width="9" height="9" fill="var(--ok)" /><rect width="4.5" height="9" fill="var(--bad-mark)" /></pattern>
            </defs>
            {a.segs.map((g) => <g key={g.s}><rect x={g.x} width={g.w} height={BAR} fill={`url(#pc-${g.s})`} stroke={TINT[g.s]} strokeWidth="1" rx="2" />
              {name(g) && <text x={g.x + 11} y={20} fill="var(--ink)" stroke="var(--paper)" strokeWidth="5" paintOrder="stroke" strokeLinejoin="round">{name(g)}</text>}</g>)}
            <g clipPath="url(#pour)">
              {bands.map((b) => {
                const [x0, x1] = a.at.get(b)!, [u0, u1] = z.at.get(b)!;
                return (
                  <path key={`${b.from}>${b.to}`} className={`band-f ${b.from === b.to ? "same" : "moved"}`} tabIndex={0} role="img"
                    aria-label={`${plural(b.count, "bill")}, ${inr(b.amount)}: ${b.from === b.to ? `stayed ${label(b.from).toLowerCase()}` : `${label(b.from).toLowerCase()} on the accounts alone, ${label(b.to).toLowerCase()} after reading`}`}
                    d={`M${x0} ${y0}C${x0} ${m} ${u0} ${m} ${u0} ${y1}H${u1}C${u1} ${m} ${x1} ${m} ${x1} ${y0}Z`}
                    onMouseEnter={() => setHot(b)} onMouseLeave={() => setHot(null)} onFocus={() => setHot(b)} onBlur={() => setHot(null)} onClick={() => setHot(b)} />
                );
              })}
            </g>
            {z.segs.map((g) => <g key={g.s}><rect x={g.x} y={H - BAR} width={g.w} height={BAR} rx="2" fill={g.s === "PARTLY_DISALLOWED" ? "url(#pc-mix)" : g.s === "HELD" ? "url(#pc-HELD)" : TINT[g.s]} stroke={g.s === "HELD" ? "var(--hold-mark)" : "none"} />
              {name(g) && <text x={g.x + 11} y={H - 10} fill={g.s === "HELD" || g.s === "OUT_OF_SCOPE" ? "var(--ink)" : "#fff"} {...(g.s === "HELD" || g.s === "PARTLY_DISALLOWED" ? { stroke: g.s === "HELD" ? "var(--paper)" : "var(--part)", strokeWidth: 5, paintOrder: "stroke", strokeLinejoin: "round" as const } : {})}>{name(g)}</text>}</g>)}
          </svg>
        );
      }}</Width>
      {children}
      <p className="flow-cap" aria-hidden="true">
        {hot ? <><b>{plural(hot.count, "bill")}, {inr(hot.amount)}.</b> {hot.from === hot.to ? `Stayed ${label(hot.from).toLowerCase()}.` : `${label(hot.from)} on the accounts alone, ${label(hot.to).toLowerCase()} once the documents were read.`} {hot.bills.slice(0, 6).join(", ")}{hot.bills.length > 6 ? ` and ${hot.bills.length - 6} more` : ""}</>
          : bands.some((b) => b.from !== b.to) ? "The marigold bands are the bills a document moved. Point at one to see which." : "No band changes place: the documents confirmed every result."}
      </p>
    </div>
  );
}

export function Bars({ items, onPick }: { items: { id: string; label: string; note?: string; value: number }[]; onPick: (id: string) => void }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <ul className="bars">
      {items.map((i, k) => (
        <li key={i.id}>
          <button type="button" onClick={() => onPick(i.id)} title={i.note}>
            <span className="who">{i.label}</span>
            <span className="track" aria-hidden="true"><i style={{ width: `${(i.value / max) * 100}%`, animationDelay: `${k * 40}ms` }} /></span>
            <span className="r money">{inr(i.value)}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

export function Cols({ items, tone }: { items: { label: string; value: number; count: number; sub?: string; ok?: boolean }[]; tone?: string }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <div className={tone}>
      <ul className={`cols ${items.length > 8 ? "many" : ""}`}>
        {items.map((i, k) => (
          <li key={`${i.label}${k}`} title={`${i.label}${i.sub ? ` ${i.sub}` : ""}: ${i.value ? `${inr(i.value)}, ${plural(i.count, "bill")}` : "nothing"}`}>
            <span className={i.value === max ? "top" : undefined}>{i.value ? tiny(i.value) : ""}<span className="sr">{i.label} {i.sub}: {i.value ? `${inr(i.value)}, ${plural(i.count, "bill")}` : "nothing"}</span></span>
            <i className={`col ${i.value ? i.ok ? "ok" : "" : "none"}`} style={i.value ? { height: `${Math.max(2, (i.value / max) * 100)}%`, animationDelay: `${k * 25}ms` } : undefined} aria-hidden="true" />
          </li>
        ))}
      </ul>
      <div className="cols-x" aria-hidden="true">{items.map((i, k) => <span key={`${i.label}${k}`}>{i.label}</span>)}</div>
    </div>
  );
}
