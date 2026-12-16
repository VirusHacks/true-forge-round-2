"use client";

// One scene of the story: a tall section whose stage stays in view while the scroll plays its timeline, forwards and backwards.
// With reduced motion nothing is pinned: the timeline is set to its finished state and the page reads like a normal page.
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useEffect, useRef } from "react";

gsap.registerPlugin(ScrollTrigger);
gsap.ticker.lagSmoothing(0);

export const calm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
export type Scene = {
  root: HTMLElement; stage: HTMLElement; tl: gsap.core.Timeline; w: number; h: number; phone: boolean; calm: boolean;
  all: <T extends Element = HTMLElement>(sel: string) => T[]; one: <T extends Element = HTMLElement>(sel: string) => T;
};

/** `build` fills the timeline. Its length is the scroll length of the section; anything it returns runs on clean-up. */
export function useScene<T extends HTMLElement>(build: (s: Scene) => void | (() => void), still = 1) {
  const ref = useRef<T>(null), make = useRef(build);
  make.current = build;
  useEffect(() => {
    const root = ref.current!; let undo = () => {}, size = "", timer: ReturnType<typeof setTimeout>, gone = false;
    const set = () => {
      const stage = root.querySelector<HTMLElement>(".lp-stage") ?? root, w = root.clientWidth, h = window.innerHeight, quiet = calm(), key = `${w}/${w < 720 ? "" : h}/${quiet}`;
      if (key === size) return;
      size = key; undo(); let end: void | (() => void);
      const ctx = gsap.context(() => {
        const tl = gsap.timeline({ paused: true, defaults: { ease: "none", duration: 1 } });
        end = make.current({ root, stage, tl, w, h, phone: w < 720, calm: quiet, all: (s) => [...root.querySelectorAll(s)] as never[], one: (s) => root.querySelector(s)! as never });
        const len = parseFloat(getComputedStyle(root).getPropertyValue("--len")) || 2;          // one unit of the timeline is one screen of scroll
        if (tl.duration() < len - 1) tl.to({}, { duration: len - 1 - tl.duration() });
        if (quiet) tl.progress(still); else ScrollTrigger.create({ trigger: root, start: "top top", end: "bottom bottom", scrub: true, animation: tl });
      }, root);
      undo = () => { end?.(); ctx.revert(); };
    };
    const later = () => { clearTimeout(timer); timer = setTimeout(set, 140); };
    document.fonts.ready.then(() => { if (!gone) set(); });
    const q = window.matchMedia("(prefers-reduced-motion: reduce)"); q.addEventListener("change", later); window.addEventListener("resize", later);
    return () => { gone = true; clearTimeout(timer); q.removeEventListener("change", later); window.removeEventListener("resize", later); undo(); };
  }, [still]);
  return ref;
}

/** Words rise out of the line they stand on, and leave upwards. `at` and `out` are timeline positions. */
export function say(tl: gsap.core.Timeline, el: Element, at: number, out?: number) {
  if (calm()) return tl;                                                                     // the page then shows every line, one under the other
  const words = el.querySelectorAll(".w > span");
  tl.set(el, { visibility: "visible" }, at).fromTo(words, { yPercent: 115 }, { yPercent: 0, duration: 0.28, stagger: { amount: 0.16 }, ease: "power3.out" }, at);
  const rest = el.querySelectorAll(".lp-p, .lp-src, .lp-act");
  if (rest.length) tl.fromTo(rest, { autoAlpha: 0, y: 18 }, { autoAlpha: 1, y: 0, duration: 0.22, stagger: 0.06, ease: "power2.out" }, at + 0.14);
  if (out !== undefined) { tl.to(words, { yPercent: -115, duration: 0.2, stagger: { amount: 0.1 }, ease: "power2.in" }, out); if (rest.length) tl.to(rest, { autoAlpha: 0, duration: 0.14 }, out); tl.set(el, { visibility: "hidden" }, out + 0.32); }
  return tl;
}

/** How a scene comes in over the one before it, during the first screen of its scroll (its section starts two screens early). */
export type Way = "up" | "down" | "split" | { x: number; y: number };
export function enter(tl: gsap.core.Timeline, stage: HTMLElement, way: Way, d = 1) {
  if (calm()) return;
  if (way === "up" || way === "down") tl.fromTo(stage, { yPercent: way === "up" ? 100 : -100 }, { yPercent: 0, duration: d }, 0);
  else if (way === "split") tl.fromTo(stage, { clipPath: "inset(50% 0% 50% 0%)" }, { clipPath: "inset(0% 0% 0% 0%)", duration: d, ease: "power1.inOut" }, 0);
  else tl.fromTo(stage, { clipPath: `circle(0px at ${way.x}px ${way.y}px)` }, { clipPath: `circle(${Math.hypot(innerWidth, innerHeight) * 1.05}px at ${way.x}px ${way.y}px)`, duration: d, ease: "power2.in" }, 0);
}

/** Where an element of another scene sits on the screen while that scene's stage is held in view. */
export function spot(sel: string): { x: number; y: number } {
  const el = document.querySelector(sel), stage = el?.closest(".lp-stage");
  if (!el || !stage) return { x: innerWidth / 2, y: innerHeight / 2 };
  const a = el.getBoundingClientRect(), b = stage.getBoundingClientRect();
  return { x: a.left - b.left + a.width / 2, y: a.top - b.top + a.height / 2 };
}

/** Run `frame` on every tick while the element is near the screen. */
export function whileNear(el: Element, frame: (t: number, dt: number) => void, margin = "20% 0%") {
  let on = false, last = 0;
  const tick = (t: number) => { frame(t, Math.min(0.1, t - last)); last = t; };
  const io = new IntersectionObserver(([e]) => { if (e.isIntersecting === on) return; on = e.isIntersecting; if (on) { last = gsap.ticker.time; gsap.ticker.add(tick); } else gsap.ticker.remove(tick); }, { rootMargin: margin });
  io.observe(el);
  return () => { io.disconnect(); gsap.ticker.remove(tick); };
}
