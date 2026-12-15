# The product: who it is for, when they use it, and how it ships

> Guide to who uses **MSME Close Desk**, how statutory compliance cycles map to product workflows, and how it
> deploys. Legal detail: [PROBLEM.md](PROBLEM.md) · Architecture: [ARCHITECTURE.md](ARCHITECTURE.md) ·
> Model routing: [ROUTING.md](ROUTING.md).

## 1. The objective in one paragraph

Indian law protects micro and small suppliers from late payment. A buyer must pay them within 15 days of accepting
the goods, or within the agreed term if it is in writing, never more than 45 days (MSMED Act s.15). If it pays late, it
owes the supplier compound interest at three times the bank rate (s.16), and that interest is never tax-deductible.
Since FY 2023-24 there is a second cost: an expense owed to such a supplier and not paid within the limit by the
year end is **not deductible** that year (s.43B(h) of the 1961 Act, s.37(2)(g) of the Income-tax Act 2025). The
deadline depends on facts the ledger often gets wrong: whether the supplier was really micro or small on that date,
the agreed term, the acceptance date, and objections that move it. **MSME Close Desk finds those facts in the
documents, computes every rupee with fixed rules, and has a person approve what gets paid and filed.**

It serves the buyer, not the supplier, but both gain: the buyer avoids the disallowance and the interest, and the
supplier gets paid on time. The product's purpose is that the right supplier is paid before the deadline, and that
whatever was missed is reported correctly.

## 2. Who uses it

| User | What they need | What we give them |
|---|---|---|
| **Accounts-payable and finance teams** of companies that buy from micro and small suppliers | Which invoices fall due soon under the law, not under the ERP's terms; easy daily/monthly updates & alerts | All-year *Clients* view (1-click Mark Paid, Vision OCR bill scan, 12-month FY tracker, automated Alerts bell + Email/Slack warnings) and approval-gated payment batches |
| **CA firms doing tax audits** | The s.37(2)(g) amount for the tax-audit report, with evidence for every line, across many clients | Multi-client Neon-backed workspaces + *Audit pack* (Clause 22 schedule with source chips, Form MSME-1 V3 4-bucket return, held items, findings hash, TrueForge session link) |
| **CFOs and financial controllers** | The exposure before the books close, and the interest accruing | *Results → Summary* (plain-English verdict, 4 explained KPIs with `?` tooltips & interactive spotlight tour, disallowed amount, tax effect, s.16 interest, suppliers on hold) |
| **Later: ERP, payables and invoice-discounting platforms** | A compliance check to embed | The same harness through its MCP tools (an integration, not built) |

**The strongest channel is likely the CA firm.** One firm audits many companies, it has to report this figure in
every tax audit, and it does the same evidence work by hand today. A company's own finance team is the daily user.

**Why now.** The tax rule (s.43B(h)) has applied only since FY 2023-24, and it is renumbered as s.37(2)(g) in the
Income-tax Act 2025. Firms are reporting it for the first few years, most of it by hand from ledgers that record the
ERP's credit terms rather than the legal deadline.

We have no verified market-size figures and do not quote any.

## 3. When each obligation falls due

The work is not only at the year end. Each obligation has its own cycle:

| Obligation | How often | When | What the product does for it |
|---|---|---|---|
| **Pay micro and small suppliers on time** (MSMED s.15) | Every payment run | 15 days from acceptance, or the agreed written term up to 45 days | The legal due date for every invoice; the payment batch, released only after approval |
| **s.16 interest** owed to the supplier on late payments | Accrues daily | From the due date until paid | Compound interest per invoice, shown separately because it is never deductible |
| **Form MSME-1** to the Registrar of Companies (companies with dues to such suppliers over 45 days) | Half-yearly | 31 Oct for April–September; 30 Apr for October–March | A draft MSME-1 from the same facts, approved in TrueForge before it goes to the mock filing |
| **Advance tax** | Quarterly | 15 Jun, 15 Sep, 15 Dec, 15 Mar | A running estimate of what would be disallowed if the year ended today, so the estimate of taxable income is not a surprise in March |
| **Tax-audit report** (Form 3CD clause 22; under the 2025 Act its successor form, to be confirmed against the notified form) | Annual | The tax-audit due date after the year end | The disallowance schedule, with every line linked to its source documents |
| **MSME disclosure in the financial statements** (MSMED s.22; Schedule III) | Annual | When the accounts are prepared | Principal and interest due to micro and small suppliers at the year end, from the same review |
| **GST input-credit reversal** when a supplier is unpaid after 180 days (CGST s.16(2)) | Continuous | 180 days from the invoice date | **Not built.** A natural add-on: it uses the same invoices and payments, but applies to all suppliers, not only micro and small ones |

A disallowance is decided by the position on 31 March: an invoice paid late but within the same year is deductible
that year; one still unpaid past its deadline on 31 March is not, until the year it is paid. That is why the year end
matters most for tax, and why the weekly and quarterly checks matter for paying on time.

## 4. How it is used: daily to yearly

| Mode | How often | Who | Status |
|---|---|---|---|
| **Client workspace & daily ops**: documents forwarded by email, read-only Tally sync, Vision OCR bill scanning, 1-click Mark Paid, 12-month Apr–Mar FY tracker, automated Alerts bell (Neon Postgres `cd_notifications` or local), and Resend/SMTP + Slack/WhatsApp alerts | Daily, monthly, weekly | Accounts payable, the CA firm | **Built (14–15 Dec)**: *Clients* pages, *Alerts* bell drawer, `make watch`. See [CLIENTS.md](CLIENTS.md) |
| **Due-date watch** before each payment run: what falls due this week, what is already late, which suppliers lack evidence | Weekly (or daily) | Accounts payable | **Built as a read-only agent**, `msme-due-watch`, with a TrueForge schedule `msme-weekly-watch` (Mondays 09:00 IST) registered **paused**, so it can never run during a live review. `uv run python -m agent.register --with-watch` (with `.env` loaded, as `make register` does) adds both |
| **Supplier onboarding check**: Udyam certificate, category, the agreed term in writing | When a supplier is added | Accounts payable, procurement | Partly built: the review checks certificates and terms; there is no separate onboarding screen |
| **Quarterly estimate** for advance tax | Quarterly | Finance, tax | Built: the client workspace's "not deductible if unpaid on 31 March" figure, every day |
| **Half-yearly MSME-1** | Twice a year | Company secretary, finance | Built: the draft return and its approval |
| **Year-end review and tax-audit pack** | Yearly | Finance, the tax auditor | **The judged workflow**: investigate, compute, verify, approve, release, audit pack |

## 5. Deployment

**Deployed on AWS** for about $9 a month: the web app as static files on S3, CloudFront in front (HTTPS,
team password, one address), and one `t4g.micro` server running TrueForge, the lightweight Finance-Aware Router
(`router`, internal only), and the harness (with the year-round check & alert loop inside the harness and an
inbound-email link). How it is set up and how to redeploy: [deploy/aws/README.md](../deploy/aws/README.md).
The rest of this section is the design and what production still needs.

**What runs today.** Four local services, each from `make` in `round2/`: TrueForge (:8790), the harness with the MCP
server and app API (:8765), the web app (:3000) and, optionally, our router (:8780). See
[RUN_IT_YOURSELF.md](RUN_IT_YOURSELF.md). Every model call goes through TrueForge to the TrueFoundry gateway.

**What is in the repo for a server.** `docker-compose.yml` with five services built from `deploy/*.Dockerfile`:
`trueforge`, `router` (Finance-Aware 4-Tier Router), `harness` (not published outside the compose network), `watch`
(year-round intake/Tally/alert loop), and `web`, plus a one-off `setup` service that registers the providers, MCP
server, and all four agents (`msme-review`, `msme-review-routed`, `msme-ocr`, `msme-due-watch`) with healthchecks and
`restart: unless-stopped`. A password-protected AWS deployment is documented in [deploy/aws/README.md](../deploy/aws/README.md).

**Ways to deploy it:**

| Option | Suits | Notes |
|---|---|---|
| Docker Compose on the company's own server or cloud account | A single company or a CA firm that keeps its data in house | The same compose file; documents never leave their infrastructure except the model calls to the gateway |
| The TrueFoundry platform | A managed setup | TrueForge, the harness and the web app as services; models through the same gateway |

**What production needs that the demo does not have:**

- **Fine-grained RBAC inside a firm:** per-firm sign-in, session cookies, and client/review ownership isolation are built with Neon Postgres (`DATABASE_URL`, `harness/auth.py`), and one workspace per client exists ([CLIENTS.md](CLIENTS.md)); production still needs intra-firm maker-checker roles (e.g. who may upload vs. approve a payment release).
- **More connectors:** Tally (read only) and email intake are built ([CLIENTS.md](CLIENTS.md)); the Tally mapping still
  needs checking against a live TallyPrime. SAP, Zoho Books and others are not built.
- **Udyam verification:** check each certificate against the government registry, not only the document supplied.
- **Handwritten / low-quality scans:** Printed scanned PDFs and `.png`/`.jpg`/`.jpeg` scans are transcribed through
  TrueForge's native Vision OCR agent (`msme-ocr`, SHA-256 cached); blank, handwritten, or illegible scans fail closed
  (`MISSING_CERTIFICATE`) for safe human review.
- **Real payment and filing:** the payment batch, the tax-audit schedule and MSME-1 go to a mock ledger
  (`runs/*/actions.jsonl`) today; production needs the bank's payment files and the MCA filing.
- **Data protection:** the documents contain personal data of supplier owners, so storage, retention and access must
  meet the Digital Personal Data Protection Act.
- **A CA's review of the legal reading.** The rules are our reading of the law and are written down in
  [PROBLEM.md](PROBLEM.md); they have not been signed off by a chartered accountant.

## 6. Model cost at this scale

On DeepSeek V4.1 Flash through the gateway, a normal case costs about $0.004 and the 600-invoice hard case $0.075–$0.10
([RUNS.md](RUNS.md)). The deterministic first pass settles most suppliers with no model call, so cost grows with the
number of suppliers that need investigation, not with the number of invoices. Our Finance-Aware 4-Tier Router
(`msme-review-routed`) uses Tax-At-Risk SA 320 materiality, ±3-day statutory deadline proximity, vision modality, and
closed-loop MCP refusals to run the 1,495-invoice `base` case **34% faster and 21% cheaper ($0.039)** than fixed
DeepSeek while escalating risky/boundary suppliers automatically; see [ROUTING.md](ROUTING.md).
