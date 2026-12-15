// Turns the agent's raw tool calls into plain sentences, and places each one in a stage of the review.
import type { TraceLine } from "@/lib/api";

export const STAGES = [
  { title: "Read the case", what: "Tables, PDFs and emails are indexed into an evidence graph." },
  { title: "Rules first pass", what: "Code settles every supplier the records alone can decide." },
  { title: "Read documents", what: "One TrueForge subagent per unclear supplier reads its certificate, POs and emails." },
  { title: "Compute & verify", what: "The rules run as code; a second, independent implementation checks every figure." },
  { title: "Your approval", what: "Nothing is paid or filed until a person approves it in TrueForge." },
] as const;

export type Tone = "read" | "ok" | "refused" | "rule" | "act" | "zoom";

export type Event = {
  i: number; stage: number; tone: Tone; icon: string; title: string; detail?: string; note?: string;
  entity?: string; at?: string; ms?: number; line: TraceLine;
};

const k = (n: number) => (n >= 1000 ? `${(n / 1000).toFixed(1)}K` : `${n}`);
const file = (s: unknown) => String(s ?? "").split("/").pop();

/** The synthetic "first pass" line marks where the rules settled most suppliers before any model call. */
export function withFirstPass(lines: TraceLine[]): TraceLine[] {
  const i = lines.findIndex((l) => l.tool === "start_case");
  if (i < 0) return lines;
  return [...lines.slice(0, i + 1), { tool: "_first_pass", args: {}, chars_out: 0, ms: 0, at: lines[i].at }, ...lines.slice(i + 1)];
}

export function narrate(l: TraceLine, i: number, ctx: { flagged: number; suppliers?: number }): Event {
  const a = l.args ?? {};
  const e = a.entity_id ? String(a.entity_id) : undefined;
  const base = { i, at: l.at, ms: l.ms, line: l, entity: e };
  switch (l.tool) {
    case "start_case":
      return { ...base, stage: 0, tone: "read", icon: "📂", title: "Opened the case and built the evidence graph",
        detail: `${k(l.chars_out)} characters of case summary handed to the agent · ${l.ms} ms` };
    case "_first_pass":
      return { ...base, stage: 1, tone: "rule", icon: "⚖", title: ctx.flagged
        ? `Rules settled ${ctx.suppliers ? `${ctx.suppliers - ctx.flagged} of ${ctx.suppliers}` : "most"} suppliers; ${ctx.flagged} need their documents read`
        : "Rules settled every supplier from the records alone",
        detail: "Deterministic first pass: no model involved" };
    case "get_context_pack":
      return a.cached
        ? { ...base, stage: 2, tone: "zoom", icon: "↺", title: `Re-opened the evidence pack for ${e}`, detail: "served from cache, no new reading" }
        : { ...base, stage: 2, tone: "read", icon: "📑", title: `Read the evidence pack for ${e}`,
          detail: `${k(l.chars_out)} characters: only this supplier's certificate, POs and emails, with a receipt` };
    case "expand":
      return { ...base, stage: 2, tone: "zoom", icon: "🔍", title: `Zoomed into ${file(a.doc_id)}${a.page ? `, page ${a.page}` : ""}`,
        detail: "to quote the exact words before recording a fact" };
    case "record_facts":
      return a.ok === false
        ? { ...base, stage: 2, tone: "refused", icon: "⛔", title: `Harness refused a fact for ${e}`,
          detail: "The agent must re-read the page and quote it exactly", note: l.note?.replace(/\s+/g, " ") }
        : { ...base, stage: 2, tone: "ok", icon: "✓", title: `Facts for ${e} recorded`, detail: "every quote was found on its cited page" };
    case "compute_review":
      return { ...base, stage: 3, tone: "rule", icon: "∑", title: "Applied MSMED s.15/16 and s.37(2)(g) as code",
        detail: `due dates, late payments, disallowance and s.16 interest · ${l.ms} ms` };
    case "verify_findings":
      return a.ok === false
        ? { ...base, stage: 3, tone: "refused", icon: "⛔", title: "Verification found a problem", note: l.note }
        : { ...base, stage: 3, tone: "ok", icon: "🛡", title: "Findings verified by an independent second check",
          detail: "the findings hash now locks the payment batch and the filing" };
    case "release_payment_batch":
      return { ...base, stage: 4, tone: "act", icon: "₹", title: "Payment batch released after a person approved it",
        detail: `tied to findings hash ${String(a.hash ?? "").slice(0, 8)}` };
    case "file_return":
      return { ...base, stage: 4, tone: "act", icon: "🧾", title: "Form MSME-1 filed (mock) after approval",
        detail: `tied to findings hash ${String(a.hash ?? "").slice(0, 8)}` };
    case "trace_figure":
      return { ...base, stage: 3, tone: "zoom", icon: "🔗", title: `Traced ${a.record_id} back to its sources` };
    default:
      return { ...base, stage: 2, tone: "zoom", icon: "•", title: l.tool };
  }
}

export type Tile = { id: string; state: "waiting" | "reading" | "retry" | "done"; packs: number; refusals: number; zooms: number };

export function tiles(flagged: string[], events: Event[]): Tile[] {
  const m = new Map<string, Tile>(flagged.map((id) => [id, { id, state: "waiting", packs: 0, refusals: 0, zooms: 0 }]));
  let last: string | undefined;
  for (const ev of events) {
    const id = ev.entity ?? (ev.line.tool === "expand" ? last : undefined);
    if (!id) continue;
    const t = m.get(id) ?? { id, state: "waiting", packs: 0, refusals: 0, zooms: 0 };
    if (ev.line.tool === "get_context_pack") { t.packs++; if (t.state !== "done") t.state = "reading"; last = id; }
    if (ev.line.tool === "expand") t.zooms++;
    if (ev.line.tool === "record_facts") {
      if (ev.line.args?.ok === false) { t.refusals++; t.state = "retry"; } else t.state = "done";
    }
    m.set(id, t);
  }
  return [...m.values()];
}
