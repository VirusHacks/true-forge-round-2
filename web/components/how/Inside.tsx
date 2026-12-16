"use client";

// For engineers: the parts, the tools and what each refuses, and the four drawings and the film, each opened full size.
// Nothing heavy loads until the reader opens this part, and the film never starts by itself under reduced motion.
import { ChevronRight, Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Dialog } from "@/components/Dialog";
import { ActorIcon, type Actor } from "@/components/icons";

const PARTS: { name: string; where: string; actor: Actor; text: string }[] = [
  { name: "TrueForge", where: "Agent plane", actor: "ai", text: "Runs the main agent, one sub-agent for each supplier that needs reading, all at once, and every model call through the TrueFoundry gateway. It asks a person before the two actions that need approval." },
  { name: "MCP harness", where: "harness/mcp/server.py", actor: "code", text: "Nine tools behind a stage machine: new, started, computed, verified, released. A call out of order is refused and names the step that must come first. Every step is saved, so a restart loses nothing." },
  { name: "Evidence graph", where: "harness/graph", actor: "code", text: "Built when the case loads, with no model. A document page is linked to a supplier or bill wherever its Udyam number, GSTIN, name, order number or bill number appears on it. Each agent gets one supplier's pack of at most 12,000 characters, with a receipt for anything left out." },
  { name: "Rules and the oracle", where: "domains/msme_43bh", actor: "code", text: "rules.py works out every due date, rupee and interest amount. oracle.py is a second version written separately, sharing no code. It agrees with the rules on 405 test cases and caught 10 of 10 planted bugs. It scores recorded runs; it does not take part in a review." },
  { name: "Finance router", where: "harness/router", actor: "code", text: "Chooses the model call by call across four tiers and three providers: GLM 5.3 Flash, DeepSeek V4.1 Flash, Claude Haiku 5.5 and Claude Sonnet 5.5. It steps up when much tax is at stake, a payment is near its legal limit, a page is a scan, or an answer was refused, and moves to another provider when one fails." },
];

const TOOLS: [string, string, string][] = [
  ["start_case", "Loads and checks the case, builds the evidence graph, gives every bill a first answer from the accounts, and names the suppliers that need reading.", "A case outside the cases folder. A case that cannot be read: nothing is reviewed."],
  ["get_context_pack", "One supplier's evidence pack, its draft facts and flags, and the receipt.", "A supplier that is not in the case."],
  ["expand", "The full text of one document or page, when the pack's excerpt is not enough.", "A file that is not in the case, or a page that does not exist."],
  ["record_facts", "Saves one supplier's facts, each with its quote.", "A quote that is not on the cited page, another supplier's papers, a rejection that came from the supplier instead of the buyer, a dropped order, a document with instructions to an AI that was not set aside. Nothing is saved."],
  ["compute_review", "Applies the rules, in code, to every bill, and lists any supplier still unread.", "Any call before start_case, or after the review was released."],
  ["verify_findings", "Checks that every flagged supplier was read and every quote is found on its page, then seals the result with the findings hash.", "Any call before compute_review. A missing supplier or an unfound quote: no action is possible."],
  ["trace_figure", "How one bill's figures were worked out: evidence, fact, rule and figure, each with its source.", "A bill that is not in the case."],
  ["release_payment_batch", "Records the payment batch and the tax-audit schedule in a simulated ledger, once a person approves in TrueForge.", "A findings hash that does not match the last check. A second release adds nothing."],
  ["file_return", "Files Form MSME-1 from the checked result in a simulated ledger, once a person approves in TrueForge.", "A findings hash that does not match the last check."],
];

const VIEWS = [
  { id: "workflow", title: "From a case folder to an approved answer", text: "The review end to end. The case folder goes in; TrueForge starts the review; the harness reads and links every page and row with no model; code drafts every supplier's facts and sends only the unclear ones to sub-agents, one each, in parallel; facts come back with quotes; code checks every quote and computes every rupee; a person approves the payment and the Form MSME-1 filing; the answer sheet, the batch, the filing and the action ledger come out." },
  { id: "architecture", title: "Where each stage runs", text: "Ten numbered steps across two systems. In TrueForge: the main agent, sub-agents (one per flagged supplier), any model through the gateway, and the person who approves. In the harness: evidence graph (start_case), context pack (get_context_pack), guards (record_facts), rules engine (compute_review), verify (verify_findings), and the ledger and lineage (trace_figure). The server accepts the calls only in this order." },
  { id: "graphs", title: "Three graphs, every node and edge", text: "The evidence graph links one supplier's certificate, order, emails and ledger rows by the identifiers found on them. The workflow graph has five states, new, started, computed, verified and released, with tool calls as edges; a new fact clears the hash. The lineage graph shows how one bill's figure was made: certificate, receipt and order become accepted date, credit days and due date, then the payments decide the amount disallowed." },
  { id: "context", title: "Each agent reads only what it needs", text: "The 600-bill case is about 167,000 characters. One sub-agent reads one supplier's pack of about 12,000: the supplier row, its ledger and receipt rows, document excerpts with pages, ranked emails, gaps, draft facts, the evidence rules and a receipt. The main agent sees facts and results, never documents." },
];

function Viewer({ view, onClose }: { view: (typeof VIEWS)[number] | null; onClose: () => void }) {
  return (
    <Dialog open={!!view} onClose={onClose} kind="viewer" title={view?.title ?? ""} sub="Drawn from earlier runs; where a figure differs, the tables on this page are current."
      actions={view && <a className="btn sm" href={`/diagrams/${view.id}.png`} target="_blank" rel="noreferrer">Open the image file</a>}>
      {view && (
        <figure className="hw-full">
          <img src={`/diagrams/${view.id}.png`} alt="" width={3840} height={2160} />
          <figcaption>{view.text}</figcaption>
        </figure>
      )}
    </Dialog>
  );
}

function useReduced() {
  const [reduced, setReduced] = useState(true);              // assume stillness until the browser says otherwise
  useEffect(() => {
    const q = matchMedia("(prefers-reduced-motion: reduce)");
    const on = () => setReduced(q.matches);
    on();
    q.addEventListener("change", on);
    return () => q.removeEventListener("change", on);
  }, []);
  return reduced;
}

function Film({ open, onClose }: { open: boolean; onClose: () => void }) {
  const reduced = useReduced();
  const ref = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);
  const toggle = () => { const v = ref.current; if (!v) return; if (v.paused) void v.play(); else v.pause(); };
  return (
    <Dialog open={open} onClose={onClose} kind="viewer" title="How the graph steers TrueForge"
      sub="TrueForge decides when an agent acts; the workflow graph decides what is allowed next. The film has no sound."
      actions={open && (
        <button type="button" className="btn sm" onClick={toggle}>
          {playing ? <Pause size={15} aria-hidden="true" /> : <Play size={15} aria-hidden="true" />}{playing ? "Pause" : "Play"}
        </button>
      )}>
      {open && (
        <figure className="hw-full">
          <video ref={ref} src="/diagrams/alive.mp4" poster="/diagrams/alive.png" muted loop playsInline controls preload="metadata"
            autoPlay={!reduced} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} />
          <figcaption>A review drawn as it happens: the main agent calls the harness, sub-agents fan out for the flagged suppliers, quoted facts come back and pass the guards, code computes and verifies, and the two approvals wait for a person in TrueForge.</figcaption>
        </figure>
      )}
    </Dialog>
  );
}

export default function Inside() {
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<(typeof VIEWS)[number] | null>(null);
  const [film, setFilm] = useState(false);
  return (
    <>
    <details className="more hw-inside" onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
      <summary><ChevronRight size={15} aria-hidden="true" />Show the parts, the tools and the drawings</summary>
      {open && (
        <div className="hw-inside-b">
          <h3 className="hw-h3">The parts, and where each runs</h3>
          <ul className="hw-parts">
            {PARTS.map((p) => (
              <li key={p.name}>
                <ActorIcon actor={p.actor} size={20} />
                <div><b>{p.name}</b> <code>{p.where}</code><p>{p.text}</p></div>
              </li>
            ))}
          </ul>

          <h3 className="hw-h3">The nine tools, in the order the server accepts them</h3>
          <div className="tbl-wrap hw-tbl">
            <table className="tbl hw-tools">
              <caption className="sr">The nine MCP tools, what each does and what each refuses</caption>
              <thead><tr><th scope="col">Tool</th><th scope="col">What it does</th><th scope="col">What it refuses</th></tr></thead>
              <tbody>
                {TOOLS.map(([t, does, refuses]) => (
                  <tr key={t}><th scope="row"><code>{t}</code>{t.startsWith("release") || t === "file_return" ? <small className="hw-gate"><ActorIcon actor="person" size={14} />Needs approval</small> : null}</th><td>{does}</td><td>{refuses}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="hw-small">A call out of order gets an answer like &ldquo;Not yet: call verify_findings first (current stage: computed).&rdquo; Payments and filings are recorded in a simulated ledger: no money moves and nothing reaches the ministry.</p>

          <h3 className="hw-h3">The drawings and the film</h3>
          <ul className="hw-views">
            <li>
              <button type="button" onClick={() => setFilm(true)}>
                <img src="/diagrams/alive.png" alt="" loading="lazy" width={3840} height={2160} />
                <b>How the graph steers TrueForge</b>
                <span>A 16-second film without sound. Open it to play or pause.</span>
              </button>
            </li>
            {VIEWS.map((v) => (
              <li key={v.id}>
                <button type="button" onClick={() => setView(v)}>
                  <img src={`/diagrams/${v.id}.png`} alt="" loading="lazy" width={3840} height={2160} />
                  <b>{v.title}</b>
                  <span>Open full size, with a description in words.</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </details>
    <Viewer view={view} onClose={() => setView(null)} />
    <Film open={film} onClose={() => setFilm(false)} />
    </>
  );
}
