"use client";

// The investigation. One thread for the review splits into a strand for each supplier that needs reading; the others are
// settled by code. The counts step through recorded runs: the number of agents follows the doubt, not the size.
import { useEffect, useRef } from "react";
import { SAMPLE } from "@/lib/sample";
import { RUNS } from "./data";
import { Say } from "./Say";
import { enter, say, spot, useScene, whileNear } from "./scene";
import { cord, fit } from "./thread";

const SHOW = ["G2", "G1", "hard-2", "base", "hard"].map((id) => RUNS.find((r) => r.id === id)!);
const AT = [0.9, 1.45, 2.05, 2.5, 3.0];                                // when each run takes the stage
const secs = (s: [number, number]) => `${Math.floor(s[0])} to ${Math.ceil(s[1])} seconds`;

export default function Agents() {
  const view = useRef({ u: 0 });
  const root = useScene<HTMLElement>(({ stage, tl, all }) => {
    enter(tl, stage, spot(".lp-files .lp-brief i"));
    const [a, b, c] = all(".lp-say"), runs = all(".lp-run");
    say(tl, a, 0.72, 1.5); say(tl, b, 1.85, 2.66); say(tl, c, 3.0);
    AT.forEach((t, i) => {
      tl.to(view.current, { u: i, duration: i ? 0.3 : 0.25, ease: "power1.inOut" }, i ? t - 0.18 : 0.6);
      tl.fromTo(runs[i], { autoAlpha: 0, y: 16 }, { autoAlpha: 1, y: 0, duration: 0.14 }, t);
      if (i < AT.length - 1) tl.to(runs[i], { autoAlpha: 0, y: -12, duration: 0.12 }, AT[i + 1] - 0.2);
    });
  });

  useEffect(() => {
    const el = root.current!, box = el.querySelector<HTMLElement>(".lp-net")!, canvas = box.querySelector("canvas")!;
    let x: CanvasRenderingContext2D | null = null, W = 0, H = 0, seen = -1;
    const size = () => { W = box.clientWidth; H = box.clientHeight; x = fit(canvas, W, H); seen = -1; };
    const slots = (run: (typeof SHOW)[number]) => {
      const n = run.suppliers, flagged = new Set<number>();
      run.agents.forEach((_, k) => flagged.add(Math.round(((k + 0.5) / run.agents.length) * n - 0.5)));
      const sample = run.id === "G2" ? SAMPLE.suppliers.map((s) => s.name) : null;          // the sample's suppliers are known by name
      if (sample) return sample.map((name, k) => ({ y: H * 0.1 + (k / (n - 1)) * H * 0.8, agent: run.agents.includes(name), name }));
      return Array.from({ length: n }, (_, k) => ({ y: H * 0.1 + (n === 1 ? 0.4 : k / (n - 1)) * H * 0.8, agent: flagged.has(k), name: run.agents.length <= 9 ? (flagged.has(k) ? run.agents[[...flagged].indexOf(k)] : "") : "" }));
    };
    const paint = () => {
      const u = view.current.u;
      if (!x || u === seen) return;
      seen = u; x.clearRect(0, 0, W, H);
      const i = Math.min(SHOW.length - 1, Math.floor(u)), f = u - i, cur = SHOW[i], next = SHOW[Math.min(SHOW.length - 1, i + 1)];
      const sx = 0, sy = H / 2, kx = W * 0.22, ex = W * (W < 520 ? 0.5 : 0.6), line = (y0: number, y1: number) => {
        const p = new Float32Array(98); for (let k = 0; k <= 48; k++) { const t = k / 48, v = 1 - t, mx = (kx + ex) / 2; p[k * 2] = v * v * v * kx + 3 * v * v * t * mx + 3 * v * t * t * mx + t * t * t * ex; p[k * 2 + 1] = v * v * v * y0 + 3 * v * v * t * y0 + 3 * v * t * t * y1 + t * t * t * y1; } return p;
      };
      const trunk = new Float32Array(Array.from({ length: 34 }, (_, k) => (k % 2 ? sy : sx + ((kx - sx) * (k >> 1)) / 16)));
      cord(x, trunk, { r: 3.2, tone: "gold", shadow: 0.5 });
      const draw = (run: (typeof SHOW)[number], grow: number, alpha: number) => {
        if (alpha <= 0) return;
        const s = slots(run), r = run.suppliers > 20 ? 1.3 : 2.2;
        s.forEach((p) => {
          x!.globalAlpha = alpha;
          if (p.agent) cord(x!, line(sy, p.y), { r, to: grow, tone: "gold", shadow: 0.45 });
          x!.globalAlpha = alpha * (p.agent ? 1 : 0.55);
          x!.beginPath(); x!.arc(ex + 9, p.y, run.suppliers > 20 ? 2.4 : 4, 0, 6.2832); x!.fillStyle = p.agent ? "#f2a51e" : "#7f8ca5"; x!.fill();
          if (p.name && grow > 0.95) { x!.fillStyle = p.agent ? "#e9eef2" : "#8593a8"; x!.font = `500 ${W < 520 ? 11 : 13.5}px ${getComputedStyle(el).fontFamily}`; x!.textBaseline = "middle"; x!.fillText(p.name, ex + 20, p.y); }
          x!.globalAlpha = 1;
        });
      };
      if (f < 0.5) draw(cur, 1 - f * 2, 1); else draw(next, (f - 0.5) * 2, 1);
    };
    document.fonts.ready.then(() => { size(); paint(); });
    const stop = whileNear(el, paint), later = () => { size(); paint(); };
    window.addEventListener("resize", later);
    return () => { stop(); window.removeEventListener("resize", later); };
  }, [root]);

  return (
    <section ref={root} className="lp-s lp-agents lp-ink" style={{ "--len": 5.5, zIndex: 4 } as React.CSSProperties}>
      <div className="lp-stage">
        <div className="lp-says">
          <Say title="Code settles what it can. Agents read the rest.">Every bill first gets an answer from the books alone. Only a supplier whose papers could change that answer gets an agent of its own: in the sample, one supplier of three.</Say>
          <Say title="The number of agents follows the doubt, not the size." source="Recorded on 14 and 15 Dec 2026: DeepSeek V4.1 Flash on TrueForge, three runs of each case.">1,495 tidy bills needed 6 agents. 12 messy bills needed 8.</Say>
          <Say title="TrueForge runs them side by side.">Up to ten at once, while the rest wait for a free place. Each one reads its own supplier’s brief and sends back facts, with the exact words it relied on.</Say>
        </div>
        <div className="lp-net" aria-hidden="true">
          <canvas />
          {SHOW.map((r) => (
            <div key={r.id} className="lp-run">
              <b className="num">{r.agents.length}</b><span>{r.agents.length === 1 ? "agent" : "agents"}</span>
              <p>{r.bills.toLocaleString("en-IN")} bills from {r.suppliers} suppliers, {r.files} files. {secs(r.seconds)}.</p>
            </div>
          ))}
          <p className="lp-key"><i className="gold" />Read by an agent <i />Settled by code</p>
        </div>
      </div>
    </section>
  );
}
