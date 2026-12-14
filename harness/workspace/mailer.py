"""Send an email, or keep it in the client's outbox when no mail server is configured.

Every message is written to ``<workspace>/outbox/`` first (the client and the app can always see what was sent), then
sent over SMTP if SMTP_HOST is set:

  SMTP_HOST, SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD, SMTP_FROM, SMTP_SECURITY (starttls | ssl | none)

Recipients come only from the client's own settings, never from a document or an email that arrived.
"""

from __future__ import annotations

import json
import os
import smtplib
import ssl
import uuid
from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from harness.workspace.store import Workspace, now

RESERVED = (".example", ".test", ".invalid", ".localhost", ".local")    # RFC 2606 / 6761: never deliverable


def undeliverable(to: list[str]) -> list[str]:
    """Addresses on reserved test domains (the demo client's): kept in the outbox, never handed to a mail server."""
    return [a for a in to if a.lower().rsplit("@", 1)[-1].endswith(RESERVED) or a.lower().endswith(("@example.com",
                                                                                                    "@example.org"))]


def smtp_configured() -> bool:
    return bool(os.environ.get("SMTP_HOST", "").strip())


def sender() -> str:
    return os.environ.get("SMTP_FROM") or os.environ.get("SMTP_USER") or "closedesk@localhost"


def build(to: list[str], subject: str, text: str, html: str | None = None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender()
    msg["To"] = ", ".join(to)
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="closedesk.local")
    msg["Auto-Submitted"] = "auto-generated"          # tells mail servers not to auto-reply to it
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg


def _send_smtp(msg: EmailMessage) -> None:
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT", "587"))
    security = os.environ.get("SMTP_SECURITY", "starttls").lower()
    user, password = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASSWORD")
    context = ssl.create_default_context()
    if security == "ssl":
        server: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=30, context=context)
    else:
        server = smtplib.SMTP(host, port, timeout=30)
    with server:
        if security == "starttls":
            server.starttls(context=context)
        if user and password:
            server.login(user, password)
        server.send_message(msg)


def deliver(ws: Workspace, kind: str, msg: EmailMessage, meta: dict | None = None,
            at: datetime | None = None) -> dict:
    """Write ``msg`` to the outbox, send it if SMTP is configured, and log the outcome.

    ``at`` is the moment the check ran (default: now); the record carries it so "already sent today" is judged
    on the same clock that decided to send."""
    at = at or now()
    out_dir = ws.root / "outbox"
    out_dir.mkdir(exist_ok=True)
    name = f"{at.strftime('%Y%m%d-%H%M%S')}-{kind}-{uuid.uuid4().hex[:4]}"
    (out_dir / f"{name}.eml").write_bytes(bytes(msg))
    record = {"name": name, "at": at.isoformat(timespec="seconds"), "kind": kind, "to": msg["To"],
              "subject": msg["Subject"],
              "sent": False, "note": "", **(meta or {})}
    reserved = undeliverable([a.strip() for a in str(msg["To"] or "").split(",") if a.strip()])
    if not smtp_configured():
        record["note"] = "no mail server is configured (SMTP_HOST), so it is kept here in the outbox"
    elif reserved:
        record["note"] = f"kept in the outbox: {', '.join(reserved)} is a test address that cannot receive mail"
    else:
        try:
            _send_smtp(msg)
            record["sent"] = True
        except (OSError, smtplib.SMTPException) as e:
            record["note"] = f"sending failed: {e.__class__.__name__}: {e}"
    with ws.lock(), (out_dir / "outbox.jsonl").open("a") as f:
        f.write(json.dumps(record) + "\n")
    return record


def outbox(ws: Workspace, limit: int = 50) -> list[dict]:
    p = ws.root / "outbox" / "outbox.jsonl"
    lines = p.read_text().splitlines() if p.exists() else []
    return [json.loads(x) for x in reversed(lines) if x.strip()][:limit]
