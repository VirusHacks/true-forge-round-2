"use client";

// Plain-language help: a "?" beside any term that needs one, and short tours that point at the real screen.
import * as Popover from "@radix-ui/react-popover";
import { driver, type DriveStep } from "driver.js";
import { CircleHelp, Compass } from "lucide-react";
import { useRef, useState } from "react";
import { useLayer } from "@/components/Dialog";

type Entry = { title: string; text: string; tip?: string };

export const GLOSSARY = {
  disallowed: {
    title: "Disallowed this year",
    text: "When a micro or small supplier is paid after the legal due date, and the bill is still unpaid on 31 March, the law does not let you count that bill as an expense this year. Income-tax Act 2025, section 37(2)(g), earlier section 43B(h).",
    tip: "The expense is not lost. It counts in the year you actually pay the supplier.",
  },
  tax_effect: {
    title: "Extra tax this year",
    text: "Expenses that do not count this year are added back to profit, and tax is paid on them. This is the disallowed amount multiplied by the company's tax rate.",
    tip: "It comes back as a lower tax bill in the year the supplier is paid.",
  },
  s16_interest: {
    title: "Interest owed to suppliers",
    text: "A late payment to a micro or small supplier automatically earns the supplier compound interest at three times the RBI bank rate, worked out monthly. MSMED Act, section 16.",
    tip: "This interest can never be counted as an expense, in any year.",
  },
  held: {
    title: "Held",
    text: "A bill that cannot be decided from the papers on file. The certificate, the signed order or the delivery date is missing, or two documents disagree. Close Desk never guesses, so only these bills wait.",
    tip: "Each held bill says which document settles it, and gives you the letter to ask for it.",
  },
  due_date: {
    title: "When a payment is due",
    text: "Within the days agreed in a signed order, but never more than 45. With no signed agreement, within 15 days. The count starts when the goods are accepted, not when the bill is dated.",
    tip: "If the buyer objects in writing within 15 days, the count starts on the day the problem is fixed.",
  },
  msme1_v3: {
    title: "Form MSME-1",
    text: "A half-yearly return to the Ministry of Corporate Affairs listing micro and small suppliers who were not paid within 45 days. Due by 31 October for April to September, and by 30 April for October to March.",
    tip: "Version 3 sorts bills into four groups: paid or unpaid, within or beyond 45 days.",
  },
  findings_hash: {
    title: "The seal on the findings",
    text: "A fingerprint worked out from every verified figure. Your approval is tied to it. If even one rupee changes, the fingerprint changes and the approval no longer fits.",
  },
  router: {
    title: "How the model is chosen",
    text: "Routine suppliers are read by a small, fast model. A stronger one takes over when a large amount of tax is at stake, when a payment falls within three days of its legal limit, when a page is a scan, or when the harness has refused an answer.",
    tip: "The model only reads documents. It never calculates an amount.",
  },
  ocr: {
    title: "Reading scans and photos",
    text: "A vision model in TrueForge reads the bill number, dates, GSTIN, Udyam number and amount from a scan or photo and fills in the form for you to check.",
    tip: "Nothing is saved until you check it and press Save.",
  },
  zip_contents: {
    title: "What goes in the ZIP",
    text: "One ZIP per company and year: case.yaml with the company and year, three tables (vendor_master.csv, ledger.csv, grn.csv), a documents folder with certificates, orders and bills, and a correspondence folder with emails.",
    tip: "No ZIP ready? Choose one of the prepared cases.",
  },
  mark_paid: {
    title: "Mark as paid",
    text: "Enter the date you paid and the bank reference. The books are updated, interest stops and the alert closes. No money moves from here.",
  },
  monthly_bar: {
    title: "The year, month by month",
    text: "Each column is a month from April to March. Its mark shows the most urgent thing in it: overdue, due soon, waiting for a document, or clear.",
    tip: "Choose a month to see only its bills.",
  },
  webhook: {
    title: "Alerts in your team chat",
    text: "Paste an incoming webhook address from Slack, Teams or a WhatsApp gateway, and urgent alerts are posted there as well.",
    tip: "Only public https addresses are accepted.",
  },
  tally_sync: {
    title: "Reading from Tally",
    text: "Purchases, payments and supplier details are read from TallyPrime on a schedule. Close Desk never writes to your books.",
  },
  before_after: {
    title: "What reading the documents changed",
    text: "First, code applies the rules to the accounts alone. Then the agents read certificates, orders and emails. A result changes only when a quoted document proves it.",
    tip: "Open the marked source to see the exact page or email.",
  },
  overdue_client: {
    title: "Overdue",
    text: "These bills are past their legal due date and unpaid. Interest is growing on each of them.",
  },
  due_soon_client: {
    title: "Due soon",
    text: "Bills that reach their legal due date within your alert window. Paid before that date, they cost no interest and no extra tax.",
  },
  year_end_risk: {
    title: "At risk on 31 March",
    text: "The unpaid bills that will not count as an expense this year if they are still unpaid when the year closes.",
  },
  first_pass: {
    title: "The first pass",
    text: "Before any AI is used, code applies the rules to the accounts and settles every supplier whose records are complete and agree with each other. Only the rest need someone to read their documents.",
  },
  evidence_pack: {
    title: "Evidence pack",
    text: "Each agent gets only its own supplier's papers: the files that carry that supplier's GSTIN, order number or bill number, cut to fit a fixed size. It never sees the whole case.",
  },
} satisfies Record<string, Entry>;

export type GlossaryKey = keyof typeof GLOSSARY;

/** "?" that explains a term: hover to peek, click, tap or press Enter to keep it open. */
export function HelpTip({ glossary, title, text, tip }: { glossary?: GlossaryKey; title?: string; text?: string; tip?: string }) {
  const [open, setOpen] = useState(false);
  const pinned = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const layer = useLayer();
  const entry: Entry | null = glossary ? GLOSSARY[glossary] : null;
  const heading = title ?? entry?.title ?? "Help";
  const body = text ?? entry?.text;
  const extra = tip ?? entry?.tip;
  if (!body) return null;
  const later = (to: boolean, ms: number) => (e: React.PointerEvent) => {
    if (e.pointerType !== "mouse" || pinned.current) return;
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setOpen(to), ms);
  };
  return (
    <Popover.Root open={open} onOpenChange={(o) => { clearTimeout(timer.current); pinned.current = o; setOpen(o); }}>
      <Popover.Trigger asChild>
        <button type="button" className="help" aria-label={`What does this mean: ${heading}`}
          onPointerEnter={later(true, 160)} onPointerLeave={later(false, 140)}
          onClick={(e) => { e.stopPropagation(); if (open && !pinned.current) { e.preventDefault(); pinned.current = true; } }}>
          <CircleHelp size={15} strokeWidth={2} aria-hidden="true" />
        </button>
      </Popover.Trigger>
      <Popover.Portal container={layer}>
        <Popover.Content className="tip" sideOffset={8} collisionPadding={14} role="note"
          onOpenAutoFocus={(e) => e.preventDefault()} onPointerEnter={later(true, 0)} onPointerLeave={later(false, 140)}
          onClick={(e) => e.stopPropagation()}>
          <b>{heading}</b>
          {body}
          {extra && <span style={{ display: "block", marginTop: 8, paddingTop: 8, borderTop: "1px solid rgb(255 255 255 / 0.2)" }}>{extra}</span>}
          <Popover.Arrow className="tip-arrow" width={12} height={6} />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

export type TourName = "home" | "review" | "report" | "client";
type Step = [target: string, title: string, description: string, side?: "top" | "right" | "bottom" | "left"];

const TOURS: Record<TourName, Step[]> = {
  home: [
    ["main-nav", "Two jobs, one desk", "Review checks a whole year at once. Clients keeps payments on track all year, so that the review has less to find."],
    ["home-start", "Start a review", "Add a year's files as one ZIP, or open a prepared case. You will watch the documents being read and approve the result yourself."],
    ["home-today", "What needs you", "Reviews waiting for your approval, and clients with bills that are overdue or close to their legal limit.", "top"],
    ["notif-bell", "Alerts", "Overdue bills, deadlines in the next few days, missing certificates and Form MSME-1 dates, across every client."],
  ],
  review: [
    ["review-dropzone", "Add the year's files", "One ZIP with the accounts, the documents and the emails. Scanned pages are read too."],
    ["review-zip-guide", "What goes in it", "Four kinds of file. Each one lands in the right place by its name; there is nothing to map.", "top"],
    ["review-cases", "Or open a prepared case", "Start with a worked example: it has four bills, and you can check the answer by hand.", "top"],
    ["review-agent-pick", "How the documents are read", "The recommended setting uses a small model for routine suppliers and a stronger one where more tax is at stake."],
    ["review-start-btn", "Start", "The review runs in TrueForge. Nothing is paid or filed until you approve it.", "top"],
    ["review-live-run", "The investigation", "Every thread on this screen is a real TrueForge thread. Choose an agent to see its task, its files and the words it quoted."],
  ],
  report: [
    ["report-verdict", "The answer", "How much cannot be counted as an expense this year, in one sentence, and what that does to the tax bill."],
    ["report-split", "Every bill, by outcome", "The width of each part is its share of the money. Choose one to see its bills.", "top"],
    ["report-before-after", "What the documents changed", "The result from the accounts alone, beside the result after the documents were read. Open a source to see the exact words.", "top"],
    ["report-tabs", "Go further", "Suppliers shows the proof behind every figure. To do lists what is left for you. Audit pack is ready to print. How it ran shows every step the agents took."],
    ["report-export", "Take it with you", "Download the schedule as a spreadsheet, or print the audit pack.", "left"],
  ],
  client: [
    ["client-headline", "Where this client stands", "What is overdue, what falls due soon, the interest growing and the tax at risk on 31 March."],
    ["client-quick-actions", "Add a bill", "Type it in, or add a photo or PDF and check the details that were read from it.", "left"],
    ["client-monthly", "The year at a glance", "Choose a month to see only its bills. The two halves show whether Form MSME-1 will be needed."],
    ["client-todos", "What to do", "Each bill says why it is listed and what settles it. Mark it as paid, or copy the letter that asks for a missing document.", "top"],
    ["client-tabs", "Files, filings and settings", "Add monthly files and sync Tally under Books and intake. Freeze a year and review it under Filing readiness."],
  ],
};

export function GuideButton({ tour, label = "Show me around", className = "btn quiet", plain }: { tour: TourName; label?: string; className?: string; plain?: boolean }) {
  function launch() {
    const steps: DriveStep[] = TOURS[tour]
      .filter(([t]) => !!document.querySelector(`[data-tour="${t}"]`))
      .map(([t, title, description, side = "bottom"]) => ({ element: `[data-tour="${t}"]`, popover: { title, description, side } }));
    if (!steps.length) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    driver({
      steps, animate: !calm, smoothScroll: !calm, allowClose: true, showProgress: steps.length > 1, progressText: "{{current}} of {{total}}",
      overlayColor: "#14213a", overlayOpacity: 0.5, stagePadding: 8, stageRadius: 4, popoverClass: "tour",
      nextBtnText: "Next", prevBtnText: "Back", doneBtnText: "Done",
    }).drive();
  }
  return (
    <button type="button" className={className} onClick={launch}>
      {!plain && <Compass size={16} aria-hidden="true" />}{label}
    </button>
  );
}
