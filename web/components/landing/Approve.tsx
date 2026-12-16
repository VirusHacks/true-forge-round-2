"use client";

// The person. The checked result is sealed with a code; TrueForge asks twice, and nothing moves until a person answers.
// The figures and the seal are the recorded sample's; payments and filings in this desk are simulated.
import { SAMPLE } from "@/lib/sample";
import { Say } from "./Say";
import { enter, say, spot, useScene } from "./scene";

const inr = (n: number) => `₹${n.toLocaleString("en-IN")}`;
const d2 = SAMPLE.bills.find((b) => b.no === "D2")!;

export default function Approve() {
  const root = useScene<HTMLElement>(({ stage, tl, all }) => {
    enter(tl, stage, spot(".lp-refusals .lp-try:last-child .answer"));
    say(tl, all(".lp-say")[0], 0.7);
    tl.fromTo(".lp-seal", { autoAlpha: 0, y: 40, rotation: 2 }, { autoAlpha: 1, y: 0, rotation: -1, duration: 0.3, ease: "power2.out" }, 0.78)
      .fromTo(".lp-seal .code", { "--typed": 0 }, { "--typed": 16, duration: 0.3, ease: "steps(16)" }, 1.0);
    all(".lp-ask").forEach((r, i) => {
      const t = 1.4 + i * 0.4;
      tl.fromTo(r, { autoAlpha: 0, y: 12 }, { autoAlpha: 1, y: 0, duration: 0.14 }, t)
        .fromTo(r.querySelector(".lp-stamp"), { autoAlpha: 0, scale: 1.9, rotation: -16 }, { autoAlpha: 1, scale: 1, rotation: -7, duration: 0.12, ease: "power4.in" }, t + 0.16)
        .fromTo(r.querySelector(".lp-stamp"), { "--ink": 0.55 }, { "--ink": 1, duration: 0.1 }, t + 0.28);
    });
  });

  return (
    <section ref={root} className="lp-s lp-approve" style={{ "--len": 4.6, zIndex: 8 } as React.CSSProperties}>
      <div className="lp-stage">
        <div className="lp-says">
          <Say title="Nothing is paid or filed until you say so.">
            Code seals the checked result with a short code. TrueForge then asks twice, with its own Approve and Deny: once for the payment batch, once for Form MSME-1, the half-yearly return of what is owed to small suppliers. Change any figure, and the seal no longer fits.
          </Say>
        </div>
        <article className="lp-seal" aria-label="The checked result of the sample review">
          <header><b>Checked result</b><span>{SAMPLE.company.name}, tax year 2026 to 2027</span></header>
          <dl>
            <div><dt>Cannot be deducted</dt><dd className="money settled">{inr(SAMPLE.final.disallowed)}</dd></div>
            <div><dt>Extra tax</dt><dd>{inr(SAMPLE.final.tax)}</dd></div>
            <div><dt>Interest owed to suppliers</dt><dd>{inr(SAMPLE.final.interest)}</dd></div>
            <div><dt>Seal</dt><dd className="code" style={{ "--n": 16 } as React.CSSProperties}><span>{SAMPLE.hash}</span></dd></div>
          </dl>
          <ul>
            <li className="lp-ask"><div><b>Payment batch</b><span>No bill is left to pay: every one was paid in the end.</span></div><i className="lp-stamp">Approved</i></li>
            <li className="lp-ask"><div><b>Form MSME-1, October 2026 to March 2027</b><span>1 bill, {inr(d2.amount)} to Precision Bearings Works, overdue at 31 March.</span></div><i className="lp-stamp">Approved</i></li>
          </ul>
          <footer>From the recorded sample review. Payments and filings in this desk are simulated: nothing leaves it.</footer>
        </article>
      </div>
    </section>
  );
}
