"use client";

// Source chips, the document viewer and the lineage of one figure: every number opens the page or row it came from.
import { useEffect, useState } from "react";
import { reports, type Cite, type Trace } from "@/lib/api";

export function Chips({ cites, open, onlyDocs = false, max }: { cites?: Cite[]; open: (c: Cite) => void; onlyDocs?: boolean; max?: number }) {
  const seen = new Set<string>();
  const list = (cites ?? []).filter((c) => (!onlyDocs || c.doc_id.includes("/")) && (() => {
    const k = `${c.doc_id}|${c.page ?? c.row ?? ""}`;
    return seen.has(k) ? false : (seen.add(k), true);
  })());
  if (!list.length) return null;
  const shown = max ? list.slice(0, max) : list;
  return (
    <span className="chips-inline">
      {shown.map((c, i) => (
        <button key={i} className={`cite ${c.doc_id.includes("/") ? "" : "row"}`} onClick={(e) => { e.stopPropagation(); open(c); }}
          title={c.quote ? `“${c.quote}”` : c.doc_id}>
          {c.doc_id.split("/").pop()}{c.page ? ` p${c.page}` : c.row ? ` ${c.row}` : ""}
        </button>
      ))}
      {max && list.length > max && <span className="chip">+{list.length - max}</span>}
    </span>
  );
}

export function Viewer({ src, cite, close }: { src: string; cite: Cite; close: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close]);
  const url = src + (cite.page && cite.doc_id.endsWith(".pdf") ? `#page=${cite.page}` : "");
  const isImg = /\.(png|jpe?g|webp)$/i.test(cite.doc_id);
  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-label={cite.doc_id} onClick={close}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <header>
          <span>
            <b>{cite.doc_id}</b>{cite.page ? `, page ${cite.page}` : ""}{cite.row ? `, row ${cite.row}` : ""}
            {cite.quote && <><br /><q>{cite.quote}</q></>}
          </span>
          <button className="btn sm" onClick={close} autoFocus>Close</button>
        </header>
        {isImg ? (
          <div style={{ flex: 1, overflow: "auto", padding: "1rem", textAlign: "center", background: "#f5f5f5" }}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={url} alt={cite.doc_id} style={{ maxWidth: "100%", height: "auto" }} />
          </div>
        ) : (
          <iframe src={url} title={cite.doc_id} />
        )}
      </div>
    </div>
  );
}

const KIND: Record<string, [string, string]> = {
  evidence: ["Source", "📄"], fact: ["Fact recorded by the agent", "A"], rule: ["Rule (code)", "§"], figure: ["Figure", "₹"],
};

/** Evidence -> fact -> rule -> figure, as a vertical chain. */
export function Lineage({ run, id, open }: { run: string; id: string; open: (c: Cite) => void }) {
  const [trace, setTrace] = useState<Trace | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setTrace(null); setError(null);
    reports.trace(run, id).then(setTrace).catch((e) => setError((e as Error).message));
  }, [run, id]);
  if (error) return <p className="empty">{error}</p>;
  if (!trace) return <div className="row muted" style={{ padding: 12 }}><span className="spinner" /> Tracing {id} to its sources…</div>;
  const byId = new Map(trace.nodes.map((n) => [n.id, n]));
  const chain: { node: Trace["nodes"][number]; rule?: string }[] = [];
  trace.edges.forEach((e, i) => {
    chain.push({ node: byId.get(e.from)!, rule: e.rule });
    if (i === trace.edges.length - 1) chain.push({ node: byId.get(e.to)! });
  });
  return (
    <ol className="lineage">
      {chain.filter((c) => c.node).map((c, i) => (
        <li key={i} className={`k-${c.node.kind} fade-in`} style={{ animationDelay: `${i * 90}ms` }}>
          <span className="ln-dot">{KIND[c.node.kind]?.[1] ?? "•"}</span>
          <div className="ln-kind">{KIND[c.node.kind]?.[0] ?? c.node.kind}</div>
          <div className="ln-label">{c.node.label}</div>
          <Chips cites={c.node.cite} open={open} />
          {c.rule && <div><span className="ln-rule">↓ {c.rule}</span></div>}
        </li>
      ))}
    </ol>
  );
}

/** Shared state for a page that opens sources: returns the viewer element and the opener. */
export function useViewer(run: string | undefined) {
  const [cite, setCite] = useState<Cite | null>(null);
  const viewer = run && cite ? <Viewer src={reports.docUrl(run, cite.doc_id)} cite={cite} close={() => setCite(null)} /> : null;
  return { open: setCite, viewer };
}
