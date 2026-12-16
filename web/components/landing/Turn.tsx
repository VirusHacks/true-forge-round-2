"use client";

// The turn. Two emails in the pile change bill D1: Acme rejected the goods in writing on 5 March and the supplier fixed them
// on 15 March, so the 45 days count from 15 March. The same bill, paid on the same day, is now on time.
import { Fragment } from "react";
import { SAMPLE } from "@/lib/sample";
import { Say } from "./Say";
import { enter, say, useScene } from "./scene";

const FROM = -6, TO = 64, at = (d: number) => `${((d - FROM) / (TO - FROM)) * 100}%`;
const WAS = 45, GOT = 0, NO = 4, FIXED = 14, DUE = 59, PAID = 55, END = 30.5;    // days after 1 March 2027
const mail = (id: string) => SAMPLE.files.find((f) => f.id === `correspondence/${id}.txt`)!;
const d1 = SAMPLE.bills.find((b) => b.no === "D1")!;
const inr = (n: number) => `₹${n.toLocaleString("en-IN")}`;

function Letter({ id, quote, dated }: { id: string; quote: string; dated: string }) {
  const f = mail(id);
  return (
    <article className="lp-letter" data-mail={id}>
      <header><b>{f.title}</b><span>{f.from?.split("@")[0] === "accounts" ? "Acme Components to Precision Bearings Works" : "Precision Bearings Works to Acme Components"}, {dated}</span></header>
      {f.lines.map((l, i) => {
        const k = l.indexOf(quote);
        return <p key={i}>{k < 0 ? l : <>{l.slice(0, k)}<mark className="lp-q"><span>{quote}</span></mark>{l.slice(k + quote.length)}</>}</p>;
      })}
    </article>
  );
}

export default function Turn() {
  const root = useScene<HTMLElement>(({ stage, tl, all, phone }) => {
    enter(tl, stage, "split");
    const [a, b, c, d] = all(".lp-say");
    say(tl, a, 0.72, 1.6); say(tl, b, 1.95, 2.8); say(tl, c, 3.14, 3.75); say(tl, d, 4.1);
    tl.fromTo(".lp-letter[data-mail='EM-0004']", { autoAlpha: 0, x: 60, rotation: 3 }, { autoAlpha: 1, x: 0, rotation: -1.2, duration: 0.34, ease: "power2.out" }, 0.8)
      .fromTo(".lp-letter[data-mail='EM-0004'] .lp-q", { "--sweep": "0%" }, { "--sweep": "100%", duration: 0.3 }, 1.12)
      .fromTo(".lp-tmark.no", { autoAlpha: 0, y: -8 }, { autoAlpha: 1, y: 0, duration: 0.14 }, 1.3);
    tl.fromTo(".lp-letter[data-mail='EM-0003']", { autoAlpha: 0, x: 60, rotation: 4 }, { autoAlpha: 1, x: phone ? 0 : 34, y: phone ? 0 : 150, rotation: 1.4, duration: 0.34, ease: "power2.out" }, 2.0)
      .fromTo(".lp-letter[data-mail='EM-0003'] .lp-q", { "--sweep": "0%" }, { "--sweep": "100%", duration: 0.3 }, 2.3)
      .fromTo(".lp-tmark.fixed", { autoAlpha: 0, y: -8 }, { autoAlpha: 1, y: 0, duration: 0.14 }, 2.4);
    // the 45 days come unpicked and are sewn again from the day the goods were fixed
    tl.to(".lp-tsew", { clipPath: "inset(-10px 100% -10px 0%)", duration: 0.24, ease: "power1.in" }, 2.46)
      .set(".lp-tsew", { left: at(FIXED) }, 2.71).to(".lp-tsew", { clipPath: "inset(-10px 0% -10px 0%)", duration: 0.4 }, 2.72)
      .to(".lp-tmark.due", { left: at(DUE), duration: 0.4, ease: "power1.inOut" }, 2.72).set(".lp-tmark.due b", { textContent: "29 April" }, 2.9)
      .to(".lp-tlate", { autoAlpha: 0, scaleX: 0.2, duration: 0.2 }, 2.72);
    tl.to(".lp-tmark.paid", { "--c": "var(--ok)", duration: 0.1 }, 3.2).fromTo(".lp-tok", { autoAlpha: 0, y: 10 }, { autoAlpha: 1, y: 0, duration: 0.2 }, 3.22);
    // the answer for the whole case
    tl.to(".lp-letter", { autoAlpha: 0, y: -30, duration: 0.24, stagger: 0.04 }, 3.98).fromTo(".lp-sum", { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.2 }, 4.1)
      .fromTo(".lp-sum .was .money", { "--strike": "0%" }, { "--strike": "100%", duration: 0.24 }, 4.3).fromTo(".lp-sum .now", { autoAlpha: 0, y: 20 }, { autoAlpha: 1, y: 0, duration: 0.24, ease: "power2.out" }, 4.42);
  });

  return (
    <section ref={root} className="lp-s lp-turn" style={{ "--len": 7.2, zIndex: 5 } as React.CSSProperties}>
      <div className="lp-stage lp-page">
        <div className="lp-says">
          <Say title="But an email says otherwise.">Four days after the goods arrived, Acme wrote to the supplier and refused them.</Say>
          <Say title="Refused goods are not accepted goods.">The law counts the days from acceptance, and a written refusal within 15 days stops the count. The supplier fixed the goods on 15 March, so the 45 days start from there.</Say>
          <Say title="Paid four days early. It can be deducted.">The last day moves to 29 April. The payment on 25 April was in time, so the ₹4,00,000 counts as an expense this year.</Say>
          <Say title="Reading the papers changed the answer.">From the books alone, ₹7,50,000 of Acme’s bills could not be deducted. Once the papers were read, ₹3,50,000. The other two late bills stay late, and the papers say exactly why.</Say>
        </div>
        <div className="lp-letters" aria-label="Two emails from the sample">
          <Letter id="EM-0004" quote={SAMPLE.quotes.rejected} dated="5 March 2027" />
          <Letter id="EM-0003" quote={SAMPLE.quotes.fixed} dated="15 March 2027" />
        </div>
        <div className="lp-sum" aria-label="The answer for the whole sample">
          <div className="was"><span>First answer, from the books</span><b className="money pencil">{inr(SAMPLE.first.disallowed)}</b><small>Extra tax {inr(SAMPLE.first.tax)}</small></div>
          <div className="now"><span>Checked answer, with the papers read</span><b className="money settled">{inr(SAMPLE.final.disallowed)}</b><small>Extra tax {inr(SAMPLE.final.tax)}</small></div>
        </div>
        <div className="lp-truler" aria-hidden="true">
          <div className="lp-ticks" />
          {([["Feb", FROM], ["March 2027", 0], ["April", 31], ["May", 61]] as const).map(([m, x]) => <span key={m} className="lp-month" style={{ left: at(x) }}>{m}</span>)}
          <div className="lp-sew lp-tsew" style={{ left: at(GOT), width: `${(WAS / (TO - FROM)) * 100}%` }} />
          <div className="lp-end" style={{ left: at(END) }}><i /><i /></div>
          <div className="lp-tlate" style={{ left: at(WAS), width: `${((PAID - WAS) / (TO - FROM)) * 100}%` }}>late</div>
          {([["got", GOT, "1 March", "Goods arrive"], ["no", NO, "5 March", "Refused"], ["fixed", FIXED, "15 March", "Fixed: accepted"], ["due", WAS, "15 April", "Last day to pay"], ["paid", PAID, "25 April", "Paid"]] as const).map(([k, x, t, s]) => (
            <Fragment key={k}><div className={`lp-tmark ${k}`} style={{ left: at(x) }}><b>{t}</b>{s}</div></Fragment>
          ))}
          <div className="lp-tok" style={{ left: at(PAID) }}>On time, {DUE - PAID} days early</div>
        </div>
        <p className="sr">Bill D1, {inr(d1.amount)}: received {d1.received}, accepted {d1.final.accepted}, due {d1.final.due}, paid {d1.paid}.</p>
      </div>
    </section>
  );
}
