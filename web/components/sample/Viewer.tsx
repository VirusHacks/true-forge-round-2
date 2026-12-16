"use client";

// Opens the source of a step in place: the typeset file with the quote marked, or the row of the accounts. No server needed.
import { FileText, Mail, TableProperties } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Dialog } from "@/components/Dialog";
import { day, inr, type Citation } from "@/lib/api";
import { SAMPLE } from "@/lib/sample";
import { fileById, fileName, fileTitle } from "./data";
import { CHAIN, RECORD } from "./record";
import { Paper } from "./Paper";

type Src = Citation & { fact?: string };
const Open = createContext<(s: Src) => void>(() => {});

export function SampleSources({ children }: { children: React.ReactNode }) {
  const [src, setSrc] = useState<Src | null>(null);
  const [open, setOpen] = useState(false);
  const show = useCallback((s: Src) => { setSrc(s); setOpen(true); }, []);
  const file = src ? fileById(src.doc_id) : undefined;
  const title = !src ? "" : file ? fileTitle(file) : src.doc_id === "ledger.csv" ? "Purchase ledger" : "Goods receipts";
  useEffect(() => {                                                          // bring the quoted words into view once the panel is open
    if (!open) return;
    const t = setTimeout(() => document.querySelector(".sa-src [data-focus]")?.scrollIntoView({ block: "center" }), 80);
    return () => clearTimeout(t);
  }, [open, src]);
  return (
    <Open.Provider value={show}>
      {children}
      <Dialog open={open} onClose={() => setOpen(false)} width={600} flush className="sa-src" title={title}
        sub={src ? (file ? `${fileName(src.doc_id)}, typeset from the sample` : `${src.doc_id}, row ${src.row}`) : undefined}>
        {src && (
          <div className="sa-src-b">
            {(src.fact || src.quote) && (
              <div className="src-quote">
                {src.fact && <b>{src.fact}</b>}
                {src.quote && <p><q className="quote-mark">{src.quote}</q></p>}
                {src.quote && <small>Quoted word for word. The harness checked that these words are in this file before it accepted them.</small>}
              </div>
            )}
            {file ? <div className="sa-src-paper"><Paper file={file} focus={src.quote} /></div> : <Row src={src} />}
          </div>
        )}
      </Dialog>
    </Open.Provider>
  );
}

/** The accounts are in the sample row by row. Of the goods receipts, the sample keeps only the date each bill's goods came in. */
function Row({ src }: { src: Src }) {
  if (src.doc_id === "ledger.csv") return (
    <div className="sa-src-rows">
      <table className="tbl">
        <thead><tr><th>Row</th><th>Date</th><th>Supplier</th><th>Entry</th><th className="r">Amount</th></tr></thead>
        <tbody>
          {SAMPLE.ledger.map((l) => (
            <tr key={l.entry_id} className={l.entry_id === src.row ? "cited" : ""} data-focus={l.entry_id === src.row || undefined}>
              <td>{l.entry_id}</td><td className="nowrap">{day(l.date)}</td><td>{l.vendor_id}</td>
              <td>{l.type === "INVOICE" ? `Bill ${l.doc_no}, order ${l.po_no}` : `Payment ${l.doc_no} for ${l.reference}`}</td>
              <td className="r">{inr(Number(l.amount))}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="sa-src-note">The whole purchase ledger of the sample: four bills and three payments.</p>
    </div>
  );
  const no = Object.entries(RECORD.receipts).find(([, g]) => g === src.row)?.[0];
  const label = no ? CHAIN[no]?.nodes.find((n) => n.id === "received")?.label : undefined;
  return (
    <div className="sa-src-rows">
      <p className="sa-src-note"><b>{src.row}</b>: {label ? `${label.replace(/\d{4}-\d\d-\d\d/, (d) => day(d))}, for bill ${no}.` : "No date is kept for this row."} The sample keeps only this date from the goods receipts.</p>
    </div>
  );
}

const icon = (id: string) => (id.endsWith(".txt") ? Mail : id.endsWith(".csv") ? TableProperties : FileText);

/** A source chip. A quote is marigold; a row of the accounts is grey. */
export function SourceChip({ c, fact }: { c: Citation; fact?: string }) {
  const open = useContext(Open);
  const I = icon(c.doc_id), f = fileById(c.doc_id);
  return (
    <button type="button" className={`cite ${f ? "" : "rowref"}`} title={c.quote ? `“${c.quote}”` : undefined} onClick={() => open({ ...c, fact })}>
      <I size={13} aria-hidden="true" /><span>{f ? fileName(c.doc_id) : `${c.doc_id === "ledger.csv" ? "Ledger" : "Receipts"}, ${c.row}`}</span>
    </button>
  );
}

/** One chip per file, however many of its lines were quoted. */
export function SourceChips({ cites, fact }: { cites: Citation[]; fact?: string }) {
  const seen = new Set<string>(), list = cites.filter((c) => { const k = c.doc_id + (c.row ?? ""); return !seen.has(k) && !!seen.add(k); });
  if (!list.length) return null;
  return <span className="cites">{list.map((c) => <SourceChip key={c.doc_id + (c.row ?? "")} c={c} fact={fact} />)}</span>;
}
