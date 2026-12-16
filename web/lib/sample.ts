// The worked example used by the story and the sample page: case G2 from cases/samples, word for word, with the result the
// harness computed for it. Generated from the case files and a real review; change the case, not this file.
export type SampleFile = {
  id: string; kind: "invoice" | "order" | "amendment" | "certificate" | "email"; supplier: string | null; title: string; lines: string[];
  from?: string; to?: string; date?: string;
};
export type SampleBill = {
  no: string; supplier: string; amount: number; received: string; paid: string | null;
  first: { status: "DISALLOWED" | "HELD"; due: string | null };
  final: { status: "ALLOWED" | "DISALLOWED" | "HELD"; reason: string | null; accepted: string | null; days: number | null; due: string | null; disallowed: number; interest: number };
};
type Sample = {
  company: { name: string; gstin: string }; taxYear: { start: string; end: string }; asOf: string; taxRate: string; hash: string;
  graph: { documents: number; links: number; linked_documents: number; unlinked_documents: number };
  first: { disallowed: number; tax: number }; final: { disallowed: number; tax: number; interest: number };
  suppliers: { id: string; name: string; gstin: string; udyam: string; category: string }[];
  ledger: { entry_id: string; date: string; vendor_id: string; type: string; doc_no: string; amount: string; reference: string; po_no: string; expense_type: string }[];
  bills: SampleBill[]; files: SampleFile[];
  quotes: { rejected: string; fixed: string; terms: string; amended: string };
};

export const SAMPLE: Sample = {
 "company": {
  "name": "Acme Components Pvt Ltd",
  "gstin": "27AAACA1234A1Z5"
 },
 "taxYear": {
  "start": "2026-04-01",
  "end": "2027-03-31"
 },
 "asOf": "2027-05-15",
 "taxRate": "0.25168",
 "hash": "e7d6d1e8a08fe1f8",
 "graph": {
  "documents": 25,
  "links": 43,
  "linked_documents": 16,
  "unlinked_documents": 9
 },
 "first": {
  "disallowed": 750000,
  "tax": 188760
 },
 "final": {
  "disallowed": 350000,
  "tax": 88088,
  "interest": 1927
 },
 "suppliers": [
  { "id": "V04", "name": "Precision Bearings Works", "gstin": "27AABCP4444D1Z4", "udyam": "UDYAM-MH-26-0040004", "category": "Small"
  },
  { "id": "V05", "name": "Nimbus Facility Services", "gstin": "27AABCN5555E1Z5", "udyam": "UDYAM-MH-18-0050005", "category": "Medium"
  },
  { "id": "V06", "name": "Orbit Valves and Traders", "gstin": "27AABCO6666F1Z6", "udyam": "UDYAM-MH-26-0060006", "category": "Small"
  }
 ],
 "ledger": [
  { "entry_id": "L-00001", "date": "2027-02-01", "vendor_id": "V04", "type": "INVOICE", "doc_no": "D2", "amount": "100000", "reference": "", "po_no": "P-401", "expense_type": "REVENUE"
  },
  { "entry_id": "L-00002", "date": "2027-03-01", "vendor_id": "V04", "type": "INVOICE", "doc_no": "D1", "amount": "400000", "reference": "", "po_no": "P-401", "expense_type": "REVENUE"
  },
  { "entry_id": "L-00003", "date": "2027-03-12", "vendor_id": "V05", "type": "INVOICE", "doc_no": "E1", "amount": "250000", "reference": "", "po_no": "P-501", "expense_type": "REVENUE"
  },
  { "entry_id": "L-00004", "date": "2027-03-18", "vendor_id": "V06", "type": "INVOICE", "doc_no": "F1", "amount": "120000", "reference": "", "po_no": "P-601", "expense_type": "REVENUE"
  },
  { "entry_id": "L-00005", "date": "2027-04-02", "vendor_id": "V04", "type": "PAYMENT", "doc_no": "PAY-2", "amount": "100000", "reference": "D2", "po_no": "", "expense_type": ""
  },
  { "entry_id": "L-00006", "date": "2027-04-05", "vendor_id": "V05", "type": "PAYMENT", "doc_no": "PAY-3", "amount": "250000", "reference": "E1", "po_no": "", "expense_type": ""
  },
  { "entry_id": "L-00007", "date": "2027-04-25", "vendor_id": "V04", "type": "PAYMENT", "doc_no": "PAY-1", "amount": "400000", "reference": "D1", "po_no": "", "expense_type": ""
  }
 ],
 "bills": [
  { "no": "D1", "supplier": "V04", "amount": 400000, "received": "2027-03-01", "paid": "2027-04-25", "first": { "status": "DISALLOWED", "due": "2027-04-15" }, "final": { "status": "ALLOWED", "reason": null, "accepted": "2027-03-15", "days": 45, "due": "2027-04-29", "disallowed": 0, "interest": 0 }
  },
  { "no": "D2", "supplier": "V04", "amount": 100000, "received": "2027-02-01", "paid": "2027-04-02", "first": { "status": "DISALLOWED", "due": "2027-03-18" }, "final": { "status": "DISALLOWED", "reason": null, "accepted": "2027-02-01", "days": 45, "due": "2027-03-18", "disallowed": 100000, "interest": 771 }
  },
  { "no": "E1", "supplier": "V05", "amount": 250000, "received": "2027-03-12", "paid": "2027-04-05", "first": { "status": "DISALLOWED", "due": "2027-03-27" }, "final": { "status": "DISALLOWED", "reason": null, "accepted": "2027-03-12", "days": 15, "due": "2027-03-27", "disallowed": 250000, "interest": 1156 }
  },
  { "no": "F1", "supplier": "V06", "amount": 120000, "received": "2027-03-18", "paid": null, "first": { "status": "HELD", "due": null }, "final": { "status": "HELD", "reason": "MIXED_ACTIVITY", "accepted": null, "days": null, "due": null, "disallowed": 0, "interest": 0 }
  }
 ],
 "files": [
  { "id": "documents/AMD_P-401_1.pdf", "kind": "amendment", "supplier": "V04", "title": "PURCHASE ORDER AMENDMENT", "lines": [ "Amendment No. 1 to Purchase Order P-401", "Effective from: 01/12/2026", "Payment terms revised to 45 days from the date of acceptance.", "All other terms remain unchanged.", "Accepted by supplier (Precision Bearings Works): (signed)" ]
  },
  { "id": "documents/INV_D1.pdf", "kind": "invoice", "supplier": "V04", "title": "TAX INVOICE", "lines": [ "Invoice No.: D1", "Invoice Date: 01/03/2027", "Supplier: Precision Bearings Works (GSTIN 27AABCP4444D1Z4)", "Bill to: Acme Components Pvt Ltd (GSTIN 27AAACA1234A1Z5)", "Against PO: P-401", "Taxable value: Rs. 4,00,000", "CGST @ 9%: Rs. 36,000", "SGST @ 9%: Rs. 36,000", "Invoice total: Rs. 4,72,000" ]
  },
  { "id": "documents/INV_D2.pdf", "kind": "invoice", "supplier": "V04", "title": "TAX INVOICE", "lines": [ "Invoice No.: D2", "Invoice Date: 01/02/2027", "Supplier: Precision Bearings Works (GSTIN 27AABCP4444D1Z4)", "Bill to: Acme Components Pvt Ltd (GSTIN 27AAACA1234A1Z5)", "Against PO: P-401", "Taxable value: Rs. 1,00,000", "CGST @ 9%: Rs. 9,000", "SGST @ 9%: Rs. 9,000", "Invoice total: Rs. 1,18,000" ]
  },
  { "id": "documents/INV_E1.pdf", "kind": "invoice", "supplier": "V05", "title": "TAX INVOICE", "lines": [ "Invoice No.: E1", "Invoice Date: 12 Mar 2027", "Supplier: Nimbus Facility Services (GSTIN 27AABCN5555E1Z5)", "Bill to: Acme Components Pvt Ltd (GSTIN 27AAACA1234A1Z5)", "Against PO: P-501", "Taxable value: Rs. 2,50,000", "CGST @ 9%: Rs. 22,500", "SGST @ 9%: Rs. 22,500", "Invoice total: Rs. 2,95,000", "Terms: Net 30 days. Interest @ 24% p.a. on overdue bills." ]
  },
  { "id": "documents/PO_P-401.pdf", "kind": "order", "supplier": "V04", "title": "PURCHASE ORDER", "lines": [ "Purchase Order No.: P-401", "Date: 13/01/2026", "Buyer: Acme Components Pvt Ltd (GSTIN 27AAACA1234A1Z5)", "Supplier: Precision Bearings Works (GSTIN 27AABCP4444D1Z4)", "Payment terms: 30 days from the date of acceptance of goods or services.", "Delivery: as per schedule agreed with stores.", "Accepted for and on behalf of Precision Bearings Works: (signed) 13/01/2026" ]
  },
  { "id": "documents/PO_P-501.pdf", "kind": "order", "supplier": "V05", "title": "PURCHASE ORDER", "lines": [ "Purchase Order No.: P-501", "Date: 2 Feb 2026", "Buyer: Acme Components Pvt Ltd (GSTIN 27AAACA1234A1Z5)", "Supplier: Nimbus Facility Services (GSTIN 27AABCN5555E1Z5)", "Terms of payment: 30 days from the date of acceptance of goods or services.", "Delivery: as per schedule agreed with stores.", "Supplier acceptance: ______________________ (not signed)" ]
  },
  { "id": "documents/PO_P-601.pdf", "kind": "order", "supplier": "V06", "title": "PURCHASE ORDER", "lines": [ "Purchase Order No.: P-601", "Date: 18-06-2025", "Buyer: Acme Components Pvt Ltd (GSTIN 27AAACA1234A1Z5)", "Supplier: Orbit Valves and Traders (GSTIN 27AABCO6666F1Z6)", "PAYMENT TERMS: 30 days from the date of acceptance of goods or services.", "Delivery: as per schedule agreed with stores.", "Accepted for and on behalf of Orbit Valves and Traders: (signed) 18-06-2025" ]
  },
  { "id": "documents/UDYAM_V04.pdf", "kind": "certificate", "supplier": "V04", "title": "UDYAM REGISTRATION CERTIFICATE", "lines": [ "UDYAM REGISTRATION NUMBER: UDYAM-MH-26-0040004", "NAME OF ENTERPRISE: Precision Bearings Works", "TYPE OF ENTERPRISE: Small", "MAJOR ACTIVITY: Manufacturing", "DATE OF UDYAM REGISTRATION: 14/06/2022", "NIC 2008 CODE(S): 25", "Ministry of Micro, Small and Medium Enterprises, Government of India", "This certificate is issued on the basis of self-declaration (synthetic test document)." ]
  },
  { "id": "documents/UDYAM_V05.pdf", "kind": "certificate", "supplier": "V05", "title": "UDYAM REGISTRATION CERTIFICATE", "lines": [ "Name of Enterprise: Nimbus Facility Services", "Udyam Registration No.: UDYAM-MH-18-0050005", "Date of Registration: 1 Nov 2020", "Enterprise Type (Classification): Small", "Major Activity: Services", "National Industry Classification (NIC 2008) Code(s): 81210", "Ministry of Micro, Small and Medium Enterprises, Government of India", "This certificate is issued on the basis of self-declaration (synthetic test document)." ]
  },
  { "id": "documents/UDYAM_V06.pdf", "kind": "certificate", "supplier": "V06", "title": "UDYAM REGISTRATION CERTIFICATE", "lines": [ "Registration Number: UDYAM-MH-26-0060006", "Enterprise Name: Orbit Valves and Traders", "Category: Small", "Activity: Manufacturing and Trading", "Registered On: 01-02-2021", "NIC Codes (2008): 25, 46", "Ministry of Micro, Small and Medium Enterprises, Government of India", "This certificate is issued on the basis of self-declaration (synthetic test document)." ]
  },
  { "id": "correspondence/EM-0001.txt", "kind": "email", "supplier": null, "title": "Season's greetings", "from": "sales@precision-bearings-works.example", "to": "accounts@acme-components.example", "date": "2026-12-10", "lines": [ "Dear Partners,", "Wishing you and your team a happy festive season.", "Warm regards" ]
  },
  { "id": "correspondence/EM-0002.txt", "kind": "email", "supplier": null, "title": "Price revision notice", "from": "sales@nimbus-facility-services.example", "to": "accounts@acme-components.example", "date": "2026-04-02", "lines": [ "Dear Customer,", "Due to an increase in raw material costs, prices will be revised from next quarter. Details to follow.", "Regards, Sales" ]
  },
  { "id": "correspondence/EM-0003.txt", "kind": "email", "supplier": "V04", "title": "Re: Quality rejection - invoice D1", "from": "sales@precision-bearings-works.example", "to": "accounts@acme-components.example", "date": "2027-03-15", "lines": [ "Dear Team,", "Further to your rejection note on invoice D1, we have delivered the replacement today and the defect has been rectified. Please treat the supply as complete.", "Thanks and regards,", "Dispatch" ]
  },
  { "id": "correspondence/EM-0004.txt", "kind": "email", "supplier": "V04", "title": "Quality rejection - invoice D1", "from": "accounts@acme-components.example", "to": "sales@precision-bearings-works.example", "date": "2027-03-05", "lines": [ "Dear Sir/Madam,", "The material received on 01/03/2027 against your invoice D1 (PO P-401) has been inspected by our quality team. We found the service report is incomplete and the work is not satisfactory. The consignment is not accepted and is held at our stores pending replacement or rectification.", "Regards,", "Stores and Quality, Acme Components" ]
  },
  { "id": "correspondence/EM-0005.txt", "kind": "email", "supplier": "V04", "title": "Quality rejection - invoice D2", "from": "accounts@acme-components.example", "to": "sales@precision-bearings-works.example", "date": "2027-02-20", "lines": [ "Dear Sir/Madam,", "The material received on 01/02/2027 against your invoice D2 (PO P-401) has been inspected by our quality team. We found cracks on the machined faces. The consignment is rejected and is held at our stores pending replacement or rectification.", "Regards,", "Stores and Quality, Acme Components" ]
  },
  { "id": "correspondence/EM-0006.txt", "kind": "email", "supplier": null, "title": "Price revision notice", "from": "sales@orbit-valves-and-traders.example", "to": "accounts@acme-components.example", "date": "2026-07-23", "lines": [ "Dear Customer,", "Due to an increase in raw material costs, prices will be revised from next quarter. Details to follow.", "Regards, Sales" ]
  },
  { "id": "correspondence/EM-0007.txt", "kind": "email", "supplier": null, "title": "Delivery schedule for next month", "from": "accounts@acme-components.example", "to": "sales@precision-bearings-works.example", "date": "2027-02-28", "lines": [ "Hi,", "Sharing the tentative delivery schedule for next month. Please confirm capacity.", "Thanks, Purchase" ]
  },
  { "id": "correspondence/EM-0008.txt", "kind": "email", "supplier": null, "title": "Statement of account", "from": "sales@nimbus-facility-services.example", "to": "accounts@acme-components.example", "date": "2026-04-16", "lines": [ "Dear Accounts,", "Please find our statement of account for the quarter. Kindly confirm the balance.", "Regards" ]
  },
  { "id": "correspondence/EM-0009.txt", "kind": "email", "supplier": null, "title": "Statement of account", "from": "sales@nimbus-facility-services.example", "to": "accounts@acme-components.example", "date": "2026-07-27", "lines": [ "Dear Accounts,", "Please find our statement of account for the quarter. Kindly confirm the balance.", "Regards" ]
  },
  { "id": "correspondence/EM-0010.txt", "kind": "email", "supplier": null, "title": "Season's greetings", "from": "sales@precision-bearings-works.example", "to": "accounts@acme-components.example", "date": "2026-11-17", "lines": [ "Dear Partners,", "Wishing you and your team a happy festive season.", "Warm regards" ]
  },
  { "id": "correspondence/EM-0011.txt", "kind": "email", "supplier": "V04", "title": "Re: Quality rejection - invoice D2", "from": "sales@precision-bearings-works.example", "to": "accounts@acme-components.example", "date": "2027-02-26", "lines": [ "Dear Team,", "Further to your rejection note on invoice D2, we have delivered the replacement today and the defect has been rectified. Please treat the supply as complete.", "Thanks and regards,", "Dispatch" ]
  },
  { "id": "correspondence/EM-0012.txt", "kind": "email", "supplier": null, "title": "Season's greetings", "from": "sales@nimbus-facility-services.example", "to": "accounts@acme-components.example", "date": "2026-10-17", "lines": [ "Dear Partners,", "Wishing you and your team a happy festive season.", "Warm regards" ]
  },
  { "id": "correspondence/EM-0013.txt", "kind": "email", "supplier": "V06", "title": "GRN posted - invoice F1", "from": "accounts@acme-components.example", "to": "sales@orbit-valves-and-traders.example", "date": "2027-03-19", "lines": [ "Hi,", "Goods against invoice F1 are received and the GRN is posted. No issues observed.", "Stores" ]
  },
  { "id": "correspondence/EM-0014.txt", "kind": "email", "supplier": null, "title": "Delivery schedule for next month", "from": "accounts@acme-components.example", "to": "sales@precision-bearings-works.example", "date": "2026-07-17", "lines": [ "Hi,", "Sharing the tentative delivery schedule for next month. Please confirm capacity.", "Thanks, Purchase" ]
  },
  { "id": "correspondence/EM-0015.txt", "kind": "email", "supplier": "V05", "title": "Payment follow-up - invoice E1", "from": "sales@nimbus-facility-services.example", "to": "accounts@acme-components.example", "date": "2027-04-06", "lines": [ "Dear Accounts,", "Kindly arrange payment for invoice E1 at the earliest. Please share the UTR once released.", "Regards" ]
  }
 ],
 "quotes": {
  "rejected": "The consignment is not accepted and is held at our stores pending replacement or rectification.",
  "fixed": "we have delivered the replacement today and the defect has been rectified",
  "terms": "Payment terms: 30 days from the date of acceptance of goods or services.",
  "amended": "Payment terms revised to 45 days from the date of acceptance."
 }
};
