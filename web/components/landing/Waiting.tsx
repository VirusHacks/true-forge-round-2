"use client";

// Why it matters: the bill was one of very many. Ink floods out of the word "late"; one dot becomes 2,56,892 of them,
// one for each complaint a small firm has filed about being paid late.
import { useEffect, useRef } from "react";
import { Say } from "./Say";
import { calm, enter, say, spot, useScene, whileNear } from "./scene";

const N = 256892;                                                       // MSME Samadhaan applications (docs/PROBLEM.md)
const T = 16, hash = (i: number) => { const x = Math.sin(i * 127.1) * 43758.5453; return x - Math.floor(x); };
let shake = 0.36;                                                       // dots smaller than a few pixels stay in rows, or they clump into a maze
const jit = (r: number, c: number) => [(hash((r % T) * 31 + (c % T)) - 0.5) * shake, (hash((r % T) * 17 + (c % T) + 911) - 0.5) * shake];

export default function Waiting() {
  const zoom = useRef({ k: 0 });
  const root = useScene<HTMLElement>(({ stage, tl, all, phone }) => {
    enter(tl, stage, spot(".lp-opening .lp-late"));
    const [a, b, c] = all(".lp-say"), big = all(".lp-lakh .w > span");
    say(tl, a, 0.62, 1.45); say(tl, b, 1.8, 2.55); say(tl, c, 2.9);
    tl.fromTo(big, { yPercent: 115 }, { yPercent: 0, duration: 0.3, stagger: 0.035, ease: "power3.out" }, 0.7).fromTo(".lp-lakh p", { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.2 }, 0.95)
      .to(big, { yPercent: -115, duration: 0.22, stagger: 0.02, ease: "power2.in" }, 1.45).to(".lp-lakh p", { autoAlpha: 0, duration: 0.14 }, 1.45);
    tl.fromTo(zoom.current, { k: 0 }, { k: 1, duration: 0.8, ease: "power1.inOut" }, 1.72).fromTo(".lp-field figcaption", { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.12 }, 2.35);
    tl.to(".lp-field", { autoAlpha: phone ? 0.2 : 0.38, duration: 0.3 }, 2.66);
  });

  useEffect(() => {
    const el = root.current!, canvas = el.querySelector<HTMLCanvasElement>(".lp-field canvas")!, x = canvas.getContext("2d")!;
    let w = 0, h = 0, d = 1, cols = 0, rows = 0, cell = 1, seen = -1, tile: HTMLCanvasElement | null = null;
    const size = () => {
      const r = canvas.getBoundingClientRect(); w = r.width; h = r.height; d = Math.min(devicePixelRatio || 1, 2);
      canvas.width = Math.round(w * d); canvas.height = Math.round(h * d);
      cols = Math.round(Math.sqrt((N * w) / h)); rows = Math.ceil(N / cols); cell = Math.min(w / cols, h / rows); seen = -1;
    };
    const paint = () => {
      const t = calm() ? 1 : zoom.current.k;
      if (t === seen || !w) return;
      seen = t; x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, canvas.width, canvas.height);
      if (t <= 0) return;
      const k = 900 ** (1 - t), s = cell * k * d, cr = Math.floor(rows / 2), cc = Math.floor(cols / 2);
      shake = 0.36 * Math.min(1, Math.max(0, (s - 2.5) / 6));
      const fw = cols * cell * d, fh = rows * cell * d, ox = (w * d - fw) / 2, oy = (h * d - fh) / 2;   // the field, centred, at rest
      const fx = ox + (cc + 0.5) * cell * d, fy = oy + (cr + 0.5) * cell * d, X0 = fx - (cc + 0.5) * s, Y0 = fy - (cr + 0.5) * s;  // zoom about the middle dot
      const left = N - (rows - 1) * cols, r = Math.max(0.5 * d, Math.min(s * 0.3, 20 * d));      // one small dot first; its neighbours come in from the edges
      x.fillStyle = "rgb(233 239 241 / 0.8)";
      if (s > 9) {                                                     // few dots on screen: draw each one
        const c0 = Math.max(0, Math.floor(-X0 / s) - 1), c1 = Math.min(cols, Math.ceil((w * d - X0) / s) + 1), r0 = Math.max(0, Math.floor(-Y0 / s) - 1), r1 = Math.min(rows, Math.ceil((h * d - Y0) / s) + 1);
        x.beginPath();
        for (let i = r0; i < r1; i++) for (let j = c0; j < (i === rows - 1 ? Math.min(c1, left) : c1); j++) { const [jx, jy] = jit(i, j), px = X0 + (j + 0.5 + jx) * s, py = Y0 + (i + 0.5 + jy) * s; x.moveTo(px + r, py); x.arc(px, py, r, 0, 6.2832); }
        x.fill(); return;
      }
      const ts = Math.max(1, Math.round(T * s));                         // many: one tile of 16 by 16 dots, repeated
      if (!tile || tile.width !== ts) { tile = document.createElement("canvas"); tile.width = tile.height = ts; }
      const g = tile.getContext("2d")!; g.clearRect(0, 0, ts, ts); g.fillStyle = "rgb(233 239 241 / 0.8)"; g.beginPath();
      const q = ts / T, rr = Math.max(0.42 * d, q * 0.3);
      for (let i = 0; i < T; i++) for (let j = 0; j < T; j++) { const [jx, jy] = jit(i, j); g.moveTo((j + 0.5 + jx) * q + rr, (i + 0.5 + jy) * q); g.arc((j + 0.5 + jx) * q, (i + 0.5 + jy) * q, rr, 0, 6.2832); }
      g.fill();
      const p = x.createPattern(tile, "repeat")!, k2 = (T * s) / ts; p.setTransform(new DOMMatrix([k2, 0, 0, k2, X0, Y0]));
      x.fillStyle = p; x.fillRect(X0, Y0, cols * s, (rows - 1) * s); x.fillRect(X0, Y0 + (rows - 1) * s, left * s, s);
    };
    document.fonts.ready.then(() => { size(); paint(); });
    const stop = whileNear(el, paint), later = () => { size(); paint(); };
    window.addEventListener("resize", later);
    return () => { stop(); window.removeEventListener("resize", later); };
  }, [root]);

  return (
    <section ref={root} className="lp-s lp-waiting lp-ink" style={{ "--len": 5, zIndex: 2 } as React.CSSProperties}>
      <div className="lp-stage">
        <div className="lp-says">
          <Say title="Small firms wait months to be paid." source="GAME and Dun & Bradstreet, reported in the ICAI Journal. A 2024 follow-up puts it at about ₹7.3 lakh crore.">
            In 2022 about <b>₹10.7 lakh crore</b> owed to India’s micro and small firms was stuck in late payments: some 6% of the value the whole economy adds in a year.
          </Say>
          <Say title="2,56,892 of them have filed a complaint." source="MSME Samadhaan data, via CRISIL Intelligence.">
            Each dot is one application to MSME Samadhaan, the government’s desk for late payments. Together they claim ₹55,244 crore, and ₹20,979 crore of it is still waiting.
          </Say>
          <Say title="So the law makes paying late expensive for the buyer.">
            A bill paid after its last day, once the tax year has closed, cannot be deducted that year. The buyer also owes interest at three times the bank rate, compounded every month, and that interest can never be deducted.
          </Say>
        </div>
        <div className="lp-lakh" aria-hidden="true">
          <b>{"₹10,70,00,00,00,00,000".split(",").map((g, i, all) => <span key={i} className="w"><span>{g}{i < all.length - 1 ? "," : ""}</span></span>)}</b>
          <p>₹10.7 lakh crore, written out</p>
        </div>
        <figure className="lp-field" aria-hidden="true"><canvas /><figcaption>One dot for each of the 2,56,892 complaints</figcaption></figure>
      </div>
    </section>
  );
}
