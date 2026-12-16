"use client";

// The case's 25 files as a drawer: grouped by the supplier they were linked to, the rest at the back. One opens on paper.
import { FileText, Mail } from "lucide-react";
import { useMemo, useState } from "react";
import { plural, Seg } from "@/components/ui";
import { SAMPLE, type SampleFile } from "@/lib/sample";
import { dayShort } from "@/lib/api";
import { billsOf, fileName, fileTitle, KINDS, supplier, USES, type BillNo, type Kind } from "./data";
import { Paper } from "./Paper";
import { RECORD } from "./record";

const GROUPS = [...SAMPLE.suppliers.map((s) => ({ id: s.id as string | null, name: s.name })), { id: null, name: "Linked to no supplier" }];

export function Drawer({ file, onFile, bill, onBill }: { file: SampleFile; onFile: (id: string) => void; bill: BillNo; onBill: (b: BillNo) => void }) {
  const [kind, setKind] = useState<Kind>("all");
  const count = (k: Kind) => SAMPLE.files.filter((f) => k === "all" || f.kind === k).length;
  const shown = useMemo(() => SAMPLE.files.filter((f) => kind === "all" || f.kind === kind), [kind]);
  const uses = USES[file.id] ?? [];
  /** On a narrow screen the paper sits under the list: bring it up when it is out of sight. */
  const open = (id: string) => {
    onFile(id);
    const v = document.getElementById("sa-view"), top = v?.getBoundingClientRect().top ?? 0;
    if (v && top > window.innerHeight - 120) v.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  };
  return (
    <div className="sa-drawer">
      <Seg label="Show files of one kind" value={kind} onChange={setKind} items={KINDS.map((k) => ({ id: k.id, label: k.label, count: count(k.id) }))} />
      <div className="sa-dr">
        <nav className="sa-files sheet" aria-label="Files in the case">
          {GROUPS.map((g) => {
            const list = shown.filter((f) => f.supplier === g.id);
            if (!list.length) return null;
            return (
              <div key={g.id ?? "none"} className="sa-fg">
                <h3>{g.name}<small>{plural(list.length, "file")}{g.id ? `, read by ${RECORD.facts[g.id]?.source === "agent" ? "AI" : "code"}` : ""}</small></h3>
                <ul>
                  {list.map((f) => {
                    const used = billsOf(f.id), I = f.kind === "email" ? Mail : FileText;
                    return (
                      <li key={f.id}>
                        <button type="button" aria-current={f.id === file.id ? "true" : undefined} onClick={() => open(f.id)}>
                          <I size={15} aria-hidden="true" />
                          <span className="sa-fn"><b>{fileTitle(f)}</b><small>{f.date ? dayShort(f.date) : fileName(f.id)}</small></span>
                          {used.length > 0 && <span className="sa-fb" aria-label={`Quoted for ${used.join(", ")}`}>{used.map((b) => <i key={b} className={b === bill ? "on" : ""}>{b}</i>)}</span>}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>
            );
          })}
        </nav>

        <div className="sa-view" id="sa-view" tabIndex={-1}>
          <p className="sa-view-h">
            <span>{file.supplier ? supplier(file.supplier).name : "Linked to no supplier"}</span>
            <span className="sa-fid">{file.id}</span>
          </p>
          <Paper file={file} />
          <div className="sa-uses">
            {uses.length ? (
              <>
                <h3>What the review took from it</h3>
                <ul>
                  {uses.map((u) => (
                    <li key={u.quote}>
                      <q className="quote-mark">{u.quote}</q>
                      <p>{u.fact}.</p>
                      <div className="sa-for">
                        {u.bills.length ? u.bills.map((b) => (
                          <button key={b} type="button" className="btn sm" onClick={() => onBill(b)}>Trace bill {b}</button>
                        )) : <small>Recorded for {supplier(file.supplier!).name}. No bill&apos;s answer needed it.</small>}
                      </div>
                    </li>
                  ))}
                </ul>
              </>
            ) : file.supplier ? (
              <p className="sa-none">Linked to {supplier(file.supplier).name}, but no line of it was needed as evidence.</p>
            ) : (
              <p className="sa-none">No GSTIN, Udyam number, supplier name, bill or order number of the three suppliers appears in this file, so it was linked to no one and the review did not use it.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
