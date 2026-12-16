"use client";

// Measured. The same 600-bill case answered four ways and scored the same way (docs/RUNS.md, the ladder on the final
// code). Each cell is one bill.
import { useEffect, useRef } from "react";
import { LADDER } from "./data";
import { Say } from "./Say";
import { enter, say, useScene, whileNear } from "./scene";
import { fit } from "./thread";

const COLS = 30, ROWS = 20;
/** what each way gave for each of the 600 bills: right, held for a person, wrong, or nothing */
const CELLS: Record<string, { right: number; held: number; wrong: number }> = { code: { right: 100, held: 498, wrong: 2 }, prompt: { right: 0, held: 0, wrong: 0 }, agents: { right: 0, held: 0, wrong: 0 }, full: { right: 600, held: 0, wrong: 0 } };

export default function Measured() {
  const fill = useRef({ p: 0 });
  const root = useScene<HTMLElement>(({ stage, tl, all }) => {
    enter(tl, stage, "up");
    const [a, b] = all(".lp-say");
    say(tl, a, 0.7, 1.85); say(tl, b, 2.2);
    tl.fromTo(".lp-way", { autoAlpha: 0, y: 14 }, { autoAlpha: 1, y: 0, duration: 0.16, stagger: 0.07 }, 0.8).fromTo(fill.current, { p: 0 }, { p: 1, duration: 0.8, ease: "power1.inOut" }, 0.95)
      .fromTo(".lp-way .n", { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.12 }, 1.7);
  });

  useEffect(() => {
    const el = root.current!, canvases = [...el.querySelectorAll<HTMLCanvasElement>(".lp-way canvas")];
    let seen = -1, ctx: { x: CanvasRenderingContext2D; w: number; h: number }[] = [];
    const size = () => { ctx = canvases.map((c) => { const r = c.getBoundingClientRect(); return { x: fit(c, r.width, r.height), w: r.width, h: r.height }; }); seen = -1; };
    const paint = () => {
      const p = fill.current.p;
      if (p === seen || !ctx.length) return;
      seen = p;
      LADDER.forEach((way, k) => {
        const { x, w, h } = ctx[k], c = CELLS[way.id], s = Math.min(w / COLS, h / ROWS), g = Math.max(1, s * 0.16), shown = Math.round(p * 600);
        x.clearRect(0, 0, w, h);
        for (let i = 0; i < 600; i++) {
          const cx = (i % COLS) * s, cy = Math.floor(i / COLS) * s, q = s - g, kind = i < c.right ? "right" : i < c.right + c.held ? "held" : i < c.right + c.held + c.wrong ? "wrong" : "none";
          if (i >= shown || kind === "none") { x.strokeStyle = "rgb(157 177 189 / 0.7)"; x.lineWidth = 1; x.strokeRect(cx + 0.5, cy + 0.5, q - 1, q - 1); continue; }
          if (kind === "right") { x.fillStyle = "#14684a"; x.fillRect(cx, cy, q, q); }
          else if (kind === "wrong") { x.fillStyle = "#b4231c"; x.fillRect(cx, cy, q, q); }
          else { x.fillStyle = "#e8edf1"; x.fillRect(cx, cy, q, q); x.strokeStyle = "#8391a6"; x.lineWidth = 1; x.beginPath(); x.moveTo(cx, cy + q); x.lineTo(cx + q, cy); x.stroke(); }
        }
      });
    };
    document.fonts.ready.then(size);
    const stop = whileNear(el, paint), later = () => size();
    window.addEventListener("resize", later);
    return () => { stop(); window.removeEventListener("resize", later); };
  }, [root]);

  return (
    <section ref={root} className="lp-s lp-measured" style={{ "--len": 4.8, zIndex: 10 } as React.CSSProperties}>
      <div className="lp-stage lp-page">
        <div className="lp-says">
          <Say title="600 bills, four ways." source="docs/RUNS.md, the comparison on the final code. Every way that uses a model used DeepSeek V4.1 Flash.">
            The same large, messy case, scored the same way. Only one way got every bill right, with a source for each answer.
          </Say>
          <Say title="And across many cases." source="Final round, 14 and 15 Dec 2026. Unsafe means a definite answer that is wrong.">
            18 cases, three runs each: 54 of 54 exact, none unsafe. Across the whole final round, seven models and 189 runs, 187 were exact and one answer was unsafe, from gpt-oss-120b.
          </Say>
        </div>
        <div className="lp-ways">
          {LADDER.map((w) => (
            <figure key={w.id} className={`lp-way ${w.id}`}>
              <canvas aria-hidden="true" />
              <figcaption><b>{w.name}</b><span className="n">{w.right} of 600 right{w.time ? `, ${w.time}, ${w.cost}` : ""}</span><small>{w.how}</small></figcaption>
            </figure>
          ))}
          <p className="lp-legend"><i className="right" />Right <i className="held" />Held for a person <i className="wrong" />Wrong <i className="none" />No answer</p>
        </div>
      </div>
    </section>
  );
}
