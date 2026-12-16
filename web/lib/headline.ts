// One plain sentence for what is happening now, and one for why. Each comes from a state the harness or TrueForge has
// reported; there is no timer and no guess.
import { inr, type Activity, type Investigation, type RunState } from "@/lib/api";
import type { View } from "@/lib/investigation";
import { count } from "@/lib/plain";

export type Say = { title: string; sub: string; tone?: "person" | "bad" | "ok" };
const s = (n: number) => (n === 1 ? "" : "s");
const list = (names: string[]) => (names.length < 3 ? names.join(" and ") : `${names.slice(0, 2).join(", ")} and ${names.length - 2} more`);

export function say(v: View, a: Activity | null, b: Investigation | null, run: RunState | null): Say {
  const flagged = v.suppliers.length, settled = b?.settled?.length ?? 0;
  const read = v.suppliers.filter((x) => x.state === "recorded").length;
  const batch = run?.result?.card?.payment_batch, form = run?.result?.card?.statutory_return;

  switch (v.phase) {
    case "idle": return { title: "Ready to start", sub: "Nothing runs until you press Start." };
    case "failed": return a?.start_error
      ? { tone: "bad", title: "The review could not start", sub: a.start_error }
      : { tone: "bad", title: "The review stopped with an error", sub: `${v.stop ?? "TrueForge reported an error in this session."} Everything recorded so far is kept.` };
    case "starting": return { title: "Opening the case", sub: "Code is linking each document to its supplier and applying the rules to the accounts." };
    case "reading": {
      if (v.question) return { tone: "person", title: "The agent has a question for you", sub: "Answer it in the TrueForge session and the review carries on." };
      if (b && !flagged) return { title: "Code settled every supplier", sub: "The accounts and the documents agree, so nothing has to be read by AI." };
      const working = v.agents.filter((x) => x.state === "working" && !x.queued);
      const byMain = v.suppliers.filter((x) => x.agent?.main && (x.state === "reading" || x.state === "corrected"));
      const lost = v.suppliers.filter((x) => x.state === "failed");
      const fixing = v.suppliers.filter((x) => x.state === "corrected");
      if (flagged && read === flagged) return { title: "Every supplier has been read", sub: working.length ? `${count(working.length, true)} agent${s(working.length)} still ${working.length === 1 ? "has" : "have"} to report back to the main agent.` : "The main agent hands the recorded facts to code, which applies the rules." };
      if (working.length) {
        const only = v.suppliers.find((x) => x.agent === working[0]);
        const busy = v.agents.filter((x) => x.queued).length;       // TrueForge runs ten sub-agents at a time
        return {
          title: working.length === 1 ? "One agent is reading the documents" : `${count(working.length, true)} agents are reading at the same time`,
          sub: fixing.length ? `The answer for ${list(fixing.map((x) => x.name))} was sent back, because a quote or a detail did not hold up. The agent is correcting it.`
            : working.length === 1 && only ? `It has the papers of ${only.name} and nothing else. ${read} of ${flagged} supplier${s(flagged)} done.`
            : `${read} of ${flagged} supplier${s(flagged)} done. Each agent sees one supplier’s papers and nothing else.${busy ? ` ${count(busy, true)} wait${busy === 1 ? "s" : ""} for a free place.` : ""}`,
        };
      }
      if (byMain.length) return { title: "The main agent is reading the documents", sub: `It is on ${list(byMain.map((x) => x.name))}. ${read} of ${flagged} supplier${s(flagged)} done, and no other agent was needed.` };
      if (lost.length) return { title: `${lost.length === 1 ? `${lost[0].name} still has` : `${count(lost.length, true)} suppliers still have`} no facts`, sub: "The agent ended before recording any. The main agent decides what to do next." };
      return { title: "The main agent is deciding who reads what", sub: `Code settled ${settled} of ${settled + flagged} supplier${s(settled + flagged)} from the accounts alone. ${count(flagged, true)} need${flagged === 1 ? "s" : ""} the documents read.` };
    }
    case "calculating": return { title: "Code is calculating the result", sub: "No AI takes part in this step. The rules are applied to the recorded facts, rupee by rupee." };
    case "verifying": return v.verify.state === "refused"
      ? { tone: "bad", title: "The check found a problem", sub: "Nothing can be approved until it passes. The agent has been told what to put right." }
      : { title: v.verify.state === "running" ? "Code is checking every figure" : "The result is calculated and waits for its check", sub: "A second piece of code, written separately, works out every bill again. Both have to agree." };
    case "approval": {
      const items = batch ? (batch.items ? `${count(batch.items, true)} overdue bill${s(batch.items)}, ${batch.total} in all.` : "No overdue bill is left to pay, so the batch is empty.") : "";
      if (v.pay.state === "asked") return { tone: "person", title: "The payment batch needs your approval", sub: `${items} Approve or decline it in TrueForge. Nothing has been paid.`.trim() };
      if (v.file.state === "asked") return { tone: "person", title: "Form MSME-1 needs your approval", sub: `${form ? `${form.items ? `${count(form.items, true)} bill${s(form.items)} listed, ${inr(form.total_due)} due to suppliers.` : "No bill has to be listed."} ` : ""}Approve or decline the filing in TrueForge.` };
      if (v.pay.state === "approved" || v.file.state === "approved") return { title: "Approved. The harness is recording it", sub: "It first checks that your approval belongs to these exact figures." };
      if (v.pay.state === "done" || a?.released) return { title: "The payment batch is recorded. The filing comes next", sub: "The agent is preparing Form MSME-1 for your approval." };
      return { title: "Every figure is verified", sub: "The agent is preparing the evidence card and the first approval." };
    }
    case "done": {
      const k = run?.result?.card?.kpis;
      return { tone: "ok", title: "The review is complete", sub: `${k ? `${k["Disallowed total"]} cannot be deducted this year, which adds ${k["Tax effect"]} of tax. ` : ""}The payment batch and Form MSME-1 are approved and recorded.` };
    }
    case "stopped": {
      const paid = v.pay.state === "done" || !!a?.released, filed = v.file.state === "done" || !!a?.filed;
      const noPay = v.pay.state === "declined" && !paid, noFile = v.file.state === "declined" && !filed;
      if (noPay || noFile) return {
        tone: "person", title: noPay && noFile ? "You declined both requests" : noPay ? "You declined the payment batch" : "You declined Form MSME-1",
        sub: `${paid ? "The payment batch is recorded, and nothing was filed." : filed ? "Nothing was paid. Form MSME-1 is approved and recorded." : "Nothing was paid or filed."} The verified result is kept, and you can ask the agent to try again in TrueForge.`,
      };
      if (a?.stage === "verified" || a?.stage === "released") return { title: "The agent finished before every approval was given", sub: "The verified result is kept. Continue in the TrueForge session to approve what is left." };
      return { tone: "bad", title: "The review ended without a verified result", sub: v.stop ?? "Nothing can be approved until every figure passes its check. Continue in the TrueForge session, or start the review again." };
    }
  }
}
