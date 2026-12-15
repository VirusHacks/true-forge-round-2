"""Reference implementation of RUBRIC.md section 3, written independently of the rules engine."""

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml


def _days(n: int) -> dt.timedelta:
    return dt.timedelta(days=n)


def _held_or_out(vendor: dict) -> tuple[str, str] | None:
    if vendor.get("quarantine"):
        return ("HELD", "QUARANTINED_DOCUMENT")
    cert = vendor.get("certificate")
    if not cert:
        declared_not_msme = str((vendor.get("master") or {}).get("msme_flag") or "").upper() == "N"
        return ("OUT_OF_SCOPE", "NOT_MICRO_SMALL") if declared_not_msme else ("HELD", "MISSING_CERTIFICATE")
    master_no = (vendor.get("master") or {}).get("udyam_number")
    if master_no and master_no != cert["udyam_number"]:
        return ("HELD", "ID_MISMATCH")
    if cert.get("gstin") and cert["gstin"] != vendor["gstin"]:
        return ("HELD", "ID_MISMATCH")
    if cert["category"] not in ("Micro", "Small"):
        return ("OUT_OF_SCOPE", "NOT_MICRO_SMALL")
    codes = [str(c) for c in cert["nic_codes"]]
    trade = sum(1 for c in codes if c[:2] in ("45", "46", "47") and c not in ("45200", "45403"))
    if trade == len(codes) and codes:
        return ("OUT_OF_SCOPE", "TRADER")
    if trade:
        return ("HELD", "MIXED_ACTIVITY")
    return None


def _terms(vendor: dict, po_no, accepted: dt.date):
    versions = []
    for po in vendor.get("pos", []):
        if po["po_no"] == po_no and (po["credit_days"], po["signed"]) not in versions:
            versions.append((po["credit_days"], po["signed"]))
    if len(versions) > 1:
        return None
    if not versions or not versions[0][1]:
        return 15
    days = versions[0][0]
    matching = [a for a in vendor.get("amendments", [])
                if a["po_no"] == po_no and a["signed"] and a["effective"] <= accepted]
    if matching:
        newest = max(a["effective"] for a in matching)
        choices = {a["credit_days"] for a in matching if a["effective"] == newest}
        if len(choices) > 1:
            return None
        days = choices.pop()
    return 45 if days > 45 else days


def expected_answers(card_path: str | Path) -> dict:
    """Return {'disallowed_total', 'tax_effect', 'invoices': {invoice_no: {...}}}."""
    card = yaml.safe_load(Path(card_path).read_text())
    start = card["tax_year_start"]
    year_end = dt.date(start.year + 1, 3, 31)
    as_of = card["as_of"]
    vendors = {v["id"]: v for v in card["vendors"]}
    invoices = [i for i in card["invoices"] if start <= i["date"] <= year_end]

    owed = {i["invoice_no"]: i["amount"] for i in invoices}
    for cn in card.get("credit_notes", []):
        if cn["date"] <= as_of and cn["reference"] in owed:
            owed[cn["reference"]] = max(0, owed[cn["reference"]] - cn["amount"])

    # Payments: walk them in date order; each pays its named invoice, then the oldest open ones.
    receipts = {no: [] for no in owed}
    left_on = dict(owed)
    for p in sorted(card.get("payments", []), key=lambda p: (p["date"], p["id"])):
        if p["date"] > as_of:
            continue
        cash = p["amount"]
        queue = sorted((i for i in invoices if i["vendor"] == p["vendor"]),
                       key=lambda i: (i["date"], i["invoice_no"]))
        named = [i for i in queue if i["invoice_no"] == p.get("reference")]
        for inv in named + [i for i in queue if i not in named]:
            no = inv["invoice_no"]
            if cash and left_on[no]:
                part = cash if cash < left_on[no] else left_on[no]
                left_on[no] -= part
                cash -= part
                receipts[no].append((p["date"], part))

    out = {}
    for inv in invoices:
        no, vendor = inv["invoice_no"], vendors[inv["vendor"]]
        row = {"status": None, "reason": None, "disallowed": 0}
        out[no] = row
        flag = _held_or_out(vendor)
        if flag:
            row["status"], row["reason"] = flag
            continue
        accepted = inv["received_on"]
        obj = inv.get("objection")
        if obj and _days(0) <= obj["raised_on"] - inv["received_on"] <= _days(15):
            if obj.get("removed_on") is None or obj["removed_on"] > as_of:
                row["status"], row["reason"] = "HELD", "OBJECTION_UNRESOLVED"
                continue
            accepted = obj["removed_on"]
        if vendor["certificate"]["registered_on"] > accepted:
            row["status"], row["reason"] = "OUT_OF_SCOPE", "REGISTERED_AFTER_ACCEPTANCE"
            continue
        days = _terms(vendor, inv.get("po_no"), accepted)
        if days is None:
            row["status"], row["reason"] = "HELD", "CONFLICTING_TERMS"
            continue
        due = accepted + _days(days)
        row["acceptance_date"], row["due_date"] = accepted, due
        ok = sum(a for when, a in receipts[no] if when <= year_end or when <= due)
        unpaid = owed[no] - sum(a for _, a in receipts[no])
        row["msmed_late"] = any(when > due for when, _ in receipts[no]) or (unpaid > 0 and as_of > due)
        if inv.get("expense_type") == "CAPITAL":
            row["status"] = "CAPITAL"
            continue
        row["disallowed"] = owed[no] - ok
        row["status"] = ("ALLOWED" if row["disallowed"] == 0
                         else "DISALLOWED" if ok == 0 else "PARTLY_DISALLOWED")

    total = sum(r["disallowed"] for r in out.values())
    tax = (Decimal(total) * Decimal(str(card["tax_rate"]))).quantize(Decimal(1), ROUND_HALF_UP)
    return {"disallowed_total": total, "tax_effect": int(tax), "invoices": out}
