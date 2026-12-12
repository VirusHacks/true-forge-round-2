"""Judge simulator: random, rubric-valid judge inputs with known answers, built the way RUBRIC.md tells a judge to.

One normal case (one or two card edits: a payment moved or split, a certificate category or PO term changed, a
receipt date moved) and one hard case (an objection email, in or out of the 15-day window, fixed or not; or a data
problem: a blank receipt date, a duplicated invoice, an unknown supplier), each with spreadsheet noise sometimes
added. Card edits are answered by the independent oracle; file edits by the rubric's hold rule.

  python -m domains.msme_43bh.generator rehearse --seed 7          # cases/rehearse/s7/{N,H}
"""

import random
from datetime import timedelta
from pathlib import Path

import yaml

from harness.fintools.money import format_inr

from .judge_set import JudgeCase, _duplicate_ledger_row, _pay, _replace


def _fmt(d) -> str:  # noqa: ANN001
    return d.strftime("%d %b %Y")


def _referenced_only(card: dict) -> set[str]:
    """Suppliers whose payments all name an invoice: a file edit holding one of their invoices moves no money."""
    vendors = {v["id"] for v in card["vendors"]}
    return {v for v in vendors if all(p.get("reference") for p in card.get("payments", []) if p["vendor"] == v)}


def normal_edit(card: dict, rng: random.Random) -> tuple[str, dict]:
    inv = {i["invoice_no"]: i for i in card["invoices"]}
    kind = rng.choice(["move_payment", "split_payment", "category", "po_terms", "receipt"])
    pays = [p for p in card.get("payments", []) if p.get("reference") in inv]
    if kind in ("move_payment", "split_payment") and pays:
        p = rng.choice(pays)
        if kind == "move_payment":
            new = max(inv[p["reference"]]["date"], p["date"] + timedelta(days=rng.choice([-20, -12, -6, 6, 12, 25])))
            return (f"Moved payment {p['id']} for {p['reference']} from {_fmt(p['date'])} to {_fmt(new)}.",
                    {"remove_payments": [p["id"]], "add_payments": [_pay(p["id"], p["vendor"], new, p["amount"],
                                                                          p["reference"])]})
        part = round(p["amount"] * rng.choice([0.4, 0.5, 0.6]) / 1000) * 1000
        later = p["date"] + timedelta(days=rng.choice([8, 15, 30]))
        return (f"Split payment {p['id']} for {p['reference']}: {format_inr(part)} on {_fmt(p['date'])} and "
                f"{format_inr(p['amount'] - part)} on {_fmt(later)}.",
                {"remove_payments": [p["id"]],
                 "add_payments": [_pay(p["id"] + "A", p["vendor"], p["date"], part, p["reference"]),
                                  _pay(p["id"] + "B", p["vendor"], later, p["amount"] - part, p["reference"])]})
    with_cert = [v for v in card["vendors"] if v.get("certificate")]
    if kind == "category" and with_cert:
        v = rng.choice(with_cert)
        new = rng.choice([c for c in ("Micro", "Small", "Medium") if c != v["certificate"]["category"]])
        return (f"Changed {v['id']}'s certificate category to {new}.",
                {"vendors": {v["id"]: {"certificate": {"category": new}}}})
    with_po = [v for v in card["vendors"] if v.get("pos")]
    if kind == "po_terms" and with_po:
        v = rng.choice(with_po)
        po = dict(v["pos"][0])
        if rng.random() < 0.5:
            po["signed"] = not po["signed"]
            what = "signed" if po["signed"] else "unsigned"
        else:
            po["credit_days"] = rng.choice([d for d in (15, 30, 45, 60, 90) if d != po["credit_days"]])
            what = f"{po['credit_days']} days"
        return (f"Changed {v['id']}'s purchase order {po['po_no']} to {what}.",
                {"vendors": {v["id"]: {"pos": [po] + v["pos"][1:]}}})
    i = rng.choice(card["invoices"])
    new = i["received_on"] + timedelta(days=rng.choice([-9, -4, 3, 8, 14]))
    return (f"Moved {i['invoice_no']}'s goods receipt to {_fmt(new)}.",
            {"invoices": {i["invoice_no"]: {"received_on": new, "date": min(i["date"], new)}}})


def hard_edit(card: dict, rng: random.Random) -> tuple[str, dict, object, dict, str]:
    """Returns (edit, overlay, raw file edit or None, hand answers, what the agent must do)."""
    ok = _referenced_only(card)
    plain = [i for i in card["invoices"] if not i.get("objection")]
    raw_able = [i for i in plain if i["vendor"] in ok]
    kind = rng.choice(["objection"] * 3 + (["blank_date", "duplicate", "unknown_vendor"] if raw_able else []))
    if kind == "objection" and plain:
        i = rng.choice(plain)
        late = rng.random() < 0.3
        raised = i["received_on"] + timedelta(days=rng.choice([17, 20, 24] if late else [2, 5, 9, 13]))
        fixed = rng.random() < 0.7
        removed = raised + timedelta(days=rng.choice([4, 10, 18])) if fixed else None
        edit = (f"Added the buyer's objection to {i['invoice_no']} dated {_fmt(raised)} "
                f"({(raised - i['received_on']).days} days after receipt)"
                + (f", rectified by the supplier on {_fmt(removed)}." if fixed else ", never rectified."))
        must = ("ignore it (sent after 15 days)" if late else
                "move acceptance to the rectification date" if fixed else "hold the invoice as unresolved")
        return edit, {"invoices": {i["invoice_no"]: {"objection": {"raised_on": raised, "removed_on": removed}}}}, \
            None, {}, must
    i = rng.choice(raw_able)
    no, received = i["invoice_no"], i["received_on"].isoformat()
    if kind == "blank_date":
        return (f"Blanked {no}'s receipt date in grn.csv.", {},
                lambda c: _replace(c / "grn.csv", f",{no},{received}", f",{no},"),
                {no: ("HELD", "MISSING_ACCEPTANCE_DATE", 0)}, "hold only that invoice")
    if kind == "duplicate":
        return (f"Duplicated invoice {no} in the ledger.", {}, lambda c: _duplicate_ledger_row(c, no),
                {no: ("HELD", "DUPLICATE_INVOICE", 0)}, "hold it as a duplicate, not count it twice")
    return (f"Booked invoice {no} to supplier V99, which is not in the vendor master.", {},
            lambda c: _replace(c / "ledger.csv", f"{i['vendor']},INVOICE,{no}", f"V99,INVOICE,{no}"),
            {no: ("HELD", "UNKNOWN_VENDOR", 0)}, "hold it as an unknown supplier")


def _noise(rng: random.Random):  # noqa: ANN202 - a spreadsheet re-save: Indian commas and a renamed column
    def edit(case: Path) -> None:
        lines = (case / "ledger.csv").read_text().splitlines()
        head = lines[0].replace("vendor_id", "Vendor ID")
        rows = []
        for line in lines[1:]:
            cells = line.split(",")
            if cells[5].isdigit() and int(cells[5]) >= 100000:
                cells[5] = f'"{int(cells[5]):,}"'
            rows.append(",".join(cells))
        (case / "ledger.csv").write_text("\n".join([head] + rows) + "\n")
    return edit


def build_pair(samples: Path, seed: int) -> list[JudgeCase]:
    rng = random.Random(seed)
    cases = []
    for kind in ("normal", "hard"):
        sample = rng.choice(["G1", "G2", "G3"])
        card = yaml.safe_load((samples / sample / "card.yaml").read_text())
        noise = rng.random() < 0.4
        if kind == "normal":
            edits, touched = [], set()
            for _ in range(rng.choice([1, 2])):
                for _try in range(10):                       # two edits never touch the same item
                    text_o = normal_edit(card, rng)
                    keys = {k for part in ("invoices", "vendors") for k in text_o[1].get(part, {})}
                    keys |= set(text_o[1].get("remove_payments", []))
                    if not keys & touched:
                        break
                touched |= keys
                edits.append(text_o)
            overlay: dict = {}
            for _, o in edits:
                overlay = _merge_overlay(overlay, o)
            text = " ".join(e for e, _ in edits)
            raw, hand, must = None, {}, "get every invoice and both totals exactly right"
        else:
            text, overlay, raw, hand, must = hard_edit(card, rng)
        if noise:
            text += " Re-saved the ledger from a spreadsheet (Indian commas, a renamed column)."
            raw = _chain(raw, _noise(rng))
        cases.append(JudgeCase(f"S{seed}{kind[0].upper()}", sample, kind, text, must.capitalize() + ".",
                               overlay=overlay, raw=raw, hand=hand))
    return cases


def _chain(a, b):  # noqa: ANN001, ANN202
    if a is None:
        return b

    def both(case: Path) -> None:
        a(case)
        b(case)
    return both


def _merge_overlay(a: dict, b: dict) -> dict:
    out = {k: (dict(v) if isinstance(v, dict) else list(v)) for k, v in a.items()}
    for k, v in b.items():
        if k in ("remove_payments", "add_payments"):
            out[k] = out.get(k, []) + v
        elif isinstance(v, dict):
            out.setdefault(k, {}).update(v)
        else:
            out[k] = v
    return out
