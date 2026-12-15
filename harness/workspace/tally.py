"""A read-only connection to TallyPrime over its XML interface (TallyPrime as a server, port 9000 by default).

Only export requests are ever sent: ``TallyClient.post`` refuses any body that is not an Export request, so this
code cannot create, alter or delete anything in the client's books. The same parser reads an XML file the client
exported from Tally by hand and forwarded or uploaded, so a client without a network connection to Tally can still
use it.

Field names come from ``config/tally.yaml``. The voucher and ledger fields used here are Tally's standard ones; the MSME
(Udyam) fields of a party ledger vary by release and are configurable, because we have not yet checked them against a
live TallyPrime. Until a client's Tally is checked, treat the MSME status read from Tally as unconfirmed: the Udyam
certificate itself is the evidence.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

import yaml

CONFIG = Path(__file__).resolve().parents[2] / "config" / "tally.yaml"
_EXPORT = re.compile(r"<TALLYREQUEST>\s*Export\s*</TALLYREQUEST>", re.IGNORECASE)
_BAD_REFS = re.compile(r"&#(?:x0*[0-8bcef]|x0*1[0-9a-f]|0*[0-8]|0*1[124-9]|0*2[0-9]|0*3[01]);", re.IGNORECASE)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_BLOCKED_HOSTS = {"trueforge", "harness", "router", "metadata", "metadata.google.internal", "instance-data"}
_BLOCKED_INTERNAL_PORTS = {8765, 8780, 8790}


def _check_ip(ip_raw: str, port: int) -> None:
    ip = ipaddress.ip_address(ip_raw)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip.is_link_local or ip.is_multicast or ip.is_unspecified:
        raise TallyError(f"refused: Tally address {ip_raw!r} targets a link-local or metadata IP")
    if ip.is_loopback and port in _BLOCKED_INTERNAL_PORTS:
        raise TallyError(f"refused: port {port} on loopback is an internal service, not TallyPrime")


def validate_tally_url(url: str, resolve_dns: bool = False) -> str:
    """Validate a TallyPrime endpoint URL and block SSRF to cloud metadata, IPv4-mapped IPv6, or internal services."""
    raw = (url or "").strip()
    if not re.match(r"^https?://", raw):
        raise TallyError(f"the Tally address {url!r} must start with http://")
    parsed = urllib.parse.urlparse(raw)
    host = (parsed.hostname or "").lower()
    if not host or parsed.username or parsed.password:
        raise TallyError(f"invalid Tally address {url!r}")
    if host in _BLOCKED_HOSTS:
        raise TallyError(f"refused: {host!r} is an internal service, not a TallyPrime server")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        _check_ip(host, port)
    except ValueError:
        if host == "localhost" and port in _BLOCKED_INTERNAL_PORTS:
            raise TallyError(f"refused: port {port} on localhost is an internal service, not TallyPrime") from None
        if resolve_dns:
            try:
                for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
                    _check_ip(str(info[4][0]), port)
            except OSError:
                pass
    return raw.rstrip("/")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN201
        raise TallyError(f"refused: Tally endpoint attempted an HTTP {code} redirect")


_TALLY_OPENER = urllib.request.build_opener(_NoRedirect)


def load_config(path: Path = CONFIG) -> dict:
    return yaml.safe_load(path.read_text())


def tally_date(d: date) -> str:
    return d.strftime("%Y%m%d")


def _static(company: str, start: date | None, end: date | None) -> str:
    parts = ["<SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>"]
    if company:
        parts.append(f"<SVCURRENTCOMPANY>{escape(company)}</SVCURRENTCOMPANY>")
    if start:
        parts.append(f'<SVFROMDATE TYPE="Date">{tally_date(start)}</SVFROMDATE>')
    if end:
        parts.append(f'<SVTODATE TYPE="Date">{tally_date(end)}</SVTODATE>')
    return "<STATICVARIABLES>" + "".join(parts) + "</STATICVARIABLES>"


def daybook_request(company: str, start: date, end: date) -> str:
    """Every voucher between two dates: Tally's Day Book report, exported as XML."""
    return ("<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Data</TYPE>"
            "<ID>DayBook</ID></HEADER><BODY><DESC>" + _static(company, start, end) + "</DESC></BODY></ENVELOPE>")


def ledgers_request(company: str, fetch: list[str]) -> str:
    """Every ledger with the fields we read: a collection defined inline (TDL), exported as XML."""
    fields = ", ".join(dict.fromkeys(f.split("/")[0] for f in fetch))
    return ("<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE>"
            "<ID>CloseDeskLedgers</ID></HEADER><BODY><DESC>" + _static(company, None, None) +
            "<TDL><TDLMESSAGE><COLLECTION NAME=\"CloseDeskLedgers\" ISMODIFY=\"No\"><TYPE>Ledger</TYPE>"
            f"<FETCH>{escape(fields)}</FETCH></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>")


class TallyError(RuntimeError):
    pass


class TallyClient:
    def __init__(self, url: str, company: str = "", timeout: float = 60):
        self.url = validate_tally_url(url)
        self.company, self.timeout = company, timeout

    def post(self, body: str) -> bytes:
        validate_tally_url(self.url, resolve_dns=True)
        if not _EXPORT.search(body) or re.search(r"<TALLYREQUEST>\s*(?!Export)", body, re.IGNORECASE):
            raise TallyError("refused: only read-only Export requests are sent to Tally")
        req = urllib.request.Request(self.url, data=body.encode("utf-8"), method="POST",
                                     headers={"Content-Type": "text/xml; charset=utf-8"})
        try:
            with _TALLY_OPENER.open(req, timeout=self.timeout) as r:
                return r.read()
        except TallyError:
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise TallyError(f"could not reach Tally at {self.url} ({e.__class__.__name__}: {e}). Is TallyPrime "
                             "open with the company loaded, and is it set to act as a server on this port?") from e

    def vouchers(self, start: date, end: date) -> bytes:
        return self.post(daybook_request(self.company, start, end))

    def ledgers(self, cfg: dict) -> bytes:
        return self.post(ledgers_request(self.company, cfg["ledger_fetch"]))


# ---- parsing ---------------------------------------------------------------------------------------------------
def _decode(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16")
    elif len(data) > 1 and data[1:2] == b"\x00":
        text = data.decode("utf-16-le", "replace")
    else:
        text = data.decode("utf-8-sig", "replace")
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text)          # the declared encoding no longer applies
    return _CONTROL.sub("", _BAD_REFS.sub("", text))


def parse_xml(data: bytes) -> ET.Element:
    try:
        return ET.fromstring(_decode(data))
    except ET.ParseError as e:
        raise ValueError(f"not readable as XML ({e})") from e


def looks_like_tally(root: ET.Element) -> bool:
    return root.tag.upper() == "ENVELOPE" and any(el.tag in ("VOUCHER", "LEDGER") for el in root.iter())


def _text(el: ET.Element, path: str) -> str:
    """A field by Tally tag path ('A/B' descends); the first non-empty match."""
    cur = [el]
    for part in path.split("/"):
        cur = [c for x in cur for c in x if c.tag == part]
    return next(((c.text or "").strip() for c in cur if (c.text or "").strip()), "")


def first(el: ET.Element, paths: list[str]) -> str:
    return next((v for p in paths if (v := _text(el, p))), "")


def amount(value: str) -> float:
    v = re.sub(r"[^\d.\-]", "", (value or "").split("@")[0].split("=")[0])
    try:
        return float(v) if v not in ("", "-", ".") else 0.0
    except ValueError:
        return 0.0


def iso(value: str) -> str:
    v = (value or "").strip()
    if re.fullmatch(r"\d{8}", v):
        return f"{v[:4]}-{v[4:6]}-{v[6:]}"
    return v


def read_ledgers(root: ET.Element, cfg: dict) -> list[dict]:
    out = []
    for el in root.iter("LEDGER"):
        name = (el.get("NAME") or _text(el, "NAME") or _text(el, "LANGUAGENAME.LIST/NAME.LIST/NAME")).strip()
        if not name:
            continue
        f = cfg["ledger_fields"]
        out.append({"name": name, "parent": _text(el, "PARENT"), "guid": _text(el, "GUID"),
                    "gstin": first(el, f["gstin"]), "udyam": first(el, f["udyam_number"]).upper(),
                    "msme_type": first(el, f["msme_type"])})
    return out


def _entries(v: ET.Element) -> list[dict]:
    rows = []
    for tag in ("ALLLEDGERENTRIES.LIST", "LEDGERENTRIES.LIST"):
        for e in v.findall(tag):
            rows.append({"ledger": _text(e, "LEDGERNAME"), "amount": amount(_text(e, "AMOUNT")),
                         "party": _text(e, "ISPARTYLEDGER").lower() == "yes",
                         "bills": [{"name": _text(b, "NAME"), "type": _text(b, "BILLTYPE"),
                                    "amount": amount(_text(b, "AMOUNT"))} for b in e.findall("BILLALLOCATIONS.LIST")]})
    for tag in ("ALLINVENTORYENTRIES.LIST", "INVENTORYENTRIES.LIST"):       # an item invoice: value by purchase ledger
        for inv in v.findall(tag):
            allocs = inv.findall("ACCOUNTINGALLOCATIONS.LIST")
            for a in allocs:
                rows.append({"ledger": _text(a, "LEDGERNAME"), "amount": amount(_text(a, "AMOUNT")), "party": False,
                             "bills": []})
            if not allocs:
                rows.append({"ledger": "", "amount": amount(_text(inv, "AMOUNT")), "party": False, "bills": []})
    return rows


def read_vouchers(root: ET.Element, cfg: dict) -> list[dict]:
    out = []
    for v in root.iter("VOUCHER"):
        if _text(v, "ISCANCELLED").lower() == "yes" or _text(v, "ISOPTIONAL").lower() == "yes":
            continue
        out.append({"guid": _text(v, "GUID") or v.get("REMOTEID", ""),
                    "type": _text(v, "VOUCHERTYPENAME") or v.get("VCHTYPE", ""),
                    "number": _text(v, "VOUCHERNUMBER"), "date": iso(_text(v, "DATE")),
                    "party": _text(v, "PARTYLEDGERNAME"), "reference": _text(v, "REFERENCE"),
                    "reference_date": iso(_text(v, "REFERENCEDATE")),
                    "order_no": first(v, cfg.get("order_number_fields") or []),
                    "narration": _text(v, "NARRATION"), "entries": _entries(v)})
    return out


def read_export(data: bytes, cfg: dict | None = None) -> dict | None:
    """A Tally XML export (a server response or a file): {"ledgers": [...], "vouchers": [...]}. None if the XML is not
    from Tally; ValueError if it is not XML at all."""
    cfg = cfg or load_config()
    root = parse_xml(data)
    if not looks_like_tally(root):
        return None
    return {"ledgers": read_ledgers(root, cfg), "vouchers": read_vouchers(root, cfg)}
