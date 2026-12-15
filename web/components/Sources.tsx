"use client";

// Source chips and the document viewer for a past review: every figure opens the page or row it came from.
import { useEffect, useState } from "react";
import { reports, type Cite, type Trace } from "@/lib/api";

export function Chips({ cites, open, onlyDocs = false }: { cites?: Cite[]; open: (c: Cite) => void; onlyDocs?: boolean }) {
  const seen = new Set<string>();
  const list = (cites ?? []).filter((c) => (!onlyDocs || c.doc_id.includes("/")) && (() => {
    const k = `${c.doc_id}|${c.page ?? c.row ?? ""}`;
    return seen.has(k) ? false : (seen.add(k), true);
  })());
  if (!list.length) return null;
  return (
    <span className="chips-inline">
      {list.map((c, i) => (
        <button key={i} className="cite" onClick={() => open(c)} title={c.quote ?? c.doc_id}>
          {c.doc_id.split("/").pop()}
          {c.page ? ` p${c.page}` : c.row ? ` ${c.row}` : ""}
        </button>
      ))}
    </span>
  );
}

export function Viewer({ run, cite, close }: { run: string; cite: Cite; close: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close]);
  const src = reports.docUrl(run, cite.doc_id) + (cite.page && cite.doc_id.endsWith(".pdf") ? `#page=${cite.page}` : "");
  const isImg = /\.(png|jpe?g|webp)$/i.test(cite.doc_id);
  return (
    <div className="viewer" role="dialog" aria-modal="true" aria-label={cite.doc_id} onClick={close}>
      <div className="paper" onClick={(e) => e.stopPropagation()}>
        <header>
          <span>
            <strong>{cite.doc_id}</strong>
            {cite.page ? `, page ${cite.page}` : ""}
            {cite.row ? `, row ${cite.row}` : ""}
            {cite.quote && <> · <q>{cite.quote}</q></>}
          </span>
          <button onClick={close} autoFocus>Close</button>
        </header>
        {isImg ? (
          <div style={{ flex: 1, overflow: "auto", padding: "1rem", textAlign: "center", background: "#f5f5f5" }}>
            <img src={src} alt={cite.doc_id} style={{ maxWidth: "100%", height: "auto" }} />
          </div>
        ) : (
          <iframe src={src} title={cite.doc_id} />
        )}
      </div>
    </div>
  );
}

export function Lineage({ run, id, open }: { run: string; id: string; open: (c: Cite) => void }) {
  const [trace, setTrace] = useState<Trace | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setTrace(null);
    setError(null);
    reports.trace(run, id).then(setTrace).catch((e) => setError((e as Error).message));
  }, [run, id]);
  if (error) return <p className="empty">{error}</p>;
  if (!trace) return <p className="empty">Working it out…</p>;
  const byId = new Map(trace.nodes.map((n) => [n.id, n]));
  return (
    <ol className="lineage">
      {trace.edges.map((e, i) => {
        const from = byId.get(e.from)!;
        const to = byId.get(e.to)!;
        return (
          <li key={i}>
            <span className={`node k-${from.kind}`}>{from.label}</span>
            <Chips cites={from.cite} open={open} />
            <small className="rule">{e.rule}</small>
            {i === trace.edges.length - 1 && <span className={`node k-${to.kind}`}>{to.label}</span>}
          </li>
        );
      })}
    </ol>
  );
}

/** Shared state for a page that opens sources: returns the viewer element and the opener. */
export function useViewer(run: string | undefined) {
  const [cite, setCite] = useState<Cite | null>(null);
  const viewer = run && cite ? <Viewer run={run} cite={cite} close={() => setCite(null)} /> : null;
  return { open: setCite, viewer };
}
