"""Take in what a client sends: a forwarded email (with its attachments), or a file uploaded in the app.

What goes where in the living case:
- PDF attachments → ``documents/`` (named by what they contain, so the evidence graph reads them as it reads any case)
- a forwarded email → ``correspondence/`` with the ORIGINAL sender, recipient and date: an objection's date decides
  the law, so the date it was forwarded on is never used when the original can be read
- an email attached to an email (``message/rfc822``, or an .eml file) → ``correspondence/``, and its own attachments
  are taken in too
- CSV exports (ledger, goods receipts, supplier master) → merged into the tables by their key
- a Tally XML export → mapped to the tables by the domain's Tally mapping

Nothing is ever executed or followed: documents are data. An email from an address the client has not allowed is kept
in the inbox, not added, until someone in the app accepts it.
"""

from __future__ import annotations

import email
import email.policy
import email.utils
import html
import io
import re
from datetime import date, datetime
from email.message import EmailMessage, Message
from pathlib import Path

from pypdf import PdfReader

from harness.fintools.dates import parse_date
from harness.ingest import ocr
from harness.workspace import connectors
from harness.workspace.store import Workspace, stamp, today

MAX_EMAIL = 30 * 1024 * 1024
MAX_PARTS = 200
FORWARD_MARKERS = re.compile(
    r"^\s*(?:-{2,}\s*Forwarded message\s*-{2,}|-{2,}\s*Original Message\s*-{2,}|Begin forwarded message:"
    r"|-{2,}\s*Forwarded by .*-{2,})\s*$", re.IGNORECASE | re.MULTILINE)
HEADER_LINE = re.compile(r"^\s*\**\s*(From|Sent|Date|To|Cc|Subject)\s*:?\**\s*:?\s*(.*)$", re.IGNORECASE)
COVER_NOTE_CHARS = 280      # a short note above attachments is a cover note, not evidence


# ---- small readers ----------------------------------------------------------------------------------------------
def address(value: str) -> str:
    return (email.utils.parseaddr(value or "")[1] or "").strip().lower()


def sender_allowed(sender: str, rules: list[str]) -> bool:
    sender = sender.lower()
    for rule in rules or []:
        rule = str(rule).strip().lower()
        if (rule.startswith("@") and sender.endswith(rule)) or sender == rule:
            return True
    return False


def read_mail_date(value: str) -> date | None:
    """The dates mail clients write: 'Fri, 5 Mar 2027 10:12:00 +0530', 'Fri, Mar 5, 2027 at 10:12 AM',
    'Friday, March 5, 2027 10:12 AM', '5 March 2027 at 10:12:00 GMT+5:30', '2027-03-05'."""
    v = (value or "").strip()
    if not v:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(v)
        if dt is not None:
            return dt.date()
    except (TypeError, ValueError, IndexError):
        pass
    v = re.sub(r"^(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s*", "", v, flags=re.IGNORECASE)
    v = re.split(r"\s+at\s+|\s+\d{1,2}:\d{2}", v, maxsplit=1)[0].strip().rstrip(",")
    try:
        return parse_date(v)
    except ValueError:
        pass
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    return None


def html_to_text(markup: str) -> str:
    t = re.sub(r"(?is)<(script|style).*?</\1>", "", markup)
    t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</h\d>|</li>", "\n", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", t)).strip()


def body_text(msg: Message) -> str:
    """The readable body of one message, not of the messages attached to it."""
    plain, rich = [], []
    stack = [msg]
    while stack:
        part = stack.pop(0)
        if part is not msg and (part.get_content_type() == "message/rfc822"
                                or part.get_content_disposition() == "attachment"):
            continue                    # an attached email or file: read on its own, never as this body
        if part.is_multipart():
            stack[0:0] = list(part.iter_parts()) if hasattr(part, "iter_parts") else part.get_payload()
            continue
        try:
            content = part.get_content() if hasattr(part, "get_content") else part.get_payload(decode=True)
        except (LookupError, KeyError):
            content = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
        if isinstance(content, bytes):
            content = content.decode("utf-8", "replace")
        if part.get_content_type() == "text/plain":
            plain.append(content)
        elif part.get_content_type() == "text/html":
            rich.append(html_to_text(content))
    return ("\n".join(plain) if plain else "\n".join(rich)).replace("\r\n", "\n").strip()


def pdf_text(data: bytes) -> str:
    try:
        return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
    except Exception:  # noqa: BLE001 - a broken PDF is reported to the client, never a crash
        return ""


def split_forwards(text: str) -> tuple[str, list[dict]]:
    """Split a body into the forwarder's own note and the forwarded messages, each with the headers the mail client
    wrote above it: [{"From", "Date", "To", "Subject", "body"}]."""
    marks = list(FORWARD_MARKERS.finditer(text))
    if not marks:
        return text.strip(), []
    note = text[: marks[0].start()].strip()
    blocks = []
    for i, m in enumerate(marks):
        chunk = text[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        lines = chunk.lstrip("\n").split("\n")
        headers: dict[str, str] = {}
        n = 0
        while n < len(lines):
            line = lines[n]
            hm = HEADER_LINE.match(line)
            if hm:
                key = hm.group(1).capitalize()
                headers["Date" if key == "Sent" else key] = hm.group(2).strip().strip("*").strip()
                n += 1
                continue
            if not line.strip() and headers:
                n += 1
                break
            if not line.strip():
                n += 1
                continue
            break
        blocks.append({**headers, "body": "\n".join(lines[n:]).strip()})
    return note, blocks


def correspondence_text(sender: str, to: str, when: date, subject: str, body: str, via: str,
                        note: str | None = None) -> str:
    head = [f"From: {sender}", f"To: {to}", f"Date: {when.isoformat()}",
            f"Subject: {subject.strip() or '(no subject)'}", f"X-Received-Via: {via}"]
    if note:
        head.append(f"X-Date-Note: {note}")
    return "\n".join(head) + "\n\n" + body.strip() + "\n"


# ---- the ingest itself -----------------------------------------------------------------------------------------
class Intake:
    """Collects what one ingest added, so the client sees exactly what came in and what needs attention."""

    def __init__(self, ws: Workspace, ingest_id: str, source: str):
        self.ws, self.id, self.source = ws, ingest_id, source
        self.added: list[dict] = []
        self.attention: list[str] = []
        self.notes: list[str] = []
        self.tables: list[dict] = []

    def pdf(self, data: bytes, filename: str) -> None:
        text = pdf_text(data)
        ocr_note = ""
        if not text.strip():
            ocr_res = ocr.ocr_bytes(filename, data, "application/pdf")
            if ocr_res:
                text = "\n".join(ocr_res["pages"])
                ocr_note = (f"{filename}: scanned PDF transcribed via TrueForge Vision OCR "
                            f"(session {ocr_res.get('session_id')})")
        prefix = connectors.classify_pdf(self.ws, text, filename)
        rel, dup = self.ws.add_document(data, filename, self.id, prefix)
        self.added.append({"kind": "document", "path": rel, "original": filename, "duplicate": dup,
                           "what": connectors.describe_prefix(self.ws, prefix)})
        if ocr_note:
            self.notes.append(ocr_note)
        elif not text.strip():
            self.attention.append(f"{filename}: no readable text and Vision OCR could not transcribe it; "
                                  "held until a clearer scan or text PDF arrives")

    def image(self, data: bytes, filename: str, ext: str) -> None:
        mime = ocr.IMAGE_MIMES.get(ext, "image/png")
        ocr_res = ocr.ocr_bytes(filename, data, mime)
        if not ocr_res:
            self.attention.append(f"{filename}: scanned image could not be transcribed via Vision OCR; "
                                  "send a clearer photo or a text PDF")
            return
        text = "\n".join(ocr_res["pages"])
        prefix = connectors.classify_pdf(self.ws, text, filename)
        rel, dup = self.ws.add_document(data, filename, self.id, prefix, ext=ext)
        self.added.append({"kind": "document", "path": rel, "original": filename, "duplicate": dup,
                           "what": connectors.describe_prefix(self.ws, prefix) + " (Vision OCR)"})
        self.notes.append(f"{filename}: image transcribed via TrueForge Vision OCR "
                          f"(session {ocr_res.get('session_id')})")

    def csv(self, data: bytes, filename: str) -> None:
        res = self.ws.merge_csv(data, filename, self.id)
        if res is not None:
            self.notes += res.get("notes") or []
        if res is None:
            self.attention.append(f"{filename}: its columns match none of the tables (ledger, goods receipts, "
                                  "supplier master); not added")
            return
        self.tables.append(res)
        self.attention += res.get("skipped") or []

    def tally_xml(self, data: bytes, filename: str) -> bool:
        try:
            out = connectors.tally_import(self.ws, data, self.id)
        except ValueError as e:
            self.attention.append(f"{filename}: {e}")
            return False
        if out is None:
            return False
        self.tables += out["tables"]
        self.attention += out["attention"]
        self.notes += out["notes"]
        return True

    def correspondence(self, text: str, original: str) -> None:
        rel, dup = self.ws.add_correspondence(text, self.id, original)
        self.added.append({"kind": "email", "path": rel, "original": original, "duplicate": dup,
                           "what": "email (evidence)"})

    def message(self, msg: Message, via: str, depth: int = 0, store_body: bool = True,
                fallback: tuple[str, str, date] | None = None) -> None:
        """One email: its forwarded messages, its own body when it is more than a cover note, its attachments."""
        if depth > 4:
            self.attention.append("emails nested more than 4 deep; the innermost were not read")
            return
        sender, to = msg.get("From", ""), msg.get("To", "")
        when = read_mail_date(msg.get("Date", "")) or (fallback[2] if fallback else None)
        subject = str(msg.get("Subject", "") or "")
        text = body_text(msg)
        note, forwards = split_forwards(text)
        for block in forwards:
            f_when = read_mail_date(block.get("Date", ""))
            date_note = None
            if f_when is None:
                f_when = when or today()
                date_note = "the original date could not be read; this is the date it was forwarded"
                self.attention.append(f"forwarded email '{block.get('Subject', subject)}': original date unreadable, "
                                      f"used {f_when}; check it, since an objection's date decides its effect")
            self.correspondence(correspondence_text(block.get("From") or sender, block.get("To") or to, f_when,
                                                    block.get("Subject") or subject, block["body"], via, date_note),
                                f"forwarded: {block.get('Subject') or subject}")
        attachments = [p for p in msg.walk() if p is not msg and (p.get_content_disposition() == "attachment"
                                                                   or p.get_content_type() == "message/rfc822")]
        own = note if forwards else text
        # The outermost email's short note above its attachments is a cover note; an attached email is evidence.
        if store_body and own and not forwards and (depth > 0 or not attachments or len(own) > COVER_NOTE_CHARS):
            if when is None:
                when = today()
                self.attention.append(f"email '{subject}': no readable date, used {when}")
            self.correspondence(correspondence_text(sender, to, when, subject, own, via), subject or "email")
        seen = 0
        for part in attachments:
            if part.get_content_type() == "message/rfc822":
                inner = part.get_payload(0) if part.is_multipart() else None
                if isinstance(inner, Message):
                    self.message(inner, via, depth + 1)
                continue
            if any(parent is not msg and part in list(parent.walk())
                   for parent in attachments if parent.get_content_type() == "message/rfc822"):
                continue        # belongs to an attached email: read when that email is read
            seen += 1
            if seen > MAX_PARTS:
                self.attention.append(f"more than {MAX_PARTS} attachments; the rest were not read")
                break
            self.file(part.get_filename() or "attachment", part.get_payload(decode=True) or b"",
                      part.get_content_type(), depth)

    def file(self, filename: str, data: bytes, content_type: str = "", depth: int = 0) -> None:
        ext = Path(filename).suffix.lower()
        if ext == ".pdf" or content_type == "application/pdf":
            self.pdf(data, filename)
        elif ext == ".csv" or content_type == "text/csv":
            self.csv(data, filename)
        elif ext == ".xml" or content_type in ("text/xml", "application/xml"):
            if not self.tally_xml(data, filename):
                self.attention.append(f"{filename}: an XML file that is not a Tally export; not added")
        elif ext == ".eml":
            self.message(email.message_from_bytes(data, policy=email.policy.default),
                         f"{self.source} {self.id} (attached email {filename})", depth + 1)
        elif ext in (".jpg", ".jpeg", ".png"):
            self.image(data, filename, ext)
        elif ext in (".heic", ".tif", ".tiff"):
            self.attention.append(f"{filename}: unsupported image format ({ext}); send PNG, JPEG or PDF")
        elif ext == ".zip":
            self.attention.append(f"{filename}: a ZIP; upload a whole case ZIP in the app, or send the files "
                                  "themselves")
        else:
            self.attention.append(f"{filename}: not a PDF, CSV, Tally XML or email; not added")

    def record(self, **extra) -> dict:  # noqa: ANN003
        rows = {t["table"]: {k: t[k] for k in ("added", "updated", "unchanged")} for t in self.tables}
        new_docs = [a for a in self.added if not a["duplicate"]]
        status = ("needs_attention" if self.attention else "added" if new_docs or any(
            r["added"] or r["updated"] for r in rows.values()) else "nothing_new")
        return {"id": self.id, "at": stamp(), "source": self.source, "status": status, "added": self.added,
                "tables": self.tables, "rows": rows, "attention": self.attention, "notes": self.notes, **extra}


def ingest_email(ws: Workspace, raw: bytes, source: str = "email", trusted: bool = False,
                 ingest_id: str | None = None, extra: dict | None = None) -> dict:
    """Take in one raw email (RFC 822 bytes). ``trusted``: the sender check is skipped (an upload by a signed-in
    user, or an email someone accepted in the app)."""
    ingest_id = ingest_id or ws.new_ingest_id()
    if len(raw) > MAX_EMAIL:
        return ws.add_ingest({"id": ingest_id, "at": stamp(), "source": source, "status": "rejected",
                              "attention": [f"the email is larger than {MAX_EMAIL // 2**20} MB"], "added": []})
    msg: EmailMessage = email.message_from_bytes(raw, policy=email.policy.default)  # type: ignore[assignment]
    sender, subject = address(msg.get("From", "")), str(msg.get("Subject", "") or "")
    meta = {"from": sender, "subject": subject, "message_id": str(msg.get("Message-ID", "") or ""), **(extra or {})}
    if source == "email":
        ws.keep_original(ingest_id, "message.eml", raw)
    if not trusted:
        auth = str(msg.get("Authentication-Results", "") or "").lower()
        if not sender_allowed(sender, ws.settings["intake"].get("allowed_senders") or []):
            return ws.add_ingest({"id": ingest_id, "at": stamp(), "source": source, "status": "held_sender",
                                  "added": [], **meta,
                                  "attention": [f"{sender or 'an unknown sender'} is not on this client's list of "
                                                "senders; accept it in the app to add what it contains"]})
        if re.search(r"\b(?:dmarc|spf)=fail\b", auth):
            return ws.add_ingest({"id": ingest_id, "at": stamp(), "source": source, "status": "held_sender",
                                  "added": [], **meta,
                                  "attention": ["the receiving mail server says this email failed its sender check "
                                                "(SPF or DMARC); accept it in the app only if you trust it"]})
    it = Intake(ws, ingest_id, source)
    it.message(msg, f"{source} {ingest_id} (from {sender})")
    if not it.added and not it.tables and not it.attention:
        it.attention.append("nothing to take in: no attachment, no forwarded email, and only a short note")
    ws.write_case_config()
    return ws.add_ingest(it.record(**meta))


def ingest_file(ws: Workspace, filename: str, data: bytes) -> dict:
    """A file uploaded in the app by a signed-in user: an email (.eml), a PDF, a CSV or a Tally XML export."""
    if Path(filename).suffix.lower() == ".eml":
        return ingest_email(ws, data, source="upload", trusted=True)
    ingest_id = ws.new_ingest_id()
    ws.keep_original(ingest_id, filename, data)
    it = Intake(ws, ingest_id, "upload")
    it.file(filename, data)
    ws.write_case_config()
    return ws.add_ingest(it.record(subject=filename))


def accept_held(ws: Workspace, ingest_id: str) -> dict:
    """Someone in the app accepted an email that was held for its sender: take it in now, as a new ingest."""
    held = next((i for i in ws.ingests(10_000) if i["id"] == ingest_id), None)
    if held is None or held.get("status") != "held_sender":
        raise KeyError(f"no held email {ingest_id!r}")
    raw_path = ws.root / "inbox" / ingest_id / "message.eml"
    if not raw_path.exists():
        raise KeyError(f"the original of {ingest_id!r} is missing")
    if any(i.get("accepts") == ingest_id for i in ws.ingests(10_000)):
        raise KeyError(f"{ingest_id!r} was already accepted")
    return ingest_email(ws, raw_path.read_bytes(), source="email", trusted=True, extra={"accepts": ingest_id})
