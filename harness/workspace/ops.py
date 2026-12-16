"""Day-to-day invoice operations, 12-month FY tracking, and Neon-backed escalation notifications.

All operational state (notifications, acknowledgements, snoozes) persists to Neon Postgres or a local SQLite file
(``cd_notifications``) whenever ``DATABASE_URL`` is configured, and falls back transparently to a
per-workspace JSON file (``<workspace>/notifications.json``) in local no-login mode.

Day-to-day updates (1-click Mark Paid, Quick Add Invoice, Vision OCR Invoice Scan) write directly
into the client's living case tables (``live/ledger.csv``, ``live/vendor_master.csv``,
``live/grn.csv``) and re-run the deterministic daily check, keeping the living register, monthly
tracker, alerts, and year-end snapshot 100% in sync.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import threading
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from harness import auth
from harness.fintools.dates import parse_date
from harness.ingest import ocr
from harness.workspace.store import Workspace, now, stamp, tax_year_of, today

OPS_SCHEMA = """
create table if not exists cd_notifications (
  id text primary key,
  client_id text not null,
  rule_key text not null,
  kind text not null,
  severity text not null,
  invoice_no text not null default '',
  vendor_id text not null default '',
  vendor_name text not null default '',
  title text not null,
  body text not null,
  amount bigint not null default 0,
  interest_daily bigint not null default 0,
  due_date text not null default '',
  status text not null default 'unread',
  snooze_until timestamptz,
  meta jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (client_id, rule_key)
);
create index if not exists idx_cd_notifications_client_status
  on cd_notifications (client_id, status);
"""

_pg_ready = False
_pg_lock = threading.Lock()

_SEVERITY_RANK = {"critical": 0, "warning": 1, "info": 2}
_STATUS_RANK = {"unread": 0, "acked": 1, "snoozed": 2, "resolved": 3}

_GSTIN_RE = re.compile(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9])\b")
_UDYAM_RE = re.compile(r"\b(UDYAM-[A-Z]{2}-\d{2}-\d{7})\b", re.IGNORECASE)
_INV_NO_RE = re.compile(
    r"(?i)(?:tax\s+)?invoice\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-_]{2,35})"
)
_PO_NO_RE = re.compile(
    r"(?i)(?:p\.?o\.?|purchase\s+order)\s*(?:no\.?|number|#|ref\.?)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-_]{2,35})"
)
_DATE_LABELED_RE = re.compile(
    r"(?i)(?:invoice\s+date|bill\s+date|dated?)\s*[:\-]?\s*"
    r"(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})"
)
_AMT_LABELED_RE = re.compile(
    r"(?i)(?:taxable\s+(?:value|amount)|sub[\s\-]?total|total\s+(?:payable|amount|invoice\s+value)|grand\s+total|net\s+payable)"
    r"\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d{1,2})?)"
)
_MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _inr(n: int | float | None) -> str:
    v = int(round(n or 0))
    sign, digits = ("-" if v < 0 else ""), str(abs(v))
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return f"{sign}₹" + ",".join([*groups, tail])


def _nid(client_id: str, rule_key: str) -> str:
    return hashlib.sha256(f"{client_id}:{rule_key}".encode()).hexdigest()[:20]


def _use_pg() -> bool:
    return auth.enabled()


def _ensure_pg() -> bool:
    global _pg_ready
    if not _use_pg():
        return False
    if _pg_ready:
        return True
    with _pg_lock:
        if _pg_ready:
            return True
        try:
            auth.store().q(OPS_SCHEMA)
            _pg_ready = True
            return True
        except Exception:  # noqa: BLE001 - fall back to local JSON if Neon is unreachable
            return False


def _local_path(ws: Workspace) -> Path:
    return ws.root / "notifications.json"


def _load_local(ws: Workspace) -> dict[str, dict]:
    p = _local_path(ws)
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_local(ws: Workspace, rows: dict[str, dict]) -> None:
    tmp = ws.root / f".notifications.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp"
    tmp.write_text(json.dumps(rows, indent=1, sort_keys=True, default=str), encoding="utf-8")
    os.replace(tmp, _local_path(ws))


def _daily_interest(unpaid: int, bank_rate: float) -> int:
    if unpaid <= 0 or bank_rate <= 0:
        return 0
    return max(1, int(round(unpaid * (3.0 * bank_rate) / 365.0)))


def _build_alerts(ws: Workspace, status: dict, on: date) -> list[dict]:
    """Compute the statutory escalation ladder for one workspace from its latest deterministic check."""
    alerts: list[dict] = []
    s = ws.settings
    try:
        bank_rate = float(s.get("bank_rate", "0.0625"))
    except ValueError:
        bank_rate = 0.0625

    items = status.get("items") or []
    upcoming = status.get("upcoming") or []

    # 1. Invoice payment deadlines (T+1d Overdue, T-3d Urgent, T-10d Upcoming)
    for it in items:
        kind = it.get("kind")
        if kind == "overdue":
            inv = str(it.get("invoice_no") or "")
            due = str(it.get("due_date") or "")
            days_late = abs(int(it.get("days") or 0))
            unpaid = int(it.get("unpaid") or 0)
            interest = int(it.get("interest") or 0)
            daily = _daily_interest(unpaid, bank_rate)
            alerts.append({
                "rule_key": f"overdue:{inv}:{due}",
                "kind": "overdue",
                "severity": "critical",
                "invoice_no": inv,
                "vendor_id": str(it.get("vendor_id") or ""),
                "vendor_name": str(it.get("vendor") or ""),
                "title": f"Overdue ({days_late}d late): {it.get('vendor')} — {inv}",
                "body": (
                    f"{_inr(unpaid)} missed its legal due date ({due}). "
                    f"Statutory interest so far: {_inr(interest)} (~{_inr(daily)}/day). "
                    f"Pay now and click Mark Paid to protect your tax deduction."
                ),
                "amount": unpaid,
                "interest_daily": daily,
                "due_date": due,
                "meta": {"days": it.get("days"), "interest": interest, "action": it.get("action", "")},
            })
        elif kind == "due_soon":
            inv = str(it.get("invoice_no") or "")
            due = str(it.get("due_date") or "")
            days = int(it.get("days") or 0)
            unpaid = int(it.get("unpaid") or 0)
            if days <= 3:
                when = "today" if days == 0 else f"in {days}d"
                alerts.append({
                    "rule_key": f"due3:{inv}:{due}",
                    "kind": "due_soon_3",
                    "severity": "warning",
                    "invoice_no": inv,
                    "vendor_id": str(it.get("vendor_id") or ""),
                    "vendor_name": str(it.get("vendor") or ""),
                    "title": f"Pay {when}: {it.get('vendor')} — {inv}",
                    "body": (
                        f"{_inr(unpaid)} is due on {due}. Pay before the statutory deadline "
                        "to avoid s.16 compounding interest and keep the expense tax-deductible."
                    ),
                    "amount": unpaid,
                    "interest_daily": 0,
                    "due_date": due,
                    "meta": {"days": days, "action": it.get("action", "")},
                })
            else:
                alerts.append({
                    "rule_key": f"due10:{inv}:{due}",
                    "kind": "due_soon_10",
                    "severity": "info",
                    "invoice_no": inv,
                    "vendor_id": str(it.get("vendor_id") or ""),
                    "vendor_name": str(it.get("vendor") or ""),
                    "title": f"Due in {days}d: {it.get('vendor')} — {inv}",
                    "body": f"{_inr(unpaid)} falls due on {due}. Schedule this bill in your next payout batch.",
                    "amount": unpaid,
                    "interest_daily": 0,
                    "due_date": due,
                    "meta": {"days": days, "action": it.get("action", "")},
                })
        elif kind == "needs_evidence":
            invs = list(it.get("invoices") or [])
            alerts.append({
                "rule_key": str(it.get("key") or f"held:{it.get('vendor_id')}"),
                "kind": "missing_doc",
                "severity": "warning",
                "invoice_no": invs[0] if len(invs) == 1 else f"{len(invs)} bills",
                "vendor_id": str(it.get("vendor_id") or ""),
                "vendor_name": str(it.get("vendor") or ""),
                "title": f"Document needed: {it.get('vendor')}",
                "body": str(it.get("action") or "Upload the missing supplier certificate or purchase order."),
                "amount": int(it.get("amount") or 0),
                "interest_daily": 0,
                "due_date": "",
                "meta": {
                    "invoices": invs,
                    "reason": it.get("reason", ""),
                    "can_mark_not_msme": bool(it.get("can_mark_not_msme")),
                },
            })
        elif kind == "review_email":
            invs = list(it.get("invoices") or [])
            alerts.append({
                "rule_key": str(it.get("key") or f"email:{it.get('vendor_id')}"),
                "kind": "review_email",
                "severity": "info",
                "invoice_no": invs[0] if len(invs) == 1 else f"{len(invs)} bills",
                "vendor_id": str(it.get("vendor_id") or ""),
                "vendor_name": str(it.get("vendor") or ""),
                "title": f"Email may move due date: {it.get('vendor')}",
                "body": str(it.get("action") or "Read the supplier email to confirm objection or credit terms."),
                "amount": 0,
                "interest_daily": 0,
                "due_date": "",
                "meta": {"invoices": invs},
            })

    # Also catch upcoming bills within T-10d when client lead_days < 10
    for u in upcoming:
        days = int(u.get("days") or 99)
        if 0 <= days <= 10:
            inv = str(u.get("invoice_no") or "")
            due = str(u.get("due_date") or "")
            unpaid = int(u.get("unpaid") or 0)
            alerts.append({
                "rule_key": f"due10:{inv}:{due}",
                "kind": "due_soon_10",
                "severity": "info",
                "invoice_no": inv,
                "vendor_id": str(u.get("vendor_id") or ""),
                "vendor_name": str(u.get("vendor") or ""),
                "title": f"Due in {days}d: {u.get('vendor')} — {inv}",
                "body": f"{_inr(unpaid)} falls due on {due}. Plan payment before the statutory deadline.",
                "amount": unpaid,
                "interest_daily": 0,
                "due_date": due,
                "meta": {"days": days},
            })

    # 2. Monthly books freshness reminder (> 15 days since last ingest)
    ingests = ws.ingests(5)
    if ingests:
        try:
            last_dt = datetime.fromisoformat(str(ingests[0]["at"]))
            days_stale = (on - last_dt.date()).days
        except ValueError:
            days_stale = 0
        if days_stale > 15:
            alerts.append({
                "rule_key": f"stale_books:{on.strftime('%Y-%m')}",
                "kind": "stale_books",
                "severity": "info",
                "invoice_no": "",
                "vendor_id": "",
                "vendor_name": s.get("name", ws.id),
                "title": f"Monthly books update due ({days_stale}d since last update)",
                "body": (
                    f"No new bills, payments, or Tally sync arrived for {s.get('name', ws.id)} in {days_stale} days. "
                    "Upload this month's invoices or sync Tally so deadlines stay accurate."
                ),
                "amount": 0,
                "interest_daily": 0,
                "due_date": "",
                "meta": {"days_stale": days_stale},
            })

    # 3. Half-yearly MCA Form MSME-1 V3 filing window (Apr 10-30 for H2, Oct 10-31 for H1)
    msme1_due: date | None = None
    half_label = ""
    if on.month == 4 and 10 <= on.day <= 30:
        msme1_due = date(on.year, 4, 30)
        half_label = "H2 (Oct–Mar)"
    elif on.month == 10 and 10 <= on.day <= 31:
        msme1_due = date(on.year, 10, 31)
        half_label = "H1 (Apr–Sep)"
    if msme1_due and (status.get("headline", {}).get("overdue_count", 0) > 0 or status.get("invoices", 0) > 0):
        days_left = (msme1_due - on).days
        alerts.append({
            "rule_key": f"msme1:{msme1_due.isoformat()}",
            "kind": "msme1_window",
            "severity": "warning",
            "invoice_no": "Form MSME-1",
            "vendor_id": "",
            "vendor_name": s.get("name", ws.id),
            "title": f"Form MSME-1 {half_label} due in {days_left}d ({msme1_due.isoformat()})",
            "body": (
                f"The MCA Form MSME-1 V3 half-yearly return for {half_label} closes on {msme1_due.isoformat()}. "
                "Check all invoices overdue beyond 45 days before filing."
            ),
            "amount": int(status.get("headline", {}).get("overdue_amount") or 0),
            "interest_daily": 0,
            "due_date": msme1_due.isoformat(),
            "meta": {"half": half_label, "days": days_left},
        })

    return alerts


def _normalize_row(row: dict, client_name: str) -> dict:
    snooze = row.get("snooze_until")
    snooze_str = snooze.isoformat() if isinstance(snooze, datetime) else (str(snooze) if snooze else None)
    created = row.get("created_at")
    updated = row.get("updated_at")
    meta = row.get("meta")
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except ValueError:
            meta = {}
    return {
        "id": str(row["id"]),
        "client_id": str(row["client_id"]),
        "client_name": client_name,
        "rule_key": str(row["rule_key"]),
        "kind": str(row["kind"]),
        "severity": str(row["severity"]),
        "invoice_no": str(row.get("invoice_no") or ""),
        "vendor_id": str(row.get("vendor_id") or ""),
        "vendor_name": str(row.get("vendor_name") or ""),
        "title": str(row["title"]),
        "body": str(row["body"]),
        "amount": int(row.get("amount") or 0),
        "interest_daily": int(row.get("interest_daily") or 0),
        "due_date": str(row.get("due_date") or ""),
        "status": str(row.get("status") or "unread"),
        "snooze_until": snooze_str,
        "meta": meta if isinstance(meta, dict) else {},
        "created_at": created.isoformat() if isinstance(created, datetime) else str(created or ""),
        "updated_at": updated.isoformat() if isinstance(updated, datetime) else str(updated or ""),
    }


def sync_notifications(ws: Workspace, status: dict, on: date | None = None) -> list[dict]:
    """Reconcile active workspace alerts into Neon Postgres (or local notifications.json)."""
    on = on or today()
    computed = _build_alerts(ws, status, on)
    active_keys = {a["rule_key"] for a in computed}
    now_dt = now()
    now_iso = now_dt.isoformat(timespec="seconds")
    client_name = ws.settings.get("name", ws.id)

    if _ensure_pg():
        db = auth.store()
        # Wake any expired snoozes first
        db.q(
            "update cd_notifications set status = 'unread', snooze_until = null, updated_at = now() "
            "where client_id = %s and status = 'snoozed' and snooze_until is not null and snooze_until <= now()",
            (ws.id,),
        )
        for a in computed:
            nid = _nid(ws.id, a["rule_key"])
            db.q(
                "insert into cd_notifications "
                "(id, client_id, rule_key, kind, severity, invoice_no, vendor_id, vendor_name, "
                " title, body, amount, interest_daily, due_date, status, meta, updated_at) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'unread',%s::jsonb,now()) "
                "on conflict (client_id, rule_key) do update set "
                "  kind = excluded.kind, severity = excluded.severity, invoice_no = excluded.invoice_no, "
                "  vendor_id = excluded.vendor_id, vendor_name = excluded.vendor_name, "
                "  title = excluded.title, body = excluded.body, amount = excluded.amount, "
                "  interest_daily = excluded.interest_daily, due_date = excluded.due_date, "
                "  meta = excluded.meta, updated_at = now(), "
                "  status = case when cd_notifications.status = 'resolved' then 'unread' "
                "           else cd_notifications.status end",
                (
                    nid, ws.id, a["rule_key"], a["kind"], a["severity"], a["invoice_no"],
                    a["vendor_id"], a["vendor_name"], a["title"], a["body"], int(a["amount"]),
                    int(a["interest_daily"]), a["due_date"], json.dumps(a["meta"]),
                ),
            )
        # Resolve items that are no longer active (e.g. paid or document received)
        if active_keys:
            db.q(
                "update cd_notifications set status = 'resolved', updated_at = now() "
                "where client_id = %s and status != 'resolved' and not (rule_key = any(%s))",
                (ws.id, list(active_keys)),
            )
        else:
            db.q(
                "update cd_notifications set status = 'resolved', updated_at = now() "
                "where client_id = %s and status != 'resolved'",
                (ws.id,),
            )
        rows = db.q(
            "select * from cd_notifications where client_id = %s and status != 'resolved'",
            (ws.id,),
        ) or []
        return [_normalize_row(dict(r), client_name) for r in rows]

    # Local JSON fallback (zero DB required)
    with ws.lock():
        existing = _load_local(ws)
        by_key = {v["rule_key"]: v for v in existing.values()}
        updated: dict[str, dict] = {}

        for a in computed:
            nid = _nid(ws.id, a["rule_key"])
            prev = by_key.get(a["rule_key"])
            st = "unread"
            snooze_until = None
            created_at = now_iso
            if prev:
                created_at = prev.get("created_at") or now_iso
                st = prev.get("status") or "unread"
                snooze_until = prev.get("snooze_until")
                if st == "resolved":
                    st = "unread"
                    snooze_until = None
                elif st == "snoozed" and snooze_until:
                    try:
                        if datetime.fromisoformat(str(snooze_until)) <= now_dt:
                            st = "unread"
                            snooze_until = None
                    except ValueError:
                        st = "unread"
                        snooze_until = None
            updated[nid] = {
                "id": nid,
                "client_id": ws.id,
                **a,
                "status": st,
                "snooze_until": snooze_until,
                "created_at": created_at,
                "updated_at": now_iso,
            }

        # Keep resolved history (capped to last 80 resolved entries)
        resolved = []
        for _key, prev in existing.items():
            if prev.get("rule_key") not in active_keys:
                rec = {**prev, "status": "resolved", "updated_at": now_iso}
                resolved.append(rec)
        for rec in resolved[-80:]:
            updated[rec["id"]] = rec

        _save_local(ws, updated)
        return [_normalize_row(v, client_name) for v in updated.values() if v["status"] != "resolved"]


def list_notifications(workspaces: list[Workspace], include_resolved: bool = False) -> dict:
    """Return active notifications across all visible workspaces, sorted by urgency."""
    names = {w.id: w.settings.get("name", w.id) for w in workspaces}
    items: list[dict] = []
    storage = ("sqlite" if auth.is_sqlite() else "neon") if _ensure_pg() else "local"

    # Lazily sync any workspace that has status.json but no notifications yet
    if storage != "local":
        db = auth.store()
        cids = [w.id for w in workspaces]
        if cids:
            q_existing = "select distinct client_id from cd_notifications where client_id = any(%s)"
            existing_cids = {r["client_id"] for r in (db.q(q_existing, (cids,)) or [])}
            for w in workspaces:
                if w.id not in existing_cids and w.status():
                    sync_notifications(w, w.status() or {})
            db.q(
                "update cd_notifications set status = 'unread', snooze_until = null, updated_at = now() "
                "where client_id = any(%s) and status = 'snoozed' "
                "and snooze_until is not null and snooze_until <= now()",
                (cids,),
            )
            sql = "select * from cd_notifications where client_id = any(%s)"
            if not include_resolved:
                sql += " and status != 'resolved'"
            rows = db.q(sql, (cids,)) or []
            items = [_normalize_row(dict(r), names.get(r["client_id"], r["client_id"])) for r in rows]
    else:
        now_dt = now()
        for w in workspaces:
            if not _local_path(w).exists() and w.status():
                sync_notifications(w, w.status() or {})
            raw = _load_local(w)
            changed = False
            for rec in raw.values():
                if rec.get("status") == "snoozed" and rec.get("snooze_until"):
                    try:
                        if datetime.fromisoformat(str(rec["snooze_until"])) <= now_dt:
                            rec["status"] = "unread"
                            rec["snooze_until"] = None
                            changed = True
                    except ValueError:
                        pass
                if include_resolved or rec.get("status") != "resolved":
                    items.append(_normalize_row(rec, names[w.id]))
            if changed:
                with w.lock():
                    _save_local(w, raw)

    items.sort(key=lambda x: (
        _STATUS_RANK.get(x["status"], 9),
        _SEVERITY_RANK.get(x["severity"], 9),
        x["due_date"] or "9999-12-31",
        -x["amount"],
    ))
    unread = sum(1 for x in items if x["status"] == "unread")
    critical = sum(1 for x in items if x["status"] == "unread" and x["severity"] == "critical")
    return {
        "unread": unread,
        "critical": critical,
        "total": len(items),
        "storage": storage,
        "items": items[:150],
    }


def act_notification(ws: Workspace, nid: str, action: str, snooze_days: int = 2) -> dict:
    """Acknowledge, snooze, resolve, or mark unread one notification."""
    if action not in ("ack", "snooze", "resolve", "unread"):
        raise ValueError("action must be 'ack', 'snooze', 'resolve', or 'unread'")
    days = max(1, min(30, int(snooze_days or 2)))
    client_name = ws.settings.get("name", ws.id)
    status_map = {"ack": "acked", "snooze": "snoozed", "resolve": "resolved", "unread": "unread"}
    new_status = status_map[action]
    snooze_until = (now() + timedelta(days=days)).isoformat(timespec="seconds") if action == "snooze" else None

    if _ensure_pg():
        db = auth.store()
        row = db.q(
            "update cd_notifications set status = %s, snooze_until = %s::timestamptz, updated_at = now() "
            "where id = %s and client_id = %s returning *",
            (new_status, snooze_until, nid, ws.id),
            one=True,
        )
        if not row:
            raise KeyError(f"no notification {nid!r}")
        return _normalize_row(dict(row), client_name)

    with ws.lock():
        raw = _load_local(ws)
        if nid not in raw:
            raise KeyError(f"no notification {nid!r}")
        raw[nid]["status"] = new_status
        raw[nid]["snooze_until"] = snooze_until
        raw[nid]["updated_at"] = stamp()
        _save_local(ws, raw)
        return _normalize_row(raw[nid], client_name)


# ---- Day-to-day invoice operations -------------------------------------------------------------------------

def mark_invoice_paid(
    ws: Workspace,
    *,
    invoice_no: str,
    vendor_id: str | None = None,
    paid_date: str | None = None,
    amount: int | float | None = None,
    reference_utr: str = "",
) -> dict:
    """Record a payment against an invoice in live/ledger.csv and re-run the daily check."""
    from harness.workspace import check

    inv_no = str(invoice_no or "").strip()
    if not inv_no:
        raise ValueError("invoice_no is required")
    ledger = ws.table("ledger.csv")
    inv_row = next(
        (
            r for r in ledger
            if r.get("type") == "INVOICE"
            and r.get("doc_no") == inv_no
            and (not vendor_id or r.get("vendor_id") == vendor_id)
        ),
        None,
    )
    if inv_row is None:
        raise KeyError(f"no invoice {inv_no!r} in this client's ledger")

    vid = inv_row["vendor_id"]
    pdate_str = str(paid_date or today().isoformat()).strip()
    try:
        pdate = parse_date(pdate_str)
    except ValueError as e:
        raise ValueError(f"paid_date: {e}") from e

    # Default amount to remaining unpaid balance of this invoice
    if amount is None or str(amount).strip() == "":
        billed = int(round(float(inv_row.get("amount") or 0)))
        already_paid = sum(
            int(round(float(r.get("amount") or 0)))
            for r in ledger
            if r.get("vendor_id") == vid
            and r.get("type") in ("PAYMENT", "CREDIT_NOTE")
            and r.get("reference") == inv_no
        )
        amt = max(0, billed - already_paid) or billed
    else:
        try:
            amt = int(round(float(amount)))
        except (TypeError, ValueError) as e:
            raise ValueError("amount must be a positive number of rupees") from e
    if amt <= 0:
        raise ValueError("payment amount must be greater than ₹0")

    utr = str(reference_utr or "").strip()[:48]
    entry_id = f"PAY-UI-{uuid.uuid4().hex[:8].upper()}"
    ingest_id = ws.new_ingest_id()
    pay_row = {
        "entry_id": entry_id,
        "date": pdate.isoformat(),
        "vendor_id": vid,
        "type": "PAYMENT",
        "doc_no": utr or entry_id,
        "amount": str(amt),
        "reference": inv_no,
        "po_no": "",
        "expense_type": "",
    }
    res = ws.merge_rows("ledger.csv", [pay_row], ingest_id)
    vname = next((r["vendor_name"] for r in ws.table("vendor_master.csv") if r["vendor_id"] == vid), vid)
    note = f"UTR / ref: {utr}" if utr else "Marked paid in Close Desk"
    ws.add_ingest({
        "id": ingest_id,
        "at": stamp(),
        "source": "app",
        "status": "added",
        "subject": f"Marked {inv_no} ({vname}) paid — {_inr(amt)} on {pdate.isoformat()}",
        "added": [],
        "attention": [],
        "notes": [note],
        "rows": {"ledger.csv": {k: res[k] for k in ("added", "updated", "unchanged")}},
    })
    status = check.run_check(ws)
    return {
        "entry_id": entry_id,
        "invoice_no": inv_no,
        "vendor_id": vid,
        "vendor_name": vname,
        "amount": amt,
        "paid_date": pdate.isoformat(),
        "reference_utr": utr,
        "status": status,
    }


def _slug_vendor_id(name: str) -> str:
    clean = re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-")
    return ("V-" + (clean[:24] or uuid.uuid4().hex[:6].upper())).rstrip("-")


def add_manual_invoice(ws: Workspace, payload: dict[str, Any]) -> dict:
    """Add or update a supplier + invoice (+ optional GRN receipt date) directly in the living case."""
    from harness.workspace import check

    inv_no = str(payload.get("invoice_no") or "").strip()[:60]
    if not inv_no:
        raise ValueError("invoice number is required")

    raw_inv_date = str(payload.get("invoice_date") or "").strip()
    if not raw_inv_date:
        raise ValueError("invoice date is required")
    try:
        inv_date = parse_date(raw_inv_date)
    except ValueError as e:
        raise ValueError(f"invoice_date: {e}") from e

    raw_rec = str(payload.get("received_on") or "").strip()
    rec_date: date | None = None
    if raw_rec:
        try:
            rec_date = parse_date(raw_rec)
        except ValueError as e:
            raise ValueError(f"received_on: {e}") from e

    try:
        amt = int(round(float(payload.get("amount") or 0)))
    except (TypeError, ValueError) as e:
        raise ValueError("amount must be a positive number of rupees") from e
    if amt <= 0:
        raise ValueError("invoice amount must be greater than ₹0")

    expense_type = str(payload.get("expense_type") or "REVENUE").strip().upper()
    if expense_type not in ("REVENUE", "CAPITAL"):
        raise ValueError("expense_type must be REVENUE or CAPITAL")

    vendors = ws.table("vendor_master.csv")
    vid = str(payload.get("vendor_id") or "").strip()
    vname = str(payload.get("vendor_name") or "").strip()
    existing_vendor = None
    if vid:
        existing_vendor = next((v for v in vendors if v.get("vendor_id") == vid), None)
    if existing_vendor is None and vname:
        existing_vendor = next((v for v in vendors if v.get("vendor_name", "").lower() == vname.lower()), None)
    if existing_vendor is None and not vname:
        raise ValueError("supplier name or existing supplier is required")

    if existing_vendor:
        vid = existing_vendor["vendor_id"]
        vname = vname or existing_vendor["vendor_name"]
    else:
        base_vid = _slug_vendor_id(vname)
        known_ids = {v.get("vendor_id") for v in vendors}
        vid = base_vid
        n = 2
        while vid in known_ids:
            vid = f"{base_vid[:34]}-{n}"
            n += 1

    gstin = str(payload.get("gstin") or (existing_vendor or {}).get("gstin") or "").strip().upper()
    if gstin and not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]", gstin):
        raise ValueError(f"GSTIN {gstin!r} is not in the valid 15-character format")
    udyam = str(payload.get("udyam_number") or (existing_vendor or {}).get("udyam_number") or "").strip().upper()
    raw_flag = (
        payload.get("msme_flag")
        if payload.get("msme_flag") is not None
        else (existing_vendor or {}).get("msme_flag")
    )
    msme_flag = str(raw_flag or "").strip().upper()
    if msme_flag not in ("", "Y", "N"):
        raise ValueError("msme_flag must be 'Y', 'N', or blank")
    msme_cat = str(payload.get("msme_category") or (existing_vendor or {}).get("msme_category") or "").strip()
    if msme_cat and msme_cat.capitalize() in ("Micro", "Small", "Medium"):
        msme_cat = msme_cat.capitalize()
    elif msme_cat:
        msme_cat = ""
    if udyam and not msme_flag:
        msme_flag = "Y"

    po_no = str(payload.get("po_no") or "").strip()[:48]
    ingest_id = ws.new_ingest_id()
    rows_summary: dict[str, dict] = {}

    v_res = ws.merge_rows(
        "vendor_master.csv",
        [{
            "vendor_id": vid,
            "vendor_name": vname,
            "gstin": gstin,
            "udyam_number": udyam,
            "msme_flag": msme_flag,
            "msme_category": msme_cat,
        }],
        ingest_id,
    )
    rows_summary["vendor_master.csv"] = {k: v_res[k] for k in ("added", "updated", "unchanged")}

    entry_id = f"INV-UI-{uuid.uuid4().hex[:8].upper()}"
    l_res = ws.merge_rows(
        "ledger.csv",
        [{
            "entry_id": entry_id,
            "date": inv_date.isoformat(),
            "vendor_id": vid,
            "type": "INVOICE",
            "doc_no": inv_no,
            "amount": str(amt),
            "reference": "",
            "po_no": po_no,
            "expense_type": expense_type,
        }],
        ingest_id,
    )
    rows_summary["ledger.csv"] = {k: l_res[k] for k in ("added", "updated", "unchanged")}

    if rec_date is not None:
        g_res = ws.merge_rows(
            "grn.csv",
            [{
                "grn_no": f"GRN-UI-{inv_no}"[:60],
                "invoice_no": inv_no,
                "received_on": rec_date.isoformat(),
            }],
            ingest_id,
        )
        rows_summary["grn.csv"] = {k: g_res[k] for k in ("added", "updated", "unchanged")}

    ws.add_ingest({
        "id": ingest_id,
        "at": stamp(),
        "source": "app",
        "status": "added",
        "subject": f"Added invoice {inv_no} from {vname} — {_inr(amt)}",
        "added": [],
        "attention": [],
        "notes": [f"Goods received on {rec_date.isoformat()}" if rec_date else "No goods-receipt date entered yet"],
        "rows": rows_summary,
    })
    status = check.run_check(ws)
    return {
        "entry_id": entry_id,
        "vendor_id": vid,
        "vendor_name": vname,
        "invoice_no": inv_no,
        "amount": amt,
        "status": status,
    }


def _parse_invoice_fields(text: str, vendors: list[dict]) -> dict[str, Any]:
    """Deterministic regex extraction of candidate invoice fields for human confirmation (never blind auto-booking)."""
    gstins = _GSTIN_RE.findall(text.upper())
    udyam_m = _UDYAM_RE.search(text)
    inv_m = _INV_NO_RE.search(text)
    po_m = _PO_NO_RE.search(text)

    inv_date = ""
    date_m = _DATE_LABELED_RE.search(text)
    if date_m:
        try:
            inv_date = parse_date(date_m.group(1)).isoformat()
        except ValueError:
            inv_date = ""

    amount: int | None = None
    amt_matches = list(_AMT_LABELED_RE.finditer(text))
    if amt_matches:
        # Prefer "taxable" match if present (s.37(2)(g) tracks taxable value before GST), else last total
        taxable_m = next((m for m in amt_matches if "taxable" in m.group(0).lower()), amt_matches[-1])
        try:
            amount = int(round(float(taxable_m.group(1).replace(",", ""))))
        except ValueError:
            amount = None

    # Match against existing suppliers by GSTIN, Udyam, or vendor name
    matched = None
    for g in gstins:
        matched = next((v for v in vendors if v.get("gstin", "").upper() == g), None)
        if matched:
            break
    if matched is None and udyam_m:
        u = udyam_m.group(1).upper()
        matched = next((v for v in vendors if v.get("udyam_number", "").upper() == u), None)
    if matched is None:
        low = text.lower()
        for v in vendors:
            nm = (v.get("vendor_name") or "").strip()
            if len(nm) >= 5 and nm.lower() in low:
                matched = v
                break

    # Guess supplier name from first non-header line if no existing supplier matched
    guessed_name = matched["vendor_name"] if matched else ""
    if not guessed_name:
        for line in text.splitlines()[:12]:
            clean = line.strip()
            if (
                len(clean) >= 4
                and not re.match(r"(?i)^(tax\s+invoice|invoice|bill|original|duplicate|page\s+\d+|gstin|date)", clean)
                and not clean.isdigit()
            ):
                guessed_name = clean[:80]
                break

    udyam_val = (matched.get("udyam_number") if matched else "") or (udyam_m.group(1).upper() if udyam_m else "")
    return {
        "vendor_id": matched["vendor_id"] if matched else "",
        "vendor_name": guessed_name,
        "gstin": (matched.get("gstin") if matched else "") or (gstins[0] if gstins else ""),
        "udyam_number": udyam_val,
        "msme_flag": (matched.get("msme_flag") if matched else "") or ("Y" if udyam_m else ""),
        "invoice_no": inv_m.group(1).strip(".,;:") if inv_m else "",
        "invoice_date": inv_date,
        "received_on": inv_date,
        "amount": amount or "",
        "po_no": po_m.group(1).strip(".,;:") if po_m else "",
        "expense_type": "REVENUE",
    }


def scan_invoice_document(ws: Workspace, filename: str, data: bytes) -> dict:
    """Read an uploaded PDF or photo invoice (via pypdf or TrueForge Vision OCR) and pre-fill editable fields."""
    ext = Path(filename or "invoice.pdf").suffix.lower()
    if ext not in (".pdf", ".png", ".jpg", ".jpeg", ".webp"):
        raise ValueError("upload a PDF or a photo (.png, .jpg, .webp) of the invoice")

    text = ""
    ocr_meta: dict | None = None
    warnings: list[str] = []

    if ext == ".pdf":
        try:
            text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
        except Exception:  # noqa: BLE001
            text = ""
        if not text.strip():
            res = ocr.ocr_bytes(filename, data, "application/pdf")
            if res:
                text = "\n".join(res.get("pages") or [])
                ocr_meta = {
                    "engine": res.get("engine"),
                    "agent": res.get("agent"),
                    "model": res.get("model"),
                    "session_id": res.get("session_id"),
                    "cached": bool(res.get("cached")),
                    "cost_usd": res.get("cost_usd", 0.0),
                }
            else:
                warnings.append(
                    "Could not extract text from this scanned PDF (check that TrueForge is running for Vision OCR). "
                    "You can still fill the invoice fields manually below."
                )
    else:
        mime = ocr.IMAGE_MIMES.get(ext, "image/png")
        res = ocr.ocr_bytes(filename, data, mime)
        if res:
            text = "\n".join(res.get("pages") or [])
            ocr_meta = {
                "engine": res.get("engine"),
                "agent": res.get("agent"),
                "model": res.get("model"),
                "session_id": res.get("session_id"),
                "cached": bool(res.get("cached")),
                "cost_usd": res.get("cost_usd", 0.0),
            }
        else:
            warnings.append(
                "Vision OCR could not read this photo (check that TrueForge is running or try a clearer image). "
                "You can still fill the invoice fields manually below."
            )

    extracted = _parse_invoice_fields(text, ws.table("vendor_master.csv"))
    if text.strip() and not extracted["invoice_no"]:
        warnings.append("Invoice number wasn't auto-detected — please check and fill it in before saving.")
    if text.strip() and not extracted["amount"]:
        warnings.append("Taxable amount wasn't auto-detected — please verify the amount (before GST) before saving.")

    return {
        "filename": filename,
        "ocr_used": ocr_meta is not None,
        "ocr_meta": ocr_meta,
        "extracted": extracted,
        "raw_text": text[:2400],
        "warnings": warnings,
    }


# ---- 12-month Financial Year Compliance Tracker ------------------------------------------------------------

def monthly_summary(ws: Workspace, on: date | None = None) -> dict:
    """Build the 12-month FY calendar (Apr -> Mar), Form MSME-1 H1/H2 readiness, and supplier list."""
    from harness.workspace import check

    on = on or today()
    status = ws.status() or check.run_check(ws, on=on)
    fy_start, fy_end = tax_year_of(on)
    fy_label = f"FY {fy_start.year}-{str(fy_end.year)[2:]}"

    # Build Apr..Mar month buckets
    months_order: list[tuple[int, int]] = [(fy_start.year, m) for m in range(4, 13)] + [
        (fy_end.year, m) for m in range(1, 4)
    ]
    buckets: dict[str, dict[str, Any]] = {}
    for y, m in months_order:
        mk = f"{y:04d}-{m:02d}"
        is_current = (y == on.year and m == on.month)
        is_future = (y > on.year or (y == on.year and m > on.month))
        buckets[mk] = {
            "month": mk,
            "label": _MONTH_NAMES[m - 1],
            "year": y,
            "half": "H1" if 4 <= m <= 9 else "H2",
            "invoices": 0,
            "billed": 0,
            "unpaid": 0,
            "overdue_count": 0,
            "overdue_amount": 0,
            "due_soon_count": 0,
            "held_count": 0,
            "status": "empty",
            "is_current": is_current,
            "is_future": is_future,
        }

    # Map invoice_no -> month_key from ledger.csv
    inv_month: dict[str, str] = {}
    ledger = ws.table("ledger.csv")
    for r in ledger:
        if r.get("type") != "INVOICE" or not r.get("date"):
            continue
        d_str = str(r["date"])[:10]
        mk = d_str[:7]
        inv_month[r.get("doc_no", "")] = mk
        if mk in buckets:
            buckets[mk]["invoices"] += 1
            with contextlib.suppress(ValueError):
                buckets[mk]["billed"] += int(round(float(r.get("amount") or 0)))

    # Overlay open overdue / due_soon / upcoming / held counts from deterministic watch status
    for it in status.get("items") or []:
        kind = it.get("kind")
        if kind == "overdue":
            mk = str(it.get("invoice_date") or "")[:7] or inv_month.get(it.get("invoice_no", ""), "")
            if mk in buckets:
                buckets[mk]["overdue_count"] += 1
                buckets[mk]["overdue_amount"] += int(it.get("unpaid") or 0)
                buckets[mk]["unpaid"] += int(it.get("unpaid") or 0)
        elif kind == "due_soon":
            mk = str(it.get("invoice_date") or "")[:7] or inv_month.get(it.get("invoice_no", ""), "")
            if mk in buckets:
                buckets[mk]["due_soon_count"] += 1
                buckets[mk]["unpaid"] += int(it.get("unpaid") or 0)
        elif kind == "needs_evidence":
            for inv in it.get("invoices") or []:
                mk = inv_month.get(inv, "")
                if mk in buckets:
                    buckets[mk]["held_count"] += 1

    for u in status.get("upcoming") or []:
        mk = str(u.get("invoice_date") or "")[:7] or inv_month.get(u.get("invoice_no", ""), "")
        if mk in buckets:
            buckets[mk]["unpaid"] += int(u.get("unpaid") or 0)

    for b in buckets.values():
        if b["overdue_count"] > 0:
            b["status"] = "overdue"
        elif b["due_soon_count"] > 0:
            b["status"] = "due_soon"
        elif b["held_count"] > 0:
            b["status"] = "held"
        elif b["invoices"] > 0:
            b["status"] = "clear"
        else:
            b["status"] = "empty"

    months_list = list(buckets.values())
    h1_months = [m for m in months_list if m["half"] == "H1"]
    h2_months = [m for m in months_list if m["half"] == "H2"]

    def _half_summary(half: str, period: str, due: date, ms: list[dict]) -> dict:
        ov_cnt = sum(m["overdue_count"] for m in ms)
        ov_amt = sum(m["overdue_amount"] for m in ms)
        held_cnt = sum(m["held_count"] for m in ms)
        invs = sum(m["invoices"] for m in ms)
        if ov_cnt > 0:
            state = "action_needed"
        elif held_cnt > 0:
            state = "verify_docs"
        elif invs == 0:
            state = "no_bills_yet"
        else:
            state = "clear"
        return {
            "half": half,
            "period": period,
            "due_date": due.isoformat(),
            "days_to_due": (due - on).days,
            "invoices": invs,
            "overdue_count": ov_cnt,
            "overdue_amount": ov_amt,
            "held_count": held_cnt,
            "state": state,
        }

    vendors = [
        {
            "vendor_id": r.get("vendor_id", ""),
            "vendor_name": r.get("vendor_name", ""),
            "gstin": r.get("gstin", ""),
            "udyam_number": r.get("udyam_number", ""),
            "msme_flag": r.get("msme_flag", ""),
            "msme_category": r.get("msme_category", ""),
        }
        for r in ws.table("vendor_master.csv")
    ]
    vendors.sort(key=lambda v: v["vendor_name"].lower())

    return {
        "tax_year": {"start": fy_start.isoformat(), "end": fy_end.isoformat(), "label": fy_label},
        "as_of": on.isoformat(),
        "months": months_list,
        "msme1": {
            "h1": _half_summary("H1", f"Apr–Sep {fy_start.year}", date(fy_start.year, 10, 31), h1_months),
            "h2": _half_summary("H2", f"Oct {fy_start.year}–Mar {fy_end.year}", date(fy_end.year, 4, 30), h2_months),
        },
        "vendors": vendors,
    }
