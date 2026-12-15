#!/usr/bin/env node
/**
 * MSME Close Desk — Playwright Live Demo Choreographer
 *
 * Works identically against local (http://localhost:3000) or AWS (https://d1zk9miidndlvy.cloudfront.net).
 * Designed for a 6-minute live stage demo + optional timed backup video recording (--auto).
 *
 * Usage examples:
 *   node scripts/demo/demo_runner.mjs                                         # local, wait for judge ZIP (presenter-paced)
 *   node scripts/demo/demo_runner.mjs --zip runs/demo-zips/G2_practice.zip    # local practice with G2 ZIP
 *   node scripts/demo/demo_runner.mjs --url https://d1zk9miidndlvy.cloudfront.net --basic-auth user:pass
 *   node scripts/demo/demo_runner.mjs --mode review-only --zip runs/rehearsal-zips/S31N.zip --zip2 runs/rehearsal-zips/S31H.zip
 *   node scripts/demo/demo_runner.mjs --auto --speed 1.0 --zip runs/demo-zips/G2_practice.zip
 */

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import readline from "node:readline/promises";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "../..");

// ---------------- CLI parsing ----------------
function parseArgs(argv) {
  const opts = {
    url: process.env.DEMO_URL || "http://localhost:3000",
    mode: "full", // full | review-only | client-only
    zip: "",
    zip2: "",
    agent: "msme-review-routed",
    client: "",
    auto: false,
    speed: 1.0,
    hud: true,
    basicAuth: process.env.DEMO_BASIC_AUTH || "",
    email: process.env.DEMO_EMAIL || "",
    password: process.env.DEMO_PASSWORD || "",
    profile: path.join(os.tmpdir(), "closedesk-demo-chrome-profile"),
    headless: false,
    help: false,
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--url" && argv[i + 1]) opts.url = argv[++i];
    else if (a === "--mode" && argv[i + 1]) opts.mode = argv[++i];
    else if (a === "--zip" && argv[i + 1]) opts.zip = argv[++i];
    else if (a === "--zip2" && argv[i + 1]) opts.zip2 = argv[++i];
    else if (a === "--agent" && argv[i + 1]) opts.agent = argv[++i];
    else if (a === "--client" && argv[i + 1]) opts.client = argv[++i];
    else if (a === "--basic-auth" && argv[i + 1]) opts.basicAuth = argv[++i];
    else if (a === "--email" && argv[i + 1]) opts.email = argv[++i];
    else if (a === "--password" && argv[i + 1]) opts.password = argv[++i];
    else if (a === "--profile" && argv[i + 1]) opts.profile = argv[++i];
    else if (a === "--speed" && argv[i + 1]) opts.speed = Math.max(0.4, Number(argv[++i]) || 1.0);
    else if (a === "--auto") opts.auto = true;
    else if (a === "--aws") opts.url = "https://d1zk9miidndlvy.cloudfront.net";
    else if (a === "--no-hud") opts.hud = false;
    else if (a === "--headless") opts.headless = true;
    else if (a === "-h" || a === "--help") opts.help = true;
  }
  opts.url = opts.url.replace(/\/+$/, "");
  return opts;
}

function printHelp() {
  console.log(`
MSME Close Desk — Playwright Demo Choreographer

Options:
  --url <url>           App URL (default: http://localhost:3000)
  --aws                 Shortcut for --url https://d1zk9miidndlvy.cloudfront.net
  --mode <mode>         full (default: Year-End Review + 75s All-Year Clients)
                        review-only (pure Year-End Review for tight time limits)
                        client-only (rehearse All-Year Clients + Alerts only)
  --zip <path>          ZIP file to auto-upload (omit to pause & drop Judge ZIP live)
  --zip2 <path>         Optional 2nd (Hard) Judge ZIP to launch after Normal review
  --agent <name>        msme-review-routed (default) | msme-review | msme-review-skills
  --client <id>         Client ID for All-Year finale (default: zenith-auto or first client)
  --auto                Auto-timed mode (for recording backup video; Space pauses)
  --speed <factor>      Timing multiplier in --auto mode (default: 1.0; >1 slower)
  --no-hud              Hide subtle bottom spotlight caption pill in Chrome
  --basic-auth u:p      CloudFront Basic Auth (or set DEMO_BASIC_AUTH=user:pass)
  --email / --password  Optional Neon sign-in creds (or DEMO_EMAIL / DEMO_PASSWORD)
  --profile <dir>       Persistent Chrome profile dir (keeps cookies & auth across runs)

Practice ZIPs available:
  runs/demo-zips/G2_practice.zip          (4 inv, ~20s — PO amendment + objection; best 1st demo)
  runs/demo-zips/S1_scanned_practice.zip  (5 inv, ~25s — raster scanned Udyam PDF via Vision OCR)
  runs/rehearsal-zips/S31N.zip            (normal judge-style rehearsal case)
  runs/rehearsal-zips/S31H.zip            (hard judge-style rehearsal case)
`);
}

// ---------------- Terminal Teleprompter & Pacing ----------------
const C = {
  reset: "\x1b[0m",
  bold: "\x1b[1m",
  dim: "\x1b[2m",
  cyan: "\x1b[36m",
  green: "\x1b[32m",
  yellow: "\x1b[33m",
  magenta: "\x1b[35m",
  red: "\x1b[31m",
};

const t0 = Date.now();
function clock() {
  const s = Math.floor((Date.now() - t0) / 1000);
  const mm = String(Math.floor(s / 60)).padStart(2, "0");
  const ss = String(s % 60).padStart(2, "0");
  return `${mm}:${ss}`;
}

function logBanner(title, sayLines = []) {
  console.log(`\n${C.cyan}${C.bold}━━━ [${clock()} / 06:00] ${title} ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${C.reset}`);
  for (const ln of sayLines) {
    console.log(`  ${C.green}▸ SAY:${C.reset} ${ln}`);
  }
}

function logInfo(msg) {
  console.log(`  ${C.dim}[${clock()}] ${msg}${C.reset}`);
}

function logWarn(msg) {
  console.log(`  ${C.yellow}⚠ ${msg}${C.reset}`);
}

const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
async function askLine(prompt, signal) {
  try {
    const ans = await rl.question(prompt, signal ? { signal } : undefined);
    return ans.trim();
  } catch {
    return "";
  }
}

async function pauseBeat(opts, label, autoSeconds = 6, extraHint = "") {
  if (opts.auto) {
    const ms = Math.round(autoSeconds * 1000 * opts.speed);
    logInfo(`Auto-advancing "${label}" in ${(ms / 1000).toFixed(1)}s… (Ctrl+C to stop)`);
    await new Promise((r) => setTimeout(r, ms));
    return "next";
  }
  const suffix = extraHint ? ` | ${extraHint}` : "";
  const ans = (await askLine(`  ${C.bold}[Enter]${C.reset} ${label}${suffix} | ${C.dim}[s] skip | [q] finish${C.reset} › `)).toLowerCase();
  if (ans === "q") return "quit";
  if (ans === "s") return "skip";
  return ans || "next";
}

// ---------------- Browser Spotlight Overlay ----------------
async function ensureSpotlightStyle(page) {
  await page.evaluate(() => {
    if (document.getElementById("cd-demo-style")) return;
    const st = document.createElement("style");
    st.id = "cd-demo-style";
    st.textContent = `
      .cd-demo-ring {
        outline: 3px solid #2c5fd6 !important;
        outline-offset: 4px !important;
        box-shadow: 0 0 0 8px rgba(44, 95, 214, 0.22) !important;
        border-radius: 12px !important;
        transition: outline 0.2s ease, box-shadow 0.2s ease !important;
        position: relative;
        z-index: 40;
      }
      #cd-demo-pill {
        position: fixed;
        left: 50%;
        bottom: 18px;
        transform: translateX(-50%);
        z-index: 99999;
        background: rgba(15, 29, 44, 0.94);
        color: #f8fafc;
        border: 1px solid rgba(255,255,255,0.16);
        border-radius: 999px;
        padding: 9px 18px;
        font: 600 13.5px/1.35 system-ui, -apple-system, sans-serif;
        box-shadow: 0 12px 30px rgba(0,0,0,0.28);
        pointer-events: none;
        max-width: min(760px, 92vw);
        text-align: center;
        letter-spacing: 0.01em;
      }
      #cd-demo-pill b { color: #93c5fd; margin-right: 6px; }
    `;
    document.head.appendChild(st);
  }).catch(() => {});
}

async function clearSpotlight(page) {
  await page.evaluate(() => {
    document.querySelectorAll(".cd-demo-ring").forEach((el) => el.classList.remove("cd-demo-ring"));
    document.getElementById("cd-demo-pill")?.remove();
  }).catch(() => {});
}

async function spotlight(page, locatorOrSel, tag, caption, opts) {
  await ensureSpotlightStyle(page);
  await clearSpotlight(page);
  if (locatorOrSel) {
    const loc = typeof locatorOrSel === "string" ? page.locator(locatorOrSel).first() : locatorOrSel.first();
    try {
      await loc.waitFor({ state: "visible", timeout: 4000 });
      await loc.scrollIntoViewIfNeeded();
      await loc.evaluate((el) => el.classList.add("cd-demo-ring"));
    } catch {
      // element optional on some cases; still show HUD caption if enabled
    }
  }
  if (opts.hud && caption) {
    await page.evaluate(
      ([t, c]) => {
        const pill = document.createElement("div");
        pill.id = "cd-demo-pill";
        const b = document.createElement("b");
        b.textContent = t;
        pill.appendChild(b);
        pill.appendChild(document.createTextNode(c));
        document.body.appendChild(pill);
      },
      [tag, caption],
    ).catch(() => {});
  }
}

async function closeAnyModalOrPopover(page) {
  await page.keyboard.press("Escape").catch(() => {});
  await page.waitForTimeout(200);
}

// ---------------- Auth Handling (AWS Basic Auth + Neon Sign-In) ----------------
async function handleNeonLoginIfNeeded(page, opts) {
  await page.waitForTimeout(600);
  if (!page.url().includes("/login")) return;
  logWarn("Sign-in screen detected (Neon Postgres auth is active).");
  if (opts.email && opts.password) {
    logInfo(`Signing in as ${opts.email}…`);
    await page.fill('input[type="email"]', opts.email);
    await page.fill('input[type="password"]', opts.password);
    await page.click('button[type="submit"]');
    await page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 15000 });
    logInfo("Signed in cleanly.");
  } else {
    console.log(`  ${C.yellow}Sign in inside the Chrome window now (your session stays saved in the demo profile).${C.reset}`);
    await page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 300000 });
    logInfo("Signed in — continuing demo!");
  }
}

// ---------------- Review Flow (Core 20+20+15 Marks) ----------------
function resolveZipPath(raw) {
  if (!raw) return "";
  const cleaned = raw.replace(/^['"]|['"]$/g, "").trim();
  const abs = path.isAbsolute(cleaned) ? cleaned : path.resolve(REPO_ROOT, cleaned);
  return fs.existsSync(abs) ? abs : "";
}

async function runOneReview(page, opts, zipArg, label = "Primary") {
  await page.goto(`${opts.url}/review`, { waitUntil: "domcontentloaded" });
  await handleNeonLoginIfNeeded(page, opts);
  await page.waitForSelector("main.page", { timeout: 15000 });

  // If a previous review is open on /review, click "Choose another case" so we land on the ZIP picker
  const chooseAnother = page.locator('button:has-text("Choose another case")');
  if (await chooseAnother.isVisible().catch(() => false)) {
    await chooseAnother.click();
    await page.waitForTimeout(300);
  }

  // Beat 1: Upload / Swap ZIP
  logBanner(`BEAT 1 · ${label} Case — Upload ZIP & Kick Off`, [
    "\"Under IT Act 2025 s.37(2)(g) and MSMED s.15/16, one late MSME bill loses your tax deduction and compounds at 3x RBI bank rate.\"",
    "\"ERPs miss legal deadlines because they live in Udyam PDFs, signed POs, and objection emails — watch TrueForge + our MCP harness solve it live.\"",
  ]);

  await spotlight(
    page,
    '[data-tour="review-dropzone"]',
    "Step 1 · Case Input",
    "Drop any unseen case ZIP here (case.yaml, CSVs, PDFs/scans, emails) — zero code changes.",
    opts,
  );

  let zipPath = resolveZipPath(zipArg);
  if (!zipPath) {
    console.log(`  ${C.magenta}${C.bold}WAITING FOR ZIP (${label}):${C.reset}`);
    console.log(`    • Drag & drop the Judges' ZIP onto Chrome, OR paste a ZIP path below and press Enter.`);
    console.log(`    • ${C.dim}Practice recommendation (20s, PO amendment + objection):${C.reset} runs/demo-zips/G2_practice.zip`);
    console.log(`    • ${C.dim}Vision OCR scanned Udyam demo:${C.reset}                           runs/demo-zips/S1_scanned_practice.zip`);
    console.log(`    • ${C.dim}Judge rehearsal pair:${C.reset}                                    runs/rehearsal-zips/S31N.zip  |  S31H.zip`);

    // Race: either user drops ZIP directly in Chrome (UI transitions out of dropzone) OR enters a path in terminal!
    let resolvedViaChrome = false;
    const ac = new AbortController();
    const waitChrome = page
      .waitForSelector('[data-tour="review-start-btn"]', { state: "visible", timeout: 600000 })
      .then(() => {
        resolvedViaChrome = true;
        ac.abort();
      })
      .catch(() => {});

    const waitTerminal = (async () => {
      while (!resolvedViaChrome) {
        const entered = await askLine(
          `  ${C.bold}Drop ZIP in Chrome or paste path (Enter = G2_practice.zip)${C.reset} › `,
          ac.signal,
        );
        if (resolvedViaChrome) return;
        const candidate = entered || "runs/demo-zips/G2_practice.zip";
        const found = resolveZipPath(candidate);
        if (!found) {
          logWarn(`File not found: ${candidate} — try again or drop in Chrome.`);
          continue;
        }
        zipPath = found;
        return;
      }
    })();

    await Promise.race([waitChrome, waitTerminal]);
    ac.abort();
  }

  if (zipPath) {
    logInfo(`Uploading ZIP: ${path.relative(REPO_ROOT, zipPath)}`);
    const input = page.locator('input[type="file"][accept=".zip"]');
    await input.setInputFiles(zipPath);
  }

  // Wait for preparation steps to finish and Ready screen to appear
  await page.waitForSelector('[data-tour="review-start-btn"]', { state: "visible", timeout: 60000 });
  await clearSpotlight(page);

  // Select configured agent (default: Finance Router msme-review-routed)
  const agentSelect = page.locator('[data-tour="review-agent-pick"] select');
  await agentSelect.selectOption(opts.agent).catch(() => {});

  await spotlight(
    page,
    '[data-tour="review-agent-pick"]',
    "TrueForge + Finance Router",
    "Routes easy suppliers to fast models; auto-escalates SA 320 Tax-At-Risk ≥ ₹25k & ±3d statutory boundaries.",
    opts,
  );
  // Open the ? HelpTip next to AI Routing Mode so judges see the plain-English routing explanation!
  const routerHelp = page.locator('[data-tour="review-agent-pick"] .helptip-btn').first();
  if (await routerHelp.isVisible().catch(() => false)) {
    await routerHelp.click();
  }

  const b1 = await pauseBeat(opts, "Start review in TrueForge", 4);
  await closeAnyModalOrPopover(page);
  if (b1 === "quit") return "quit";

  // Click Start review!
  await clearSpotlight(page);
  await page.locator('[data-tour="review-start-btn"]').click();
  await page.waitForSelector('[data-tour="review-live-run"]', { state: "visible", timeout: 20000 });

  // Beat 2: Watch TrueForge live orchestration (MCP tools + parallel subagents)
  logBanner("BEAT 2 · TrueForge Live Run (MCP + Parallel Subagents)", [
    "\"It's NOT about a frontier model — it's about TrueForge orchestrating our MCP harness (Bearer auth, deferred tools).\"",
    "\"Deterministic rules settle clean suppliers at ₹0; TrueForge spawns one isolated subagent per unclear supplier in parallel.\"",
  ]);

  await spotlight(
    page,
    ".stepper",
    "5-Stage Enforced MCP Pipeline",
    "Graph ingest → Rules first pass → Parallel TrueForge subagents → Deterministic compute → Human approval.",
    opts,
  );

  // Give user a few seconds to watch tiles fill, then open TrueForge Session drawer so judges see native TrueForge!
  await page.waitForTimeout(3500);
  const tfBtn = page.locator('button:has-text("TrueForge session")');
  if (await tfBtn.isVisible().catch(() => false)) {
    logInfo("Opening TrueForge Session Drawer on the right so judges see live subagents & MCP calls…");
    await tfBtn.click();
  }

  // Beat 3: STRICT Human-in-the-Loop Approval Gate (NEVER auto-click Approve!)
  logBanner("BEAT 3 · Human-in-the-Loop Approval Gate (TrueForge)", [
    "\"The rules engine verified every citation and locked the findings with a SHA-256 hash.\"",
    "\"TrueForge now pauses BOTH consequential actions — release_payment_batch & file_return — until a human approves live.\"",
  ]);
  console.log(`  ${C.yellow}${C.bold}>>> ACTION FOR PRESENTER: When '2 tools need your input' appears in the TrueForge drawer, click 'Approve once' on BOTH actions LIVE! <<<${C.reset}`);

  // Wait until either "Open TrueForge to approve →" appears (ensure drawer is open) and then "Open full results →" appears!
  const approvePromptBtn = page.locator('button:has-text("Open TrueForge to approve")');
  const openResultsLink = page.locator('a:has-text("Open full results")');

  const deadline = Date.now() + 10 * 60 * 1000;
  let notifiedApprove = false;
  while (Date.now() < deadline) {
    if (await openResultsLink.isVisible().catch(() => false)) break;
    if (!notifiedApprove && (await approvePromptBtn.isVisible().catch(() => false))) {
      notifiedApprove = true;
      logWarn("TrueForge is WAITING FOR YOUR APPROVAL! Ensure drawer is open and click 'Approve once' on both tools.");
      // Ensure drawer is open
      const drawerOpen = await page.locator(".drawer.open").isVisible().catch(() => false);
      if (!drawerOpen) await approvePromptBtn.click().catch(() => {});
    }
    await page.waitForTimeout(1000);
  }

  // Close drawer cleanly and jump into Results!
  const closeDrawer = page.locator('.drawer.open button:has-text("Close"), .drawer.open button[aria-label*="Close"]').first();
  if (await closeDrawer.isVisible().catch(() => false)) {
    await closeDrawer.click().catch(() => {});
  } else {
    await closeAnyModalOrPopover(page);
  }
  await clearSpotlight(page);

  await openResultsLink.waitFor({ state: "visible", timeout: 15000 });
  const b3 = await pauseBeat(opts, "Open full verified results", 3);
  if (b3 === "quit") return "quit";
  await openResultsLink.click();
  await page.waitForSelector('[data-tour="report-verdict"]', { state: "visible", timeout: 20000 });

  // Beat 4: Summary Verdict + Plain-English KPI Tooltip
  logBanner("BEAT 4 · Verified Results & Self-Explanatory KPIs", [
    "\"Here is the exact s.37(2)(g) disallowance, extra tax impact, non-deductible s.16 compound interest, and any safely held bills.\"",
    "\"Every metric has a plain-English '?' toggletip and an 'Explain these results' spotlight tour so anyone on the finance team understands it.\"",
  ]);

  await spotlight(
    page,
    '[data-tour="report-kpis"]',
    "4 Key Tax-Audit Numbers",
    "Computed 100% by deterministic Python code (cross-checked by an independent zero-shared-code oracle).",
    opts,
  );
  // Click the '?' HelpTip on Disallowed KPI so judges see the Radix tooltip live
  const disTip = page.locator('[data-tour="report-kpis"] .helptip-btn').first();
  if (await disTip.isVisible().catch(() => false)) {
    await disTip.click();
  }

  const b4 = await pauseBeat(opts, "Show uploaded source document & verbatim citation proof", 6);
  await closeAnyModalOrPopover(page);
  if (b4 === "quit") return "quit";

  // Beat 5: Source Verification Proof — open an actual uploaded PDF / email from a citation chip!
  if (b4 !== "skip") {
    logBanner("BEAT 5 · Live Document Verification & Verbatim Citations", [
      "\"Compare 'Books only' vs 'After reading documents' — only invoices backed by a verified PDF or email moved.\"",
      "\"Watch what happens when I click a citation chip: it opens the exact uploaded document & page with the verbatim quote.\"",
    ]);
    await spotlight(
      page,
      '[data-tour="report-before-after"]',
      "Books Only vs. After Reading Docs",
      "Every changed invoice links directly to the uploaded PDF page or email quote that proved it.",
      opts,
    );
    await page.waitForTimeout(1200);
    const firstCite = page.locator('[data-tour="report-before-after"] button.cite').first();
    if (await firstCite.isVisible().catch(() => false)) {
      await firstCite.click();
      await page.waitForSelector(".modal", { state: "visible", timeout: 5000 }).catch(() => {});
      logInfo("Opened source document modal with verbatim quote!");
    } else {
      logInfo("No changed-row citation chip on this case; will open a citation inside Suppliers next.");
    }
    const b5 = await pauseBeat(opts, "Close PDF viewer & show per-figure Lineage in Suppliers", 6);
    const closeModal = page.locator('.modal button:has-text("Close")').first();
    if (await closeModal.isVisible().catch(() => false)) await closeModal.click();
    else await closeAnyModalOrPopover(page);
    if (b5 === "quit") return "quit";
  }

  // Beat 6: Suppliers Tab — Per-Figure Lineage (Evidence -> Fact -> Rule -> Rupee)
  logBanner("BEAT 6 · Suppliers & Per-Figure Lineage (Zero LLM Math)", [
    "\"Each supplier lists every extracted fact (Udyam, signed PO, amendment, objection) with clickable page quotes.\"",
    "\"Clicking 'How?' traces any invoice step-by-step: Source Document → Extracted Fact → Statutory Rule → Exact Rupee.\"",
  ]);
  await page.locator('button[role="tab"]:has-text("Suppliers")').click();
  await page.waitForSelector(".facts", { state: "visible", timeout: 10000 }).catch(() => {});
  const howBtn = page.locator('button.link:has-text("How?")').first();
  if (await howBtn.isVisible().catch(() => false)) {
    await howBtn.click();
    await page.waitForSelector("#lineage-card", { state: "visible", timeout: 10000 }).catch(() => {});
    await spotlight(
      page,
      "#lineage-card",
      "Per-Figure Audit Lineage",
      "Source → Agent Fact → Deterministic Statutory Rule → Computed Rupee (trace_figure MCP tool).",
      opts,
    );
  }
  const b6 = await pauseBeat(opts, "Open Audit Pack (Findings Hash, MSME-1 V3 & Idempotency)", 6);
  if (b6 === "quit") return "quit";

  // Beat 7: Audit Pack — Findings Hash + TrueForge Session Link + MSME-1 V3 + Idempotency!
  logBanner("BEAT 7 · Audit Pack: Findings Hash, MSME-1 V3, Idempotency & TrueForge Link", [
    "\"Every approval is cryptographically bound to this SHA-256 Findings Hash — change ₹1 and approval invalidates.\"",
    "\"Notice the Actions Taken ledger: release_payment_batch and file_return are strictly idempotent (1 row each, cannot double-pay), and the TrueForge session link opens the exact live run.\"",
  ]);
  await page.locator('button[role="tab"]:has-text("Audit pack")').click();
  await page.waitForTimeout(450);

  // Highlight top metadata bar (Findings Hash + TrueForge session link) & open Findings Hash '?' popover
  const hashHelp = page.locator('.helptip-btn[aria-label*="Hash"], .helptip-btn[aria-label*="hash"]').first();
  await spotlight(
    page,
    "section.card.pad",
    "Audit Seal & TrueForge Link",
    "SHA-256 Findings Hash + direct TrueForge Session link — tamper-proof provenance for statutory audit.",
    opts,
  );
  if (await hashHelp.isVisible().catch(() => false)) {
    await hashHelp.click();
  }

  const b7a = await pauseBeat(opts, "Scroll to Form MSME-1 V3 & Idempotent Actions Ledger", 5);
  await closeAnyModalOrPopover(page);
  if (b7a === "quit") return "quit";

  // Scroll to Actions taken card (idempotency proof!)
  const actionsCard = page.locator('section.card:has-text("Actions taken")').first();
  if (await actionsCard.isVisible().catch(() => false)) {
    await spotlight(
      page,
      actionsCard,
      "Idempotent Action Ledger",
      "Each human-approved action is recorded exactly once against the findings hash — re-running cannot double-pay or double-file.",
      opts,
    );
  }
  const b7b = await pauseBeat(opts, "Open Agent Trail (TrueForge MCP + Finance Router Proof)", 5);
  if (b7b === "quit") return "quit";

  // Beat 8: Agent Trail — TrueForge Architecture + Finance-Aware Router + Guardrails!
  logBanner("BEAT 8 · Agent Trail: TrueForge Architecture, Finance Router & Guardrails", [
    "\"Here's why the harness + TrueForge wins: deterministic rules handle clean suppliers in milliseconds; TrueForge subagents only read unclear docs.\"",
    "\"Our Finance-Aware 4-Tier Router routes easy bills to cheap models and escalates high Tax-At-Risk / ±3d boundary bills automatically — and every rejected quote is logged under Guardrails.\"",
  ]);
  await page.locator('button[role="tab"]:has-text("Agent trail")').click();
  await page.waitForSelector(".arch", { state: "visible", timeout: 10000 }).catch(() => {});
  await spotlight(
    page,
    ".arch",
    "TrueForge + MCP Harness Split",
    "TrueForge owns sessions, parallel subagents, approvals & Vision OCR; our MCP harness owns graph, grounding & rules.",
    opts,
  );
  const b8a = await pauseBeat(opts, "Highlight Finance-Aware Router decisions & Guardrails", 5);
  if (b8a === "quit") return "quit";

  const routerCard = page.locator('section.card:has-text("Model calls")').first();
  if (await routerCard.isVisible().catch(() => false)) {
    await spotlight(
      page,
      routerCard,
      "Finance-Aware 4-Tier Router",
      "SA 320 Tax-At-Risk materiality + ±3d statutory boundary escalations across 3 providers — exact accuracy at pennies per case.",
      opts,
    );
  }
  return await pauseBeat(opts, "Continue to next section", 5);
}

// ---------------- All-Year Client Ops Finale (75 seconds) ----------------
async function runClientFinale(page, opts) {
  logBanner("BEAT 9 · All-Year Prevention (Clients, 12-Month Tracker, Vision OCR & Neon Alerts)", [
    "\"Year-end review tells you what went wrong on 31 March. Now here's how a CA firm prevents it all year — using the exact same rules engine.\"",
    "\"12-month Apr–Mar compliance strip, Form MSME-1 H1/H2 readiness, Vision OCR bill scanning, 1-click Mark Paid, and live Neon Postgres alerts.\"",
  ]);

  await clearSpotlight(page);
  await page.goto(`${opts.url}/clients`, { waitUntil: "domcontentloaded" });
  await handleNeonLoginIfNeeded(page, opts);
  await page.waitForSelector("main.page", { timeout: 15000 });

  // Open target client (--client or zenith-auto or first listed client)
  if (opts.client) {
    await page.goto(`${opts.url}/clients/view?id=${encodeURIComponent(opts.client)}`, { waitUntil: "domcontentloaded" });
  } else {
    const zenith = page.locator('a:has-text("Open")').first();
    const zenithRow = page.locator('tr:has-text("Zenith Auto") a:has-text("Open")').first();
    if (await zenithRow.isVisible().catch(() => false)) {
      await zenithRow.click();
    } else if (await zenith.isVisible().catch(() => false)) {
      await zenith.click();
    }
  }

  await page.waitForSelector('[data-tour="client-monthly"]', { state: "visible", timeout: 15000 }).catch(() => {});

  // 1. Highlight 12-month FY tracker + Form MSME-1 H1/H2
  await spotlight(
    page,
    '[data-tour="client-monthly"]',
    "12-Month FY Tracker & MSME-1",
    "Click any month (Apr–Mar) to filter bills; live Form MSME-1 H1 (31 Oct) & H2 (30 Apr) readiness.",
    opts,
  );
  const c1 = await pauseBeat(opts, "Open Global Alerts Bell Drawer (Neon Postgres escalations)", 5);
  if (c1 === "quit") return "quit";

  // 2. Open global Notification Bell drawer
  await clearSpotlight(page);
  const bell = page.locator('[data-tour="notif-bell"]');
  if (await bell.isVisible().catch(() => false)) {
    await bell.click();
    await page.waitForTimeout(500);
    await spotlight(
      page,
      ".drawer.open",
      "Automated Escalation Alerts",
      "Neon Postgres cd_notifications: Overdue (+ daily s.16 interest), T-3d warnings, Missing Udyam, + Resend/Slack webhooks.",
      opts,
    );
  }
  const c2 = await pauseBeat(opts, "Close Alerts & flash Vision OCR 'Add / Scan Invoice' + Mark Paid", 5);
  await closeAnyModalOrPopover(page);
  if (c2 === "quit") return "quit";

  // 3. Flash Add / Scan Invoice modal (Vision OCR)
  const addBtn = page.locator('button:has-text("Add / Scan Invoice")').first();
  if (await addBtn.isVisible().catch(() => false)) {
    await addBtn.click();
    await page.waitForSelector(".modal", { state: "visible", timeout: 5000 }).catch(() => {});
    await spotlight(
      page,
      ".modal",
      "TrueForge Vision OCR Bill Scan",
      "Drop a bill photo or scanned PDF — msme-ocr (Gemini 3.5 Flash) pre-fills supplier, GSTIN, Udyam & taxable amount for review.",
      opts,
    );
    const c3 = await pauseBeat(opts, "Close modal & highlight 1-Click Mark Paid", 4);
    await closeAnyModalOrPopover(page);
    if (c3 === "quit") return "quit";
  }

  // 4. Highlight 1-Click Mark Paid (read-only highlight unless presenter presses 'm' to click it!)
  const markPaidBtn = page.locator('button:has-text("Mark Paid")').first();
  if (await markPaidBtn.isVisible().catch(() => false)) {
    await spotlight(
      page,
      markPaidBtn,
      "1-Click Mark Paid",
      "Logs NEFT/UTR straight to live/ledger.csv, stops s.16 interest immediately, and auto-resolves the overdue alert.",
      opts,
    );
    const c4 = await pauseBeat(opts, "Finish demo", 4, "[m] open Mark Paid box");
    if (c4 === "m") {
      await markPaidBtn.click();
      await pauseBeat(opts, "Finish demo", 4);
    }
  }
  await clearSpotlight(page);
  return "done";
}

// ---------------- Main ----------------
async function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (opts.help) {
    printHelp();
    rl.close();
    return;
  }

  console.log(`\n${C.bold}${C.cyan}MSME Close Desk — Live Stage Demo Runner${C.reset}`);
  console.log(`  Target URL : ${opts.url}`);
  console.log(`  Mode       : ${opts.mode} | Pacing: ${opts.auto ? `auto (${opts.speed}x)` : "presenter-paced (Enter per beat)"}`);
  console.log(`  Agent      : ${opts.agent}`);
  if (opts.zip) console.log(`  ZIP 1      : ${opts.zip}`);
  if (opts.zip2) console.log(`  ZIP 2      : ${opts.zip2}`);

  const contextOpts = {
    viewport: { width: 1440, height: 900 },
    acceptDownloads: true,
  };
  if (opts.basicAuth && opts.basicAuth.includes(":")) {
    const idx = opts.basicAuth.indexOf(":");
    contextOpts.httpCredentials = {
      username: opts.basicAuth.slice(0, idx),
      password: opts.basicAuth.slice(idx + 1),
    };
  }

  fs.mkdirSync(opts.profile, { recursive: true });
  let context;
  try {
    context = await chromium.launchPersistentContext(opts.profile, {
      channel: "chrome",
      headless: opts.headless,
      args: ["--disable-blink-features=AutomationControlled"],
      ...contextOpts,
    });
  } catch (e) {
    logWarn(`Could not launch installed Google Chrome (${e.message}); trying default Chromium…`);
    context = await chromium.launchPersistentContext(opts.profile, {
      headless: opts.headless,
      ...contextOpts,
    });
  }

  const page = context.pages()[0] || (await context.newPage());
  page.setDefaultTimeout(20000);

  try {
    if (opts.mode === "client-only") {
      await runClientFinale(page, opts);
    } else {
      const r1 = await runOneReview(page, opts, opts.zip, "Normal");
      if (r1 !== "quit" && opts.zip2) {
        logBanner("SECOND JUDGE CASE (HARD ZIP)", [
          "\"Now let's run the second (Hard) case on the exact same pipeline.\"",
        ]);
        await runOneReview(page, opts, opts.zip2, "Hard");
      }
      if (r1 !== "quit" && opts.mode === "full") {
        await runClientFinale(page, opts);
      }
    }

    logBanner("DEMO COMPLETE", [
      "\"Recap: 54/54 final release exact, 8/8 routed live exact, 799 automated tests, 0 unsafe answers — every rupee traced to its source.\"",
      "\"Happy to take your questions!\"",
    ]);
    await clearSpotlight(page);
    if (!opts.auto) {
      await askLine(`  ${C.dim}Browser stays open for Judge Q&A. Press [Enter] whenever you want to close Chrome…${C.reset} `);
    }
  } finally {
    await context.close().catch(() => {});
    rl.close();
  }
}

main().catch((err) => {
  console.error(`\n${C.red}Demo runner error:${C.reset}`, err);
  rl.close();
  process.exit(1);
});
