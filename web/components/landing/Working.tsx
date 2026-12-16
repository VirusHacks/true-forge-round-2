"use client";

// How bill D1 was decided, step by step, as the harness traced it (GET /api/trace for D1 in the recorded run): what the
// papers say, read by an agent; the rule, applied by code; the figure that follows.
import Link from "next/link";
import { SAMPLE } from "@/lib/sample";
import { Say } from "./Say";
import { enter, say, useScene } from "./scene";

const STEPS: { read: React.ReactNode; rule: string; law: string; figure: string }[] = [
  { read: <><q>{SAMPLE.quotes.rejected}</q><small>Acme to the supplier, 5 March</small><q>{SAMPLE.quotes.fixed}</q><small>The supplier’s reply, 15 March</small></>, rule: "A refusal sent within 15 days of delivery moves acceptance to the day the goods were fixed.", law: "MSMED Act s.2(b)", figure: "Accepted 15 March" },
  { read: <><q>{SAMPLE.quotes.amended}</q><small>Signed change to order P-401, from 1 December 2026</small></>, rule: "Days agreed in writing count, up to 45. With nothing in writing, 15.", law: "MSMED Act s.15", figure: "45 days to pay" },
  { read: <span className="none">Nothing to read: both figures come from the steps above.</span>, rule: "The last day is the day of acceptance plus the days to pay.", law: "MSMED Act s.15", figure: "Last day 29 April" },
  { read: <><span className="row">Paid ₹4,00,000 on 25 April</span><small>The books, row L-00007</small></>, rule: "A bill paid by its last day counts as an expense this year.", law: "Income-tax Act 2025 s.37(2)(g)", figure: "Counts: ₹0 to add back" },
];

export default function Working() {
  const root = useScene<HTMLElement>(({ stage, tl, all }) => {
    enter(tl, stage, "up");
    const [a, b] = all(".lp-say");
    say(tl, a, 0.66, 1.9); say(tl, b, 2.25);
    tl.fromTo(".lp-proof thead", { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.14 }, 0.74);
    all(".lp-proof tbody tr").forEach((r, i) => {
      const t = 0.82 + i * 0.3;
      tl.fromTo(r.children[0], { autoAlpha: 0, x: -18 }, { autoAlpha: 1, x: 0, duration: 0.16 }, t).fromTo(r.children[1], { autoAlpha: 0, x: -18 }, { autoAlpha: 1, x: 0, duration: 0.16 }, t + 0.08)
        .fromTo(r.children[2], { autoAlpha: 0, scale: 0.92 }, { autoAlpha: 1, scale: 1, duration: 0.16, ease: "back.out(2)" }, t + 0.16);
    });
  });

  return (
    <section ref={root} className="lp-s lp-working" style={{ "--len": 5, zIndex: 6 } as React.CSSProperties}>
      <div className="lp-stage lp-page">
        <div className="lp-says">
          <Say title="The model never writes a figure.">An agent records facts, each with the exact words behind it. Code checks that those words are on that page, then works out every date and every rupee by the rules.</Say>
          <Say title="A second program tests the first.">
            It was written separately and shares no code with the rules. It agrees on 405 test cases and caught 10 of 10 mistakes planted in the rules on purpose. It reads the law the same way, so it catches slips in the code, not a wrong reading of the law.
            <span className="lp-act"><Link href="/how" className="lp-more">Try the rule on bill D1 yourself</Link></span>
          </Say>
        </div>
        <div className="lp-proofbox"><table className="lp-proof">
          <caption className="sr">How bill D1 was decided</caption>
          <thead><tr><th scope="col"><i className="ai" />What the papers say, read by an agent</th><th scope="col"><i className="code" />The rule, applied by code</th><th scope="col">The figure</th></tr></thead>
          <tbody>
            {STEPS.map((s) => <tr key={s.figure}><td>{s.read}</td><td>{s.rule}<small>{s.law}</small></td><td><b>{s.figure}</b></td></tr>)}
          </tbody>
        </table></div>
      </div>
    </section>
  );
}
