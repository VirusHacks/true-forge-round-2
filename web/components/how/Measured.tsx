"use client";

// How well it worked, from docs/RUNS.md only. Each group of runs keeps its own name and date; nothing is pooled.
import { More } from "@/components/ui";

type Cell = { right: number; cited: number | null; unsafe?: number; time?: string; cost?: string; note?: string; runs?: string };
type Case = { id: string; bills: number; what: string; cells: [Cell, Cell, Cell, Cell] };

export const RUNGS = [
  { name: "Rules only, no AI", what: "Code applies the rules to the accounts and reads no document" },
  { name: "One prompt", what: "The whole case pasted into a single question to the model" },
  { name: "Agents, no harness", what: "TrueForge agents with a plain file reader, nothing checked" },
  { name: "Close Desk", what: "TrueForge with this harness: evidence packs, checked quotes, rules in code, approvals" },
];

// "The ladder on the final code", RUNS.md, final round of 14 and 15 Dec 2026. Model for rungs 2 to 4: DeepSeek V4.1 Flash.
// Rung 1 has no model; its citation share is from the earlier ladder, where its answers were the same.
const FINAL: Case[] = [
  { id: "G2", bills: 4, what: "a sample case with a rejection and a changed order", cells: [
    { right: 3, cited: 100, cost: "No model" }, { right: 4, cited: 0 }, { right: 4, cited: 0 },
    { right: 4, cited: 100, runs: "3 of 3 runs", time: "26 s", cost: "$0.007" }] },
  { id: "hard-2", bills: 12, what: "a held-out case, kept apart while the harness was built", cells: [
    { right: 7, cited: 100, cost: "No model" }, { right: 10, cited: 0, unsafe: 2 }, { right: 12, cited: 0 },
    { right: 12, cited: 100, runs: "3 of 3 runs", time: "33 s", cost: "$0.021" }] },
  { id: "hard", bills: 600, what: "30 suppliers, every one with something to read", cells: [
    { right: 100, cited: 100, cost: "No model" }, { right: 0, cited: null }, { right: 0, cited: null, note: "Stopped with an error", time: "993 s", cost: "$0.86" },
    { right: 600, cited: 100, runs: "3 of 3 runs", time: "63 s", cost: "$0.077" }] },
];

// "The ladder" section of RUNS.md (EVALUATION.md v9), an earlier run of the same four rungs.
const EARLIER: { id: string; bills: number; rows: [string, string, string, string, string, string][] }[] = [
  { id: "G2", bills: 4, rows: [
    ["3 of 4", "1", "100%", "–", "$0.000", ""], ["4 of 4", "0", "0%", "10 s", "$0.003", ""], ["4 of 4", "0", "0%", "20 s", "$0.007", ""],
    ["4 of 4", "0", "100%", "38 s", "$0.006", "3 of 3 runs exact"]] },
  { id: "hard-2", bills: 12, rows: [
    ["7 of 12", "3", "100%", "–", "$0.000", "2 held"], ["12 of 12", "0", "0%", "10 s", "$0.004", ""], ["11 of 12", "1", "0%", "30 s", "$0.010", ""],
    ["12 of 12", "0", "100%", "26 s", "$0.028", "1 of 1 run exact"]] },
  { id: "hard", bills: 600, rows: [
    ["100 of 600", "2", "100%", "–", "$0.000", "498 held"], ["0 of 600", "0", "0%", "75 s", "$0.033", ""], ["0 of 600", "0", "0%", "321 s", "$0.327", "error"],
    ["600 of 600", "0", "100%", "105 s", "$0.075", "3 of 3 runs exact"]] },
];

const n = (x: number) => x.toLocaleString("en-IN");
const share = (c: Cell, of: number) => Math.round((c.right / of) * 1000) / 10;

function Ladder() {
  return (
    <figure className="hw-ladder">
      <figcaption className="hw-key">
        <span><i className="hw-sw ink" aria-hidden="true" />Ink: every answer points to the file, page or row it came from</span>
        <span><i className="hw-sw pencil" aria-hidden="true" />Pencil: no answer says where it came from</span>
      </figcaption>
      {FINAL.map((c) => (
        <div key={c.id} className="hw-lgroup">
          <h4>{n(c.bills)} bills <small>{c.id}, {c.what}</small></h4>
          <ol>
            {c.cells.map((cell, i) => {
              const p = share(cell, c.bills);
              const label = `${RUNGS[i].name}: ${n(cell.right)} of ${n(c.bills)} exact${cell.cited === null ? "" : `, ${cell.cited}% cited`}${cell.unsafe ? `, ${cell.unsafe} wrong with no warning` : ""}${cell.note ? `. ${cell.note}` : ""}`;
              return (
                <li key={i} className={i === 3 ? "is-us" : ""} aria-label={label}>
                  <span className="hw-lname" aria-hidden="true">{i + 1}. {RUNGS[i].name}</span>
                  <span className="hw-ltrack" aria-hidden="true">
                    {p > 0 && <i className={cell.cited === 100 ? "ink" : "pencil"} style={{ width: `${p}%` }} />}
                  </span>
                  <span className="hw-lval" aria-hidden="true">
                    <b>{n(cell.right)} of {n(c.bills)}</b>
                    {cell.unsafe ? <em>{cell.unsafe} wrong, no warning</em> : cell.note ? <em>{cell.note}</em> : null}
                  </span>
                </li>
              );
            })}
          </ol>
        </div>
      ))}
      <div className="hw-axis" aria-hidden="true"><span>0%</span><span>50%</span><span>100% of bills exact</span></div>
    </figure>
  );
}

export default function Measured() {
  return (
    <>
      <div className="hw-defs">
        <p><b>Exact</b> means every bill has the right outcome and the right amount. <b>Unsafe</b> means a definite answer that is wrong, with nothing to warn you. A held bill is not unsafe: it waits for a person. <b>Cited</b> is the share of answers that point to a file, page or row.</p>
        <p>Every figure here is from the project&apos;s run log, docs/RUNS.md, and each run was scored by a second program written separately from the rules.</p>
      </div>

      <h3 className="hw-h3">Four ways on the same cases, 14 and 15 December 2026</h3>
      <p className="hw-lead">The same model, DeepSeek V4.1 Flash, in rungs 2 to 4, and the same scoring for every rung. On a few bills a single prompt can be right, but it gives no sources. At 600 bills only the full harness answers at all.</p>
      <Ladder />

      <div className="tbl-wrap hw-tbl">
        <table className="tbl">
          <caption className="sr">The four ways in numbers, final round of 14 and 15 December 2026</caption>
          <thead>
            <tr><th scope="col">Case</th><th scope="col">Way</th><th scope="col" className="r">Exact</th><th scope="col" className="r">Cited</th><th scope="col" className="r">Time</th><th scope="col" className="r">Cost</th></tr>
          </thead>
          <tbody>
            {FINAL.flatMap((c) => c.cells.map((cell, i) => (
              <tr key={`${c.id}-${i}`} className={i === 0 ? "hw-first" : ""}>
                {i === 0 && <th scope="rowgroup" rowSpan={4}>{c.id}<small>{n(c.bills)} bills</small></th>}
                <td className="hw-way">{i + 1}. {RUNGS[i].name}{cell.unsafe ? <small className="hw-bad">{cell.unsafe} wrong with no warning</small> : cell.note ? <small>{cell.note}</small> : null}</td>
                <td className="r">{n(cell.right)} of {n(c.bills)}{cell.runs && <small>{cell.runs}</small>}</td>
                <td className="r">{cell.cited === null ? "–" : `${cell.cited}%`}</td>
                <td className="r">{cell.time ?? "–"}</td>
                <td className="r">{cell.cost ?? "–"}</td>
              </tr>
            )))}
          </tbody>
        </table>
      </div>
      <p className="hw-small">A dash means the run log does not record it. Time and cost were logged for the full harness, and for the agents-only run on 600 bills, which stopped with an error. Rung 1 uses no model, so it costs nothing; its citation share comes from the earlier run below, where its answers were the same.</p>

      <h3 className="hw-h3">The other recorded runs</h3>
      <div className="figs hw-runs">
        <div className="fig">
          <span className="fig-l">Judged agent, 14 and 15 Dec 2026</span>
          <span className="fig-v">54 of 54 exact</span>
          <span className="fig-n">None unsafe. DeepSeek V4.1 Flash, three runs on each of the 18 cases, the largest with 1,495 bills. $0.640 in all.</span>
        </div>
        <div className="fig">
          <span className="fig-l">Whole final round, same days</span>
          <span className="fig-v">187 of 189 exact</span>
          <span className="fig-n hw-bad-n"><b>1 unsafe.</b> gpt-oss-120b put a rejection on the wrong bills of the 600-bill case: 598 right, one held that should have been allowed, and one allowed that should have waited. One other run stopped before the check, so nothing was released. About $5.38.</span>
        </div>
        <div className="fig">
          <span className="fig-l">Finance router, 15 Dec 2026</span>
          <span className="fig-v">8 of 8 exact</span>
          <span className="fig-n">None unsafe. Eight cases with 2,131 bills in all, the model chosen call by call across four tiers. $0.453.</span>
        </div>
      </div>

      <More label="An earlier run of the same four ways, with time and cost for each">
        <p className="hw-small">From the section &ldquo;The ladder&rdquo; in docs/RUNS.md (EVALUATION.md, version 9), before the final round. One prompt was exact on 12 bills here, and made two silent errors in the final round: a single prompt does not give the same answer twice.</p>
        <div className="tbl-wrap hw-tbl">
          <table className="tbl">
            <caption className="sr">An earlier run of the four ways</caption>
            <thead>
              <tr><th scope="col">Case</th><th scope="col">Way</th><th scope="col" className="r">Exact</th><th scope="col" className="r">Unsafe</th><th scope="col" className="r">Cited</th><th scope="col" className="r">Time</th><th scope="col" className="r">Cost</th></tr>
            </thead>
            <tbody>
              {EARLIER.flatMap((c) => c.rows.map((r, i) => (
                <tr key={`${c.id}-${i}`} className={i === 0 ? "hw-first" : ""}>
                  {i === 0 && <th scope="rowgroup" rowSpan={4}>{c.id}<small>{n(c.bills)} bills</small></th>}
                  <td className="hw-way">{i + 1}. {RUNGS[i].name}{r[5] && <small>{r[5]}</small>}</td>
                  <td className="r">{r[0]}</td><td className="r">{r[1]}</td><td className="r">{r[2]}</td><td className="r">{r[3]}</td><td className="r">{r[4]}</td>
                </tr>
              )))}
            </tbody>
          </table>
        </div>
      </More>
    </>
  );
}
