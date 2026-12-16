// The recorded review behind the sample page, word for word as the harness answered on 16 Dec 2026 for run G2-20261216-024056:
// CHAIN is GET /api/trace?run=G2-20261216-024056&id=D1 (and D2, E1, F1); RECORD is taken from GET /api/report with the same run.
// The files, the accounts and the totals are in lib/sample.ts. Nothing here is written by hand: if the case changes, ask again.
import type { Facts, Trace } from "@/lib/api";

type Record_ = {
  run: string; at: string; facts: Record<string, Facts>;
  /** the bill's row in the goods receipts, and the payments matched to it: [ledger row, date, amount] */
  receipts: Record<string, string>; allocations: Record<string, [string, string, number][]>;
  held: { supplier: string; resolve_with: string };
  payment: { at: string; hash: string; items: { invoice_no: string; amount: number }[]; total: number };
  filing: { at: string; hash: string; form: string; period: string; due_by: string; items: { supplier: string; invoice_no: string; amount_due: number; due_since: string }[]; total_due: number };
};

export const RECORD: Record_ = {
 "run": "G2-20261216-024056",
 "at": "2026-12-16T02:42:01",
 "facts": {
  "V04": {
   "vendor_id": "V04",
   "source": "agent",
   "certificate": {
    "present": true,
    "udyam_number": "UDYAM-MH-26-0040004",
    "category": "Small",
    "registered_on": "2022-06-14",
    "nic_codes": [ "25" ],
    "cite": [
     { "doc_id": "documents/UDYAM_V04.pdf", "page": 1, "quote": "UDYAM REGISTRATION NUMBER: UDYAM-MH-26-0040004" },
     { "doc_id": "documents/UDYAM_V04.pdf", "page": 1, "quote": "TYPE OF ENTERPRISE: Small" },
     { "doc_id": "documents/UDYAM_V04.pdf", "page": 1, "quote": "DATE OF UDYAM REGISTRATION: 14/06/2022" },
     { "doc_id": "documents/UDYAM_V04.pdf", "page": 1, "quote": "NIC 2008 CODE(S): 25" }
    ]
   },
   "purchase_orders": [
    {
     "po_no": "P-401",
     "credit_days": 30,
     "signed": true,
     "cite": [
      { "doc_id": "documents/PO_P-401.pdf", "page": 1, "quote": "Payment terms: 30 days from the date of acceptance of goods or services." },
      { "doc_id": "documents/PO_P-401.pdf", "page": 1, "quote": "Accepted for and on behalf of Precision Bearings Works: (signed) 13/01/2026" }
     ]
    }
   ],
   "amendments": [
    {
     "po_no": "P-401",
     "effective": "2026-12-01",
     "credit_days": 45,
     "signed": true,
     "cite": [
      { "doc_id": "documents/AMD_P-401_1.pdf", "page": 1, "quote": "Payment terms revised to 45 days from the date of acceptance." },
      { "doc_id": "documents/AMD_P-401_1.pdf", "page": 1, "quote": "Effective from: 01/12/2026" },
      { "doc_id": "documents/AMD_P-401_1.pdf", "page": 1, "quote": "Accepted by supplier (Precision Bearings Works): (signed)" }
     ]
    }
   ],
   "objections": [
    {
     "invoice_no": "D2",
     "raised_on": "2027-02-20",
     "removed_on": "2027-02-26",
     "cite_raised": {
      "doc_id": "correspondence/EM-0005.txt",
      "page": 1,
      "quote": "The consignment is rejected and is held at our stores pending replacement or rectification."
     },
     "cite_removed": { "doc_id": "correspondence/EM-0011.txt", "page": 1, "quote": "we have delivered the replacement today and the defect has been rectified" }
    },
    {
     "invoice_no": "D1",
     "raised_on": "2027-03-05",
     "removed_on": "2027-03-15",
     "cite_raised": {
      "doc_id": "correspondence/EM-0004.txt",
      "page": 1,
      "quote": "The consignment is not accepted and is held at our stores pending replacement or rectification."
     },
     "cite_removed": { "doc_id": "correspondence/EM-0003.txt", "page": 1, "quote": "we have delivered the replacement today and the defect has been rectified" }
    }
   ]
  },
  "V05": {
   "vendor_id": "V05",
   "source": "deterministic",
   "certificate": {
    "present": true,
    "udyam_number": "UDYAM-MH-18-0050005",
    "cite": [
     { "doc_id": "documents/UDYAM_V05.pdf", "page": 1, "quote": "Udyam Registration No.: UDYAM-MH-18-0050005" },
     { "doc_id": "documents/UDYAM_V05.pdf", "page": 1, "quote": "Enterprise Type (Classification): Small" },
     { "doc_id": "documents/UDYAM_V05.pdf", "page": 1, "quote": "Date of Registration: 1 Nov 2020" },
     { "doc_id": "documents/UDYAM_V05.pdf", "page": 1, "quote": "National Industry Classification (NIC 2008) Code(s): 81210" }
    ],
    "category": "Small",
    "registered_on": "2020-11-01",
    "nic_codes": [ "81210" ]
   },
   "purchase_orders": [
    {
     "po_no": "P-501",
     "credit_days": 30,
     "signed": false,
     "cite": [
      { "doc_id": "documents/PO_P-501.pdf", "page": 1, "quote": "Terms of payment: 30 days from the date of acceptance of goods or services." },
      { "doc_id": "documents/PO_P-501.pdf", "page": 1, "quote": "Purchase Order No.: P-501" }
     ]
    }
   ],
   "amendments": [],
   "objections": []
  },
  "V06": {
   "vendor_id": "V06",
   "source": "deterministic",
   "certificate": {
    "present": true,
    "udyam_number": "UDYAM-MH-26-0060006",
    "cite": [
     { "doc_id": "documents/UDYAM_V06.pdf", "page": 1, "quote": "Registration Number: UDYAM-MH-26-0060006" },
     { "doc_id": "documents/UDYAM_V06.pdf", "page": 1, "quote": "Category: Small" },
     { "doc_id": "documents/UDYAM_V06.pdf", "page": 1, "quote": "Registered On: 01-02-2021" },
     { "doc_id": "documents/UDYAM_V06.pdf", "page": 1, "quote": "NIC Codes (2008): 25, 46" }
    ],
    "category": "Small",
    "registered_on": "2021-02-01",
    "nic_codes": [ "25", "46" ]
   },
   "purchase_orders": [
    {
     "po_no": "P-601",
     "credit_days": 30,
     "signed": true,
     "cite": [
      { "doc_id": "documents/PO_P-601.pdf", "page": 1, "quote": "PAYMENT TERMS: 30 days from the date of acceptance of goods or services." },
      { "doc_id": "documents/PO_P-601.pdf", "page": 1, "quote": "Purchase Order No.: P-601" }
     ]
    }
   ],
   "amendments": [],
   "objections": []
  }
 },
 "receipts": { "D2": "GRN-00001", "D1": "GRN-00002", "E1": "GRN-00003", "F1": "GRN-00004" },
 "allocations": {
  "D2": [ [ "L-00005", "2027-04-02", 100000 ] ],
  "D1": [ [ "L-00007", "2027-04-25", 400000 ] ],
  "E1": [ [ "L-00006", "2027-04-05", 250000 ] ],
  "F1": []
 },
 "held": {
  "supplier": "V06",
  "resolve_with": "confirmation of what was supplied (manufacturing or service, not trading), since the certificate lists both kinds of NIC code"
 },
 "payment": { "at": "2026-12-16T02:41:58", "hash": "e7d6d1e8a08fe1f8", "items": [], "total": 0 },
 "filing": {
  "at": "2026-12-16T02:42:01",
  "hash": "e7d6d1e8a08fe1f8",
  "form": "MSME-1",
  "period": "2026-10-01 to 2027-03-31",
  "due_by": "2027-04-30",
  "items": [ { "supplier": "Precision Bearings Works", "invoice_no": "D2", "amount_due": 100000, "due_since": "2027-03-18" } ],
  "total_due": 100000
 }
};

export const CHAIN: Record<string, Pick<Trace, "nodes" | "edges">> = {
 "D1": {
  "nodes": [
   { "id": "invoice", "kind": "evidence", "label": "Invoice D1: ₹4,00,000 dated 2027-03-01", "cite": [ { "doc_id": "ledger.csv", "row": "L-00002" } ] },
   {
    "id": "scope",
    "kind": "fact",
    "label": "Udyam certificate: Small, NIC 25",
    "cite": [
     { "doc_id": "documents/UDYAM_V04.pdf", "page": 1, "quote": "UDYAM REGISTRATION NUMBER: UDYAM-MH-26-0040004" },
     { "doc_id": "documents/UDYAM_V04.pdf", "page": 1, "quote": "TYPE OF ENTERPRISE: Small" },
     { "doc_id": "documents/UDYAM_V04.pdf", "page": 1, "quote": "DATE OF UDYAM REGISTRATION: 14/06/2022" },
     { "doc_id": "documents/UDYAM_V04.pdf", "page": 1, "quote": "NIC 2008 CODE(S): 25" }
    ]
   },
   { "id": "received", "kind": "evidence", "label": "Goods received 2027-03-01", "cite": [ { "doc_id": "grn.csv", "row": "GRN-00002" } ] },
   { "id": "acceptance", "kind": "figure", "label": "Accepted 2027-03-15", "cite": [] },
   {
    "id": "objection",
    "kind": "fact",
    "label": "Buyer objected 2027-03-05; supplier fixed it 2027-03-15",
    "cite": [
     {
      "doc_id": "correspondence/EM-0004.txt",
      "page": 1,
      "quote": "The consignment is not accepted and is held at our stores pending replacement or rectification."
     },
     { "doc_id": "correspondence/EM-0003.txt", "page": 1, "quote": "we have delivered the replacement today and the defect has been rectified" }
    ]
   },
   {
    "id": "terms",
    "kind": "fact",
    "label": "Written PO P-401: 30 days, signed by supplier; amendment from 2026-12-01: 45 days, agreed in writing",
    "cite": [
     { "doc_id": "documents/PO_P-401.pdf", "page": 1, "quote": "Payment terms: 30 days from the date of acceptance of goods or services." },
     { "doc_id": "documents/PO_P-401.pdf", "page": 1, "quote": "Accepted for and on behalf of Precision Bearings Works: (signed) 13/01/2026" },
     { "doc_id": "documents/AMD_P-401_1.pdf", "page": 1, "quote": "Payment terms revised to 45 days from the date of acceptance." },
     { "doc_id": "documents/AMD_P-401_1.pdf", "page": 1, "quote": "Effective from: 01/12/2026" },
     { "doc_id": "documents/AMD_P-401_1.pdf", "page": 1, "quote": "Accepted by supplier (Precision Bearings Works): (signed)" }
    ]
   },
   { "id": "credit_days", "kind": "figure", "label": "45 credit days (written agreement (capped at 45 days, MSMED s.15))", "cite": [] },
   { "id": "due", "kind": "figure", "label": "Due 2027-04-29", "cite": [] },
   { "id": "payment0", "kind": "evidence", "label": "Paid ₹4,00,000 on 2027-04-25 (L-00007)", "cite": [ { "doc_id": "ledger.csv", "row": "L-00007" } ] },
   { "id": "result", "kind": "figure", "label": "ALLOWED: ₹0 disallowed", "cite": [] }
  ],
  "edges": [
   { "from": "scope", "to": "invoice", "rule": "MSMED s.2: only micro and small suppliers that are not traders are in scope" },
   { "from": "received", "to": "objection", "rule": "an objection counts only if sent within 15 days of receipt" },
   { "from": "objection", "to": "acceptance", "rule": "acceptance moves to the date the defect was removed (MSMED s.2(b))" },
   { "from": "terms", "to": "credit_days", "rule": "agreed in writing: the PO's days, at most 45; otherwise 15 (MSMED s.15)" },
   { "from": "acceptance", "to": "due", "rule": "due date = acceptance + credit days" },
   { "from": "credit_days", "to": "due", "rule": "due date = acceptance + credit days" },
   { "from": "due", "to": "payment0", "rule": "on time if paid by the due date, or by the year end 2027-03-31" },
   { "from": "payment0", "to": "result", "rule": "s.37(2)(g): the part not paid in time is disallowed this year" }
  ]
 },
 "D2": {
  "nodes": [
   { "id": "invoice", "kind": "evidence", "label": "Invoice D2: ₹1,00,000 dated 2027-02-01", "cite": [ { "doc_id": "ledger.csv", "row": "L-00001" } ] },
   {
    "id": "scope",
    "kind": "fact",
    "label": "Udyam certificate: Small, NIC 25",
    "cite": [
     { "doc_id": "documents/UDYAM_V04.pdf", "page": 1, "quote": "UDYAM REGISTRATION NUMBER: UDYAM-MH-26-0040004" },
     { "doc_id": "documents/UDYAM_V04.pdf", "page": 1, "quote": "TYPE OF ENTERPRISE: Small" },
     { "doc_id": "documents/UDYAM_V04.pdf", "page": 1, "quote": "DATE OF UDYAM REGISTRATION: 14/06/2022" },
     { "doc_id": "documents/UDYAM_V04.pdf", "page": 1, "quote": "NIC 2008 CODE(S): 25" }
    ]
   },
   { "id": "received", "kind": "evidence", "label": "Goods received 2027-02-01", "cite": [ { "doc_id": "grn.csv", "row": "GRN-00001" } ] },
   { "id": "acceptance", "kind": "figure", "label": "Accepted 2027-02-01", "cite": [] },
   {
    "id": "objection",
    "kind": "fact",
    "label": "Buyer objected 2027-02-20; supplier fixed it 2027-02-26",
    "cite": [
     {
      "doc_id": "correspondence/EM-0005.txt",
      "page": 1,
      "quote": "The consignment is rejected and is held at our stores pending replacement or rectification."
     },
     { "doc_id": "correspondence/EM-0011.txt", "page": 1, "quote": "we have delivered the replacement today and the defect has been rectified" }
    ]
   },
   {
    "id": "terms",
    "kind": "fact",
    "label": "Written PO P-401: 30 days, signed by supplier; amendment from 2026-12-01: 45 days, agreed in writing",
    "cite": [
     { "doc_id": "documents/PO_P-401.pdf", "page": 1, "quote": "Payment terms: 30 days from the date of acceptance of goods or services." },
     { "doc_id": "documents/PO_P-401.pdf", "page": 1, "quote": "Accepted for and on behalf of Precision Bearings Works: (signed) 13/01/2026" },
     { "doc_id": "documents/AMD_P-401_1.pdf", "page": 1, "quote": "Payment terms revised to 45 days from the date of acceptance." },
     { "doc_id": "documents/AMD_P-401_1.pdf", "page": 1, "quote": "Effective from: 01/12/2026" },
     { "doc_id": "documents/AMD_P-401_1.pdf", "page": 1, "quote": "Accepted by supplier (Precision Bearings Works): (signed)" }
    ]
   },
   { "id": "credit_days", "kind": "figure", "label": "45 credit days (written agreement (capped at 45 days, MSMED s.15))", "cite": [] },
   { "id": "due", "kind": "figure", "label": "Due 2027-03-18", "cite": [] },
   { "id": "payment0", "kind": "evidence", "label": "Paid ₹1,00,000 on 2027-04-02 (L-00005)", "cite": [ { "doc_id": "ledger.csv", "row": "L-00005" } ] },
   { "id": "result", "kind": "figure", "label": "DISALLOWED: ₹1,00,000 disallowed; s.16 interest ₹771", "cite": [] }
  ],
  "edges": [
   { "from": "scope", "to": "invoice", "rule": "MSMED s.2: only micro and small suppliers that are not traders are in scope" },
   { "from": "received", "to": "objection", "rule": "an objection counts only if sent within 15 days of receipt" },
   { "from": "objection", "to": "acceptance", "rule": "sent more than 15 days after receipt, so it is ignored: acceptance is the receipt date" },
   { "from": "terms", "to": "credit_days", "rule": "agreed in writing: the PO's days, at most 45; otherwise 15 (MSMED s.15)" },
   { "from": "acceptance", "to": "due", "rule": "due date = acceptance + credit days" },
   { "from": "credit_days", "to": "due", "rule": "due date = acceptance + credit days" },
   { "from": "due", "to": "payment0", "rule": "on time if paid by the due date, or by the year end 2027-03-31" },
   { "from": "payment0", "to": "result", "rule": "s.37(2)(g): the part not paid in time is disallowed this year" }
  ]
 },
 "E1": {
  "nodes": [
   { "id": "invoice", "kind": "evidence", "label": "Invoice E1: ₹2,50,000 dated 2027-03-12", "cite": [ { "doc_id": "ledger.csv", "row": "L-00003" } ] },
   {
    "id": "scope",
    "kind": "fact",
    "label": "Udyam certificate: Small, NIC 81210",
    "cite": [
     { "doc_id": "documents/UDYAM_V05.pdf", "page": 1, "quote": "Udyam Registration No.: UDYAM-MH-18-0050005" },
     { "doc_id": "documents/UDYAM_V05.pdf", "page": 1, "quote": "Enterprise Type (Classification): Small" },
     { "doc_id": "documents/UDYAM_V05.pdf", "page": 1, "quote": "Date of Registration: 1 Nov 2020" },
     { "doc_id": "documents/UDYAM_V05.pdf", "page": 1, "quote": "National Industry Classification (NIC 2008) Code(s): 81210" }
    ]
   },
   { "id": "received", "kind": "evidence", "label": "Goods received 2027-03-12", "cite": [ { "doc_id": "grn.csv", "row": "GRN-00003" } ] },
   { "id": "acceptance", "kind": "figure", "label": "Accepted 2027-03-12", "cite": [] },
   {
    "id": "terms",
    "kind": "fact",
    "label": "Written PO P-501: 30 days, unsigned (not a written agreement)",
    "cite": [
     { "doc_id": "documents/PO_P-501.pdf", "page": 1, "quote": "Terms of payment: 30 days from the date of acceptance of goods or services." },
     { "doc_id": "documents/PO_P-501.pdf", "page": 1, "quote": "Purchase Order No.: P-501" }
    ]
   },
   { "id": "credit_days", "kind": "figure", "label": "15 credit days (no signed written agreement (15-day statutory limit, MSMED s.15))", "cite": [] },
   { "id": "due", "kind": "figure", "label": "Due 2027-03-27", "cite": [] },
   { "id": "payment0", "kind": "evidence", "label": "Paid ₹2,50,000 on 2027-04-05 (L-00006)", "cite": [ { "doc_id": "ledger.csv", "row": "L-00006" } ] },
   { "id": "result", "kind": "figure", "label": "DISALLOWED: ₹2,50,000 disallowed; s.16 interest ₹1,156", "cite": [] }
  ],
  "edges": [
   { "from": "scope", "to": "invoice", "rule": "MSMED s.2: only micro and small suppliers that are not traders are in scope" },
   { "from": "received", "to": "acceptance", "rule": "no valid objection: acceptance is the receipt date" },
   { "from": "terms", "to": "credit_days", "rule": "agreed in writing: the PO's days, at most 45; otherwise 15 (MSMED s.15)" },
   { "from": "acceptance", "to": "due", "rule": "due date = acceptance + credit days" },
   { "from": "credit_days", "to": "due", "rule": "due date = acceptance + credit days" },
   { "from": "due", "to": "payment0", "rule": "on time if paid by the due date, or by the year end 2027-03-31" },
   { "from": "payment0", "to": "result", "rule": "s.37(2)(g): the part not paid in time is disallowed this year" }
  ]
 },
 "F1": {
  "nodes": [
   { "id": "invoice", "kind": "evidence", "label": "Invoice F1: ₹1,20,000 dated 2027-03-18", "cite": [ { "doc_id": "ledger.csv", "row": "L-00004" } ] },
   {
    "id": "scope",
    "kind": "fact",
    "label": "Udyam certificate: Small, NIC 25, 46",
    "cite": [
     { "doc_id": "documents/UDYAM_V06.pdf", "page": 1, "quote": "Registration Number: UDYAM-MH-26-0060006" },
     { "doc_id": "documents/UDYAM_V06.pdf", "page": 1, "quote": "Category: Small" },
     { "doc_id": "documents/UDYAM_V06.pdf", "page": 1, "quote": "Registered On: 01-02-2021" },
     { "doc_id": "documents/UDYAM_V06.pdf", "page": 1, "quote": "NIC Codes (2008): 25, 46" }
    ]
   },
   {
    "id": "result",
    "kind": "figure",
    "label": "HELD: mixed activity. Needs confirmation of what was supplied (manufacturing or service, not trading), since the certificate lists both kinds of NIC code",
    "cite": []
   }
  ],
  "edges": [
   { "from": "scope", "to": "invoice", "rule": "MSMED s.2: only micro and small suppliers that are not traders are in scope" },
   { "from": "invoice", "to": "result", "rule": "the review stops here and nothing is disallowed for this invoice" }
  ]
 }
};
