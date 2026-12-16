"use client";

// Every figure can be followed to the words it rests on. A source chip opens the page, the email or the ledger row
// itself, with the quoted part marked.
import { ExternalLink, FileText, Image as ImageIcon, Mail, TableProperties } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { Dialog } from "@/components/Dialog";
import { Failed, Loading } from "@/components/ui";
import { api, day, reports, type Citation } from "@/lib/api";
import { citeLabel, fileName, isDocument } from "@/lib/plain";

export type Source = Citation & { fact?: string };
const Opener = createContext<(s: Source) => void>(() => {});
export const useSource = () => useContext(Opener);

const isMail = (id: string) => /\.(txt|eml)$/i.test(id);
const isImage = (id: string) => /\.(png|jpe?g|webp)$/i.test(id);
const isTable = (id: string) => /\.csv$/i.test(id);

/** Wraps a page whose sources open in place. `run` is a finished review; without it the case that is open now. */
export function Sources({ run, url, children }: { run?: string | null; url?: (path: string) => string; children: React.ReactNode }) {
  const [src, setSrc] = useState<Source | null>(null);
  const [open, setOpen] = useState(false);
  const show = useCallback((s: Source) => { setSrc(s); setOpen(true); }, []);
  const href = src ? (url ? url(src.doc_id) : run ? reports.docUrl(run, src.doc_id) : api.docUrl(src.doc_id)) : "";
  return (
    <Opener.Provider value={show}>
      {children}
      <Viewer src={src} href={href} open={open} onClose={() => setOpen(false)} />
    </Opener.Provider>
  );
}

export function SourceIcon({ id, size = 14 }: { id: string; size?: number }) {
  const I = isMail(id) ? Mail : isImage(id) ? ImageIcon : isTable(id) ? TableProperties : FileText;
  return <I size={size} aria-hidden="true" />;
}

export function Cite({ c, label }: { c: Source; label?: string }) {
  const open = useSource();
  return (
    <button type="button" className={`cite ${isDocument(c.doc_id) ? "" : "rowref"}`} title={c.quote ? `“${c.quote}”` : undefined}
      onClick={(e) => { e.stopPropagation(); open(c); }}>
      <SourceIcon id={c.doc_id} size={13} /><span>{label ?? citeLabel(c)}</span>
    </button>
  );
}

/** A short row of sources, each page named once. */
export function Cites({ cites, onlyDocs, max, fact }: { cites?: Citation[]; onlyDocs?: boolean; max?: number; fact?: string }) {
  const [all, setAll] = useState(false);
  const list = useMemo(() => {
    const seen = new Set<string>();
    return (cites ?? []).filter((c) => {
      const k = `${c.doc_id}|${c.page ?? c.row ?? ""}`;
      return !(onlyDocs && !isDocument(c.doc_id)) && !seen.has(k) && !!seen.add(k);
    });
  }, [cites, onlyDocs]);
  if (!list.length) return null;
  const shown = max && !all ? list.slice(0, max) : list;
  return (
    <span className="cites">
      {shown.map((c) => <Cite key={`${c.doc_id}|${c.page ?? c.row}`} c={fact ? { ...c, fact } : c} />)}
      {shown.length < list.length && <button type="button" className="cite rowref" onClick={(e) => { e.stopPropagation(); setAll(true); }}>{list.length - shown.length} more</button>}
    </span>
  );
}

/** Finds a quote in a text however its lines are wrapped. */
function marked(text: string, quote?: string): React.ReactNode {
  const parts = quote?.trim().split(/\s+/).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const hit = parts?.length ? new RegExp(parts.join("\\s+"), "i").exec(text) : null;
  if (!hit) return text;
  return <>{text.slice(0, hit.index)}<mark className="quote-mark" id="quoted">{hit[0]}</mark>{text.slice(hit.index + hit[0].length)}</>;
}

function Viewer({ src, href, open, onClose }: { src: Source | null; href: string; open: boolean; onClose: () => void }) {
  const id = src?.doc_id ?? "";
  const pdf = !!src && !isMail(id) && !isImage(id) && !isTable(id);
  return (
    <Dialog open={open} onClose={onClose} kind="viewer" flush className="src"
      title={fileName(id) || "Document"}
      sub={src?.page && pdf ? `Page ${src.page}` : src?.row ? `Row ${src.row}` : undefined}
      actions={<a className="btn sm" href={href + (src?.page && pdf ? `#page=${src.page}` : "")} target="_blank" rel="noreferrer"><ExternalLink size={14} aria-hidden="true" />Open in a new tab</a>}>
      {src && (
        <div className="src-body">
          {(src.quote || src.fact) && (
            <div className="src-quote">
              {src.fact && <b>{src.fact}</b>}
              {src.quote && <p><q className="quote-mark">{src.quote}</q></p>}
              {src.quote && <small>Quoted word for word. The harness checked that these words are on this page before it accepted them.</small>}
            </div>
          )}
          {isMail(id) || isTable(id) ? <TextSource key={href} id={id} href={href} quote={src.quote} row={src.row} />
            // eslint-disable-next-line @next/next/no-img-element
            : isImage(id) ? <div className="src-img"><img src={href} alt={`Scan: ${fileName(id)}`} /></div>
            : <iframe key={`${href}|${src.page}`} className="src-frame" src={`${href}#page=${src.page ?? 1}&navpanes=0&view=FitH`} title={fileName(id)} />}
        </div>
      )}
    </Dialog>
  );
}

function TextSource({ id, href, quote, row }: { id: string; href: string; quote?: string; row?: string }) {
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    setError(null);
    fetch(href).then(async (r) => { if (!r.ok) throw new Error((await r.json().catch(() => null))?.error ?? `The file could not be read (${r.status})`); return r.text(); })
      .then(setText).catch((e) => setError((e as Error).message));
  }, [href]);
  useEffect(load, [load]);
  useEffect(() => { if (text) document.getElementById(isTable(id) ? "cited-row" : "quoted")?.scrollIntoView({ block: "center" }); }, [text, id]);
  if (error) return <div style={{ padding: 20 }}><Failed what={fileName(id)} error={error} retry={load} /></div>;
  if (text === null) return <div style={{ padding: "0 22px" }}><Loading label="Opening the file" /></div>;
  return isTable(id) ? <Rows text={text} row={row} /> : <Letter text={text} quote={quote} />;
}

function Letter({ text, quote }: { text: string; quote?: string }) {
  const [head, ...rest] = text.replace(/\r/g, "").split(/\n\s*\n/);
  const lines = head.replace(/\n[ \t]+/g, " ").split("\n").map((l) => /^([A-Za-z-]+):\s*(.*)$/.exec(l));
  const fields = lines.filter((l): l is RegExpExecArray => !!l);
  const isHead = fields.length > 1 && fields.length === lines.filter(Boolean).length && lines.every(Boolean);
  const get = (k: string) => fields.find((f) => f[1].toLowerCase() === k)?.[2];
  const body = isHead ? rest.join("\n\n") : text;
  return (
    <article className="letter">
      {isHead && (
        <header>
          <h3>{get("subject") ?? "No subject"}</h3>
          <dl>
            {get("from") && <div><dt>From</dt><dd>{get("from")}</dd></div>}
            {get("to") && <div><dt>To</dt><dd>{get("to")}</dd></div>}
            {get("date") && <div><dt>Date</dt><dd>{/^\d{4}-\d\d-\d\d/.test(get("date")!) ? day(get("date")!) : get("date")}</dd></div>}
          </dl>
        </header>
      )}
      <div className="letter-b">{marked(body.trim(), quote)}</div>
    </article>
  );
}

function parseCsv(text: string): string[][] {
  const rows: string[][] = [[]];
  let cell = "", quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) { if (ch === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else quoted = false; } else cell += ch; }
    else if (ch === '"') quoted = true;
    else if (ch === ",") { rows[rows.length - 1].push(cell); cell = ""; }
    else if (ch === "\n") { rows[rows.length - 1].push(cell.replace(/\r$/, "")); cell = ""; rows.push([]); }
    else cell += ch;
  }
  rows[rows.length - 1].push(cell);
  return rows.filter((r) => r.length > 1 || r[0] !== "");
}

/** The cited row with its neighbours, so it can be found again in the books. */
function Rows({ text, row }: { text: string; row?: string }) {
  const rows = useMemo(() => parseCsv(text), [text]);
  const at = row ? rows.findIndex((r, i) => i > 0 && r.includes(row)) : -1;      // a row is named by its own key
  const from = at > 0 ? Math.max(1, at - 12) : 1, to = at > 0 ? at + 13 : 60;
  return (
    <div className="rows">
      <table className="tbl">
        <thead><tr><th className="r">Row</th>{rows[0]?.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
        <tbody>
          {rows.slice(from, to).map((r, i) => {
            const k = from + i;
            return <tr key={k} id={k === at ? "cited-row" : undefined} className={k === at ? "cited" : ""}><td className="r dim">{k + 1}</td>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>;
          })}
        </tbody>
      </table>
      {rows.length - 1 > to - from && <p className="dim" style={{ padding: "12px 14px" }}>Showing rows {from + 1} to {Math.min(to, rows.length)} of {rows.length.toLocaleString("en-IN")}. Open the file to see all of it.</p>}
    </div>
  );
}
