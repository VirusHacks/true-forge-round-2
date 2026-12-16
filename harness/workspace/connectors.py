"""Bridges between a workspace and its domain pack, and the Tally sync itself.

The workspace code is domain-agnostic; the domain's ``workspace:`` module (domain.yaml) says how to name a PDF, how
Tally's books map to its tables, and what the daily watch reports. A domain without one still gets intake (PDFs are
stored as DOC_*, CSVs merge by their columns) and no Tally.
"""

from __future__ import annotations

from datetime import date

from harness.workspace import tally
from harness.workspace.store import Workspace, stamp, tax_year_of, today


def classify_pdf(ws: Workspace, text: str, filename: str) -> str:
    mod = ws.module
    return mod.classify_pdf(text, filename) if mod is not None and hasattr(mod, "classify_pdf") else "DOC"


def describe_prefix(ws: Workspace, prefix: str) -> str:
    return (getattr(ws.module, "PREFIX_LABEL", None) or {}).get(prefix, "document")


def _apply(ws: Workspace, parsed: dict, ingest_id: str) -> dict:
    mod = ws.module
    if mod is None or not hasattr(mod, "tally_rows"):
        raise ValueError("this domain has no Tally mapping")
    cfg = tally.load_config()
    mapped = mod.tally_rows(parsed["ledgers"], parsed["vouchers"], cfg, ws.settings, ws.table("grn.csv"),
                            ws.table("vendor_master.csv"))
    rows = mapped["rows"]
    tables = []
    for name in ("vendor_master.csv", "ledger.csv", "grn.csv"):        # suppliers first: rows refer to them
        if rows.get(name):
            tables.append({"table": name, "file": "Tally", **ws.merge_rows(name, rows[name], ingest_id)})
    attention = mapped["attention"] + [s for t in tables for s in t.get("skipped") or []]
    return {"tables": tables, "attention": attention, "notes": mapped["notes"],
            "counts": {"ledgers": len(parsed["ledgers"]), "vouchers": len(parsed["vouchers"])}}


def tally_import(ws: Workspace, data: bytes, ingest_id: str) -> dict | None:
    """A Tally XML export sent by email or uploaded. None when the XML is not from Tally."""
    parsed = tally.read_export(data)
    if parsed is None:
        return None
    return _apply(ws, parsed, ingest_id)


def sync_window(on: date) -> tuple[date, date]:
    """From the start of the previous tax year while its unpaid invoices still matter (April to October, before its
    tax audit), else from the start of this tax year, to today."""
    start, _ = tax_year_of(on)
    if on.month <= 10:
        start = date(start.year - 1, 4, 1)
    return start, on


def tally_probe(
    ws: Workspace,
    *,
    url: str | None = None,
    company: str | None = None,
    start: date | None = None,
    end: date | None = None,
    client: tally.TallyClient | None = None,
) -> dict:
    """Strictly read-only connection test and preview against TallyPrime or a Windows read-only proxy.

    Touches neither the remote Tally server nor the client's workspace files.
    """
    s = ws.settings["tally"]
    target_url = (url if url is not None else s.get("url", "")).strip()
    target_company = (company if company is not None else s.get("company", "")).strip()
    default_start, default_end = sync_window(today())
    s_date = start or default_start
    e_date = end or default_end
    if s_date > e_date:
        raise ValueError("start date cannot be after end date")
    cfg = tally.load_config()
    cli = client or tally.TallyClient(target_url, target_company, timeout=20)
    return cli.probe(cfg, s_date, e_date, auto_window=(start is None and end is None))


def tally_sync(
    ws: Workspace,
    client: tally.TallyClient | None = None,
    *,
    url: str | None = None,
    company: str | None = None,
    start: date | None = None,
    end: date | None = None,
    save_connection: bool = False,
) -> dict:
    """Read the client's suppliers and vouchers from Tally (read-only) and record what changed as one ingest."""
    s = ws.settings["tally"]
    target_url = (url if url is not None else s.get("url", "")).strip()
    target_company = (company if company is not None else s.get("company", "")).strip()
    ingest_id = ws.new_ingest_id()
    default_start, default_end = sync_window(today())
    s_date = start or default_start
    e_date = end or default_end
    if s_date > e_date:
        raise ValueError("start date cannot be after end date")
    try:
        cli = client or tally.TallyClient(target_url, target_company)
        cfg = tally.load_config()
        fetched = cli.fetch_smart(cfg, s_date, e_date, auto_window=(start is None and end is None))
        for fname, blob in fetched["raw"].items():
            ws.keep_original(ingest_id, fname, blob)
        out = _apply(ws, {"ledgers": fetched["ledgers"], "vouchers": fetched["vouchers"]}, ingest_id)
    except (tally.TallyError, ValueError) as e:
        ws.update_state("tally", last_error=str(e), last_attempt=stamp())
        return ws.add_ingest({"id": ingest_id, "at": stamp(), "source": "tally", "status": "failed",
                              "subject": f"Tally sync {s_date} to {e_date}", "added": [], "attention": [str(e)]})

    if save_connection and target_url:
        ws.save_settings({"tally": {"enabled": True, "url": cli.url,
                                    "company": fetched.get("company") or target_company}})
    ws.update_state("tally", last_sync=stamp(), last_attempt=stamp(), last_error="")
    rows = {t["table"]: {k: t[k] for k in ("added", "updated", "unchanged")} for t in out["tables"]}
    changed = any(r["added"] or r["updated"] for r in rows.values())
    ws.write_case_config()
    win = fetched["window"]
    attention = list(out["attention"]) + list(fetched.get("warnings") or [])
    notes = list(fetched.get("notes") or []) + list(out["notes"])
    return ws.add_ingest({
        "id": ingest_id,
        "at": stamp(),
        "source": "tally",
        "status": "needs_attention" if attention else "added" if changed else "nothing_new",
        "subject": f"Tally sync {win['start']} to {win['end']}: {out['counts']['vouchers']} vouchers, "
                   f"{out['counts']['ledgers']} ledgers",
        "added": [],
        "tables": out["tables"],
        "rows": rows,
        "attention": attention,
        "notes": notes,
        "meta": {"mode": fetched["mode"], "company": fetched["company"], "window": win,
                 "voucher_method": fetched["voucher_method"], "read_only": True},
    })
