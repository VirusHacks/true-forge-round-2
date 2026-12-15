"""Alert and weekly-summary emails from a workspace's latest check.

- Alerts: once a day at the client's hour, only when something is NEW (an invoice entering the due-soon window, one
  turning overdue, a hold, an email that may move a date). An alert is never sent twice for the same invoice and due
  date; if new evidence moves the date, that is new.
- Weekly summary: on the client's day, at the client's hour, whatever happened.

Plain words and one number first. Every figure is from the check (the rules engine), never written by a model.
"""

from __future__ import annotations

import html
import json
import os
from datetime import date, datetime

from harness.workspace import mailer
from harness.workspace.store import WEEKDAYS, Workspace, now, stamp

ALERT_KINDS = ("overdue", "due_soon", "needs_evidence", "review_email")
KIND_LABEL = {"overdue": "Overdue", "due_soon": "Due soon", "needs_evidence": "Document needed",
              "review_email": "Email to read"}


def inr(n: int | float | None) -> str:
    n = int(round(n or 0))
    sign, digits = ("-" if n < 0 else ""), str(abs(n))
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return f"{sign}₹" + ",".join([*groups, tail])


def day(iso: str | None) -> str:
    if not iso:
        return "—"
    return date.fromisoformat(str(iso)[:10]).strftime("%-d %b %Y")


def app_link(ws: Workspace) -> str:
    return f"{os.environ.get('APP_URL', 'http://localhost:3000').rstrip('/')}/clients/view?id={ws.id}"


# ---- what was already sent ---------------------------------------------------------------------------------------
def sent_keys(ws: Workspace) -> set[str]:
    p = ws.root / "alerts.jsonl"
    return {json.loads(x)["key"] for x in p.read_text().splitlines() if x.strip()} if p.exists() else set()


def _remember(ws: Workspace, keys: list[str], email_name: str) -> None:
    with ws.lock(), (ws.root / "alerts.jsonl").open("a") as f:
        for k in keys:
            f.write(json.dumps({"key": k, "at": stamp(), "email": email_name}) + "\n")


def new_alerts(ws: Workspace, status: dict) -> list[dict]:
    seen = sent_keys(ws)
    return [i for i in status.get("items", []) if i["kind"] in ALERT_KINDS and i["key"] not in seen]


def _sent_today(ws: Workspace, kind: str, on: date) -> bool:
    return any(r["kind"] == kind and r["at"][:10] == on.isoformat() for r in mailer.outbox(ws, 200))


# ---- composing ---------------------------------------------------------------------------------------------------
def _line(i: dict) -> tuple[str, str]:
    """One item as (text, html)."""
    if i["kind"] in ("overdue", "due_soon"):
        when = (f"{-i['days']} day{'s' if i['days'] != -1 else ''} ago" if i["days"] < 0
                else "today" if i["days"] == 0 else f"in {i['days']} day{'s' if i['days'] != 1 else ''}")
        head = f"{i['vendor']}, invoice {i['invoice_no']}: {inr(i['unpaid'])} due {day(i['due_date'])} ({when})"
        extra = f" Interest so far {inr(i['interest'])}." if i.get("interest") else ""
        detail = f"{i['action']}.{extra} Why: {i['why']}."
    elif i["kind"] == "needs_evidence":
        n = len(i["invoices"])
        head = f"{i['vendor']}: {'invoice' if n == 1 else f'{n} invoices'} {inr(i['amount'])} on hold"
        detail = f"{i['action']} ({', '.join(i['invoices'][:6])}{'…' if len(i['invoices']) > 6 else ''})"
    else:
        head = f"{i['vendor']}: an email may change a due date"
        detail = f"{i['action']}. Invoices: {', '.join(i['invoices'][:6])}"
    label = KIND_LABEL[i["kind"]]
    text = f"- {label}: {head}\n  {detail}"
    color = {"overdue": "#b3261e", "due_soon": "#1c2a35", "needs_evidence": "#a86b12", "review_email": "#5a6b78"}
    markup = (f'<tr><td style="padding:10px 0;border-bottom:1px solid #c9d6e2;vertical-align:top;'
              f'border-left:3px solid {color[i["kind"]]};padding-left:10px">{html.escape(head)}<br>'
              f'<span style="color:#5a6b78;font-size:13px">{html.escape(detail)}</span></td></tr>')
    return text, markup


def _wrap(ws: Workspace, title: str, lead: str, sections: list[tuple[str, list[dict]]],
          footer: list[str]) -> tuple[str, str]:
    name = ws.settings["name"]
    text = [f"{name}: {title}", "", lead, ""]
    body = [f'<div style="font-family:system-ui,Segoe UI,Arial,sans-serif;color:#1c2a35;max-width:640px">'
            f'<p style="margin:0;color:#5a6b78;font-size:13px">{html.escape(name)}</p>'
            f'<h1 style="font-size:20px;margin:4px 0 8px">{html.escape(title)}</h1>'
            f'<p style="font-size:16px;margin:0 0 16px">{html.escape(lead)}</p>']
    for heading, items in sections:
        if not items:
            continue
        text += [heading, *(_line(i)[0] for i in items), ""]
        body.append(f'<h2 style="font-size:14px;margin:18px 0 0;border-bottom:2px solid #1c2a35;padding-bottom:4px">'
                    f'{html.escape(heading)}</h2><table style="width:100%;border-collapse:collapse;font-size:14px">'
                    + "".join(_line(i)[1] for i in items) + "</table>")
    text += footer
    body += [f'<p style="font-size:13px;color:#5a6b78;margin-top:18px">{html.escape(f)}</p>' for f in footer]
    body.append("</div>")
    return "\n".join(text), "".join(body)


def _footer(ws: Workspace, status: dict) -> list[str]:
    h = status["headline"]
    ty = status["tax_year"]
    out = []
    if h["at_risk_year_end"]:
        out.append(f"If these stay unpaid on {day(ty['end'])}: {inr(h['at_risk_year_end'])} would not be deductible "
                   f"for {ty['label']} (tax {inr(h['tax_at_risk'])}).")
    out += [f"Open {ws.settings['name']} in MSME Close Desk: {app_link(ws)}",
            "Figures come from the documents and ledger you sent, checked by fixed rules (MSMED Act s.15 and s.16; "
            "Income-tax Act 2025 s.37(2)(g)). The year-end review confirms them. Reply is not monitored."]
    return out


def compose_alert(ws: Workspace, status: dict, items: list[dict]) -> mailer.EmailMessage:
    overdue = [i for i in items if i["kind"] == "overdue"]
    soon = [i for i in items if i["kind"] == "due_soon"]
    if overdue:
        title = f"{inr(sum(i['unpaid'] for i in overdue))} to MSME suppliers is overdue"
    elif soon:
        last = max(i["due_date"] for i in soon)
        title = f"Pay {inr(sum(i['unpaid'] for i in soon))} to MSME suppliers by {day(last)}"
    else:
        title = f"{len(items)} MSME item(s) need a document or a look"
    lead = (f"{len(overdue) + len(soon)} payment(s) and {len(items) - len(overdue) - len(soon)} other item(s) "
            f"since the last alert, as of {day(status['as_of'])}.")
    text, markup = _wrap(ws, title, lead, [
        ("Overdue", overdue), ("Due soon", soon),
        ("Documents needed", [i for i in items if i["kind"] == "needs_evidence"]),
        ("Emails to read", [i for i in items if i["kind"] == "review_email"])], _footer(ws, status))
    return mailer.build(ws.settings["alerts"]["recipients"], f"{ws.settings['name']}: {title}", text, markup)


def compose_weekly(ws: Workspace, status: dict) -> mailer.EmailMessage:
    h = status["headline"]
    items = status.get("items", [])
    week_ago = (now().timestamp() - 7 * 86400)
    arrived = [i for i in ws.ingests(500)
               if datetime.fromisoformat(i["at"]).timestamp() >= week_ago and i.get("status") != "held_sender"]
    held_mail = [i for i in ws.ingests(500) if i.get("status") == "held_sender"
                 and datetime.fromisoformat(i["at"]).timestamp() >= week_ago]
    title = f"Week of {day(status['as_of'])}: {inr(h['overdue_amount'] + h['due_soon_amount'])} to pay"
    lead = (f"Overdue {inr(h['overdue_amount'])} ({h['overdue_count']}), due in the next "
            f"{ws.settings['alerts']['lead_days']} days {inr(h['due_soon_amount'])} ({h['due_soon_count']}), "
            f"interest so far {inr(h['interest_accrued'])}, {h['needs_evidence']} invoice(s) waiting for a document.")
    nxt = status.get("deadlines", [])[:3]
    footer = [f"This week {len(arrived)} delivery(ies) came in (emails, uploads, Tally)."
              + (f" {len(held_mail)} email(s) from unknown senders are waiting for you to accept them." if held_mail
                 else ""),
              "Coming up: " + "; ".join(f"{d['name'].split(':')[0]} on {day(d['date'])}" for d in nxt) + "."
              if nxt else "", *_footer(ws, status)]
    text, markup = _wrap(ws, title, lead, [
        ("Overdue", [i for i in items if i["kind"] == "overdue"]),
        ("Due soon", [i for i in items if i["kind"] == "due_soon"]),
        ("Documents needed", [i for i in items if i["kind"] == "needs_evidence"]),
        ("Emails to read", [i for i in items if i["kind"] == "review_email"])], [f for f in footer if f])
    return mailer.build(ws.settings["alerts"]["recipients"], f"{ws.settings['name']}: {title}", text, markup)


# ---- deciding ----------------------------------------------------------------------------------------------------
def run_notifications(ws: Workspace, status: dict, at: datetime | None = None, force: str | None = None) -> list[dict]:
    """Send what is due now (``force``: "alerts" or "weekly" sends it now). Returns the outbox records written."""
    at = at or now()
    a = ws.settings["alerts"]
    if not a.get("recipients") and not a.get("webhook_url"):
        return [{"kind": force or "alerts", "skipped": "no alert recipients are set for this client"}]
    if a.get("paused") and not force:
        return [{"kind": "alerts", "skipped": "alerts are paused for this client"}]
    done: list[dict] = []
    on_time = at.hour >= int(a["send_hour"])
    fresh = new_alerts(ws, status)
    if force == "alerts" or (force is None and on_time and fresh and not _sent_today(ws, "alert", at.date())):
        if fresh:
            rec = mailer.deliver(ws, "alert", compose_alert(ws, status, fresh), {"items": len(fresh)}, at=at)
            _remember(ws, [i["key"] for i in fresh], rec["name"])
            done.append(rec)
        else:
            done.append({"kind": "alert", "skipped": "nothing new since the last alert"})
    weekly_due = WEEKDAYS[at.weekday()] == a["weekly_day"] and on_time and not _sent_today(ws, "weekly", at.date())
    if force == "weekly" or (force is None and weekly_due):
        rec = mailer.deliver(ws, "weekly", compose_weekly(ws, status), at=at)
        seen = sent_keys(ws)          # what the summary showed counts as told: no alert repeats it tomorrow
        _remember(ws, [i["key"] for i in status.get("items", []) if i["kind"] in ALERT_KINDS and i["key"] not in seen],
                  rec["name"])
        done.append(rec)
    return done
