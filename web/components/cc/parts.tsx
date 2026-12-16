"use client";

// Small pieces the investigation screen shares: its clock, the files of a supplier, and how an outcome moved.
import { ArrowRight } from "lucide-react";
import { createContext, useContext, useEffect, useState } from "react";
import { useSource } from "@/components/Evidence";
import { StatusIcon } from "@/components/icons";
import { STATUS } from "@/components/ui";
import { dayShort, type LinkedDoc } from "@/lib/api";
import type { Agent, Quote, Supplier } from "@/lib/investigation";
import { docTitle, LINK, reasonText, seconds } from "@/lib/plain";

const Now = createContext(0);
export const useClock = () => useContext(Now);

/** Ticks only the parts that show time. A replay passes the moment it has reached instead. */
export function Clock({ skew, running, at, children }: { skew: number; running: boolean; at?: number; children: React.ReactNode }) {
  const [now, setNow] = useState(() => Date.now() + skew);
  useEffect(() => {
    if (!running || at !== undefined) return;
    const tick = () => setNow(Date.now() + skew);
    tick();
    const id = setInterval(tick, 500);
    return () => clearInterval(id);
  }, [running, skew, at]);
  return <Now.Provider value={at ?? now}>{children}</Now.Provider>;
}

export function Elapsed({ from, to }: { from?: number; to?: number }) {
  const now = useClock();
  return from ? <>{seconds((to ?? Math.max(now, from)) - from)}</> : null;
}

const isMail = (d: LinkedDoc) => d.kind === "email";

export function FileDots({ docs, opened, quoted, max = 16 }: { docs: LinkedDoc[]; opened: boolean; quoted: Set<string>; max?: number }) {
  const n = docs.filter((d) => quoted.has(d.doc_id)).length;
  return (
    <span className="files">
      {docs.slice(0, max).map((d) => <i key={d.doc_id} className={`file ${isMail(d) ? "mail" : ""} ${opened ? "open" : ""} ${quoted.has(d.doc_id) ? "hit" : ""}`} title={docTitle(d)} />)}
      <small>{docs.length > max ? `${docs.length} files` : `${docs.length} file${docs.length === 1 ? "" : "s"}`}{n ? `, ${n} quoted` : ""}</small>
    </span>
  );
}

/** One file of a supplier: what it is, why it belongs here, and the words taken from it. */
export function FileRow({ d, opened, quotes }: { d: LinkedDoc; opened: boolean; quotes: Quote[] }) {
  const open = useSource();
  const why = [...new Set(d.links.filter((l) => l.value || l.record).map((l) => `${LINK[l.via] ?? l.via} ${l.record ?? l.value}`))];
  const q = quotes[0];
  return (
    <button type="button" className="ins-doc" onClick={() => open({ doc_id: d.doc_id, page: q?.page ?? d.links[0]?.page ?? 1, quote: q?.quote, fact: q?.fact })}>
      <i className={`file ${isMail(d) ? "mail" : ""} ${opened ? "open" : ""} ${quotes.length ? "hit" : ""}`} aria-hidden="true" />
      <span>
        <b>{docTitle(d)}{d.date && <span className="dim" style={{ fontWeight: 420 }}> {dayShort(d.date)}</span>}</b>
        <small>{d.ocr ? "A scan, read by the vision model. " : ""}{why.length ? `Carries the ${why.slice(0, 2).join(" and the ")}` : "Linked to this supplier"}</small>
        {quotes.slice(0, 2).map((x) => <span key={x.quote} className="ins-q"><q className="quote-mark">{x.quote}</q></span>)}
      </span>
    </button>
  );
}

type Change = Supplier["changes"][number];
/** A supplier with many bills moves in groups: "17 bills, held, is now allowed". */
export function groupMoves(changes: Change[]): (Change & { ids: string[] })[] {
  if (changes.length <= 3) return changes.map((c) => ({ ...c, ids: [c.id] }));
  const by = new Map<string, Change & { ids: string[] }>();
  for (const c of changes) { const k = `${c.was}>${c.now}`, g = by.get(k); if (g) g.ids.push(c.id); else by.set(k, { ...c, ids: [c.id] }); }
  return [...by.values()].sort((a, b) => b.ids.length - a.ids.length);
}

const RANK = ["DISALLOWED", "PARTLY_DISALLOWED", "HELD", "ALLOWED", "CAPITAL", "OUT_OF_SCOPE"];
/** How many of its bills ended where, the ones that cost money first. */
export function tally(changes: Change[]): [status: string, n: number][] {
  const n = new Map<string, number>();
  for (const c of changes) n.set(c.now, (n.get(c.now) ?? 0) + 1);
  return [...n].sort((a, b) => RANK.indexOf(a[0]) - RANK.indexOf(b[0]));
}
export const tallyText = (changes: Change[]) => `${changes.length} bills changed: ${tally(changes).map(([k, n]) => `${n} ${(STATUS[k]?.label ?? k).toLowerCase()}`).join(", ")}`;

export function Moves({ s }: { s: Supplier }) {
  return (
    <>
      {groupMoves(s.changes).map((c) => (
        <span className="move" key={c.ids[0]}>
          <span className="inv" title={c.ids.length > 1 ? c.ids.join(", ") : undefined}>{c.ids.length > 1 ? `${c.ids.length} bills` : c.id}</span>
          <span className="turn">
            <span className="was">{STATUS[c.was]?.label ?? c.was}</span>
            <ArrowRight className="to" size={14} aria-label="is now" />
            <span className={`mark s-${c.now}`} title={reasonText(c.nowReason) || STATUS[c.now]?.plain}><StatusIcon status={c.now} size={16} />{STATUS[c.now]?.label ?? c.now}</span>
          </span>
        </span>
      ))}
    </>
  );
}

export const tookOf = (a: Agent | undefined) => (a?.ended ? a.ended - (a.began ?? a.started) : undefined);
