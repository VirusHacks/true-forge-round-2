"""Send an email or webhook alert, or keep it in the client's outbox when no mail server is configured.

Every message is written to ``<workspace>/outbox/`` first (the client and the app can always see what was sent), then
sent via:
- Resend API if RESEND_API_KEY is set (3rd-party transactional email, zero SMTP boilerplate), OR
- SMTP if SMTP_HOST is set: SMTP_HOST, SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD, SMTP_FROM, SMTP_SECURITY

Optional Slack / WhatsApp / Teams webhook delivery is supported via ``alerts.webhook_url`` with strict SSRF checks.
Recipients come only from the client's own settings, never from a document or an email that arrived.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import smtplib
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from harness.workspace.store import Workspace, now

RESERVED = (".example", ".test", ".invalid", ".localhost", ".local")    # RFC 2606 / 6761: never deliverable
_BLOCKED_WEBHOOK_HOSTS = {"localhost", "trueforge", "harness", "router", "metadata",
                          "metadata.google.internal", "instance-data"}


def _check_public_ip(ip_raw: str) -> None:
    ip = ipaddress.ip_address(ip_raw)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        raise ValueError(f"webhook URL cannot point to a private, loopback, or metadata IP ({ip_raw})")


def validate_webhook_url(url: str, resolve_dns: bool = False) -> str:
    """Validate an alert webhook URL (Slack / Teams / WhatsApp) and block SSRF to internal/private addresses."""
    raw = (url or "").strip()
    if not raw:
        return ""
    if not re.match(r"^https://", raw):
        raise ValueError("webhook URL must start with https://")
    parsed = urllib.parse.urlparse(raw)
    host = (parsed.hostname or "").lower()
    if not host or parsed.username or parsed.password:
        raise ValueError("invalid webhook URL")
    if host in _BLOCKED_WEBHOOK_HOSTS or host.endswith((".local", ".internal")):
        raise ValueError(f"webhook host {host!r} is an internal service, not an external webhook")
    try:
        _check_public_ip(host)
    except ValueError as e:
        if "cannot point to" in str(e):
            raise
        if resolve_dns:
            try:
                port = parsed.port or 443
                for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
                    _check_public_ip(str(info[4][0]))
            except OSError:
                pass
    return raw


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN201
        raise ValueError(f"webhook refused HTTP {code} redirect")


_WEBHOOK_OPENER = urllib.request.build_opener(_NoRedirect)


def undeliverable(to: list[str]) -> list[str]:
    """Addresses on reserved test domains (the demo client's): kept in the outbox, never handed to a mail server."""
    return [a for a in to if a.lower().rsplit("@", 1)[-1].endswith(RESERVED) or a.lower().endswith(("@example.com",
                                                                                                    "@example.org"))]


def resend_configured() -> bool:
    return bool(os.environ.get("RESEND_API_KEY", "").strip())


def mail_provider() -> str | None:
    if resend_configured():
        return "resend"
    if os.environ.get("SMTP_HOST", "").strip():
        return "smtp"
    return None


def smtp_configured() -> bool:
    return mail_provider() is not None


def sender() -> str:
    return (
        os.environ.get("RESEND_FROM")
        or os.environ.get("SMTP_FROM")
        or os.environ.get("SMTP_USER")
        or "MSME Close Desk <onboarding@resend.dev>"
    )


def _send_resend(msg: EmailMessage) -> None:
    api_key = os.environ["RESEND_API_KEY"].strip()
    recipients = [a.strip() for a in str(msg["To"] or "").split(",") if a.strip()]
    text_part = msg.get_body(("plain",))
    html_part = msg.get_body(("html",))
    payload: dict = {
        "from": str(msg["From"] or sender()),
        "to": recipients,
        "subject": str(msg["Subject"] or ""),
        "text": text_part.get_content() if text_part else "",
    }
    if html_part:
        payload["html"] = html_part.get_content()
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "msme-close-desk/2.0",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        if r.status >= 400:
            raise OSError(f"Resend API returned HTTP {r.status}")


def send_webhook(url: str, title: str, text: str, client_name: str, extra: dict | None = None) -> tuple[bool, str]:
    """Dispatch a Slack/Teams/WhatsApp-compatible JSON alert webhook with SSRF protection."""
    clean = validate_webhook_url(url, resolve_dns=True)
    if not clean:
        return False, ""
    payload = {
        "text": f"*{client_name}* — {title}\n{text[:1800]}",
        "client": client_name,
        "title": title,
        **(extra or {}),
    }
    req = urllib.request.Request(
        clean,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "msme-close-desk/2.0"},
    )
    try:
        with _WEBHOOK_OPENER.open(req, timeout=15) as r:
            return (200 <= r.status < 300), f"HTTP {r.status}"
    except Exception as e:  # noqa: BLE001
        return False, f"webhook failed: {e.__class__.__name__}: {e}"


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
    provider = mail_provider()
    record = {"name": name, "at": at.isoformat(timespec="seconds"), "kind": kind, "to": msg["To"],
              "subject": msg["Subject"], "provider": provider or "outbox",
              "sent": False, "note": "", **(meta or {})}
    recipients = [a.strip() for a in str(msg["To"] or "").split(",") if a.strip()]
    reserved = undeliverable(recipients)
    if not recipients:
        record["note"] = "no email recipients configured; dispatched to webhook/outbox only"
    elif not provider:
        record["note"] = "no mail provider (RESEND_API_KEY or SMTP_HOST) is configured, so it is kept in the outbox"
    elif reserved:
        record["note"] = f"kept in the outbox: {', '.join(reserved)} is a test address that cannot receive mail"
    else:
        try:
            if provider == "resend":
                _send_resend(msg)
            else:
                _send_smtp(msg)
            record["sent"] = True
        except (OSError, smtplib.SMTPException, urllib.error.URLError) as e:
            record["note"] = f"sending failed ({provider}): {e.__class__.__name__}: {e}"
    webhook_url = str((ws.settings.get("alerts") or {}).get("webhook_url") or "").strip()
    if webhook_url:
        text_body = msg.get_body(("plain",))
        ok, wnote = send_webhook(
            webhook_url,
            str(msg["Subject"] or kind),
            text_body.get_content() if text_body else "",
            ws.settings.get("name", ws.id),
            {"kind": kind, "client_id": ws.id},
        )
        record["webhook_sent"] = ok
        if not ok and wnote:
            record["webhook_note"] = wnote
    with ws.lock(), (out_dir / "outbox.jsonl").open("a") as f:
        f.write(json.dumps(record) + "\n")
    return record


def outbox(ws: Workspace, limit: int = 50) -> list[dict]:
    p = ws.root / "outbox" / "outbox.jsonl"
    lines = p.read_text().splitlines() if p.exists() else []
    return [json.loads(x) for x in reversed(lines) if x.strip()][:limit]
