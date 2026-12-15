# Client workspaces: MSME payments all year, not only at year end

> **Status:** built 14–15 Dec 2026. Code: [`harness/workspace/`](../harness/workspace/) (`ops.py`, `mailer.py`, `api.py`,
> `tally.py`, `intake.py`) and the domain's part, [`domains/msme_43bh/workspace.py`](../domains/msme_43bh/workspace.py).
> Pages: *Clients* + global *Alerts* bell in the web app. Tests: [`tests/test_workspace.py`](../tests/test_workspace.py),
> [`tests/test_ops_and_notifications.py`](../tests/test_ops_and_notifications.py), [`tests/test_auth.py`](../tests/test_auth.py).
> Who uses it and when: [PRODUCT.md](PRODUCT.md).

## 1. What it does

The year-end review takes one ZIP and answers once. A client workspace keeps **one file per client that grows all
year**, supports **day-to-day & monthly invoice updates**, and checks compliance every day:

| Way in | How | What it adds |
|---|---|---|
| **Add / Scan Invoice (Vision OCR)** | Click **Add / Scan Invoice** on the client page and drop a PDF or photo (`.png`/`.jpg`/`.webp`), or enter manually | Transcribed via TrueForge Vision OCR (`msme-ocr`) to pre-fill supplier, GSTIN, Udyam, invoice number, date, and taxable amount for human confirmation; updates `live/` tables immediately |
| **1-Click Mark Paid** | Click **Mark Paid** on any Overdue, Due Soon, or Upcoming bill (with date, amount, and optional UTR) | Writes a `PAYMENT` row directly into `live/ledger.csv`, re-runs the daily check, stops s.16 interest, and auto-resolves the bill's alert |
| **Email** | The client's accounts team forwards invoices, purchase orders, Udyam certificates and supplier emails to their own address, e.g. `closedesk+zenith-auto@example.com` | PDFs, scanned images, the emails themselves as evidence (with original sender & date), CSV and Tally exports |
| **Tally** (read only) | The harness asks the client's TallyPrime for its suppliers and vouchers over Tally's XML interface | Suppliers (with MSME details), purchase invoices, payments, debit notes, receipt dates |
| **Upload** | Drag monthly CSVs, PDFs, scanned photos, `.eml` files, or Tally XML onto the client's page | The same as email, without the sender check |

Every client page also includes a **12-Month Financial Year Tracker (`Apr`–`Mar`)** with clickable month filtering,
**Form MSME-1 V3 H1 (`31 Oct`) / H2 (`30 Apr`)** readiness badges, 1-click **Copy vendor request** emails for missing
documents, and an interactive **Guide me** spotlight walkthrough (`driver.js`) with `?` plain-English tooltips.

Then, every day (and after every update), with **no model call**: the same first pass and rules engine as the year-end
review runs as of today, syncing an **automated escalation ladder** to the global **Alerts** bell drawer (persisted in
**Neon Postgres `cd_notifications`** when `DATABASE_URL` is set, or local `<workspace>/notifications.json` otherwise):

- **Overdue (`T+1d`)**: unpaid past the legal date, with live s.16 interest & daily accrual, and what it costs if still unpaid on 31 March;
- **Urgent (`T-3d`) & Upcoming (`T-10d`)**: falling due before the statutory limit, with the plain-English reason for the date;
- **Waiting for a document (`missing_doc`)**: invoices whose deadline can't be worked out (no Udyam certificate, conflicting terms, no receipt date), with 1-click vendor request email copy;
- **Monthly books freshness (`stale_books`) & Form MSME-1 windows (`msme1_window`)**: reminds the team if >15 days pass with no update or when the Oct/Apr half-yearly MCA filing window opens;
- **Emails to read**: a supplier email that looks like an objection or a change of terms (dates shown are the earliest possible; the year-end review settles them).

At year end, **Review FY …** freezes a copy of the file for that tax year and loads it into the normal review: the agent
investigates in a TrueForge session and a person approves the payment batch and the MSME-1 filing, as before.

### One company or many

**Many.** Each company is a separate client with its own file, settings, deliveries, alerts and year-end
snapshots: **Clients → Add a client** (name, GSTIN, who may send documents, who gets the alerts). It fits two users:

- **a CA firm**, the main target: one site, one client per company it audits;
- **a company's own finance team**: one client, itself.

What is shared vs. isolated today:
- **Per-firm sign-in & ownership (Neon Postgres via `DATABASE_URL`):** when `DATABASE_URL` is configured, each CA firm signs up and logs in (`harness/auth.py`, tables `cd_users`, `cd_sessions`, `cd_owners`); uploaded cases, clients, notifications (`cd_notifications`), and year-end snapshots are scoped to that firm, while prepared demo cases remain shared. When `DATABASE_URL` is omitted, the app runs in local no-login mode.
- **One inbound email address:** each email goes to the client that lists its sender (or by `+client-id` tag). A sender listed by two clients can't be placed and is set aside, not guessed.
- **The TrueForge review runs one year-end review at a time.** The year-round checks and day-to-day updates run for every client.

## 2. Try it locally

```bash
make mcp                      # terminal 1: harness and app API (:8765)
make web                      # terminal 2: the app (:3000)
make demo-client              # a demo client dated around today, its Tally books and three emails
make fake-tally               # terminal 3: a stand-in TallyPrime on :9000 serving those books
```

Open <http://localhost:3000/clients>, then on *Zenith Auto Components*:

1. **Read Tally now**: six suppliers, eight purchases and a payment arrive. Several invoices are on hold: no Udyam
   certificates yet.
2. Drop `examples/client-demo/email/01-certificates-and-po.eml` on the page: the certificates and the signed PO (45
   days) arrive, the holds clear, and the deadlines appear.
3. Drop `02-quality-rejection.eml`: Sharma Engineering's date becomes provisional, with an email to read.
4. On Bharat Freight Lines (no MSME details): **They are not an MSME**, with a reason. It leaves the list and stays
   that way after the next Tally sync.
5. **Send this week's summary**, then open it from the list below the button.

`make demo-client FILL=1` instead takes everything in as if it had arrived by email, including
`03-unknown-sender.eml`, which is **held** because its sender is not on the client's list: **Accept and take it in**
releases it. (A file you upload yourself is trusted, so an uploaded `.eml` is never held.)

## 3. Setting it up for real clients

All settings are environment variables (in `.env`, never committed):

| What | Variables | Notes |
|---|---|---|
| The intake mailbox | `INTAKE_ADDRESS` (e.g. `closedesk@yourfirm.in`), `IMAP_HOST`, `IMAP_USER`, `IMAP_PASSWORD`, optional `IMAP_FOLDER`, `IMAP_PORT` | One mailbox for every client; each client's address is the mailbox with `+client-id`. Gmail, Google Workspace, Microsoft 365 and Zoho deliver plus-addressed mail to the base mailbox. Use an app password, not the account password |
| Receiving email with no mailbox (CloudMailin, SendGrid Inbound Parse, Mailgun routes) | `INTAKE_WEBHOOK_TOKEN` (a long random secret); `INTAKE_ADDRESS` = the service's address | Point the service at `https://<app>/api/intake/email/<INTAKE_WEBHOOK_TOKEN>`, posting the **raw** message (CloudMailin: POST format *Raw*). Each email goes to the client whose allowed senders include its sender (or by the `+client` tag when the service keeps it); unknown senders are logged, not bounced |
| Sign-in & synced alerts | `DATABASE_URL` (Neon Postgres URL) | Enables per-firm sign-in, client/review ownership (`cd_users`, `cd_sessions`, `cd_owners`), and cross-client operational notifications (`cd_notifications`); falls back cleanly to local mode when unset |
| Sending alerts (Email) | `RESEND_API_KEY` (+ optional `RESEND_FROM`) **or** `SMTP_HOST`, `SMTP_PORT` (587), `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_SECURITY` (`starttls`, `ssl` or `none`) | Uses Resend API if `RESEND_API_KEY` is set, else SMTP; without either, emails are kept in the client's outbox and shown in the app |
| Sending alerts (Chat webhook) | Per-client `alerts.webhook_url` in Settings | Optional public `https://` incoming webhook (Slack / Teams / WhatsApp gateway) with strict SSRF validation blocking private, loopback, and cloud metadata addresses |
| Sending from a test address | — | Mail to reserved test domains (`.example`, `.test`, `.invalid`, `.local`) is kept in the outbox and never given to the mail server, so the demo client never bounces |
| Links in emails | `APP_URL` (default `http://localhost:3000`) | Where the app is reachable by the client |
| Where files live | `HARNESS_WORKSPACES_DIR` (default `cases/workspaces`) | Must stay inside the cases folder for the year-end snapshot to load |

Then run the year-round loop next to the harness, as its own process, or inside the harness with
`WORKSPACE_LOOP_SECONDS=300` (what the AWS deployment does):

```bash
make watch                    # reads the mailbox, syncs Tally, checks each client, sends what is due
```

It runs a round every two minutes. Each round: take in new email; sync Tally for clients that have it on and are due
(every 6 hours by default); re-check a client when something came in, or the last check is from an earlier day or more
than an hour old; send alerts at the client's hour (9:00 IST by default) when something is new; send the weekly summary
on the client's day (Monday by default). `python -m harness.workspace.daemon --once` runs one round, e.g. from cron.

**Tally.** On the client's machine, TallyPrime must be open with the company loaded and set to act as a server (port
9000 by default, in TallyPrime's connectivity settings). The harness must be able to reach that port: on the
same office network, or through a tunnel. Then in the client's settings: turn on Tally, give the address and the company
name as Tally shows it. A client who can't allow a connection can export the Day Book and the ledger list as XML from
Tally and email or upload them; the same reader takes them in.

### On the live deployment (AWS)

The deployment ([deploy/aws/README.md](../deploy/aws/README.md)) is set up like this:

- **Email out: Gmail.** Sent from the team's Gmail account with an app password (`smtp.gmail.com`, port 587). It is
  free up to 500 messages a day.
- **Email in: CloudMailin.** It gives one address (`xxxx@cloudmailin.net`) and posts every email it receives to the
  harness's secret inbound link. Nobody's mailbox is read.

To connect CloudMailin (once):

1. In CloudMailin, create an inbound address. For *Where shall we send your email?* paste the inbound link from
   `deploy/aws/ACCESS.local.md` (`https://<app>/api/intake/email/<secret>`), choose POST format **Raw**, then Next.
2. CloudMailin shows the address it created. Put it in the server's settings as `INTAKE_ADDRESS` (the SSM parameter
   `/closedesk/env`) and run `bash deploy/aws/redeploy.sh`, so each client's page shows where to forward.
3. Add the people who forward documents to each client's *Who may send documents* (an address, or `@theirdomain`).
4. Forward an email with a PDF to the CloudMailin address. Within seconds it appears under *Everything that came in*
   on that client's page.

If an email doesn't appear, CloudMailin's dashboard shows the delivery and the harness's answer. `routed: false`
means no client lists the sender; a 403 means the link's secret is wrong.

## 4. How the pieces work

```
email (IMAP)  ─┐                                  ┌─▶ status.json  ─▶  the Clients page
upload (app)  ─┼─▶ intake ─▶ live/ case folder ─▶ daily check ─┤
Tally (XML)   ─┘   (inbox/ keeps the originals)   (first pass + rules,  └─▶ alert and weekly emails (SMTP or outbox)
                                                   no model)
                                      year end: reviews/<stamp>/case ─▶ the TrueForge review, as for any case
```

**The living case is an ordinary case folder** (`live/`: `case.yaml`, the three CSVs, `documents/`,
`correspondence/`), in mode `year_round` with `as_of` = today. So the year-end review, the evidence graph, the
validator and the rules need no changes; `config_after_modes` in `domain.yaml` lets a `year_round` case be checked
during the year, while a `year_end_review` still has to come after the year ends.

**Email intake** ([`intake.py`](../harness/workspace/intake.py)):
- A forwarded email keeps its **original** sender, recipient and date. They are read from the block the mail client
  writes ("Forwarded message", "Original Message", "Begin forwarded message") or from an attached email
  (`message/rfc822` or `.eml`). An objection's date decides the law, so the forwarding date is used only when the
  original can't be read, and then the ingest says so.
- The forwarder's short note above the attachments is a cover note, not evidence.
- PDFs and scanned images (`.png`/`.jpg`/`.jpeg`) are named by **what they contain** (a Udyam certificate, a purchase order, an amendment, an invoice), never by the sender's filename, so the evidence graph reads them as it reads any case. Image-only scans are transcribed via TrueForge Vision OCR (`msme-ocr`, SHA-256 cached); blank or illegible scans fail closed and are flagged for follow-up.
- CSVs are matched to a table by their columns, with the same aliases and normalisation as an uploaded case, and merged
  by key.
- **Only allowed senders** (an address or `@domain`, per client) are taken in. Anything else, or anything the
  receiving server marks as failing SPF or DMARC, is kept in `inbox/` and waits for a person to accept it.
- Every original is kept in `inbox/<ingest>/`. Each ingest is one line in `ingests.jsonl`: where it came from, what it
  added (documents, table rows added or updated), what needs a look.
- Duplicates are recognised by content (SHA-256), and mailbox email also by Message-ID: forwarding the same email
  twice adds nothing.

**Tally** ([`tally.py`](../harness/workspace/tally.py), [`config/tally.yaml`](../config/tally.yaml)):
- **Read only, enforced in code:** the client sends only `Export` requests, and refuses any other body before it
  leaves the machine. The stand-in server used by the tests and the demo also answers only `Export`.
- Suppliers: ledgers under *Sundry Creditors* and every party a purchase or payment names. Udyam number and enterprise
  type come from the ledger's MSME details.
- A purchase is an invoice at its **taxable value** (the lines that are not the party and not GST, cess or TDS), dated
  by the supplier's invoice date (`REFERENCEDATE`). Its bill name (`New Ref`) is the invoice number, which is what
  payments refer to.
- A payment settles bills by name (`Agst Ref`). Tally pays amounts with GST; the case tables hold taxable values, so
  each payment is recorded at the taxable share of the bill it pays.
- A debit note against a bill reduces that invoice.
- Receipt dates: Tally has no "goods received" date on a purchase. By default the purchase voucher date is used (right
  when bills are booked as goods arrive); the client can switch this off, and a goods-receipt CSV they send always
  replaces it.
- A supplier with no MSME details in Tally is "unknown" by default (held until a certificate arrives), or "not MSME"
  if the client chooses. A person can also mark one supplier not MSME in the app, with a reason; that decision is kept
  (`overrides.json`) and survives every later sync.

**The daily check** ([`check.py`](../harness/workspace/check.py), the domain's `watch()`):
- The first pass and the rules on the living case as of today: due dates, unpaid amounts, s.16 interest to date.
- From April to October it also checks last tax year (its invoices are still being paid and audited), as a year-end
  view as of today: those unpaid invoices are already not deductible for that year, and the alert says so.
- Dates for a supplier with an objection-like email are marked as the earliest; the model is not asked during the
  year.

**Emails out** ([`notify.py`](../harness/workspace/notify.py), [`mailer.py`](../harness/workspace/mailer.py)):
- An alert is sent once per invoice and due date (`alerts.jsonl`). If new evidence moves the date, that is a new alert.
  The weekly summary counts as telling, so the next day's alert does not repeat it.
- Recipients come only from the client's settings, never from a document or an incoming email.
- Every email is written to `outbox/` first, then sent if SMTP is configured.

## 5. Limits, stated plainly

- **Tally field names are from our reading of its XML format and have not been checked against a live TallyPrime.**
  Vouchers, bills and ledgers use Tally's standard tags; the MSME (Udyam) tags on a party ledger vary by release and are
  configurable in `config/tally.yaml`. Check them on the client's release before relying on Tally's MSME details; the
  Udyam certificate itself is the evidence either way.
- **A purchase order number** is read from the voucher's order details when Tally has it. Without it, the rules
  cannot apply a signed PO's terms and use 15 days, the earliest date: safe for alerts, but the year-end review should
  link the PO.
- Per-firm sign-in and ownership isolation exist when `DATABASE_URL` (Neon Postgres) is set (`harness/auth.py`); finer-grained per-user RBAC roles within a firm (e.g. separate preparer vs. approver roles) remain future production work.
- One inbound address for all clients, matched by sender: a sender that two clients both list is set aside, not
  placed.
- Printed scanned PDFs and `.png`/`.jpg`/`.jpeg` uploads/attachments are transcribed via TrueForge Vision OCR
  (`msme-ocr`, SHA-256 cached); blank, illegible, or handwritten scans fail closed and are reported for follow-up.
- One tax year per check (plus last year from April to October). A client's earlier years are reviewed through a
  snapshot.
- The daily check does not call a model: an objection email moves no date until the year-end review reads it.
