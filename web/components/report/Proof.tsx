"use client";

// From the paper to the rupee: every document, fact and rule behind one bill, in the order the rule uses them.
import { FileText } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Cites } from "@/components/Evidence";
import { ActorIcon } from "@/components/icons";
import { Failed, Loading } from "@/components/ui";
import { day, reports, type Trace } from "@/lib/api";

/** The engine writes dates as 2027-03-15 and its own words for an outcome; people read 15 Mar 2027. */
const read = (s: string) => s.replace(/\b\d{4}-\d\d-\d\d\b/g, (d) => day(d)).replace(/\(written agreement \((.*?)\)\)/, "from the written agreement, $1")
  .replace(/^([A-Z_]{4,}):/, (_, w: string) => `${w[0]}${w.slice(1).toLowerCase().replace(/_/g, " ")}:`).replace(/; s\.16 interest/, "; interest owed").replace(/^Allowed: ₹0 disallowed/, "Allowed. Nothing is disallowed").replace(/^(?!s\.\d)./, (c) => c.toUpperCase());

/** Causes before what follows from them: the rejection is read before the acceptance date it moves. */
function inOrder(t: Trace) {
  const left = [...t.nodes], done = new Set<string>(), out: Trace["nodes"] = [];
  while (left.length) {
    const k = left.findIndex((n) => t.edges.every((e) => e.to !== n.id || done.has(e.from) || !left.some((x) => x.id === e.from)));
    const [n] = left.splice(Math.max(0, k), 1);
    done.add(n.id); out.push(n);
  }
  return out;
}

export function Proof({ run, id }: { run: string; id: string }) {
  const [trace, setTrace] = useState<Trace | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    setTrace(null); setError(null);
    reports.trace(run, id).then(setTrace).catch((e) => setError((e as Error).message));
  }, [run, id]);
  useEffect(load, [load]);
  if (error) return <Failed what={`The proof for ${id}`} error={error} retry={load} />;
  if (!trace) return <Loading label={`Following ${id} back to its documents`} />;
  const nodes = inOrder(trace);
  return (
    <div>
      <div className="proof-key">
        <span><span className="p-doc" style={{ width: 16, height: 16, borderRadius: 2, boxShadow: "inset 0 0 0 1.5px var(--rule-2)", background: "var(--sheet)", display: "inline-block" }} />From the files</span>
        <span><ActorIcon actor="ai" size={16} />A fact, with its quote</span>
        <span><ActorIcon actor="code" size={16} />Worked out by code</span>
      </div>
      <ol className="proof">
        {nodes.map((n, i) => {
          const rules = [...new Set(trace.edges.filter((e) => e.to === n.id && e.rule).map((e) => e.rule))];
          return (
            <li key={n.id} className={`${n.kind === "fact" ? "ai" : ""} ${i === nodes.length - 1 ? "end" : ""}`}>
              <span className="p-i">{n.kind === "fact" ? <ActorIcon actor="ai" size={24} /> : n.kind === "evidence" ? <span className="p-doc"><FileText size={14} aria-hidden="true" /></span> : <ActorIcon actor="code" size={24} />}</span>
              <div>
                <b>{read(n.label)}</b>
                {rules.map((x) => <p className="rule" key={x}>{read(x)}</p>)}
                <Cites cites={n.cite} fact={read(n.label)} />
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
