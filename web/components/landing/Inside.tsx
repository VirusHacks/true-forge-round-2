"use client";

// Inside: the layers of the system, pulled apart, with one call threaded through all of them.
import { useEffect, useRef } from "react";
import { Say } from "./Say";
import { enter, say, useScene, whileNear } from "./scene";
import { cord, fit, spline } from "./thread";

const LAYERS = [
  ["Close Desk", "The review, the results and the audit pack you are reading about."],
  ["TrueForge", "The session, the agents running side by side, both approvals, and the choice of model for each call."],
  ["Close Desk’s tools", "start_case, get_context_pack, expand, record_facts, compute_review, verify_findings, release_payment_batch, file_return: each refuses a step out of turn."],
  ["The rules", "Every date and rupee, worked out by code. A second program that shares none of that code tests it."],
  ["The year’s files", "The books, orders, certificates, invoices and emails, read where they are."],
] as const;

export default function Inside() {
  const gap = useRef({ z: 0, thread: 0 });
  const root = useScene<HTMLElement>(({ stage, tl, all, phone }) => {
    enter(tl, stage, "up");
    say(tl, all(".lp-say")[0], 0.7);
    tl.fromTo(gap.current, { z: 0 }, { z: phone ? 46 : 74, duration: 0.7, ease: "power2.inOut" }, 0.8)
      .fromTo(all(".lp-layer p"), { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.14, stagger: 0.06 }, 1.36)
      .fromTo(gap.current, { thread: 0 }, { thread: 1, duration: 0.6 }, 1.5);
  });

  useEffect(() => {
    const el = root.current!, stack = el.querySelector<HTMLElement>(".lp-layers")!, canvas = el.querySelector<HTMLCanvasElement>(".lp-inside-thread")!;
    let x: CanvasRenderingContext2D | null = null, seen = "", W = 0, H = 0;
    const size = () => { const r = canvas.getBoundingClientRect(); W = r.width; H = r.height; x = fit(canvas, W, H); seen = ""; };
    const paint = () => {
      const { z, thread } = gap.current, key = `${z.toFixed(2)}/${thread.toFixed(3)}`;
      if (key === seen || !x) return;
      seen = key;
      stack.querySelectorAll<HTMLElement>(".lp-layer").forEach((l, i) => { l.style.transform = `translateZ(${(2 - i) * z}px)`; });
      x.clearRect(0, 0, W, H);
      if (thread <= 0) return;
      const box = canvas.getBoundingClientRect(), pins = [...stack.querySelectorAll(".lp-pin")].map((p) => { const b = p.getBoundingClientRect(); return [b.left - box.left + b.width / 2, b.top - box.top + b.height / 2] as const; });
      const down = spline([[pins[0][0], pins[0][1] - 90], ...pins]);
      cord(x, down, { r: 2.6, to: thread, tone: "gold", shadow: 0.35 });
    };
    document.fonts.ready.then(size);
    const stop = whileNear(el, paint), later = () => size();
    window.addEventListener("resize", later);
    return () => { stop(); window.removeEventListener("resize", later); };
  }, [root]);

  return (
    <section ref={root} className="lp-s lp-inside" style={{ "--len": 4.6, zIndex: 9 } as React.CSSProperties}>
      <div className="lp-stage lp-page">
        <div className="lp-says">
          <Say title="Built on TrueForge.">TrueForge runs the session, the agents and both approvals. Close Desk adds the tools that hold the files, the rules and the checks, and that say no to any step taken out of order.</Say>
        </div>
        <div className="lp-scene3d" aria-label="The layers of Close Desk, from the screen down to the files">
          <ol className="lp-layers">
            {LAYERS.map(([t, d]) => <li key={t} className="lp-layer"><i className="lp-pin" /><b>{t}</b><p>{d}</p></li>)}
          </ol>
          <canvas className="lp-inside-thread" aria-hidden="true" />
        </div>
      </div>
    </section>
  );
}
