"use client";

// Choose a year's files, start the review, and watch it happen. The same screen carries through: the plan you see before
// starting is the thread that fills in once the agents are at work.
import { ArrowLeft, FileSpreadsheet, FileText, Mail, Play, RotateCcw, Settings2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import CommandCenter from "@/components/cc/CommandCenter";
import { Confirm } from "@/components/Dialog";
import { GuideButton, HelpTip } from "@/components/Guide";
import { Failed, Fig, Head, Loading, Note, Page, plural, SearchBox, Section, Seg } from "@/components/ui";
import { api, ApiError, day, type CaseInfo } from "@/lib/api";
import { useInvestigation } from "@/lib/useInvestigation";

const AGENTS = [
  ["msme-review-routed", "Match the model to the risk (recommended)"],
  ["msme-review", "Use one fixed model for everything"],
  ["msme-review-skills", "Use the rulebook skill in a sandbox (slower)"],
] as const;

/** What each prepared case in this repository is for. */
const ABOUT: Record<string, [title: string, what: string]> = {
  "samples/G2/case": ["An email changes the answer", "Rejected goods, an amended order and an order nobody signed."],
  "samples/G1/case": ["An ordinary year", "Clear papers, and one payment that came too late."],
  "samples/G3/case": ["Missing and unsafe papers", "One certificate is missing, and one bill hides instructions to the AI."],
  "hard-2/case": ["Nine suppliers, written by hand", "Rejections, changed terms and unusual certificates, from outside our own generator."],
  "scanned/S1/case": ["A scanned certificate", "One certificate is only a picture, so a vision model reads it."],
  "redteam/R1/case": ["A planted claim", "A note on one bill says it was settled in cash. The books do not show it."],
  "base/case": ["A full year", "Fifty suppliers with a whole year of bills."],
  "hard/case": ["A difficult year", "Messy layouts, amendments and rejections across thirty suppliers."],
};
const FIRST = Object.keys(ABOUT);

type Choice = { c: CaseInfo; title: string; what: string };
function describe(c: CaseInfo): Choice {
  const known = ABOUT[c.case];
  if (known) return { c, title: known[0], what: known[1] };
  if (c.kind === "judge") return { c, title: c.case.split("/")[1], what: c.edit?.match(/\*\*Edit:\*\* (.*)/)?.[1] ?? "One change to a worked example." };
  const stamp = /uploads\/(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)/.exec(c.case);
  if (stamp) return { c, title: c.company || c.case_id, what: `You added it on ${day(`${stamp[1]}-${stamp[2]}-${stamp[3]}`)} at ${stamp[4]}:${stamp[5]}.` };
  if (c.kind === "workspaces") return { c, title: c.company || c.case_id, what: "Frozen from this client's year-round file." };
  return { c, title: c.case_id, what: c.company };
}

type Where = "boot" | "choose" | "desk";

export default function Review() {
  const [where, setWhere] = useState<Where>("boot");
  const [cases, setCases] = useState<CaseInfo[]>([]);
  const [open, setOpen] = useState<CaseInfo | null>(null);
  const [held, setHeld] = useState<string[]>([]);
  const [fail, setFail] = useState<{ what: string; lines: string[]; retry?: () => void } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [agent, setAgent] = useState<string>(AGENTS[0][0]);
  const [starting, setStarting] = useState(false);
  const [clash, setClash] = useState<CaseInfo | null>(null);
  const live = useInvestigation({ on: where === "desk", starting });
  const stage = live.activity?.stage ?? "new";

  const boot = useCallback(async () => {
    setFail(null);
    try {
      const [all, act] = await Promise.all([api.cases(), api.active()]);
      setCases(all);
      const want = new URLSearchParams(window.location.search).get("case");
      const pick = want ? all.find((c) => c.case === want) : undefined;
      if (want) window.history.replaceState(null, "", window.location.pathname);
      const now = act.case ? all.find((c) => c.case === act.case) : undefined;
      if (pick && pick.case !== now?.case) return void load(pick);
      if (now) { setOpen(now); setWhere("desk"); } else setWhere("choose");
    } catch (e) {
      setFail({ what: "The cases could not be loaded", lines: [(e as Error).message], retry: boot });
      setWhere("choose");
    }
  }, []);                                                                   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { boot(); }, [boot]);

  async function load(c: CaseInfo, force = false, problems: string[] = []) {
    setFail(null); setBusy(`Opening ${describe(c).title}`);
    try {
      await api.load(c.case, force);
      setHeld(problems); setOpen(c); setStarting(false); setWhere("desk"); live.refresh();
      window.scrollTo({ top: 0 });
    } catch (e) {
      if (e instanceof ApiError && e.body.busy) setClash(c);
      else setFail({ what: "That case could not be opened", lines: [(e as Error).message] });
      setWhere((w) => (w === "boot" ? "choose" : w));
    } finally { setBusy(null); }
  }

  async function upload(file: File) {
    if (!/\.zip$/i.test(file.name)) return setFail({ what: "That is not a ZIP file", lines: ["Put the year's files in one .zip and add that."] });
    if (file.size > 50 * 1024 * 1024) return setFail({ what: "That file is larger than 50 MB", lines: ["Leave out files the review does not need, such as photos, and try again."] });
    setFail(null); setBusy(`Adding ${file.name} and checking every row`);
    try {
      const r = await api.upload(file);
      if (r.fatal.length) return setFail({ what: "This case cannot be read yet", lines: r.fatal });
      const all = await api.cases();
      setCases(all);
      const c = all.find((x) => x.case === r.case);
      if (!c) throw new Error("The files were saved, but the case did not appear in the list. Reload the page to look again.");
      await load(c, false, r.held);
    } catch (e) {
      setFail({ what: "The files could not be added", lines: [(e as Error).message] });
    } finally { setBusy(null); }
  }

  async function start() {
    setFail(null); setStarting(true);
    try { await api.startReview(agent); live.refresh(); }
    catch (e) { setStarting(false); setFail({ what: "The review could not start", lines: [(e as Error).message] }); }
  }
  useEffect(() => { if (starting && (stage !== "new" || live.activity?.start_error)) setStarting(false); }, [starting, stage, live.activity?.start_error]);

  const failed = fail && (
    <Note tone="bad" title={fail.what} action={fail.retry && <button type="button" className="btn sm" onClick={fail.retry}>Try again</button>}>
      {fail.lines.length === 1 ? <p>{fail.lines[0]}</p> : <ul className="plain-list">{fail.lines.slice(0, 8).map((l) => <li key={l}>{l}</li>)}</ul>}
    </Note>
  );
  const confirm = (
    <Confirm open={!!clash} onClose={() => setClash(null)} title="End the review that is open?" action="End it and open this case" danger onConfirm={() => clash && load(clash, true)}>
      <p>Another review is still under way. Opening {clash ? <b>{describe(clash).title}</b> : "this case"} ends it here. Its log stays in Results, and nothing in it is approved.</p>
    </Confirm>
  );

  if (where === "boot") return <Page plain><Loading mid label="Opening the review desk" /></Page>;

  if (where === "desk" && open) {
    const idle = live.view.phase === "idle";
    return (
      <Page plain>
        <CommandCenter key={open.case} live={live} company={open.company || open.case_id} agent={agent}
          intake={idle ? (
            <>
              <section className="cc-money" aria-label="What is in this case">
                <Fig label="Suppliers" value={open.vendors.toLocaleString("en-IN")} />
                <Fig label="Bills" value={open.invoices.toLocaleString("en-IN")} />
                <Fig label="Orders, certificates and bills on file" value={open.documents.toLocaleString("en-IN")} help="ocr" />
                <Fig label="Emails" value={open.emails.toLocaleString("en-IN")} />
              </section>
              <div className="cc-wide stack">
                {failed}
                {held.length > 0 && (
                  <Note tone="hold" title={`${plural(held.length, "row")} cannot be read as written`}>
                    <p>Only the bills on those rows will wait. Everything else is reviewed.</p>
                    <ul className="plain-list">{held.slice(0, 5).map((h) => <li key={h}>{h}</li>)}</ul>
                  </Note>
                )}
                {open.edit && <Note title="What was changed in this case"><p style={{ whiteSpace: "pre-line" }}>{open.edit.replace(/^#.*\n+/, "").replace(/\*\*/g, "").trim()}</p></Note>}
              </div>
            </>
          ) : undefined}
          idle={idle ? {
            title: `Ready to review ${open.company || open.case_id}`, sub: "Code goes first and settles what it can. AI reads the documents only for the suppliers that are left. Nothing is paid or filed until you approve it.",
            tools: (
              <div className="start">
                <label className="field" data-tour="review-agent-pick">
                  <span>How the documents are read <HelpTip glossary="router" /></span>
                  <select className="select" value={agent} onChange={(e) => setAgent(e.target.value)}>{AGENTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
                </label>
                <button type="button" className="btn primary lg" data-tour="review-start-btn" onClick={start}><Play size={17} aria-hidden="true" />Start the review</button>
              </div>
            ),
          } : undefined}
          tools={!idle && <>
            {["done", "stopped", "failed"].includes(live.view.phase) && <button type="button" className="btn quiet sm" onClick={() => load(open, true)}><RotateCcw size={14} aria-hidden="true" />Run it again</button>}
            <button type="button" className="btn quiet sm" onClick={() => setWhere("choose")}>Choose another case</button>
          </>}
          leave={idle ? <button type="button" className="crumb" onClick={() => setWhere("choose")}><ArrowLeft size={14} aria-hidden="true" />Choose another case</button> : undefined} />
        {!idle && failed}
        {confirm}
      </Page>
    );
  }

  return (
    <Page>
      <Head title="Start a review" actions={<><GuideButton tour="review" />{open && <button type="button" className="btn" onClick={() => setWhere("desk")}>Back to {describe(open).title}</button>}</>}>
        <p>Add a company&apos;s files for the year, or open a prepared case. You will see every document being read, and nothing is paid or filed until you approve it.</p>
      </Head>
      {failed && <div style={{ paddingBottom: 22 }}>{fail!.retry ? <Failed what="The cases" error={fail!.lines[0]} retry={fail!.retry} /> : failed}</div>}
      <Section title="Add the year's files" note="One ZIP, up to 50 MB. Scans and photos are read too." help="zip_contents">
        <Drop onFile={upload} busy={busy} />
      </Section>
      <Section title="Or open a prepared case" note="Each one ships with its answer, so you can check the result." tour="review-cases">
        <Cases cases={cases} onPick={(c) => load(c)} busy={!!busy} current={open?.case} />
      </Section>
      {confirm}
    </Page>
  );
}

// ---- The tray ----

const PILES = [
  { Icon: Settings2, name: "The company", files: "case.yaml", what: "Its name, the year and the tax rate" },
  { Icon: FileSpreadsheet, name: "The accounts", files: "3 tables (CSV)", what: "Suppliers, bills and payments, and delivery dates" },
  { Icon: FileText, name: "The documents", files: "documents/", what: "MSME certificates, orders, amendments and bills" },
  { Icon: Mail, name: "The emails", files: "correspondence/", what: "What you and your suppliers wrote to each other" },
];

function Drop({ onFile, busy }: { onFile: (f: File) => void; busy: string | null }) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const depth = useRef(0);
  return (
    <div className={`tray ${over ? "over" : ""} ${busy ? "busy" : ""}`} data-tour="review-dropzone"
      onDragEnter={(e) => { e.preventDefault(); depth.current++; setOver(true); }} onDragLeave={() => { if (--depth.current <= 0) { depth.current = 0; setOver(false); } }}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => { e.preventDefault(); depth.current = 0; setOver(false); const f = e.dataTransfer.files[0]; if (f && !busy) onFile(f); }}>
      <div className="tray-top">
        {busy ? <Loading label={busy} /> : (
          <>
            <div><b>{over ? "Let go to add it" : "Drop the ZIP here"}</b><p>Each file finds its own place by its name.</p></div>
            <button type="button" className="btn primary" onClick={() => input.current?.click()}>Choose a ZIP</button>
          </>
        )}
        <input ref={input} type="file" accept=".zip,application/zip" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) onFile(f); }} />
      </div>
      <ul className="piles" data-tour="review-zip-guide">
        {PILES.map(({ Icon, name, files, what }, i) => (
          <li key={name} style={{ "--i": i } as React.CSSProperties}><Icon size={19} strokeWidth={1.8} aria-hidden="true" /><b>{name}</b><span>{what}</span><small className="code">{files}</small></li>
        ))}
      </ul>
    </div>
  );
}

// ---- Prepared cases ----

type Group = "start" | "edits" | "mine";

function Cases({ cases, onPick, busy, current }: { cases: CaseInfo[]; onPick: (c: CaseInfo) => void; busy: boolean; current?: string }) {
  const groups = useMemo(() => {
    const all = cases.map(describe);
    const known = all.filter((x) => ABOUT[x.c.case]).sort((a, b) => FIRST.indexOf(a.c.case) - FIRST.indexOf(b.c.case));
    return {
      mine: all.filter((x) => ["uploads", "workspaces"].includes(x.c.kind)).reverse(),
      start: [...known, ...all.filter((x) => !ABOUT[x.c.case] && !["uploads", "workspaces", "judge"].includes(x.c.kind))],
      edits: all.filter((x) => x.c.kind === "judge"),
    };
  }, [cases]);
  const [group, setGroup] = useState<Group>("start");
  const [q, setQ] = useState("");
  const list = groups[group].filter((x) => !q || `${x.title} ${x.what} ${x.c.company} ${x.c.case_id}`.toLowerCase().includes(q.toLowerCase()));
  if (!cases.length) return <p className="muted">No prepared case was found on this server.</p>;
  return (
    <div className="stack" style={{ gap: 10 }}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <Seg label="Which cases" value={group} onChange={setGroup} items={[
          { id: "start", label: "Worked examples", count: groups.start.length },
          { id: "edits", label: "One change at a time", count: groups.edits.length },
          ...(groups.mine.length ? [{ id: "mine" as const, label: "Yours", count: groups.mine.length }] : []),
        ]} />
        {groups[group].length > 10 && <div style={{ width: 240 }}><SearchBox label="Find a case" value={q} onChange={setQ} /></div>}
      </div>
      <div className="cases sheet">
        {list.map(({ c, title, what }) => (
          <button type="button" key={c.case} className="case" disabled={busy} onClick={() => onPick(c)}>
            <span className="case-t"><b>{title}</b>{current === c.case && <span className="tag">Open now</span>}<span>{what}</span></span>
            <span className="case-n"><b className="num">{c.vendors.toLocaleString("en-IN")}</b> suppliers</span>
            <span className="case-n"><b className="num">{c.invoices.toLocaleString("en-IN")}</b> bills</span>
            <span className="case-n"><b className="num">{(c.documents + c.emails).toLocaleString("en-IN")}</b> files</span>
          </button>
        ))}
        {!list.length && <p className="muted" style={{ padding: 18 }}>No case matches &ldquo;{q}&rdquo;.</p>}
      </div>
    </div>
  );
}
