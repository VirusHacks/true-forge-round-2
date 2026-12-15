"use client";

// Year-end review of one whole case: drop a ZIP or pick a sample, see exactly what goes where,
// choose the Finance-Aware Router, watch it run live, approve, and open the explained results.
import { FileSpreadsheet, FileText, FolderOpen, Mail, Play, Settings2, UploadCloud } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { GuideButton, HelpTip } from "@/components/Guide";
import LiveRun from "@/components/LiveRun";
import SessionDrawer from "@/components/Session";
import { Card, Kpi, Loading, PageHeader, short, sleep } from "@/components/ui";
import { api, reports, type CaseInfo, type Report, type RunState, type TraceLine } from "@/lib/api";
import { STAGES } from "@/lib/narrate";
import { useReport } from "@/lib/report";

const GROUPS: [string, string, string][] = [
  ["workspaces", "Client year-end snapshots", "Frozen from a client's year-round file"],
  ["uploads", "Uploaded by you", "ZIPs you have uploaded"],
  ["samples", "Worked examples", "Small cases you can check by hand"],
  ["scanned", "Scanned / Vision OCR cases", "Image-only PDFs transcribed automatically via TrueForge Vision OCR"],
  ["judge", "Judge-style edits", "One change each to a worked example"],
  ["base", "Base case", "A full year for one company"],
  ["hard", "Hard case", "Messy layouts, amendments, objections"],
  ["hard-2", "Held-out case", "Written outside our generator"],
];

const AGENTS = [
  ["msme-review-routed", "Finance Router (Recommended · Tax-At-Risk SA 320 + ±3d Boundary)"],
  ["msme-review", "Standard (Single fixed model)"],
  ["msme-review-skills", "With rulebook skill (Sandbox, slower)"],
] as const;

type Phase = "boot" | "pick" | "preparing" | "ready" | "running";
type Prep = { label: string; state: "todo" | "active" | "done" | "failed" }[];

function caseLabel(c: CaseInfo) {
  return c.kind === "judge" ? c.case.split("/")[1] : c.case_id;
}

function PrepSteps({ steps }: { steps: Prep }) {
  return (
    <ol className="steps">
      {steps.map((s, i) => (
        <li key={s.label} className={`step ${s.state === "active" ? "active" : s.state === "done" ? "done" : ""}`}>
          <span className="s-dot">{s.state === "done" ? "✓" : s.state === "active" ? <span className="spinner" /> : s.state === "failed" ? "!" : i + 1}</span>
          <span><b>{s.label}</b></span>
          <span />
        </li>
      ))}
    </ol>
  );
}

export default function ReviewDesk() {
  const { pick: pickReport } = useReport();
  const [phase, setPhase] = useState<Phase>("boot");
  const [cases, setCases] = useState<CaseInfo[]>([]);
  const [loaded, setLoaded] = useState<CaseInfo | null>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const [prep, setPrep] = useState<Prep>([]);
  const [error, setError] = useState<string | null>(null);
  const [agent, setAgent] = useState<string>("msme-review-routed");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [drawer, setDrawer] = useState(false);
  const [drag, setDrag] = useState(false);
  const [open, setOpen] = useState<string | null>("samples");
  const [run, setRun] = useState<RunState | null>(null);
  const [lines, setLines] = useState<TraceLine[]>([]);
  const [result, setResult] = useState<Report | null>(null);
  const [finished, setFinished] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const linesRef = useRef<TraceLine[]>([]);

  // Pick up where the harness is: a loaded case, or a review already under way.
  useEffect(() => {
    Promise.all([api.cases(), api.active().catch(() => null)]).then(([all, act]) => {
      setCases(all);
      const c = act?.case ? all.find((x) => x.case === act.case) : undefined;
      if (c && act) {
        setLoaded(c);
        setPhase(act.stage === "new" ? "ready" : "running");
      } else setPhase("pick");
    }).catch((e) => { setError((e as Error).message); setPhase("pick"); });
  }, []);

  const animate = async (labels: string[], work: (step: (i: number) => void) => Promise<void>) => {
    let cur = 0;
    const set = (i: number, state: Prep[number]["state"] = "active") =>
      setPrep(labels.map((label, j) => ({ label, state: j < i ? "done" : j === i ? state : "todo" })));
    set(0);
    const step = (i: number) => { cur = i; set(i); };
    const [res] = await Promise.allSettled([work(step), sleep(450)]);
    if (res.status === "rejected") { set(cur, "failed"); throw res.reason; }
    for (let i = cur + 1; i <= labels.length; i++) { await sleep(360); set(i); }
  };

  async function load(c: CaseInfo, force = false) {
    setError(null); setProblems([]); setPhase("preparing");
    try {
      await animate(["Opening the case folder", "Checking every table row", "Building the evidence graph", "Ready to review"], async (step) => {
        await sleep(350); step(1); await sleep(350);
        await api.load(c.case, force); step(2); await sleep(400);
      });
      await sleep(220);
      setLoaded(c); setSessionId(null); setLines([]); linesRef.current = []; setFinished(false); setResult(null);
      setPhase("ready");
      toast.success(`Loaded ${caseLabel(c)} — ready to start review`);
    } catch (e) {
      const msg = (e as Error).message;
      if (msg.startsWith("A review of") && window.confirm(`${msg}\n\nReset it and load ${caseLabel(c)}?`)) return load(c, true);
      setError(msg); setPhase("pick");
    }
  }

  async function upload(file: File) {
    if (!file.name.toLowerCase().endsWith(".zip")) { setError("Choose a .zip file"); return; }
    setError(null); setProblems([]); setPhase("preparing");
    let added: CaseInfo | undefined;
    let held: string[] = [];
    try {
      await animate([`Uploading ${file.name}`, "Unpacking and finding case.yaml", "Checking every table row", "Building the evidence graph", "Ready to review"], async (step) => {
        const res = await api.upload(file);
        step(1); await sleep(400);
        if (res.fatal.length) throw new Error(`This case can't be read: ${res.fatal[0]}`);
        step(2); held = res.held; await sleep(400);
        const all = await api.cases(); setCases(all);
        added = all.find((c) => c.case === res.case);
        if (!added) throw new Error("The upload was saved but could not be found.");
        await api.load(added.case, true); step(3); await sleep(350);
      });
      await sleep(220);
      setProblems(held); setLoaded(added!); setSessionId(null); setLines([]); linesRef.current = []; setPhase("ready");
      toast.success(`Uploaded ${file.name} — ready to review`);
    } catch (e) {
      setError((e as Error).message); setPhase("pick");
    }
  }

  async function start() {
    setError(null);
    window.localStorage.removeItem("msme-review");
    try {
      const { session_id } = await api.startReview(agent);
      setSessionId(session_id); setLines([]); linesRef.current = []; setFinished(false); setResult(null);
      setPhase("running");
      toast.info("Review started in TrueForge — watching live progress");
    } catch (e) {
      setError((e as Error).message);
    }
  }

  // While running: fetch only the trace lines not seen yet.
  useEffect(() => {
    if (phase !== "running") return;
    let alive = true;
    const tick = async () => {
      try {
        const r = await api.run(linesRef.current.length);
        if (!alive) return;
        setRun(r);
        if (r.start_error) setError(`Review could not start: ${r.start_error}`);
        if (r.session && !sessionId) setSessionId(r.session);
        if (r.trace_total != null) {
          if ((r.trace_from ?? 0) === linesRef.current.length && r.trace.length) linesRef.current = [...linesRef.current, ...r.trace];
          else if (r.trace_from === 0) linesRef.current = r.trace;
        } else if (r.trace.length > linesRef.current.length) linesRef.current = r.trace;
        setLines(linesRef.current);
      } catch { /* the next tick retries */ }
    };
    tick();
    const id = setInterval(tick, 1500);
    return () => { alive = false; clearInterval(id); };
  }, [phase, sessionId]);

  const onFinished = useCallback(() => {
    setFinished(true);
    toast.success("Year-end review complete! Open full results to inspect every figure.");
    reports.report().then((r) => { setResult(r); pickReport(r.id); }).catch(() => {});
  }, [pickReport]);

  const serverStage = run?.stage ?? "new";
  const verifiedNotReleased = serverStage === "verified";
  const shownStageWaiting = verifiedNotReleased && lines.some((l) => l.tool === "verify_findings");

  if (phase === "boot") return <main className="page"><Loading label="Opening the review desk…" /></main>;

  return (
    <main className="page">
      <PageHeader
        eyebrow={<><span>Year-end review</span><span>·</span><span>s.37(2)(g) with MSMED s.15/16</span></>}
        title={phase === "running" || phase === "ready" ? (loaded ? `${loaded.company || caseLabel(loaded)}` : "Review") : "Start a year-end review"}
        sub={phase === "pick" || phase === "preparing"
          ? "Upload a client's year-end ZIP, or open a worked example below. AI reads PDFs & emails, code calculates exact tax disallowance, and you approve every action."
          : loaded ? `${caseLabel(loaded)} · ${loaded.vendors} suppliers · ${loaded.invoices.toLocaleString("en-IN")} invoices · ${loaded.documents} documents · ${loaded.emails} emails` : undefined}
        actions={
          <>
            <GuideButton tour="review" label="Where does everything go?" />
            {phase === "running" && <button className="btn" onClick={() => setDrawer(true)}>TrueForge session</button>}
            {(phase === "running" || phase === "ready") && (
              <button className="btn ghost" onClick={() => { setPhase("pick"); setError(null); }}>Choose another case</button>
            )}
          </>
        }
      />

      {error && <div className="alert bad" role="alert" style={{ marginBottom: 16 }}><span>⚠</span><span>{error}</span></div>}

      {phase === "pick" && (
        <div className="stack">
          <div className={`dropzone ${drag ? "over" : ""}`} role="button" tabIndex={0} data-tour="review-dropzone"
            onClick={() => fileInput.current?.click()}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && fileInput.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if (f) upload(f); }}>
            <span className="dz-icon"><UploadCloud size={24} aria-hidden="true" /></span>
            <b>Drop the year&apos;s ZIP here, or click to browse</b>
            <small>One .zip containing your CSV tables, PDFs/scans, and emails (up to 50 MB). Scanned PDFs are read via Vision OCR.</small>
            <input ref={fileInput} type="file" accept=".zip" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = ""; }} />
          </div>

          <Card
            title={<span className="row" style={{ gap: 6 }}>What goes inside your ZIP? <HelpTip glossary="zip_contents" /></span>}
            sub="Every file lands in the right place automatically — no manual mapping required."
          >
            <div className="zip-guide" data-tour="review-zip-guide">
              <div className="zip-item">
                <b><Settings2 size={15} style={{ color: "var(--brand)" }} /> case.yaml</b>
                <small>Company name, GSTIN, financial year dates (Apr–Mar), and corporate tax rate.</small>
              </div>
              <div className="zip-item">
                <b><FileSpreadsheet size={15} style={{ color: "var(--ok)" }} /> 3 CSV tables</b>
                <small><b>vendor_master.csv</b> (suppliers), <b>ledger.csv</b> (bills &amp; payments), <b>grn.csv</b> (goods receipt dates).</small>
              </div>
              <div className="zip-item">
                <b><FileText size={15} style={{ color: "var(--cap)" }} /> documents/</b>
                <small>Udyam certificates, signed POs, amendments, and bills — text PDFs or scanned images.</small>
              </div>
              <div className="zip-item">
                <b><Mail size={15} style={{ color: "var(--hold)" }} /> correspondence/</b>
                <small>Supplier emails (.txt) showing quality objections, removals, or agreed credit terms.</small>
              </div>
            </div>
          </Card>

          <div className="section-title" style={{ margin: "6px 0 0" }}>Or test with a prepared case (1 click)</div>
          <div className="case-groups" data-tour="review-cases">
            {GROUPS.map(([kind, title, hint]) => {
              const items = cases.filter((c) => c.kind === kind);
              if (!items.length) return null;
              const isOpen = open === kind || items.length <= 3;
              return (
                <Card key={kind} title={<><FolderOpen size={15} style={{ verticalAlign: "-2px", marginRight: 6, color: "var(--ink-3)" }} />{title} <span className="chip" style={{ marginLeft: 6 }}>{items.length}</span></>} sub={hint}
                  actions={items.length > 3 ? <button className="btn sm ghost" onClick={() => setOpen(isOpen ? null : kind)}>{isOpen ? "Hide" : "Show"}</button> : undefined}>
                  {isOpen && (
                    <div className="case-grid">
                      {items.map((c) => (
                        <button key={c.case} className="case-card" onClick={() => load(c)}>
                          <b>{caseLabel(c)}</b>
                          <small>{c.edit ? (c.edit.match(/\*\*Edit:\*\* (.*)/)?.[1] ?? c.company) : c.company}</small>
                          <span className="cc-stats"><span>{c.vendors} suppliers</span><span>{c.invoices.toLocaleString("en-IN")} invoices</span><span>{c.documents} docs</span></span>
                        </button>
                      ))}
                    </div>
                  )}
                </Card>
              );
            })}
          </div>
        </div>
      )}

      {phase === "preparing" && (
        <div className="grid2">
          <Card title="Preparing the case" sub="Each check takes a moment; problems in a row hold only that row, never the whole case.">
            <PrepSteps steps={prep} />
          </Card>
          <Card title="What happens next">
            <ol className="steps">
              {STAGES.map((s, i) => (
                <li key={s.title} className="step"><span className="s-dot">{i + 1}</span><span><b>{s.title}</b><small>{s.what}</small></span><span /></li>
              ))}
            </ol>
          </Card>
        </div>
      )}

      {phase === "ready" && loaded && (
        <div className="stack fade-in">
          <div className="kpis">
            <Kpi label="Suppliers" value={loaded.vendors} tone="brand" />
            <Kpi label="Invoices" value={loaded.invoices.toLocaleString("en-IN")} />
            <Kpi label="Documents (PDF / Scan)" value={loaded.documents} glossary="ocr" />
            <Kpi label="Emails" value={loaded.emails} />
          </div>
          {problems.length > 0 && (
            <div className="alert hold"><span>⏸</span><span><b>{problems.length} row problem{problems.length > 1 ? "s" : ""} found.</b> Only those invoices will be held, with what resolves them:
              <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>{problems.slice(0, 5).map((p) => <li key={p}>{p}</li>)}</ul></span></div>
          )}
          {loaded.edit && <div className="alert info"><span>✎</span><span>{loaded.edit.replace(/^#.*\n/, "").replace(/\*\*/g, "").trim()}</span></div>}
          <div className="grid-7-5">
            <Card title="Run the review" sub="Starts a TrueForge session. Watch every step live here, or open the raw TrueForge session on the right.">
              <div className="stack" style={{ gap: 14 }}>
                <label className="field" data-tour="review-agent-pick">
                  <span className="row" style={{ gap: 6 }}>AI Routing Mode <HelpTip glossary="router" /></span>
                  <select className="select" value={agent} onChange={(e) => setAgent(e.target.value)}>
                    {AGENTS.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
                  </select>
                </label>
                <button className="btn primary lg" data-tour="review-start-btn" onClick={start}>
                  <Play size={16} aria-hidden="true" /> Start review of {caseLabel(loaded)}
                </button>
                <small className="muted">Finance Router saves ~55–75% cost on routine suppliers while escalating high Tax-At-Risk (≥ ₹25k) and ±3-day statutory boundary cases automatically. Nothing is paid or filed without your approval.</small>
              </div>
            </Card>
            <Card title="What will happen">
              <ol className="steps">
                {STAGES.map((s, i) => (
                  <li key={s.title} className="step"><span className="s-dot">{i + 1}</span><span><b>{s.title}</b><small>{s.what}</small></span><span /></li>
                ))}
              </ol>
            </Card>
          </div>
        </div>
      )}

      {phase === "running" && (
        <div className="stack" data-tour="review-live-run">
          <LiveRun lines={lines} flagged={run?.flagged ?? []} suppliers={loaded?.vendors} serverStage={serverStage}
            onApprove={() => setDrawer(true)} onFinished={onFinished} />
          {finished && (
            <Card title="Result ready!" sub="Verified, approved and saved. Click 'Open full results' for interactive charts, plain-English explanations, and the printable audit pack."
              actions={result ? <Link className="btn primary" href={`/report?run=${encodeURIComponent(result.id)}`}>Open full results →</Link> : <span className="spinner" />}
              className="fade-in">
              {result ? (
                <div className="kpis">
                  <Kpi label="Disallowed this year" value={short(result.result.disallowed_total)} tone="bad" hint="s.37(2)(g)" glossary="disallowed" />
                  <Kpi label="Tax effect" value={short(result.result.tax_effect)} hint="deduction moves to the year paid" glossary="tax_effect" />
                  <Kpi label="Interest owed to suppliers" value={short(result.result.s16_interest_total)} tone="hold" hint="MSMED s.16 · never deductible" glossary="s16_interest" />
                  <Kpi label="Invoices held" value={result.ui.card.kpis["Invoices held"] ?? "0"} hint="waiting for a document" glossary="held" />
                </div>
              ) : <Loading label="Gathering the results…" />}
            </Card>
          )}
        </div>
      )}

      {(phase === "running" || phase === "ready") && (
        <SessionDrawer sessionId={sessionId ?? run?.session ?? null} agent={agent} open={drawer}
          attention={shownStageWaiting} onToggle={setDrawer} />
      )}
    </main>
  );
}
