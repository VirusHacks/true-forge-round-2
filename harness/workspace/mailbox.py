"""Read the intake mailbox over IMAP and route each email to its client by the plus tag in the address.

One mailbox serves every client: closedesk+acme@example.com and closedesk+zenith@example.com both arrive in
closedesk@example.com, and the part after "+" names the client. Configure it with:

  INTAKE_ADDRESS   the mailbox's address, e.g. closedesk@example.com (the app shows each client their own address)
  IMAP_HOST, IMAP_USER, IMAP_PASSWORD, IMAP_FOLDER (INBOX), IMAP_PORT (993)

Gmail, Google Workspace, Microsoft 365 and Zoho Mail all deliver plus-addressed mail to the base mailbox. Each email is
marked as read once it has been taken in (or found to belong to no client), so it is never taken in twice; the
Message-ID is also checked against the client's past ingests.
"""

from __future__ import annotations

import email
import email.policy
import email.utils
import imaplib
import json
import os
import re
from pathlib import Path

from harness.workspace import intake
from harness.workspace.store import ID, Workspace, get, stamp, workspaces_root


def configured() -> bool:
    return all(os.environ.get(k, "").strip() for k in ("IMAP_HOST", "IMAP_USER", "IMAP_PASSWORD"))


def client_of(raw: bytes) -> str | None:
    """The client id from the plus tag of the intake address, read from the headers that carry the envelope
    recipient (Delivered-To, X-Original-To) and then To and Cc."""
    base = os.environ.get("INTAKE_ADDRESS", "").strip().lower()
    if "@" not in base:
        return None
    local, domain = base.split("@", 1)
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    tag = re.compile(rf"^{re.escape(local)}\+([a-z0-9-]+)@{re.escape(domain)}$")
    for header in ("Delivered-To", "X-Original-To", "To", "Cc"):
        for value in msg.get_all(header) or []:
            for _, addr in email.utils.getaddresses([str(value)]):
                m = tag.match(addr.strip().lower())
                if m and ID.match(m.group(1)):
                    return m.group(1)
    return None


def client_for_sender(raw: bytes, root: Path | None = None) -> str | None:
    """The one client whose allowed senders include this email's sender (when the address carries no tag, as with
    a single inbound address for every client). None when no client, or more than one, allows the sender."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    sender = intake.address(str(msg.get("From", "")))
    from harness.workspace.store import all_workspaces
    hits = [w.id for w in all_workspaces(root)
            if intake.sender_allowed(sender, w.settings["intake"].get("allowed_senders") or [])]
    return hits[0] if len(hits) == 1 else None


def _already_have(ws: Workspace, message_id: str) -> bool:
    return bool(message_id) and any(i.get("message_id") == message_id for i in ws.ingests(5000))


def take_in(raw: bytes, root: Path | None = None) -> dict:
    """Route one raw email to its client and take it in. Returns what happened."""
    cid = client_of(raw) or client_for_sender(raw, root)
    if cid is None:
        return {"routed": False, "reason": "no client tag in the address, and no single client allows the sender"}
    try:
        ws = get(cid, root)
    except KeyError:
        return {"routed": False, "reason": f"no client {cid!r}"}
    message_id = str(email.message_from_bytes(raw, policy=email.policy.default).get("Message-ID", "") or "")
    if _already_have(ws, message_id):
        return {"routed": True, "client": cid, "duplicate": True}
    rec = intake.ingest_email(ws, raw, source="email")
    return {"routed": True, "client": cid, "ingest": rec["id"], "status": rec["status"]}


def unrouted(root: Path | None, reason: str, raw: bytes) -> None:
    _unrouted(root, reason, raw)


def poll(root: Path | None = None, limit: int = 50) -> list[dict]:
    """Take in up to ``limit`` unread emails. Returns one result per email."""
    if not configured():
        return []
    host, port = os.environ["IMAP_HOST"], int(os.environ.get("IMAP_PORT", "993"))
    results = []
    with imaplib.IMAP4_SSL(host, port, timeout=60) as box:
        box.login(os.environ["IMAP_USER"], os.environ["IMAP_PASSWORD"])
        box.select(os.environ.get("IMAP_FOLDER", "INBOX"))
        status, data = box.uid("search", None, "UNSEEN")
        if status != "OK":
            return []
        for uid in (data[0] or b"").split()[:limit]:
            status, parts = box.uid("fetch", uid, "(BODY.PEEK[])")
            raw = next((p[1] for p in parts or [] if isinstance(p, tuple)), None)
            if status != "OK" or raw is None:
                continue
            try:
                out = take_in(raw, root)
            except Exception as e:  # noqa: BLE001 - one bad email must not stop the rest; it stays unread
                results.append({"uid": uid.decode(), "error": f"{e.__class__.__name__}: {e}"})
                continue
            box.uid("store", uid, "+FLAGS", "(\\Seen)")
            if not out.get("routed"):
                _unrouted(root, out["reason"], raw)
            results.append({"uid": uid.decode(), **out})
    return results


def _unrouted(root: Path | None, reason: str, raw: bytes) -> None:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    base = root or workspaces_root()
    base.mkdir(parents=True, exist_ok=True)
    with (base / "_unrouted.jsonl").open("a") as f:
        f.write(json.dumps({"at": stamp(), "reason": reason, "from": str(msg.get("From", "")),
                            "to": str(msg.get("To", "")), "subject": str(msg.get("Subject", ""))}) + "\n")
