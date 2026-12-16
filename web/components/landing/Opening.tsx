"use client";

// The cover and the first page. The cord comes undone, the cloth folds up until only the strip with the menu is left, and
// under it lies one bill on a line of days: the rule, told with the sample's first bill.
import Link from "next/link";
import { useEffect, useRef } from "react";
import { createCloth, typeset, type Cloth } from "./cloth";
import { Say, Words } from "./Say";
import { calm, say, useScene, whileNear } from "./scene";
import { cord, fit, spline, type Pt } from "./thread";

const FROM = -6, TO = 64, DUE = 45, PAID = 55, YEAR_END = 30.5;                  // days after 1 March 2027
const mix = (a: number, b: number, t: number) => a + (b - a) * t, clamp = (x: number) => Math.min(1, Math.max(0, x));
const ease = (t: number) => t * t * (3 - 2 * t);

/** The two halves of the cord, tied in a bow (0) or pulled apart and gone (1). */
function bow(w: number, h: number, t: number): [Pt[], Pt[]] {
  const u = Math.min(w / 1440, h / 860) * (w < 720 ? 1.25 : 1), x = w < 720 ? w * 0.66 : w * 0.755, y = h * 0.34, loose = ease(clamp(t / 0.5)), off = ease(clamp((t - 0.42) / 0.58)), fall = off * h * 0.1;
  const L = 1 - loose, T = 1 + loose * 0.9, side = (s: 1 | -1): Pt[] => {
    const dx = -s * off * w * 1.25, k = (px: number, py: number): Pt => [x + s * px * u + dx, y + py * u + fall];
    const far: Pt = [s > 0 ? -60 + dx * 0.2 : w + 60 + dx * 0.2, y + (s > 0 ? 10 : -6) * u + fall * 0.4], half: Pt = [mix(far[0], x + dx, 0.5), y + 13 * u + fall];
    return [far, half, k(-14, 3), k(6, -5), k(mix(8, 92, L), mix(0, -78, L)), k(mix(10, 196, L), mix(2, -62, L)), k(mix(12, 206, L), mix(4, 10, L)), k(mix(12, 104, L), mix(6, 44, L)), k(2, 5), k(-34, 64 * T), k(-58 * T, 150 * T), k(-40 * T, 238 * T)];
  };
  return [side(1), side(-1)];
}

export default function Opening() {
  const hero = useRef<HTMLHeadingElement>(null), state = useRef({ fold: 0, untie: 0, tied: 0 });
  const root = useScene<HTMLElement>(({ root, tl, w, h, phone, all, one, calm: quiet }) => {
    const s = state.current, cover = one(".lp-cover"), day = (d: number) => `${((d - FROM) / (TO - FROM)) * 100}%`;
    root.style.setProperty("--day", `${one(".lp-days").clientWidth / (TO - FROM)}px`);
    if (!quiet) tl.fromTo(s, { untie: 0 }, { untie: 1, duration: 0.62 }, 0.02).fromTo(s, { fold: 0 }, { fold: 1, duration: 1, ease: "sine.inOut" }, 0.22)
      .fromTo(document.documentElement, { "--gathered": 0 }, { "--gathered": 1, duration: 0.12 }, 1.02);
    tl.fromTo(".lp-slip", { y: -h * 0.16, rotate: -9 }, { y: 0, rotate: -2.2, duration: 0.5, ease: "power2.out" }, 0.78);
    const [a, b, c, d] = all(".lp-say");
    say(tl, a, 1.02, 1.55); say(tl, b, 1.9, 2.5); say(tl, c, 2.85, 3.4); say(tl, d, 3.75);
    tl.fromTo(".lp-sew", { clipPath: "inset(-10px 100% -10px 0)" }, { clipPath: "inset(-10px 0% -10px 0)", duration: 0.66 }, 1.95);
    const count = { d: 0 }, num = one(".lp-count b");
    tl.set(".lp-count", { autoAlpha: 1 }, 1.95).fromTo(count, { d: 0 }, { d: DUE, duration: 0.66, onUpdate: () => { const n = String(Math.round(count.d)); if (num.textContent !== n) num.textContent = n; } }, 1.95).fromTo(".lp-count", { left: day(0) }, { left: day(DUE), duration: 0.66 }, 1.95);
    tl.fromTo(".lp-mark.due", { autoAlpha: 0, y: -8 }, { autoAlpha: 1, y: 0, duration: 0.12 }, 2.55).fromTo(".lp-mark.end", { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.14 }, 2.9).fromTo(".lp-end i", { scaleY: 0 }, { scaleY: 1, duration: 0.24, ease: "power2.out" }, 2.86);
    tl.fromTo(".lp-late", { scaleX: 0.02, autoAlpha: 0 }, { scaleX: 1, autoAlpha: 1, duration: 0.5, ease: "power1.out" }, 2.95).fromTo(".lp-mark.paid", { left: day(DUE), autoAlpha: 0 }, { left: day(PAID), autoAlpha: 1, duration: 0.5, ease: "power1.out" }, 2.95).to(".lp-count", { autoAlpha: 0, duration: 0.1 }, 2.85);
    if (phone) tl.to(".lp-slip", { autoAlpha: 0, duration: 0.16 }, 1.75);
    cover.classList.toggle("flat", quiet);
  });

  useEffect(() => {
    const el = root.current!, stage = el.querySelector<HTMLElement>(".lp-stage")!, cover = el.querySelector<HTMLElement>(".lp-cover")!, [cc, rc] = cover.querySelectorAll("canvas");
    const s = state.current, quiet = calm(); let cloth: Cloth | null = null, w = 0, h = 0, seen = "", rope: CanvasRenderingContext2D | null = null, gone = false;
    const light: [number, number] = [-0.62, 0.55], aim = { x: -0.62, y: 0.55 };
    const size = () => {
      w = stage.clientWidth; h = quiet ? cover.clientHeight : stage.clientHeight; rope = fit(rc, w, h); seen = "";
      if (!cloth) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2); cloth.resize(w, h, dpr); const r = cover.getBoundingClientRect();
      cover.style.clipPath = ""; cloth.print(typeset(hero.current!, new DOMRect(r.left, r.top, w, h), dpr));
    };
    const start = () => {
      if (gone) return;
      try { cloth = createCloth(cc); } catch { cloth = null; }
      size(); cover.classList.toggle("woven", !!cloth);
      if (quiet) { s.tied = 1; paint(0, 0); }
    };
    const paint = (t: number, dt: number) => {
      if (!w) return;
      if (s.tied < 1 && !quiet) s.tied = Math.min(1, s.tied + dt / 1.5);
      light[0] += (aim.x - light[0]) * 0.08; light[1] += (aim.y - light[1]) * 0.08;
      const moving = s.fold > 0 && s.fold < 1, key = `${s.fold.toFixed(4)}/${s.untie.toFixed(3)}/${s.tied.toFixed(3)}/${light[0].toFixed(3)}/${light[1].toFixed(3)}`;
      if (key === seen) return;
      seen = key;
      cover.style.visibility = s.fold >= 1 ? "hidden" : "visible";
      if (s.fold >= 1) return;
      cloth?.draw(s.fold, { light, time: t, flutter: moving ? Math.sin(Math.PI * s.fold) : 0 });
      const [l, r] = cloth?.clear(s.fold) ?? [h * (1 - s.fold), h * (1 - s.fold)], words = cover.querySelector<HTMLElement>(".lp-cover-in")!;
      words.style.clipPath = s.fold > 0 ? `polygon(0 0, 100% 0, 100% ${r}px, 0 ${l}px)` : "";
      if (!cloth) cover.style.clipPath = s.fold > 0 ? `polygon(0 0, 100% 0, 100% ${r}px, 0 ${l}px)` : "";
      if (!rope) return;
      rope.clearRect(0, 0, w, h);
      if (s.untie >= 1) return;
      const [a, b] = bow(w, h, s.untie), width = Math.max(3.4, Math.min(w, h * 1.6) / 250), e = 1 - (1 - s.tied) ** 3;
      rope.save(); if (s.fold > 0) { rope.beginPath(); rope.moveTo(0, 0); rope.lineTo(w, 0); rope.lineTo(w, r); rope.lineTo(0, l); rope.clip(); }
      cord(rope, spline(b), { r: width, to: e }); cord(rope, spline(a), { r: width, to: e });
      rope.restore();
    };
    document.fonts.ready.then(start);
    const stop = quiet ? () => {} : whileNear(el, paint), later = () => { if (w !== stage.clientWidth || Math.abs(h - stage.clientHeight) > 120) size(); };
    const move = (e: PointerEvent) => { if (e.pointerType === "mouse") { aim.x = -0.62 + (e.clientX / innerWidth - 0.3) * 0.5; aim.y = 0.55 - (e.clientY / innerHeight - 0.4) * 0.4; } };
    window.addEventListener("resize", later); if (!quiet) window.addEventListener("pointermove", move, { passive: true });
    return () => { gone = true; stop(); window.removeEventListener("resize", later); window.removeEventListener("pointermove", move); cloth?.dispose(); };
  }, [root]);

  return (
    <section ref={root} className="lp-s lp-opening" id="story" style={{ "--len": 6 } as React.CSSProperties}>
      <div className="lp-stage">
        <div className="lp-first lp-page">
          <div className="lp-says">
            <Say title="Goods worth ₹4,00,000 arrive on 1 March.">A small supplier has sent bearings to Acme Components. This is the bill.</Say>
            <Say title="They had agreed on 45 days, in writing.">India protects small suppliers. A buyer must pay within the agreed days, and 45 is the most anyone may agree. With nothing in writing, it is 15.</Say>
            <Say title="The bill is paid on 25 April.">Ten days after the last day, and after 31 March, when the tax year closes.</Say>
            <Say title="Late. So none of it can be deducted this year.">Acme pays tax as if it had never bought the goods: <b className="pencil">₹1,00,672</b> more. That is the first answer, worked out from the accounts alone.</Say>
          </div>
          <div className="lp-ruler">
            <article className="lp-slip" aria-label="Bill D1">
              <h3>Tax invoice</h3><p>Invoice No.: D1<br />Supplier: Precision Bearings Works<br />Bill to: Acme Components Pvt Ltd</p><b>Taxable value: Rs. 4,00,000</b>
            </article>
            <div className="lp-days" aria-hidden="true">
              <div className="lp-ticks" />
              {[["Feb", FROM], ["March 2027", 0], ["April", 31], ["May", 61]].map(([m, d]) => <span key={m} className="lp-month" style={{ left: `${((Number(d) - FROM) / (TO - FROM)) * 100}%` }}>{m}</span>)}
              <div className="lp-sew" style={{ left: `${((0 - FROM) / (TO - FROM)) * 100}%`, width: `${(DUE / (TO - FROM)) * 100}%` }} />
              <div className="lp-count"><b>0</b> days</div>
              <div className="lp-end" style={{ left: `${((YEAR_END - FROM) / (TO - FROM)) * 100}%` }}><i /><i /></div>
              <div className="lp-late" style={{ left: `${((DUE - FROM) / (TO - FROM)) * 100}%`, width: `${((PAID - DUE) / (TO - FROM)) * 100}%` }}><svg viewBox="0 0 100 40" preserveAspectRatio="none"><text x="50" y="33" textAnchor="middle" textLength="99" lengthAdjust="spacingAndGlyphs">late</text></svg></div>
              <div className="lp-mark got" style={{ left: `${((0 - FROM) / (TO - FROM)) * 100}%` }}><b>1 March</b>Goods arrive</div>
              <div className="lp-mark end" style={{ left: `${((YEAR_END - FROM) / (TO - FROM)) * 100}%` }}><b>31 March</b>Tax year ends</div>
              <div className="lp-mark due" style={{ left: `${((DUE - FROM) / (TO - FROM)) * 100}%` }}><b>15 April</b>Last day to pay</div>
              <div className="lp-mark paid" style={{ left: `${((PAID - FROM) / (TO - FROM)) * 100}%` }}><b>25 April</b>Paid</div>
            </div>
          </div>
        </div>
        <div className="lp-cover">
          <canvas aria-hidden="true" /><canvas aria-hidden="true" />
          <div className="lp-cover-in">
            <h1 ref={hero}>The ledger says late. An&nbsp;email says otherwise.</h1>
            <div className="lp-cover-side">
              <p>Close Desk checks a year of supplier bills against the papers behind them, and shows the proof for every rupee of tax.</p>
              <div className="lp-go"><Link className="lp-btn" href="/review">Start a review</Link><Link className="lp-link" href="/sample-audit">See a finished review</Link></div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
export { Words };
