"""The MSME domain's part of a year-round client workspace (harness/workspace):

- ``classify_pdf``: name an incoming PDF by what it contains, so the evidence graph reads it like any case document;
- ``tally_rows``: TallyPrime's suppliers and vouchers as rows of the case tables;
- ``supersede``: a goods-receipt row sent by the client replaces the one derived from Tally;
- ``watch``: from the deterministic first pass, what is due, what is late, what is missing, and what that costs.

No model is called here: the dates and rupees come from the same rules engine as the year-end review.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from harness.fintools.money import apply_rate

from . import extract
from .plugin import RESOLVE_WITH

PREFIX_LABEL = {"UDYAM": "Udyam certificate", "PO": "purchase order", "AMD": "purchase order amendment",
                "INV": "invoice", "DOC": "other document"}
_CERT = re.compile(r"(?i)udyam registration certificate|certificate of udyam registration"
                   r"|(?:type of enterprise|enterprise type)\b")
_INVOICE = re.compile(r"(?i)\b(?:tax\s+)?invoice\s*(?:no|number|#|date)\b|\btax invoice\b")


def classify_pdf(text: str, filename: str) -> str:
    """A filename prefix the domain's reader recognises. Content decides, not the sender's filename."""
    if re.search(r"(?i)amendment\s+no\.?\s*\d+\s+to\s+purchase\s+order", text):
        return "AMD"
    if _CERT.search(text) and re.search(r"UDYAM-[A-Z]{2}-\d{2}-\d{7}", text):
        return "UDYAM"
    if _INVOICE.search(text):
        return "INV"            # an invoice may print the supplier's Udyam number; it is still an invoice
    kind = extract.doc_kind("documents/x.pdf", text)
    return {"certificate": "UDYAM", "amendment": "AMD", "po": "PO"}.get(kind, "DOC")


# ---- Tally -------------------------------------------------------------------------------------------------------
def vendor_id(name: str) -> str:
    s = re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-")
    return ("T-" + s)[:40].rstrip("-")


def _kind(vtype: str, cfg: dict) -> str | None:
    t = vtype.lower()
    for kind, names in cfg["voucher_types"].items():
        if any(n.lower() in t for n in names):
            return kind
    return None


def _category(value: str) -> str:
    m = re.search(r"(?i)\b(micro|small|medium)\b", value or "")
    return m.group(1).capitalize() if m else ""


def _rupees(x: float) -> int:
    return int(abs(x) + 0.5)


def tally_rows(ledgers: list[dict], vouchers: list[dict], cfg: dict, settings: dict, existing_grn: list[dict],
               existing_vendors: list[dict] | None = None) -> dict:
    """Map a Tally export to the case tables. Read-only: the books are not changed. Returns
    {"rows": {table: rows}, "notes": [for information], "attention": [for the client to act on]}.

    - A purchase is an INVOICE at its taxable value (the lines that are not the party and not GST, cess or TDS), dated
      by the supplier's invoice date; its goods receipt is the voucher date when the client says bills are booked on
      the day goods arrive.
    - A payment settles bills by name. Tally pays the gross amount (with GST); the case tables hold taxable values, so
      each payment is converted to the taxable share of the bill it pays.
    - A debit note against a bill reduces that invoice by its taxable value.
    - A voucher's party that this export has no ledger for keeps the supplier row it already has (a Day Book exported
      on its own must not blank the MSME details an earlier ledger export brought in).
    """
    tally = settings.get("tally") or {}
    receipt_from = tally.get("receipt_date_from") or cfg.get("receipt_date_from", "voucher_date")
    unmarked = tally.get("unmarked_suppliers") or cfg.get("unmarked_suppliers", "unknown")
    tax_re = re.compile(cfg["tax_ledger_pattern"])
    parent = {lg["name"]: lg["parent"] for lg in ledgers}
    by_name = {lg["name"]: lg for lg in ledgers}

    def is_tax(ledger: str) -> bool:
        return parent.get(ledger) in cfg["tax_groups"] or bool(tax_re.search(ledger or ""))

    suppliers: dict[str, dict] = {lg["name"]: lg for lg in ledgers if lg["parent"] in cfg["creditor_groups"]}
    rows: dict[str, list[dict]] = {"vendor_master.csv": [], "ledger.csv": [], "grn.csv": []}
    notes: list[str] = []
    attention: list[str] = []
    paise = 0
    provided_grn = {g["invoice_no"] for g in existing_grn if not g.get("grn_no", "").startswith("TALLY-")}
    skipped_types: dict[str, int] = {}
    share: dict[str, float] = {}            # bill name -> taxable / gross, from its purchase
    vendor_share: dict[str, list[float]] = {}

    parsed = []
    for v in vouchers:
        kind = _kind(v["type"], cfg)
        if kind is None:
            skipped_types[v["type"] or "untyped"] = skipped_types.get(v["type"] or "untyped", 0) + 1
            continue
        party = v["party"] or next((e["ledger"] for e in v["entries"] if e["party"]), "")
        if not party:
            attention.append(f"Tally {v['type']} {v['number']} ({v['date']}): no party ledger; not read")
            continue
        suppliers.setdefault(party, by_name.get(party, {"name": party, "parent": "", "gstin": "", "udyam": "",
                                                        "msme_type": ""}))
        party_entries = [e for e in v["entries"] if e["ledger"] == party or e["party"]]
        others = [e for e in v["entries"] if e not in party_entries and not is_tax(e["ledger"])]
        gross = sum(abs(e["amount"]) for e in party_entries)
        taxable = sum(abs(e["amount"]) for e in others)
        if kind in ("purchase", "debit_note") and not others:
            taxable = gross
            attention.append(f"Tally {v['type']} {v['number']}: no purchase ledger line, so the party amount (which "
                             "may include GST) is used as the taxable value")
        parsed.append((v, kind, party, party_entries, others, gross, taxable))

    for v, kind, party, party_entries, others, gross, taxable in parsed:    # purchases first: payments need them
        if kind != "purchase":
            continue
        bills = [b for e in party_entries for b in e["bills"]]
        new_ref = next((b["name"] for b in bills if b["type"].lower() == "new ref" and b["name"]), "")
        doc_no = new_ref or v["reference"] or v["number"]
        ratio = taxable / gross if gross else 1.0
        share[doc_no] = ratio
        vendor_share.setdefault(party, []).append(ratio)
        capital = any(parent.get(e["ledger"]) in cfg["capital_groups"] for e in others)
        paise += taxable != round(taxable)
        rows["ledger.csv"].append({"entry_id": f"TALLY-{v['guid'] or (v['type'] + '-' + v['number'])}",
                                   "date": v["reference_date"] or v["date"], "vendor_id": vendor_id(party),
                                   "type": "INVOICE", "doc_no": doc_no, "amount": str(_rupees(taxable)),
                                   "reference": "", "po_no": v["order_no"],
                                   "expense_type": "CAPITAL" if capital else "REVENUE"})
        if receipt_from == "voucher_date" and doc_no not in provided_grn and v["date"]:
            rows["grn.csv"].append({"grn_no": f"TALLY-GRN-{doc_no}"[:60], "invoice_no": doc_no,
                                    "received_on": v["date"]})

    for v, kind, party, party_entries, _others, gross, taxable in parsed:
        base_id = f"TALLY-{v['guid'] or (v['type'] + '-' + v['number'])}"
        bills = [b for e in party_entries for b in e["bills"]]
        if kind == "payment":
            paid = [b for b in bills if b["name"]] or [{"name": "", "type": "On Account", "amount": gross}]
            for i, b in enumerate(paid):
                ref = b["name"] if b["type"].lower().startswith("agst") else ""
                ratios = vendor_share.get(party) or []
                ratio = share.get(ref) or (sum(ratios) / len(ratios) if ratios else None)
                if ratio is None:
                    ratio = 1.0
                    attention.append(f"Tally payment {v['number']} to {party}: no purchase from them in this export, "
                                     "so the gross amount (with GST) is recorded; send the purchases too")
                rows["ledger.csv"].append({"entry_id": f"{base_id}-{i}", "date": v["date"],
                                           "vendor_id": vendor_id(party), "type": "PAYMENT",
                                           "doc_no": v["number"] or base_id,
                                           "amount": str(_rupees(abs(b["amount"]) * ratio)), "reference": ref,
                                           "po_no": "", "expense_type": ""})
        elif kind == "debit_note":
            ref = next((b["name"] for b in bills if b["type"].lower().startswith("agst") and b["name"]), "")
            rows["ledger.csv"].append({"entry_id": base_id, "date": v["date"], "vendor_id": vendor_id(party),
                                       "type": "CREDIT_NOTE", "doc_no": v["number"] or base_id,
                                       "amount": str(_rupees(taxable)), "reference": ref, "po_no": "",
                                       "expense_type": ""})
            if not ref:
                attention.append(f"Tally debit note {v['number']}: not set against a bill, so it reduces no invoice")

    known = {r.get("vendor_id") for r in existing_vendors or []}
    for name, lg in sorted(suppliers.items()):
        if name not in by_name and vendor_id(name) in known:
            continue
        cat = _category(lg.get("msme_type", ""))
        flag = "Y" if (lg.get("udyam") or cat) else ("N" if unmarked == "not_msme" else "")
        rows["vendor_master.csv"].append({"vendor_id": vendor_id(name), "vendor_name": name,
                                          "gstin": (lg.get("gstin") or "").upper(), "udyam_number": lg.get("udyam", ""),
                                          "msme_flag": flag, "msme_category": cat})
    if paise:
        notes.append(f"{paise} Tally amount(s) had paise; rounded to whole rupees")
    if skipped_types:
        notes.append("not purchases, payments or debit notes, so not read: " +
                     ", ".join(f"{n} {t}" for t, n in sorted(skipped_types.items())))
    if receipt_from == "voucher_date" and rows["grn.csv"]:
        notes.append("goods-receipt dates are the Tally purchase voucher dates (this client's setting); send a "
                     "goods-receipt CSV to use the real dates")
    if any(r["type"] == "PAYMENT" for r in rows["ledger.csv"]):
        notes.append("payments are recorded at the taxable share of the bills they pay (Tally pays amounts with GST)")
    return {"rows": rows, "notes": notes, "attention": attention}


def supersede(table: str, existing: list[dict], incoming: list[dict]) -> list[dict]:
    """A goods receipt the client sends replaces the one derived from a Tally voucher date for the same invoice."""
    if table != "grn.csv":
        return existing
    sent = {r.get("invoice_no") for r in incoming if not str(r.get("grn_no", "")).startswith("TALLY-")}
    return [r for r in existing if not (str(r.get("grn_no", "")).startswith("TALLY-") and r.get("invoice_no") in sent)]


# ---- the daily watch ---------------------------------------------------------------------------------------------
_PAYABLE = {"ALLOWED", "DISALLOWED", "PARTLY_DISALLOWED", "CAPITAL"}
_EMAIL_FLAGS = {"OBJECTION_CANDIDATE", "TERMS_CANDIDATE", "CORRESPONDENCE"}


def _d(value) -> date | None:  # noqa: ANN001
    return date.fromisoformat(str(value)) if value else None


def _say(value) -> str:  # noqa: ANN001 - an ISO date as people write it: 9 Dec 2026
    d = _d(value)
    return f"{d.day} {d.strftime('%b %Y')}" if d else ""


def deadlines(today: date, tax_year_end: date) -> list[dict]:
    """The dates this work feeds, from today: year end, Form MSME-1 and the advance-tax instalments."""
    out = [{"name": "Tax year ends: pay late MSME invoices before this to keep them deductible this year",
            "date": tax_year_end}]
    for y in (today.year, today.year + 1):
        out += [{"name": "Form MSME-1 (October to March), if any micro or small supplier was owed for more than "
                         "45 days", "date": date(y, 4, 30)},
                {"name": "Form MSME-1 (April to September), same test", "date": date(y, 10, 31)}]
        out += [{"name": f"Advance tax instalment ({n})", "date": date(y, m, 15)}
                for n, m in (("first", 6), ("second", 9), ("third", 12), ("fourth", 3))]
    upcoming = sorted((d for d in out if d["date"] >= today), key=lambda d: d["date"])
    seen, keep = set(), []
    for d in upcoming:
        tag = d["name"].split(" (")[0].split(":")[0]
        if tag not in seen:
            seen.add(tag)
            keep.append({**d, "date": d["date"].isoformat(), "days": (d["date"] - today).days})
    return keep


def watch(fp, today: date, settings: dict, prior=None) -> dict:  # noqa: ANN001 - FirstPass from harness.eval
    """What the client should know today. ``prior``: the first pass of the previous tax year, while its unpaid
    invoices still matter (until its tax audit)."""
    lead = int(settings["alerts"]["lead_days"])
    rate = str(settings.get("tax_rate", "0.25168"))
    items: list[dict] = []
    headline = {"overdue_amount": 0, "overdue_count": 0, "due_soon_amount": 0, "due_soon_count": 0,
                "at_risk_year_end": 0, "tax_at_risk": 0, "interest_accrued": 0, "needs_evidence": 0,
                "unpaid_total": 0, "provisional": 0}
    upcoming: list[dict] = []

    def run(first_pass, year_label: str, closed: bool) -> None:
        case = first_pass.case
        tax_end = _d((case.config.get("tax_year") or {}).get("end"))
        master = {r["vendor_id"]: r for r in case.table("vendor_master.csv")}
        names = {v: r["vendor_name"] for v, r in master.items()}
        inv_rows = {r["doc_no"]: r for r in case.table("ledger.csv") if r["type"] == "INVOICE"}
        email_vendors = {e for e, d in first_pass.drafts.items()
                         if any(f.split(":")[0] in _EMAIL_FLAGS for f in d["flags"])}
        flag_text = {e: [f for f in d["flags"] if f.split(":")[0] in _EMAIL_FLAGS]
                     for e, d in first_pass.drafts.items()}
        held_by_reason: dict[tuple[str, str], list[dict]] = {}
        for r in first_pass.result["invoices"]:
            vid, inv = r["vendor_id"], r["invoice_no"]
            row = inv_rows.get(inv, {})
            base = {"vendor_id": vid, "vendor": names.get(vid, vid), "invoice_no": inv, "year": year_label,
                    "invoice_date": row.get("date"), "amount": r.get("amount") or 0,
                    "cite": [{"doc_id": "ledger.csv", "row": row.get("_row")}] if row else []}
            if r["status"] == "HELD":
                held_by_reason.setdefault((vid, r.get("reason") or "HELD"), []).append(base)
                continue
            if r["status"] not in _PAYABLE or not r.get("due_date"):
                continue
            due, unpaid = _d(r["due_date"]), int(r.get("unpaid_amount") or 0)
            if unpaid <= 0:
                continue
            provisional = vid in email_vendors
            why = (f"accepted {_say(r['acceptance_date'])}, {r['credit_days']}-day limit, so due {_say(r['due_date'])}"
                   + ("; an email about this supplier may move the date (this is the earliest)" if provisional else ""))
            deductible = r["status"] != "CAPITAL"
            entry = {**base, "unpaid": unpaid, "due_date": r["due_date"], "days": (due - today).days,
                     "interest": int(r.get("s16_interest") or 0), "why": why, "provisional": provisional,
                     "acceptance_date": r["acceptance_date"], "credit_days": r["credit_days"]}
            headline["unpaid_total"] += unpaid
            headline["provisional"] += provisional
            if due < today:
                headline["overdue_amount"] += unpaid
                headline["overdue_count"] += 1
                headline["interest_accrued"] += entry["interest"]
                if closed:
                    action = (f"Pay now: interest is building up. Not deductible for {year_label}; deductible in the "
                              "year you pay it")
                elif deductible:
                    action = f"Pay before {_say(tax_end)}: if still unpaid then, it is not deductible for {year_label}"
                else:
                    action = "Pay now: interest is building up (a capital purchase, so no deduction is at stake)"
                items.append({**entry, "kind": "overdue", "key": f"overdue:{inv}:{r['due_date']}", "action": action})
            elif (due - today).days <= lead:
                headline["due_soon_amount"] += unpaid
                headline["due_soon_count"] += 1
                items.append({**entry, "kind": "due_soon", "key": f"due_soon:{inv}:{r['due_date']}",
                              "action": f"Pay by {_say(r['due_date'])} to stay within the legal limit"})
            else:
                upcoming.append({**entry, "kind": "upcoming"})
            if deductible and not closed and tax_end and due <= tax_end:
                headline["at_risk_year_end"] += unpaid
        for (vid, reason), group in sorted(held_by_reason.items()):
            headline["needs_evidence"] += len(group)
            invs = [g["invoice_no"] for g in group]
            need = RESOLVE_WITH.get(reason, "the missing evidence")
            m = master.get(vid, {})
            unknown_status = (reason == "MISSING_CERTIFICATE" and not m.get("udyam_number")
                              and not m.get("msme_flag"))
            if unknown_status:
                need = ("the supplier's Udyam certificate if they are a micro or small enterprise (no MSME details "
                        "are recorded for them); if you know they are not, mark them not MSME")
            if reason == "MISSING_ACCEPTANCE_DATE":
                earliest = min((g["invoice_date"] for g in group if g.get("invoice_date")), default=None)
                hint = (f" If goods arrived on the invoice date, the first deadline is "
                        f"{_say(_d(earliest) + timedelta(days=15))}." if earliest else "")
            else:
                hint = ""
            items.append({"kind": "needs_evidence", "key": f"held:{vid}:{reason}:{','.join(sorted(invs))}",
                          "vendor_id": vid, "vendor": names.get(vid, vid), "year": year_label, "reason": reason,
                          "can_mark_not_msme": unknown_status,
                          "invoices": invs, "amount": sum(g["amount"] for g in group),
                          "action": f"Send {need}.{hint}".rstrip("."),
                          "why": "the deadline can't be worked out from the evidence yet",
                          "cite": [c for g in group for c in g["cite"]][:5]})
        for vid in sorted(email_vendors):
            open_invoices = [i for i in items if i.get("vendor_id") == vid and i["kind"] in ("overdue", "due_soon")]
            open_invoices += [u for u in upcoming if u["vendor_id"] == vid]
            if not open_invoices:
                continue
            docs = sorted({f.split(" ")[1] for f in flag_text[vid] if len(f.split(" ")) > 1})
            items.append({"kind": "review_email", "key": f"email:{vid}:{','.join(docs)}", "vendor_id": vid,
                          "vendor": names.get(vid, vid), "year": year_label,
                          "invoices": sorted({i["invoice_no"] for i in open_invoices}),
                          "action": "Read the email(s): an objection or agreed terms would change the due date. The "
                                    "year-end review settles it",
                          "why": "found an email that looks like an objection or a change of terms",
                          "cite": [{"doc_id": d} for d in docs]})

    tax_year = first_pass_year(fp)
    if prior is not None:
        run(prior, first_pass_year(prior)["label"], closed=True)
    run(fp, tax_year["label"], closed=False)
    headline["tax_at_risk"] = apply_rate(headline["at_risk_year_end"], rate)
    order = {"overdue": 0, "due_soon": 1, "needs_evidence": 2, "review_email": 3}
    items.sort(key=lambda i: (order[i["kind"]], i.get("due_date") or "9999",
                              -(i.get("unpaid") or i.get("amount") or 0)))
    upcoming.sort(key=lambda u: u["due_date"])
    problems = [str(p) for p in fp.problems]
    return {"as_of": today.isoformat(), "tax_year": tax_year, "headline": headline, "items": items,
            "upcoming": upcoming[:100], "deadlines": deadlines(today, _d(tax_year["end"])),
            "counts": _counts(fp.result), "invoices": len(fp.result["invoices"]),
            "suppliers": len(fp.case.table("vendor_master.csv")),
            "problems": problems[:100], "fatal": [str(p) for p in fp.problems if p.fatal]}


def first_pass_year(fp) -> dict:  # noqa: ANN001
    ty = fp.case.config.get("tax_year") or {}
    start, end = str(ty.get("start", "")), str(ty.get("end", ""))
    return {"start": start, "end": end, "label": f"FY {start[:4]}-{end[2:4]}" if start and end else "this year"}


def _counts(result: dict) -> dict:
    out: dict[str, int] = {}
    for r in result["invoices"]:
        out[r["status"]] = out.get(r["status"], 0) + 1
    return out
