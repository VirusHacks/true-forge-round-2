"use client";

// The papers. The sample's 25 real files land in a pile. Code ties 16 of them to the rows of the books they name, by 43
// threads; 9 tie to nothing and fall away. Then one supplier's nine files become the short brief its agent reads.
import { FileText, Mail } from "lucide-react";
import { useEffect, useRef } from "react";
import { SAMPLE } from "@/lib/sample";
import { LINKS } from "./data";
import { Say } from "./Say";
import { enter, say, useScene, whileNear } from "./scene";
import { cord, fit } from "./thread";

const ROWS = [["V04", "Precision Bearings Works"], ["D1", "Bill D1"], ["D2", "Bill D2"], ["V05", "Nimbus Facility Services"], ["E1", "Bill E1"], ["V06", "Orbit Valves and Traders"], ["F1", "Bill F1"]] as const;
const OWNER: Record<string, string> = { V04: "V04", D1: "V04", D2: "V04", V05: "V05", E1: "V05", V06: "V06", F1: "V06" };
const BILL = Object.fromEntries(SAMPLE.bills.map((b) => [b.no, b.amount]));
const name = (id: string) => SAMPLE.suppliers.find((s) => s.id === id)?.name ?? id;

const label = (f: (typeof SAMPLE.files)[number]) => {
  const n = f.id.split("/").pop()!.replace(/\.\w+$/, "");
  if (f.kind === "email") return f.title;
  if (f.kind === "invoice") return `Invoice ${n.slice(4)}`;
  if (f.kind === "order") return `Order ${n.slice(3)}`;
  if (f.kind === "amendment") return `Change to order ${n.split("_")[1]}`;
  return `Udyam certificate, ${name(n.split("_")[1]).split(" ")[0]}`;
};
const file = (id: string) => id.split("/").pop()!;
const tied = (f: (typeof SAMPLE.files)[number]) => LINKS.filter(([d]) => d === file(f.id));
const rnd = (i: number) => { const x = Math.sin(i * 91.7 + 13.1) * 43758.5453; return x - Math.floor(x); };
/** The order the linked files stand in once sorted: by supplier, then by the first row they name. */
const order = (f: (typeof SAMPLE.files)[number]) => { const r = tied(f).map(([, row]) => ROWS.findIndex(([k]) => k === row)); return Math.min(...r) * 0 + ["V04", "V05", "V06"].indexOf(f.supplier ?? "") * 100 + Math.max(...r); };

export default function Files() {
  const links = useRef({ p: 0, focus: 0 });
  const root = useScene<HTMLElement>(({ stage, tl, all, one, phone }) => {
    enter(tl, stage, "up");
    const desk = one(".lp-desk"), cards = all(".lp-file"), rows = all(".lp-row"), W = desk.clientWidth, H = desk.clientHeight;
    const B = Math.min(phone ? 150 : 250, W * 0.4), gap = Math.max(phone ? 34 : 70, W * 0.13), cw = Math.min(232, W - B - gap), ch = phone ? 24 : 30, step = ch + (phone ? 3 : 5);
    desk.style.setProperty("--cw", `${cw}px`); desk.style.setProperty("--ch", `${ch}px`); desk.style.setProperty("--b", `${B}px`);
    const linked = cards.filter((c) => c.dataset.tied === "1").sort((a, b) => +a.dataset.order! - +b.dataset.order!), top = Math.max(0, (H - linked.length * step) / 2);
    const at = new Map(linked.map((c, i) => [c, top + i * step]));
    // each row of the books sits beside the files that name it first
    const ys = ROWS.map(([k], i) => {
      const mine = linked.filter((c) => c.dataset.first === k).map((c) => at.get(c)!), y = (mine.length ? (Math.min(...mine) + Math.max(...mine)) / 2 : top + i * step * 2.3) + ch / 2;
      rows[i].style.setProperty("--y", `${y}px`); return y;
    });
    const books = one(".lp-books"); books.style.top = `${Math.min(...ys) - 26}px`; books.style.height = `${Math.max(...ys) - Math.min(...ys) + 52}px`;
    rows.forEach((r, i) => r.style.setProperty("--y", `${ys[i] - Math.min(...ys) + 26}px`));
    tl.fromTo(books, { autoAlpha: 0, x: -24 }, { autoAlpha: 1, x: 0, duration: 0.3, ease: "power2.out" }, 1.78);
    cards.forEach((c, i) => {
      const px = rnd(i) * (W - cw), py = H * 0.06 + rnd(i + 40) * (H * 0.88 - ch), r = (rnd(i + 80) - 0.5) * 30;
      tl.fromTo(c, { x: px + (rnd(i + 7) - 0.5) * 120, y: -H * 0.45 - rnd(i + 3) * 200, rotation: r * 2, autoAlpha: 0 }, { x: px, y: py, rotation: r, autoAlpha: 1, duration: 0.34, ease: "power2.out" }, 0.86 + rnd(i + 9) * 0.32);
      if (c.dataset.tied === "1") tl.to(c, { x: B + gap, y: at.get(c)!, rotation: 0, duration: 0.42, ease: "power2.inOut" }, 1.86 + rnd(i) * 0.12);
      else tl.to(c, { y: H + 120 + rnd(i) * 200, x: `+=${(rnd(i + 5) - 0.5) * 160}`, rotation: (rnd(i + 6) - 0.5) * 120, duration: 0.5, ease: "power2.in" }, 1.92 + rnd(i) * 0.2).to(c, { autoAlpha: 0, duration: 0.1 }, 2.36 + rnd(i) * 0.2);
    });
    tl.fromTo(links.current, { p: 0 }, { p: 1, duration: 0.5 }, 2.14);
    const [a, b, c] = all(".lp-say");
    say(tl, a, 1.0, 1.72); say(tl, b, 2.05, 2.78); say(tl, c, 3.12);
    // the brief: one supplier's files, gathered and cut down
    const mine = linked.filter((el) => el.dataset.owner === "V04");
    mine.forEach((el, i) => tl.to(el, { x: B + gap + i * 3, y: top + i * 3, duration: 0.34, ease: "power2.inOut" }, 3.0 + i * 0.012));
    tl.to(linked.filter((el) => el.dataset.owner !== "V04"), { autoAlpha: 0.22, duration: 0.2 }, 3.0).to(rows.filter((r) => r.dataset.owner !== "V04"), { autoAlpha: 0.3, duration: 0.2 }, 3.0)
      .fromTo(links.current, { focus: 0 }, { focus: 1, duration: 0.3 }, 3.0)
      .fromTo(".lp-brief", { autoAlpha: 0, y: 14 }, { autoAlpha: 1, y: 0, duration: 0.24 }, 3.3).fromTo(".lp-brief i", { scaleX: 0 }, { scaleX: 4759 / 12000, duration: 0.4, ease: "power2.out" }, 3.36);
    one(".lp-brief").style.setProperty("--y", `${top + 9 * 3 + ch + 18}px`);
  });

  useEffect(() => {
    const el = root.current!, desk = el.querySelector<HTMLElement>(".lp-desk")!, canvas = desk.querySelector("canvas")!;
    let x: CanvasRenderingContext2D | null = null, seen = "", W = 0, H = 0;
    const size = () => { W = desk.clientWidth; H = desk.clientHeight; x = fit(canvas, W, H); seen = ""; };
    const paint = () => {
      const { p, focus } = links.current, box = desk.getBoundingClientRect(), cards = [...desk.querySelectorAll<HTMLElement>(".lp-file[data-tied='1']")];
      const key = `${p.toFixed(3)}/${focus.toFixed(3)}/${cards.map((c) => c.style.transform).join("")}`;
      if (!x || key === seen) return;
      seen = key; x.clearRect(0, 0, W, H);
      if (p <= 0) return;
      const rowAt = new Map([...desk.querySelectorAll<HTMLElement>(".lp-row")].map((r) => { const b = r.getBoundingClientRect(); return [r.dataset.row!, [b.right - box.left, b.top - box.top + b.height / 2]]; }));
      const seenPair = new Map<string, number>();
      LINKS.forEach(([f, row], i) => {
        const card = desk.querySelector<HTMLElement>(`.lp-file[data-file="${f}"]`); if (!card) return;
        const b = card.getBoundingClientRect(), [rx, ry] = rowAt.get(row)!, n = seenPair.get(f + row) ?? 0; seenPair.set(f + row, n + 1);
        const sx = b.left - box.left, sy = b.top - box.top + b.height / 2 + (n - 0.5) * 3, mx = (sx + rx) / 2;
        const path = new Float32Array(66); for (let k = 0; k <= 32; k++) { const t = k / 32, u = 1 - t; path[k * 2] = u * u * u * sx + 3 * u * u * t * mx + 3 * u * t * t * mx + t * t * t * rx; path[k * 2 + 1] = u * u * u * sy + 3 * u * u * t * sy + 3 * u * t * t * ry + t * t * t * ry; }
        const away = OWNER[row] !== "V04", to = Math.min(1, Math.max(0, p * 1.6 - (i / LINKS.length) * 0.6));
        cord(x!, path, { r: 0.8, to, tone: "faint", shadow: 0, alpha: (away ? 1 - focus * 0.85 : 1) * 0.75 });
      });
    };
    document.fonts.ready.then(size);
    const stop = whileNear(el, paint), later = () => size();
    window.addEventListener("resize", later);
    return () => { stop(); window.removeEventListener("resize", later); };
  }, [root]);

  return (
    <section ref={root} className="lp-s lp-files" style={{ "--len": 5.5, zIndex: 3 } as React.CSSProperties}>
      <div className="lp-stage lp-page">
        <div className="lp-says">
          <Say title="The answer is in a pile of papers.">The books list bills and payments. Whether a bill was paid late depends on orders, certificates and letters. The sample case has {SAMPLE.graph.documents} files.</Say>
          <Say title="Code ties each file to the rows it names.">An order number, a bill number, a supplier’s name or registration. {SAMPLE.graph.linked_documents} files tie on, by {SAMPLE.graph.links} threads. {SAMPLE.graph.unlinked_documents} tie to nothing, like season’s greetings, and are set aside.</Say>
          <Say title="Each agent gets one supplier’s papers, not the pile.">For Precision Bearings Works: 9 files, cut down to the 4,759 characters that matter, within a budget of 12,000.</Say>
        </div>
        <div className="lp-desk" aria-hidden="true">
          <canvas />
          <ol className="lp-books">
            {ROWS.map(([k, t]) => <li key={k} className={`lp-row ${k.startsWith("V") ? "firm" : ""}`} data-row={k} data-owner={OWNER[k]}><span>{t}</span>{BILL[k] ? <b className="num">₹{BILL[k].toLocaleString("en-IN")}</b> : null}</li>)}
          </ol>
          {SAMPLE.files.map((f) => {
            const t = tied(f), first = t.length ? t.map(([, r]) => r).sort((a, b) => ROWS.findIndex(([k]) => k === a) - ROWS.findIndex(([k]) => k === b))[0] : "";
            const Icon = f.kind === "email" ? Mail : FileText;
            return <div key={f.id} className={`lp-file ${f.kind}`} data-file={file(f.id)} data-tied={t.length ? 1 : 0} data-owner={f.supplier ?? ""} data-first={first} data-order={t.length ? order(f) : 0}><Icon size={13} /><span>{label(f)}</span></div>;
          })}
          <div className="lp-brief"><span>Brief for the agent</span><i /><b className="num">4,759 of 12,000 characters</b></div>
        </div>
      </div>
    </section>
  );
}
