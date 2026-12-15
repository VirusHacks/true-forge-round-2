"use client";

// Self-explanatory guidance layer built on 3rd-party libraries:
// - @radix-ui/react-popover + @radix-ui/react-tooltip for WCAG-friendly "?" toggletips (hover + click + keyboard)
// - driver.js for interactive spotlight walkthroughs ("Where does everything go?" and "Explain these results")
import * as Popover from "@radix-ui/react-popover";
import * as Tooltip from "@radix-ui/react-tooltip";
import { driver, type DriveStep } from "driver.js";
import { HelpCircle, Sparkles } from "lucide-react";
import { useState } from "react";

export type GlossaryKey =
  | "disallowed"
  | "tax_effect"
  | "s16_interest"
  | "held"
  | "msme1_v3"
  | "findings_hash"
  | "router"
  | "ocr"
  | "zip_contents"
  | "mark_paid"
  | "monthly_bar"
  | "webhook"
  | "tally_sync"
  | "before_after"
  | "overdue_client"
  | "due_soon_client"
  | "year_end_risk";

export const GLOSSARY: Record<GlossaryKey, { title: string; text: string; tip?: string }> = {
  disallowed: {
    title: "What does 'Disallowed' mean?",
    text: "Under Income-tax Act s.37(2)(g) (old s.43B(h)), if a Micro or Small supplier is paid late AND remains unpaid on 31 March, you cannot deduct that expense this tax year.",
    tip: "Good news: you don't lose the deduction forever — you claim it in the year you actually pay the supplier.",
  },
  tax_effect: {
    title: "What is 'Tax effect'?",
    text: "This is the extra income tax you have to pay this year because the disallowed bills are temporarily added back to taxable profit (Disallowed × your tax rate).",
    tip: "Paying late MSME bills before 31 March eliminates this extra tax outflow.",
  },
  s16_interest: {
    title: "Why is statutory interest owed?",
    text: "Under MSMED Act s.16, paying a Micro or Small supplier even 1 day late triggers compound interest at 3× the RBI bank rate (monthly rests).",
    tip: "Unlike normal bank interest, MSMED s.16 interest is NEVER tax-deductible under s.23.",
  },
  held: {
    title: "Why are some invoices 'Held'?",
    text: "Close Desk never guesses. If a supplier's Udyam certificate, signed PO, or goods-receipt date is missing, only those bills are paused until proof arrives.",
    tip: "Use the Action List to copy a 1-click document request email to each supplier.",
  },
  msme1_v3: {
    title: "What is MCA Form MSME-1 V3?",
    text: "Every company with Micro or Small supplier payments delayed beyond 45 days must file Form MSME-1 twice a year: by 31 Oct (for Apr–Sep) and 30 Apr (for Oct–Mar).",
    tip: "V3 groups bills into 4 buckets: paid within 45d, paid after 45d, unpaid ≤45d, and unpaid >45d.",
  },
  findings_hash: {
    title: "What is the Findings Hash?",
    text: "A tamper-proof SHA-256 fingerprint of all verified numbers in this review. Human approval for payment batches and filings is cryptographically locked to this exact hash.",
    tip: "If even ₹1 changes after a document update, the hash changes and requires fresh sign-off.",
  },
  router: {
    title: "Finance-Aware 4-Tier AI Router",
    text: "Instead of paying for an expensive model on every simple supplier, the router uses fast models for routine checks and escalates automatically when tax-at-risk ≥ ₹25,000 (SA 320), a payment lands within ±3 days of the legal deadline, or a quote fails verification.",
    tip: "Every single model call runs through TrueForge with full cost and token logs.",
  },
  ocr: {
    title: "TrueForge Vision OCR",
    text: "Drop a photographed bill or scanned PDF — TrueForge's vision model reads the invoice number, date, GSTIN, Udyam number, and taxable amount and pre-fills the form for you to verify.",
    tip: "Nothing is ever booked blindly; you always review and click Save.",
  },
  zip_contents: {
    title: "What goes inside a Year-End ZIP?",
    text: "Put your client's year-end folder into one .zip file containing: case.yaml (company & tax year), vendor_master.csv, ledger.csv, grn.csv, documents/ (Udyam PDFs, POs, invoices), and correspondence/ (supplier emails).",
    tip: "Not ready with your own ZIP? Click any prepared worked example below to test in 1 click.",
  },
  mark_paid: {
    title: "1-Click Mark Paid",
    text: "Paid a supplier via NEFT/RTGS/UPI? Click Mark Paid, enter the date and UTR reference, and Close Desk updates the live ledger, stops further interest, and clears the alert instantly.",
  },
  monthly_bar: {
    title: "12-Month Financial Year Tracker",
    text: "Shows every month from April to March color-coded by compliance health: red = overdue bills, amber = due soon, purple = waiting for documents, green = all clear.",
    tip: "Click any month tile to filter the list below to that month's activity.",
  },
  webhook: {
    title: "Slack / WhatsApp / Teams Alerts",
    text: "Paste an incoming HTTPS webhook URL (e.g. Slack Incoming Webhook or WhatsApp gateway) so urgent overdue and 3-day payment warnings also land in your team chat.",
    tip: "Only public HTTPS webhooks are allowed; internal addresses are blocked for security.",
  },
  tally_sync: {
    title: "Read-Only TallyPrime Sync",
    text: "Connects directly to TallyPrime's XML server to pull purchase vouchers, payments, and supplier ledgers on a schedule — strictly read-only, so it never alters your books.",
  },
  before_after: {
    title: "Why did these invoices change?",
    text: "Step 1 runs fixed rules on your accounting CSVs alone. Step 2 sends AI subagents to read Udyam certificates, signed POs, amendments, and objection emails — changing outcomes only when a verified document proves it.",
    tip: "Click any document chip to jump directly to the exact PDF page or email quote.",
  },
  overdue_client: {
    title: "Already Late (Overdue)",
    text: "These MSME invoices have already crossed their 15-day or agreed (max 45-day) statutory due date and are accruing compounding s.16 interest daily.",
    tip: "Click Mark Paid on any row as soon as payment clears to update your compliance status.",
  },
  due_soon_client: {
    title: "Due Soon",
    text: "Invoices approaching their legal payment deadline within your warning window. Paying these before the due date avoids both s.16 penalty interest and tax disallowance.",
  },
  year_end_risk: {
    title: "Tax-Deductibility at Risk on 31 March",
    text: "Total amount of open MSME bills that will be disallowed from this year's income-tax return under s.37(2)(g) if they remain unpaid at the close of 31 March.",
  },
};

/** Accessible "?" toggletip: opens on click/tap (Radix Popover) + quick hover hint (Radix Tooltip). */
export function HelpTip({
  glossary,
  title,
  text,
  tip,
  label,
}: {
  glossary?: GlossaryKey;
  title?: string;
  text?: string;
  tip?: string;
  label?: string;
}) {
  const [open, setOpen] = useState(false);
  const entry = glossary ? GLOSSARY[glossary] : null;
  const heading = title ?? entry?.title ?? "Help";
  const body = text ?? entry?.text ?? "";
  const extra = tip ?? entry?.tip;
  if (!body) return null;

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Tooltip.Root>
        <Tooltip.Trigger asChild>
          <Popover.Trigger asChild>
            <button
              type="button"
              className="helptip-btn"
              aria-label={label ?? heading}
              onClick={(e) => e.stopPropagation()}
            >
              <HelpCircle size={14} strokeWidth={2.2} aria-hidden="true" />
            </button>
          </Popover.Trigger>
        </Tooltip.Trigger>
        {!open && (
          <Tooltip.Portal>
            <Tooltip.Content className="helptip-mini" sideOffset={6} collisionPadding={12}>
              <b>{heading}</b>
              <span>{body.length > 130 ? `${body.slice(0, 128)}… (click ? for full detail)` : body}</span>
              <Tooltip.Arrow className="helptip-mini-arrow" />
            </Tooltip.Content>
          </Tooltip.Portal>
        )}
      </Tooltip.Root>
      <Popover.Portal>
        <Popover.Content
          className="helptip-pop"
          sideOffset={8}
          collisionPadding={16}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="helptip-pop-head">
            <b>{heading}</b>
            <Popover.Close asChild>
              <button type="button" className="helptip-close" aria-label="Close explanation">×</button>
            </Popover.Close>
          </div>
          <p>{body}</p>
          {extra && <div className="helptip-tip">{extra}</div>}
          <Popover.Arrow className="helptip-arrow" />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

export type TourName = "home" | "review" | "report" | "client";

const TOURS: Record<TourName, DriveStep[]> = {
  home: [
    {
      element: '[data-tour="sidebar-nav"]',
      popover: {
        title: "Welcome to MSME Close Desk",
        description: "Everything is split into two simple jobs: Year-End Review (audit a full financial year ZIP) and All-Year Clients (track monthly bills, mark invoices paid, and get automatic due-date alerts).",
        side: "right",
      },
    },
    {
      element: '[data-tour="notif-bell"]',
      popover: {
        title: "Automated Notification Center",
        description: "Your live alert bell shows overdue MSME bills, 3-day warnings, missing Udyam certificates, monthly ledger reminders, and MCA Form MSME-1 deadlines across every client — backed by Neon Postgres.",
        side: "right",
      },
    },
    {
      element: '[data-tour="home-review-card"]',
      popover: {
        title: "1. Year-End Review (One ZIP)",
        description: "Upload a client's year-end ZIP or click a worked example. AI reads PDFs, scans, POs, and emails; deterministic code calculates exact s.37(2)(g) tax disallowance and s.16 interest; you approve every action.",
        side: "bottom",
      },
    },
    {
      element: '[data-tour="home-clients-card"]',
      popover: {
        title: "2. All-Year Client Tracking",
        description: "Record monthly bills (or scan a photo/PDF with Vision OCR), click Mark Paid in 1 click, view the 12-month FY calendar, and send automatic email/Slack alerts before deadlines pass.",
        side: "bottom",
      },
    },
    {
      element: '[data-tour="home-recent"]',
      popover: {
        title: "Jump straight back in",
        description: "See your latest verified year-end reviews on the left and clients with urgent overdue bills or missing documents on the right.",
        side: "top",
      },
    },
  ],
  review: [
    {
      element: '[data-tour="review-dropzone"]',
      popover: {
        title: "Step 1 · Drop your Year-End ZIP here",
        description: "Put your company's case.yaml, CSV files (vendor_master, ledger, grn), documents/ folder (Udyam PDFs, POs, scanned bills), and correspondence/ folder (emails) into one .zip file and drop it here.",
        side: "bottom",
      },
    },
    {
      element: '[data-tour="review-zip-guide"]',
      popover: {
        title: "Not sure what goes inside the ZIP?",
        description: "Each card shows exactly which file belongs where — and remember: even scanned PDFs and photographed certificates are read automatically via TrueForge Vision OCR.",
        side: "top",
      },
    },
    {
      element: '[data-tour="review-cases"]',
      popover: {
        title: "Or try a ready-made case in 1 click",
        description: "No ZIP handy? Pick any worked example (like G2 or S1 Scanned) to watch the full AI + deterministic rules workflow live.",
        side: "top",
      },
    },
    {
      element: '[data-tour="review-agent-pick"]',
      popover: {
        title: "Step 2 · Choose the AI engine",
        description: "We recommend 'Finance Router (Recommended)': it routes easy suppliers to fast, cheap models and escalates high Tax-At-Risk (≥ ₹25,000) or ±3-day statutory boundary bills to a stronger model automatically.",
        side: "right",
      },
    },
    {
      element: '[data-tour="review-start-btn"]',
      popover: {
        title: "Step 3 · Start & watch live",
        description: "Click Start to launch the TrueForge session. Every figure is verified by code, and nothing is ever paid or filed until you click Approve.",
        side: "top",
      },
    },
    {
      element: '[data-tour="review-live-run"]',
      popover: {
        title: "Live AI Investigation",
        description: "Watch the 5 stages complete in real time: rules first pass → AI reading PDFs/emails per supplier → recalculation → verification → your human approval gate.",
        side: "bottom",
      },
    },
  ],
  report: [
    {
      element: '[data-tour="report-verdict"]',
      popover: {
        title: "1. The Headline Answer",
        description: "This banner tells you in plain English how much is disallowed from this year's income-tax deduction under s.37(2)(g) and how many invoices were fully decided vs held for missing proof.",
        side: "bottom",
      },
    },
    {
      element: '[data-tour="report-kpis"]',
      popover: {
        title: "2. The Four Key Tax-Audit Numbers",
        description: "Disallowed = added back to taxable profit this year (you get it back when paid). Tax effect = extra tax this year. Interest owed = mandatory 3× RBI bank rate penalty (never deductible). Held = waiting on a missing certificate or PO. Click any '?' icon for full details.",
        side: "bottom",
      },
    },
    {
      element: '[data-tour="report-charts"]',
      popover: {
        title: "3. Visual Breakdown by Status & Supplier",
        description: "The donut shows every invoice by outcome (green Allowed, red Disallowed, amber Held). The bar chart on the right shows which suppliers drive the biggest tax impact — click any supplier bar to inspect its exact documents.",
        side: "top",
      },
    },
    {
      element: '[data-tour="report-before-after"]',
      popover: {
        title: "4. What Reading Documents Changed",
        description: "Compare 'Books only' vs 'After reading PDFs & emails'. Click any document chip on a row to open the exact PDF page or email quote that proved the change.",
        side: "top",
      },
    },
    {
      element: '[data-tour="report-tabs"]',
      popover: {
        title: "5. Explore Deep-Dive Tabs",
        description: "Use Suppliers to inspect every invoice's proof chain, Action List to copy vendor document requests & approve payment batches, Audit Pack for printable Form 3CD / Form MSME-1 V3 schedules, and Agent Trail to audit every AI model call & router decision.",
        side: "bottom",
      },
    },
    {
      element: '[data-tour="report-export"]',
      popover: {
        title: "6. Export & Print",
        description: "Download the full CSV schedule for your working papers or print the tamper-proof Audit Pack (locked to the SHA-256 Findings Hash).",
        side: "left",
      },
    },
  ],
  client: [
    {
      element: '[data-tour="client-headline"]',
      popover: {
        title: "1. Today's Payment Priorities",
        description: "See immediately what is already overdue, what falls due within your alert window, how much s.16 penalty interest is accruing, and what is at risk of tax disallowance on 31 March.",
        side: "bottom",
      },
    },
    {
      element: '[data-tour="client-quick-actions"]',
      popover: {
        title: "2. Day-to-Day & Monthly Updates",
        description: "Click 'Add / Scan Invoice' to snap a photo or upload a PDF bill (TrueForge Vision OCR fills the form for you!) or enter a bill manually in seconds.",
        side: "left",
      },
    },
    {
      element: '[data-tour="client-monthly"]',
      popover: {
        title: "3. 12-Month FY Calendar & Form MSME-1",
        description: "Track compliance month-by-month from April to March. Click any month to filter bills, and monitor Form MSME-1 V3 readiness for H1 (due 31 Oct) and H2 (due 30 Apr).",
        side: "bottom",
      },
    },
    {
      element: '[data-tour="client-todos"]',
      popover: {
        title: "4. 1-Click Mark Paid & Document Requests",
        description: "Every overdue or due-soon invoice has a 'Mark Paid' button that updates the ledger and clears the alert immediately. Missing documents include a 1-click vendor request email.",
        side: "top",
      },
    },
    {
      element: '[data-tour="client-intake"]',
      popover: {
        title: "5. Drop Files, Sync Tally & Auto-Alerts",
        description: "Drop monthly CSVs, PDFs, photos, or Tally XML here, configure automatic email/Slack alerts, and freeze a Year-End Snapshot whenever a financial year closes.",
        side: "left",
      },
    },
  ],
};

export function GuideButton({
  tour,
  label = "Guide me",
  variant = "default",
  onBeforeStart,
}: {
  tour: TourName;
  label?: string;
  variant?: "default" | "primary";
  onBeforeStart?: () => void;
}) {
  function launch() {
    onBeforeStart?.();
    setTimeout(() => {
      const steps = TOURS[tour].filter((s) => typeof s.element === "string" && !!document.querySelector(s.element));
      if (!steps.length) return;
      const d = driver({
        showProgress: true,
        animate: true,
        smoothScroll: true,
        allowClose: true,
        overlayOpacity: 0.45,
        stagePadding: 8,
        stageRadius: 12,
        popoverClass: "cd-driver-popover",
        nextBtnText: "Next →",
        prevBtnText: "← Back",
        doneBtnText: "Got it!",
        steps,
      });
      d.drive();
    }, onBeforeStart ? 120 : 0);
  }

  return (
    <button
      type="button"
      className={`btn ${variant === "primary" ? "guide-pill-primary" : "guide-pill"}`}
      onClick={launch}
    >
      <Sparkles size={15} aria-hidden="true" />
      {label}
    </button>
  );
}
