"use client";

// A finished review that needs no server: case G2 and its recorded run. A reader picks one of four bills and follows it
// from the files (Read documents) through the proof (Trace finding) to the totals and the approvals (Review report).
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { HelpTip } from "@/components/Guide";
import { ActorIcon } from "@/components/icons";
import { Fig, Head, Mark, Money, Page, plural, Section } from "@/components/ui";
import { clock, day, inr } from "@/lib/api";
import { SAMPLE } from "@/lib/sample";
import "@/app/styles/sample.css";
import { BILLS, billsOf, fileById, isBill, KEY_FILE, supplier, type BillNo } from "./data";
import { Drawer } from "./Drawer";
import { RECORD } from "./record";
import { Trace } from "./Trace";
import { SampleSources } from "./Viewer";

const CHAPTERS = [{ id: "read", label: "Read documents" }, { id: "trace", label: "Trace finding" }, { id: "report", label: "Review report" }];
const pct = (rate: string) => `${+(Number(rate) * 100).toFixed(3)}%`;
const and = (xs: string[]) => (xs.length > 1 ? `${xs.slice(0, -1).join(", ")} and ${xs.at(-1)}` : xs.join(""));
const reduced = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The address holds the bill and the open file, so a link shows the same page. */
function useChoice() {
  const q = useSearchParams();
  const qb = q.get("bill"), qf = q.get("file");
  const bill: BillNo = isBill(qb) ? qb : "D1";
  const file = fileById(qf) ?? fileById(KEY_FILE[bill])!;
  const set = useCallback((b: BillNo, f: string | null) => {
    const u = new URL(window.location.href);
    u.searchParams.set("bill", b);
    if (f) u.searchParams.set("file", f); else u.searchParams.delete("file");
    window.history.replaceState(null, "", u.pathname + u.search + u.hash);
  }, []);
  return { bill, file, set };
}

export default function Sample() {
  const { bill, file, set } = useChoice();
  const [at, setAt] = useState("read");

  /** A new bill keeps the open file when that file speaks about it; otherwise the drawer opens the file the bill turns on. */
  const pick = (b: BillNo) => set(b, billsOf(file.id).includes(b) ? file.id : null);
  const go = (id: string, b?: BillNo) => {
    if (b) set(b, file.id);
    const el = document.getElementById(id);
    el?.scrollIntoView({ behavior: reduced() ? "auto" : "smooth", block: "start" });
    el?.querySelector<HTMLElement>("h2")?.focus({ preventScroll: true });
  };

  useEffect(() => {                                                          // the chapter being read is marked in the bar
    let raf = 0;
    const look = () => { raf = 0; const y = window.innerHeight * 0.4; setAt(CHAPTERS.filter((c) => (document.getElementById(c.id)?.getBoundingClientRect().top ?? 1e9) < y).at(-1)?.id ?? "read"); };
    const on = () => { raf ||= requestAnimationFrame(look); };
    look();
    window.addEventListener("scroll", on, { passive: true });
    return () => { window.removeEventListener("scroll", on); cancelAnimationFrame(raf); };
  }, []);

  const [pay, filing] = [RECORD.payment, RECORD.filing];
  const [from, to] = filing.period.split(" to ");
  const sumFirst = SAMPLE.first, sumFinal = SAMPLE.final;

  return (
    <SampleSources>
      <Page className="sa">
        <Head back={{ href: "/", label: "The story" }} title="A finished review"
          actions={<Link href="/review" className="btn primary">Start a review</Link>}>
          <p>Four bills from one company&apos;s year, followed from the files to the answer. The documents were read and quoted word for word, code worked out every date and rupee, and a person approved.</p>
          <p className="sa-rec">
            <span className="sa-rec-tag">Recorded sample</span>
            Case G2, reviewed on {day(RECORD.at)}. The data is synthetic, the files are typeset from it, and the approvals were simulated. Nothing on this page is live.
          </p>
        </Head>

        <div className="sa-bar">
          <nav aria-label="Chapters" className="sa-chapters">
            {CHAPTERS.map((c, i) => (
              <a key={c.id} href={`#${c.id}`} aria-current={at === c.id ? "step" : undefined} onClick={(e) => { e.preventDefault(); go(c.id); }}>
                <span className="sa-n" aria-hidden="true">{i + 1}</span>{c.label}
              </a>
            ))}
          </nav>
          <div className="sa-switch" role="radiogroup" aria-label="Bill to follow">
            <span aria-hidden="true">Bill</span>
            {BILLS.map((b) => (
              <button key={b.no} type="button" role="radio" aria-checked={b.no === bill} tabIndex={b.no === bill ? 0 : -1} onClick={() => pick(b.no)}
                onKeyDown={(e) => {
                  const d = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
                  if (!d) return;
                  e.preventDefault();
                  const n = BILLS[(BILLS.findIndex((x) => x.no === bill) + d + BILLS.length) % BILLS.length].no;
                  pick(n);
                  (e.currentTarget.parentElement?.querySelector(`[data-b="${n}"]`) as HTMLElement | null)?.focus();
                }} data-b={b.no}>{b.no}</button>
            ))}
          </div>
        </div>

        <Section title="Four bills" note="Each one turns on a different document. Pick one and the whole page follows it.">
          <fieldset className="sa-pick sheet">
            <legend className="sr">Bill to follow</legend>
            {BILLS.map((b) => (
              <label key={b.no} className={b.no === bill ? "on" : ""}>
                <input type="radio" name="sa-bill" checked={b.no === bill} onChange={() => pick(b.no)} />
                <span className="sa-pick-n"><b>Bill {b.no}</b><small>{supplier(b.supplier).name}</small></span>
                <span className="sa-pick-a"><Money value={b.amount} /></span>
                <span className="sa-pick-s">
                  <span className="sa-was"><Mark status={b.first.status} /></span>
                  <ArrowRight size={15} aria-hidden="true" /><span className="sr">then</span>
                  <Mark status={b.final.status} />
                </span>
              </label>
            ))}
          </fieldset>
        </Section>

        <Section id="read" title="Read documents" note={`The case came with ${SAMPLE.graph.documents} files. Code linked ${SAMPLE.graph.linked_documents} of them to the three suppliers; ${SAMPLE.graph.unlinked_documents} name none of them.`}>
          <p className="sa-lede">Code linked each file to a supplier by what it found in it, such as a GSTIN, a Udyam number, a name, or a bill or order number: {SAMPLE.graph.links} links in all. In this run an AI agent read the files of {supplier("V04").name}, and code read those of the other two. Either way, a fact counts only with a quote that is word for word in its file.</p>
          <Drawer file={file} bill={bill} onFile={(id) => set(bill, id)} onBill={(b) => go("trace", b)} />
          <p className="sa-fine">Typeset from the sample: the words are the files&apos; own, the layout is not. Every name, number and email address is synthetic.</p>
        </Section>

        <Section id="trace" title="Trace finding" note="Pencil is the answer from the accounts alone. Ink is the answer once the documents were read, checked by code.">
          <Trace no={bill} key={bill} />
        </Section>

        <Section id="report" title="Review report" note={`The books as they stood on ${day(SAMPLE.asOf)}, for the year to ${day(SAMPLE.taxYear.end)}.`}>
          <div className="figs sa-figs">
            <Fig label="Cannot be deducted" help="disallowed" value={<Money value={sumFinal.disallowed} state="settled" />}
              note={<><span className="pencil">{inr(sumFirst.disallowed)}</span> from the accounts alone</>} />
            <Fig label="Extra tax this year" help="tax_effect" value={<Money value={sumFinal.tax} state="settled" />}
              note={<><span className="pencil">{inr(sumFirst.tax)}</span> from the accounts alone. {pct(SAMPLE.taxRate)} of the amount</>} />
            <Fig label="Interest owed to suppliers" help="s16_interest" value={<Money value={sumFinal.interest} state="settled" />}
              note={BILLS.filter((b) => b.final.interest).map((b) => `${inr(b.final.interest)} on ${b.no}`).join(", ")} />
            <Fig label="Bills held" help="held" value={BILLS.filter((b) => b.final.status === "HELD").length}
              note={`${BILLS.filter((b) => b.final.status === "HELD").map((b) => b.no).join(", ")}, until a person says what was supplied`} />
          </div>

          <div className="tbl-wrap sa-tbl">
            <table className="tbl">
              <caption className="sr">The four bills, before and after the documents were read</caption>
              <thead><tr><th>Bill</th><th>Supplier</th><th className="r">Amount</th><th>From the accounts alone</th><th>After the documents</th><th className="r">Cannot be deducted</th><th className="r">Interest</th></tr></thead>
              <tbody>
                {BILLS.map((b) => (
                  <tr key={b.no} aria-selected={b.no === bill}>
                    <td className="c-bill"><button type="button" className="sa-link" onClick={() => go("trace", b.no)} aria-label={`Bill ${b.no}, follow it`}>{b.no}</button></td>
                    <td className="c-sup">{supplier(b.supplier).name}</td>
                    <td className="r c-amt"><Money value={b.amount} /></td>
                    <td className="sa-was c-was" data-l="From the accounts alone"><Mark status={b.first.status} /></td>
                    <td className="c-now" data-l="After the documents"><Mark status={b.final.status} /></td>
                    <td className="r c-cut" data-l="Cannot be deducted"><Money value={b.final.disallowed} /></td>
                    <td className="r c-int" data-l="Interest">{b.final.interest ? inr(b.final.interest) : "–"}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot><tr><td colSpan={2} className="c-bill">{plural(BILLS.length, "bill")}</td><td className="r c-amt">{inr(BILLS.reduce((n, b) => n + b.amount, 0))}</td><td className="sa-was c-was" data-l="From the accounts alone">{inr(sumFirst.disallowed)}</td><td className="c-now" /><td className="r c-cut" data-l="Cannot be deducted">{inr(sumFinal.disallowed)}</td><td className="r c-int" data-l="Interest">{inr(sumFinal.interest)}</td></tr></tfoot>
            </table>
          </div>

          <div className="sa-approved">
            <h3>What a person approved in TrueForge</h3>
            <p className="sa-sim">Simulated in the recorded run. Nothing was paid and nothing was filed.</p>
            <ul className="sa-acts sheet">
              <li>
                <ActorIcon actor="person" size={22} />
                <div>
                  <b>Payment batch: nothing to pay</b>
                  <p>{pay.items.length ? `${plural(pay.items.length, "bill")}, ${inr(pay.total)}.` : `No bill was left to pay: ${and(BILLS.filter((b) => b.paid).map((b) => b.no))} were already paid, and ${and(BILLS.filter((b) => b.final.status === "HELD").map((b) => b.no))} is held.`}</p>
                </div>
                <span className="sa-when">Approved {day(pay.at)}, {clock(pay.at)}</span>
              </li>
              <li>
                <ActorIcon actor="person" size={22} />
                <div>
                  <b>Form {filing.form} for {day(from)} to {day(to)}</b>
                  <p>Lists {plural(filing.items.length, "bill")}: {filing.items.map((i) => `${i.invoice_no} to ${i.supplier}, ${inr(i.amount_due)}, due since ${day(i.due_since)}`).join("; ")}. The form was due by {day(filing.due_by)}.</p>
                </div>
                <span className="sa-when">Approved {day(filing.at)}, {clock(filing.at)}</span>
              </li>
            </ul>
            <p className="sa-seal">Both approvals are tied to the check code <span className="nowrap"><span className="code">{SAMPLE.hash}</span><HelpTip glossary="findings_hash" /></span>. It is worked out from every checked figure: if one rupee changed, the code would change and the approvals would no longer fit.</p>
          </div>
        </Section>

        <section className="sa-end" aria-labelledby="sa-end-h">
          <h2 id="sa-end-h">Your own year, the same way</h2>
          <p>Bring a purchase ledger and the documents behind it. The review reads them, works out every figure and waits for your approval.</p>
          <div className="sa-end-act">
            <Link href="/review" className="btn primary lg">Start a review</Link>
            <Link href="/how" className="btn lg">How it works</Link>
          </div>
        </section>
      </Page>
    </SampleSources>
  );
}
