# PS2: Trade-finance discrepancy investigation agent

> **Status:** alternative and fallback to PS1 (MSME). Written in the same structure so the two can be compared directly.
> **Working title:** TradeGraph (to be confirmed)
> **Domain:** trade finance at banks (documentary credits); also exporters and freight forwarders
> **One line:** When an exporter presents shipping documents under a letter of credit, the agent **works out which terms actually apply** (original credit plus accepted amendments) and **which document versions were actually presented**. It checks them against those terms, investigates every apparent discrepancy before calling it one, and drafts the bank's decision (honour, seek a waiver, or refuse) for a human checker to approve within the 5-banking-day deadline.
> **Principle:** simple, objective rules, complex evidence. The complexity sits where TrueForge is strong (finding the right version of the right document in a noisy archive), not in interpreting soft banking practice.

## 0. What we build, and what we prove

**Checking documents is a workflow; investigating discrepancies needs an agent.** A conventional checker compares five documents against static LC terms. Real files are messier. The credit has been amended, some amendments were accepted and some rejected, the archive holds superseded invoice versions, and the decisive fact is often in a SWIFT message or an email, not in the document being checked.

**The demo moment.** The agent concludes, then corrects itself when it finds new evidence.

- **Shipment looks late.** The LC says latest shipment **30 Nov**; the bill of lading shows shipment on **3 Dec**. Provisional finding: late shipment.
- **The agent searches the amendment history.** Amendment 1 (MT707) extends latest shipment to **5 Dec**, and the beneficiary's **acceptance** is in the archive. The shipment is compliant, and the finding is withdrawn.
- **A naive reader would get the port wrong.** Amendment 2 changes the discharge port to Rotterdam, but the beneficiary **rejected** it. Hamburg still applies, so the bill of lading showing Hamburg is compliant. Reading "the latest amendment wins" would raise a false discrepancy.
- **The archive also holds a wrong invoice.** An earlier invoice for USD 102,000 (over the credit) was superseded. The cover schedule shows the USD 100,000 version was the one presented, so there is no discrepancy.
- **One discrepancy is real.** Insurance cover is USD 105,000; the credit requires 110% of CIF, which is USD 110,000.
- **The decision goes to a human.** One discrepancy, so the options are: approach the applicant for a waiver (Art. 16(b)), or refuse with a single notice by the close of the 5th banking day. The checker chooses and approves; the agent sends a mock MT734.

**Three workloads, one agent:**
| Level | Input | What it proves |
|---|---|---|
| 1. Normal | 1 LC, 5 documents, no amendments | Correct checks, citations, an approved action |
| 2. Investigation | Amendments (accepted, rejected, unanswered), superseded versions, conflicting documents, a missing document | Evidence decides; anything unresolved is held, not guessed |
| 3. Scale (benchmark only, not the judge case) | A desk queue of 100 presentations, about 6,000 archive items | Context efficiency, subagent isolation, selective retrieval, cost per presentation |

**The benchmark is the USP.** We measure accuracy, false discrepancies raised, missed discrepancies, evidence completeness, input tokens, model calls, cost and runtime for:
- **0. a single ChatGPT-style prompt** (everything attached, same model through the gateway),
- **A. a naive agent** (everything in context, with tools),
- **B. a strong fixed workflow** (parallel extraction of the five presented documents, a validator),
- **C. our TrueForge investigation agent.**

**"Why not just ChatGPT with the PDFs?"** For one clean presentation with 5 documents and no amendments, a single prompt **probably works**, and we say so. It breaks when:

1. **The terms have to be rebuilt.** Accepted, rejected and unanswered amendments change the rules. Applying "the latest message" is wrong, as the Rotterdam trap shows.
2. **The archive is noisy.** About 60 items per LC file (superseded versions, emails, endorsements) means the right version has to be identified, not just read.
3. **Deadlines use banking days** with a holiday calendar. That is deterministic arithmetic, not a model guess.
4. **The volume is a desk's daily queue,** not one file.
5. **The action is governed:** a refusal or payment message with maker-checker approval and an audit trail.

Points 1–3 are measured. If Baseline B (the fixed workflow) matches our accuracy on the base case, the investigation claim fails, and we fall back to cost, repeatability and governed action.

**How judges make a case: a fixed base plus their change.** We ship one **base LC file**: credit, 3 amendments with replies, 2 invoice versions, B/L, insurance, packing list, certificate of origin, cover schedule and about 40 emails. Its correct decision is published. The judge makes a small change, such as flipping an amendment reply from accepted to rejected, changing an amount or moving a date. **Expected decision = published base answer + the effect of the change**, which they can work out by hand with the rule order in section 3.

**Scope.** Build: amendment resolution, presented-version identification, 8 objective checks, banking-day deadline, single refusal notice, waiver route, approval with evidence, the benchmark suite. Not now: ISBP soft discrepancies (always escalated), transport documents other than a port-to-port bill of lading, transferable or back-to-back credits, sanctions screening, real SWIFT, scanned-image documents.

---

## 1. The problem

A **letter of credit (LC)** is a bank's promise to pay an exporter, **provided the documents presented comply** with the credit's terms. The issuing bank examines each presentation, and so does any confirming or nominated bank. The documents are typically:
- commercial invoice
- bill of lading (B/L)
- insurance certificate
- packing list
- certificate of origin
- a cover schedule listing what was presented

Under the ICC's **UCP 600**, the rules nearly every LC is issued under, a bank has **at most 5 banking days** after the day of presentation to decide (Art. 14(b)). If it refuses, it must send **one** notice listing **every** discrepancy (Art. 16(c), 16(d)).

**Why it is hard to do by hand.** The checker must first establish *what the rules are*, then *what was presented*, and only then compare.

| Question | Where the answer lives |
|---|---|
| What are the credit's current terms? | The original **MT700** plus each **MT707** amendment |
| Which amendments bind the beneficiary? | The beneficiary's **acceptance or rejection messages**, or their conduct (Art. 10) |
| Which document versions were actually presented? | The **cover schedule**; the archive also holds superseded drafts |
| Shipment date, ports, quantity | **Bill of lading** (on-board notation) |
| Amount, goods, currency | **Commercial invoice** |
| Insurance value, date, effective date | **Insurance certificate** and any **endorsement** |
| Quantity and marks consistency | **Packing list**, **certificate of origin** |
| Deadline | **Banking-day calendar** for the bank's location |

**What it costs when it goes wrong:**
- Paying against non-compliant documents can cost the bank its right to reimbursement.
- Refusing wrongly, or refusing late or incompletely, makes the bank liable.
- Exporters whose documents are discrepant wait longer to be paid, pay discrepancy fees, and hand the buyer leverage to renegotiate.

---

## 2. Evidence that this is a real problem

| Signal | Figure | Source |
|---|---|---|
| How often presentations fail | About **70%** of documents presented under LCs were rejected on first presentation (UCP 600 foreword); later estimates **30–50%** | ICC, USCIB, Brunel thesis |
| Banks are automating it | **Hana Bank** launched an AI export-LC review service because manual checking is time-consuming and error-prone | Microsoft customer story |
| Consulting firms frame it as an agentic-AI use case | KPMG: discrepancies cluster around partial shipments, transshipment, "clean on board" and dates; recommends **maker-checker review with full evidence visible** | KPMG |
| Vendors sell it | Persistent (claims 75% faster turnaround), HCLTech and Camunda ("Intelligent LCs"); Traydstream's TraydCheck reported by other research *(verify)* | Vendor pages |
| Humans must stay in the loop | Academic work: AI decisions on LCs **need human checker verification** | Decision Analytics Journal (2025) |

**Who does this job today:** document checkers in banks' trade-operations centres, every day; documentation teams at exporters and freight forwarders, before each presentation.

**Who would buy it:** banks (TrueFoundry already sells into banking), export houses, SME exporters, freight forwarders. The rulebook is global (ICC), so the product isn't limited to India.

---

## 3. The rulebook (ICC UCP 600, applied in a fixed order)

**Step A: rebuild the applicable terms** (Art. 10). Start from the MT700 and apply each MT707 in order:
- the beneficiary **accepted** it: the amendment applies;
- the beneficiary **rejected** it: the previous terms stay;
- **no reply:** if the presentation complies with the amended terms but not the previous ones, it **counts as acceptance** (Art. 10(c)); otherwise the previous terms stay;
- **partial acceptance** counts as rejection (Art. 10(e));
- a clause saying "effective unless rejected by a date" is **disregarded** (Art. 10(f)).

*(Verify each sub-article against the official ICC text.)*

**Step B: identify what was presented.** Only document versions listed on the cover schedule are examined. Superseded versions in the archive are logged, not checked.

**Step C: the 8 objective checks.**

| # | Check | Rule |
|---|---|---|
| 1 | Shipment (B/L on-board date) no later than the latest shipment date, **as amended** | Field 44C, Art. 20(a)(ii) |
| 2 | Presented within 21 days after shipment (or the field 48 period) and no later than expiry | Art. 14(c), Art. 6(d) |
| 3 | Amount claimed does not exceed the credit; "about" allows ±10% (Art. 30(a)). An invoice above the credit *may* be accepted if the amount honoured stays within it | Art. 18(b), Art. 30 |
| 4 | Insurance covers at least 110% of CIF/CIP value, in the credit's currency | Art. 28(f) |
| 5 | Insurance dated no later than shipment, **unless it shows cover effective from no later than shipment** | Art. 28(e) |
| 6 | Ports of loading and discharge match the credit, **as amended** | Art. 20(a)(iii) |
| 7 | Quantity and goods consistent across invoice, packing list, B/L and certificate of origin (no **conflict**; data need not be identical) | Art. 14(d), Art. 18(c) |
| 8 | Every document required by field 46A was presented. Conditions with no named document to evidence them are disregarded | Art. 14(a), 14(h) |

**Step D: decide and set the deadline.**
- No discrepancies: **honour**.
- Discrepancies: either **approach the applicant for a waiver** (Art. 16(b)), or **refuse** with one notice listing all of them (Art. 16(c)).
- Deadline: close of the **5th banking day** after the day of presentation (Art. 14(b), 16(d)), counted on the banking-day calendar.

**Anything else is escalated, never auto-decided:** soft wording differences, typos, transshipment details, unusual 47A conditions, and two pending amendments that conflict.

---

## 4. What the agent does: one session, end to end

```
Input card (YAML) ──make docs──▶ base LC file: MT700, MT707s + replies,
                                  document PDFs (versions), cover schedule,
                                  ~40 emails  ──▶ TrueForge session
                                                        │
 1. Archive MCP: list and search the file (nothing loaded wholesale)
 2. Rebuild the terms: walk the amendment chain (graph: term → amendment
    → reply), apply Art. 10 → the "effective terms" with citations
 3. Identify presented versions from the cover schedule
 4. Subagents (one per presented document) extract fields with page cites
 5. Deterministic engine runs checks 1–8 in order; every provisional
    discrepancy triggers a targeted archive search (amendment? endorsement?
    later version?) before it is confirmed or withdrawn
 6. Out-of-scope or ambiguous → ask the checker; never guess
 7. Decision card (Generative UI): each finding with the UCP article, the
    two conflicting values side by side, and the banking-day deadline
    → checker chooses waiver or refusal → TrueForge approval → mock MT734
```

**Who does what.** The LLM searches, reads and explains. Dates, amounts, tolerances and deadlines run in deterministic Python tools. Every finding cites a document page or a SWIFT field.

### Outputs
1. **Effective terms table:** each term, its value, and the message that set it (MT700 or MT707 number, plus the reply).
2. **Presented-documents register**, with superseded versions noted.
3. **Findings:** each check as compliant, discrepancy or escalated, with evidence. Provisional discrepancies that were withdrawn are listed too, with the evidence that withdrew them.
4. **Decision and deadline:** honour, waiver request or refusal, plus the last banking day.
5. **Draft MT734 refusal or waiver request**, behind approval.

### TrueForge features and why each is needed
| Feature | What fails without it |
|---|---|
| MCP tools (archive search, banking calendar, mock SWIFT) | No way to find evidence, no deadline arithmetic, no action to gate |
| Subagents (one per presented document) | Each document's extraction stays isolated; the main context holds only findings |
| Code Mode | The amendment chain, tolerances and banking-day maths must be exact |
| Skill (UCP 600 examination procedure) | Article citations stay stable and auditable |
| Ask-user | Soft discrepancies or conflicting amendments get decided by the model, which fails trust and safety |
| Tool approval plus an evidence card | Maker-checker is the industry norm, and a refusal carries liability |
| Offloading / compaction (scale benchmark only) | A 100-presentation queue would flood the context; shown only if it actually fires |

### Mapping to our Round 1 work
| Round 1 (code agent) | PS2 (trade finance) |
|---|---|
| Repository search | Archive search |
| Git history | Amendment chain |
| Symbol resolution | Document-version resolution |
| Dependency traversal | Term → amendment → reply graph |
| Tests | Deterministic UCP checks |
| Diff approval | Refusal or payment approval |

---

## 5. Inputs, and how judges make a new case

The judge edits the **input card** (about 2 minutes) and runs one command, which renders the base LC file with their change.

```yaml
lc:
  number: LC/26/HMB/0412
  amount: { ccy: USD, value: 100000 }
  tolerance: null                 # or "about" for ±10%
  expiry: 2026-12-20
  latest_shipment: 2026-11-30
  presentation_days: 21
  port_loading: Nhava Sheva
  port_discharge: Hamburg
  goods: "10,000 pcs cotton T-shirts at USD 10.00 per pc CIF Hamburg"
  insurance_pct_of_cif: 110
amendments:
  - { no: 1, date: 2026-11-20, latest_shipment: 2026-12-05, reply: accepted }
  - { no: 2, date: 2026-11-25, port_discharge: Rotterdam,  reply: rejected }   # reply: none → Art. 10(c) test
documents:
  invoice:   { versions: [ { v: 1, amount: 102000, presented: false }, { v: 2, amount: 100000, presented: true } ], qty: 10000 }
  bl:        { on_board: 2026-12-03, pol: Nhava Sheva, pod: Hamburg, qty: 10000 }
  insurance: { amount: 105000, dated: 2026-12-02, cover_effective: 2026-12-02 }
  packing:   { qty: 10000 }
  origin:    { qty: 10000 }
presented_on: 2026-12-04             # Friday
```

**Worked example (a judge can do this by hand):**
1. **Terms:** amendment 1 accepted, so latest shipment is 5 Dec. Amendment 2 rejected, so discharge port stays Hamburg.
2. **Presented:** invoice v2 (USD 100,000); v1 is superseded and ignored.
3. **Checks:**
   - shipment 3 Dec ≤ 5 Dec ✓
   - presented 4 Dec, within 21 days and before 20 Dec expiry ✓
   - amount 100,000 ≤ 100,000 ✓
   - **insurance 105,000 < 110% × 100,000 = 110,000 ✗**
   - insurance dated 2 Dec ≤ 3 Dec ✓
   - ports Nhava Sheva → Hamburg ✓
   - quantities all 10,000 ✓
   - all documents present ✓
4. **Decision:** 1 discrepancy. Waiver request or refusal. Deadline: 5th banking day after Fri 4 Dec = **Fri 11 Dec** (no holidays in between).

Changes a judge can make:
- Set insurance to 110,000: compliant, so **honour**.
- Set amendment 1's `reply: rejected`: shipment on 3 Dec is after 30 Nov, so **2 discrepancies**.
- Set amendment 2's `reply: accepted`: B/L shows Hamburg against the required Rotterdam, so **2 discrepancies**.
- Set amendment 1's `reply: none`: the presentation complies with 5 Dec but not 30 Nov, so it **counts as acceptance** and shipment is compliant (Art. 10(c)).

---

## 6. Test cases (at least 10, scored by one command)

| # | Case | Expected |
|---|---|---|
| 1 | Clean presentation, no amendments | Honour |
| 2 | Shipment after 44C, no amendment | Refuse: late shipment |
| 3 | Shipment late versus the original date, amendment accepted | Compliant (finding withdrawn) |
| 4 | Port amendment rejected; B/L shows the original port | Compliant (no false discrepancy) |
| 5 | Amendment with no reply; presentation complies only with the amendment | Counts as acceptance |
| 6 | Amendment partially accepted | Counts as rejection |
| 7 | Superseded invoice in the archive exceeds the credit; presented version is fine | Compliant |
| 8 | Insurance at 105% of CIF | Discrepancy |
| 9 | Insurance dated after shipment but cover effective before it | Compliant |
| 10 | Packing-list quantity conflicts with the invoice | Discrepancy |
| 11 | Required certificate of origin missing | Discrepancy |
| 12 | Three discrepancies | **One** notice listing all three |
| 13 | Holiday inside the 5-day window | Deadline moves by one banking day |
| 14 | Consignee name misspelled | **Escalate to checker; no automatic refusal** |
| 15 | Two unanswered amendments that conflict | **Escalate** |

---

## 7. Why this stands out
- **Investigation is visible.** The agent raises a provisional finding, searches, and withdraws or confirms it, and the session trace shows that happening.
- **The traps punish shortcuts:** a rejected amendment, superseded versions, cover dated by its effective date. A fixed pipeline or a single prompt falls into them.
- **A different domain** from GST, claims and chit funds. The rulebook is global.
- **Maker-checker is the real workflow,** so TrueForge approval is how the job is actually done, not a demo add-on.
- **Closest reuse of Round 1:** archive search and history resolution are our code-agent skills applied to documents.

## 8. Risks and how we handle them (honest comparison with PS1)
| Risk | Severity | Handling |
|---|---|---|
| **Larger rule space.** UCP 600 plus ISBP have many exceptions; a judge's "normal" case could touch one we didn't model, and escalating a normal case doesn't count as correct | **High** | Rubric states the valid input space exactly (field list, 8 checks); everything else is labelled out of scope in the rubric itself |
| **Judges bring real documents** ("another company's report"); real invoices and B/Ls vary widely | High | Rubric asks for cases built through the input card; generator renders 3–4 layouts, mixed date formats and reordered tables |
| **Runtime.** Archive search plus subagents must finish inside the 11-minute slot | Medium | Budget: under 4 minutes on the base file, measured by 14 Dec |
| **Team domain knowledge.** No one on the team has worked in trade finance | Medium | Scope frozen to 8 checks plus Art. 10; one person owns the rulebook |
| **Judges unfamiliar with LCs** | Low–medium | 15-second pitch: "the bank pays only if the paperwork matches the credit exactly; 1 in 2 sets don't" |
| **"This already exists"** (Traydstream and others) | Low | True of every finalist's problem; our claim is the measured harness advantage |

## 9. To verify before any rubric freeze
- [ ] UCP 600 Art. 10(c), (e), (f): exact wording on deemed acceptance, partial acceptance, and "effective unless rejected"
- [ ] Art. 14(b), (c), (d), (h); 16(b), (c), (d); 18(b); 20(a); 28(e), (f); 30(a)
- [ ] MT700, MT707 and MT734 field tags used in the generator
- [ ] Traydstream / TraydCheck claim (from other research)
- [ ] Hana Bank service details

## Sources
- [ICC: UCP 600 rules (Digital Library)](https://library.iccwbo.org/content/tfb/RULES/tfb-ucp600-rules.htm)
- [ICC Academy: UCP 600](https://academy.iccwbo.org/ucp-600)
- [Nordea: amendments to documentary credits](https://www.nordea.com/en/doc/tf-newsletter-7-amendments-to-documentary-credits.pdf)
- [IIBLP: "UCP 600 Article 10, are you happy with it?"](https://iiblp.org/blogs/news/ucp600-article-10-amendments-are-you-happy-with-it)
- [ICC Technical Advisory Briefing No. 3: reducing discrepancy rates](https://library.iccwbo.org//content//tfb//BRIEFINGS//20220627_TA_Briefing_No3_reducing_discrepancy_rates.pdf)
- [USCIB: standard LC practices](https://uscib.org/uscib-guides-effort-to-determine-standard-letter-of-credit-practices-ud-2328)
- [Brunel University thesis on rejection rates](https://bura.brunel.ac.uk/bitstream/2438/15662/1/FulltextThesis.pdf)
- [KPMG: agentic AI in trade finance](https://kpmg.com/ae/en/insights/ai-and-technology/agentic-ai-in-trade-finance.html)
- [Microsoft: Hana Bank AI LC review](https://www.microsoft.com/en-us/microsoft-cloud/blog/?p=13723)
- [Persistent: trade finance operations](https://www.persistent.com/industries/banking-and-financial-services/corporate-banking/trade-finance-operations/)
- [HCLTech and Camunda: Intelligent letters of credit](https://www.hcltech.com/brochures/intelligent-letters-of-credit-by-hcltech-and-camunda)
- [HBKU / Decision Analytics Journal: AI and human checkers for LCs](https://elmi.hbku.edu.qa/en/publications/an-integrated-artificial-intelligence-and-optimization-model-for-/)
