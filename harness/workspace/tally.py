"""A read-only connection to TallyPrime over its XML interface (TallyPrime as a server, port 9000 by default)
or a read-only HTTP proxy/tunnel running on a Windows machine.

Only read-only requests are ever sent:
- ``TallyClient.post`` refuses any XML body that is not a ``<TALLYREQUEST>Export</TALLYREQUEST>`` request and blocks
  ``<IMPORTDATA>`` or mutating ``ACTION`` attributes, so this code cannot create, alter or delete anything in the
  client's books.
- ``TallyClient.get_readonly`` uses HTTP ``GET`` only, allowing a read-only Windows proxy serving Tally XML or JSON.

The same parser reads an XML file the client exported from Tally by hand and forwarded or uploaded, so a client
without a network connection to Tally can still use it.

Field names come from ``config/tally.yaml``. Use ``TallyClient.probe`` to inspect loaded companies, book dates,
voucher counts and which tag variants are present on a live TallyPrime server before syncing.
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from xml.sax.saxutils import escape

import yaml

CONFIG = Path(__file__).resolve().parents[2] / "config" / "tally.yaml"
_EXPORT = re.compile(r"<TALLYREQUEST>\s*Export\s*</TALLYREQUEST>", re.IGNORECASE)
_NON_EXPORT = re.compile(r"<TALLYREQUEST>\s*(?!Export\s*</TALLYREQUEST>)", re.IGNORECASE)
_MUTATING_XML = re.compile(
    r"<\s*IMPORTDATA\b|\bACTION\s*=\s*[\"'](?:Create|Alter|Delete|Cancel)[\"']",
    re.IGNORECASE,
)
_BAD_REFS = re.compile(r"&#(?:x0*[0-8bcef]|x0*1[0-9a-f]|0*[0-8]|0*1[124-9]|0*2[0-9]|0*3[01]);", re.IGNORECASE)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_BLOCKED_HOSTS = {"trueforge", "harness", "router", "metadata", "metadata.google.internal", "instance-data"}
_BLOCKED_INTERNAL_PORTS = {8765, 8780, 8790}
_TUNNEL_HEADERS = {
    "Accept": "text/xml, application/xml, application/json, */*",
    "User-Agent": "CloseDesk-TallyReader/1.0",
    "ngrok-skip-browser-warning": "1",
    "Bypass-Tunnel-Reminder": "true",
}
_HTML_START = re.compile(r"^\s*(?:<!doctype\s+html|<html\b)", re.IGNORECASE)
_MONTH_FORMATS = ("%d-%b-%Y", "%d-%b-%y", "%d-%B-%Y", "%d/%m/%Y", "%Y-%m-%d")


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
        raise TallyError(f"the Tally address {url!r} must start with http:// or https://")
    parsed = urllib.parse.urlparse(raw)
    host = (parsed.hostname or "").lower()
    if not host or parsed.username or parsed.password or parsed.query or parsed.fragment:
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
    if parsed.path in ("", "/"):
        return raw.rstrip("/")
    return raw


class TallyError(RuntimeError):
    pass


class _MethodNotAllowed(TallyError):
    pass


class _TrailingSlashRedirect(TallyError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN201
        cur_path = urllib.parse.urlparse(req.full_url).path
        new_path = urllib.parse.urlparse(newurl).path
        if cur_path and not cur_path.endswith("/") and new_path == cur_path + "/":
            raise _TrailingSlashRedirect(f"endpoint requires trailing slash on {cur_path}")
        raise TallyError(f"refused: Tally endpoint attempted an HTTP {code} redirect")


_TALLY_OPENER = urllib.request.build_opener(_NoRedirect)


def load_config(path: Path = CONFIG) -> dict:
    return yaml.safe_load(path.read_text())


def tally_date(d: date) -> str:
    return d.strftime("%Y%m%d")


def _static(company: str, start: date | None, end: date | None, *, explode: bool = False) -> str:
    parts = ["<SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>"]
    if explode:
        parts.append("<EXPLODEFLAG>Yes</EXPLODEFLAG>")
    if company:
        parts.append(f"<SVCURRENTCOMPANY>{escape(company)}</SVCURRENTCOMPANY>")
    if start:
        parts.append(f'<SVFROMDATE TYPE="Date">{tally_date(start)}</SVFROMDATE>')
    if end:
        parts.append(f'<SVTODATE TYPE="Date">{tally_date(end)}</SVTODATE>')
    return "<STATICVARIABLES>" + "".join(parts) + "</STATICVARIABLES>"


def companies_request() -> str:
    """List loaded companies and their book dates via an inline read-only TDL collection."""
    return (
        "<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE>"
        "<ID>CloseDeskCompanies</ID></HEADER><BODY><DESC>"
        + _static("", None, None)
        + '<TDL><TDLMESSAGE><COLLECTION NAME="CloseDeskCompanies" ISMODIFY="No"><TYPE>Company</TYPE>'
        "<FETCH>NAME, STARTINGFROM, BOOKSFROM, ENDINGAT, LASTVOUCHERDATE, GUID</FETCH>"
        "</COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>"
    )


def companies_builtin_request() -> str:
    """Built-in Tally Collection fallback for listing open companies."""
    return (
        "<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE>"
        "<ID>List of Companies</ID></HEADER><BODY><DESC>" + _static("", None, None) + "</DESC></BODY></ENVELOPE>"
    )


def daybook_request(company: str, start: date, end: date) -> str:
    """Every voucher between two dates: Tally's Day Book report, exported as XML."""
    return (
        "<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Data</TYPE>"
        "<ID>DayBook</ID></HEADER><BODY><DESC>"
        + _static(company, start, end, explode=True)
        + "</DESC></BODY></ENVELOPE>"
    )


def vouchers_collection_request(company: str, start: date, end: date) -> str:
    """Inline TDL Collection of vouchers for TallyPrime releases where DayBook omits bill lines or date ranges."""
    fetch = (
        "DATE, EFFECTIVEDATE, GUID, VOUCHERTYPENAME, VOUCHERNUMBER, PARTYLEDGERNAME, REFERENCE, REFERENCEDATE, "
        "NARRATION, ISCANCELLED, ISOPTIONAL, BASICPURCHASEORDERNO, BASICORDERREF, INVOICEORDERLIST.*, "
        "ALLLEDGERENTRIES.*, LEDGERENTRIES.*, ALLINVENTORYENTRIES.*, INVENTORYENTRIES.*"
    )
    return (
        "<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE>"
        "<ID>CloseDeskVouchers</ID></HEADER><BODY><DESC>"
        + _static(company, start, end)
        + '<TDL><TDLMESSAGE><COLLECTION NAME="CloseDeskVouchers" ISMODIFY="No"><TYPE>Voucher</TYPE>'
        f"<FETCH>{escape(fetch)}</FETCH></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>"
    )


def ledgers_request(company: str, fetch: list[str]) -> str:
    """Every ledger with the fields we read: a collection defined inline (TDL), exported as XML."""
    fields = ", ".join(dict.fromkeys(f.split("/")[0] for f in fetch))
    return (
        "<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE>"
        "<ID>CloseDeskLedgers</ID></HEADER><BODY><DESC>"
        + _static(company, None, None)
        + '<TDL><TDLMESSAGE><COLLECTION NAME="CloseDeskLedgers" ISMODIFY="No"><TYPE>Ledger</TYPE>'
        f"<FETCH>{escape(fields)}</FETCH></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>"
    )


def _is_html(data: bytes) -> bool:
    return bool(_HTML_START.match(data[:256].decode("utf-8", "replace")))


_MAX_FOLDER_FILES = 25
_MAX_FILE_BYTES = 25 * 1024 * 1024


class _LinkCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        for k, v in attrs:
            if k.lower() == "href" and v:
                self.hrefs.append(v.strip())


def _discover_folder_links(base_url: str, html_bytes: bytes) -> tuple[list[tuple[str, str]], list[str]]:
    """Extract same-origin, same-prefix .xml file links (and 1-level subfolders) from an HTML directory index."""
    parser = _LinkCollector()
    parser.feed(html_bytes.decode("utf-8", "replace"))
    base_dir = base_url if base_url.endswith("/") else base_url + "/"
    bp = urllib.parse.urlparse(base_dir)
    base_origin = (bp.scheme.lower(), (bp.hostname or "").lower(), bp.port or (443 if bp.scheme == "https" else 80))
    prefix = bp.path

    xml_files: list[tuple[str, str]] = []
    subdirs: list[str] = []
    seen: set[str] = set()
    for href in parser.hrefs:
        if not href or href.startswith(("#", "mailto:", "javascript:")):
            continue
        joined = urllib.parse.urljoin(base_dir, href)
        p = urllib.parse.urlparse(joined)
        origin = (p.scheme.lower(), (p.hostname or "").lower(), p.port or (443 if p.scheme == "https" else 80))
        if origin != base_origin or p.query or p.fragment:
            continue
        if not p.path.startswith(prefix) or p.path == prefix:
            continue
        clean = urllib.parse.urlunparse((p.scheme, p.netloc, p.path, "", "", ""))
        if clean in seen:
            continue
        seen.add(clean)
        rel = p.path[len(prefix):]
        if ".." in rel.split("/"):
            continue
        name = Path(urllib.parse.unquote(p.path.rstrip("/"))).name
        if p.path.lower().endswith(".xml"):
            xml_files.append((name or "tally.xml", clean))
        elif p.path.endswith("/") and rel.count("/") == 1:
            subdirs.append(clean)
    return xml_files[:_MAX_FOLDER_FILES], subdirs[:5]


def _filter_vouchers_window(vouchers: list[dict], start: date, end: date) -> list[dict]:
    s_iso, e_iso = start.isoformat(), end.isoformat()
    return [v for v in vouchers if not v.get("date") or s_iso <= v["date"] <= e_iso]


def _assert_export_only(body: str) -> None:
    if not _EXPORT.search(body) or _NON_EXPORT.search(body) or _MUTATING_XML.search(body):
        raise TallyError("refused: only read-only Export requests are sent to Tally")


class TallyClient:
    def __init__(self, url: str, company: str = "", timeout: float = 60):
        self.url = validate_tally_url(url)
        self.company, self.timeout = company.strip(), timeout

    def _with_company(self, company: str) -> TallyClient:
        return TallyClient(self.url, company, timeout=self.timeout)

    def post(self, body: str) -> bytes:
        validate_tally_url(self.url, resolve_dns=True)
        _assert_export_only(body)
        headers = {**_TUNNEL_HEADERS, "Content-Type": "text/xml; charset=utf-8"}
        req = urllib.request.Request(self.url, data=body.encode("utf-8"), method="POST", headers=headers)
        try:
            with _TALLY_OPENER.open(req, timeout=self.timeout) as r:
                return r.read()
        except TallyError:
            raise
        except urllib.error.HTTPError as e:
            if e.code == 405:
                raise _MethodNotAllowed(f"server at {self.url} refused POST (HTTP 405)") from e
            detail = e.read().decode("utf-8", "replace")[:200].strip()
            raise TallyError(f"Tally server at {self.url} returned HTTP {e.code}"
                             + (f": {detail}" if detail and not detail.startswith("<") else "")) from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise TallyError(
                f"could not reach Tally at {self.url} ({e.__class__.__name__}: {e}). Is TallyPrime "
                "open with the company loaded, and is it set to act as a server (or tunnel running) on this address?"
            ) from e

    def _open_get(self, url: str) -> tuple[bytes, str, str]:
        """Execute one strictly read-only HTTP GET on a validated URL, retrying once with trailing slash if needed."""
        validate_tally_url(url, resolve_dns=True)
        has_subpath = not url.endswith("/") and urllib.parse.urlparse(url).path not in ("", "/")
        candidates = (url, url + "/") if has_subpath else (url,)
        for candidate in candidates:
            req = urllib.request.Request(candidate, method="GET", headers=dict(_TUNNEL_HEADERS))
            try:
                with _TALLY_OPENER.open(req, timeout=self.timeout) as r:
                    return r.read(_MAX_FILE_BYTES + 1), (r.headers.get("Content-Type") or ""), candidate
            except _TrailingSlashRedirect:
                continue
            except TallyError:
                raise
            except urllib.error.HTTPError as e:
                if e.code == 405:
                    raise _MethodNotAllowed(f"server at {candidate} refused GET (HTTP 405)") from e
                raise TallyError(f"server at {candidate} returned HTTP {e.code}") from e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                raise TallyError(f"could not reach server at {candidate} ({e.__class__.__name__}: {e})") from e
        raise TallyError(f"server at {url} redirected unexpectedly")

    def get_readonly(self, subpath: str = "", params: dict[str, str] | None = None) -> tuple[bytes, str]:
        """Strictly read-only HTTP GET for Windows proxy/tunnel servers exposing Tally XML, JSON, or shared folders."""
        target = self.url
        if subpath:
            target = f"{target.rstrip('/')}/{subpath.lstrip('/')}"
        if params:
            q = urllib.parse.urlencode({k: v for k, v in params.items() if v})
            if q:
                target = f"{target}?{q}"
        blob, ctype, _ = self._open_get(target)
        return blob, ctype

    def vouchers(self, start: date, end: date) -> bytes:
        return self.post(daybook_request(self.company, start, end))

    def vouchers_collection(self, start: date, end: date) -> bytes:
        return self.post(vouchers_collection_request(self.company, start, end))

    def ledgers(self, cfg: dict) -> bytes:
        return self.post(ledgers_request(self.company, cfg["ledger_fetch"]))

    def companies(self) -> list[dict]:
        """Discover companies currently open in TallyPrime (read-only). Empty list if unsupported."""
        for body in (companies_request(), companies_builtin_request()):
            try:
                blob = self.post(body)
            except TallyError:
                return []
            if _is_html(blob):
                return []
            try:
                root = parse_xml(blob)
            except ValueError:
                continue
            found = read_companies(root)
            if found:
                return found
        return []

    def _fetch_vouchers_xml(self, start: date, end: date, cfg: dict) -> tuple[bytes, list[dict], str, list[str]]:
        """Read vouchers with automatic DayBook -> TDL Collection fallback and GUID deduplication."""
        notes: list[str] = []
        last_err = ""
        first_blob = b""

        for method, fn in (("DayBook", self.vouchers), ("CloseDeskVouchers", self.vouchers_collection)):
            try:
                blob = fn(start, end)
            except TallyError as e:
                last_err = str(e)
                continue
            if _is_html(blob):
                raise TallyError(
                    f"server at {self.url} returned an HTML page instead of Tally XML. "
                    "Check that your tunnel is active and forwarding to TallyPrime port 9000."
                )
            if not first_blob:
                first_blob = blob
            try:
                root = parse_xml(blob)
            except ValueError as e:
                last_err = str(e)
                continue
            err = line_error(root)
            if err:
                last_err = f"Tally reported: {err}"
                continue
            vouchers = read_vouchers(root, cfg)
            if vouchers or method == "CloseDeskVouchers":
                if method == "CloseDeskVouchers" and first_blob:
                    notes.append("used Tally TDL voucher collection fallback to read full voucher details")
                return blob, _dedupe_vouchers(vouchers), method, notes
            # DayBook succeeded with 0 vouchers: try TDL collection too in case DayBook ignored the date window.
        if last_err and not first_blob:
            raise TallyError(last_err)
        if last_err:
            try:
                root = parse_xml(first_blob)
                if not looks_like_tally(root) and line_error(root):
                    raise TallyError(last_err)
            except ValueError:
                raise TallyError(last_err) from None
        return first_blob, [], "DayBook", notes

    def _fetch_shared_folder(self, base_url: str, html_bytes: bytes, cfg: dict, start: date, end: date, *,
                             auto_window: bool = True) -> dict | None:
        """Discover and download Tally XML exports from a read-only shared folder (e.g. openfolder / autoindex)."""
        xml_links, subdirs = _discover_folder_links(base_url, html_bytes)
        if not xml_links and subdirs:
            for sub in subdirs:
                try:
                    sub_html, _, sub_final = self._open_get(sub)
                except TallyError:
                    continue
                if _is_html(sub_html):
                    sub_xmls, _ = _discover_folder_links(sub_final, sub_html)
                    xml_links.extend(sub_xmls)
        if not xml_links:
            return None

        ledgers: list[dict] = []
        vouchers: list[dict] = []
        raw: dict[str, bytes] = {}
        downloaded: list[str] = []
        skipped: list[str] = []

        for name, file_url in xml_links[:_MAX_FOLDER_FILES]:
            blob, _, _ = self._open_get(file_url)
            if len(blob) > _MAX_FILE_BYTES:
                skipped.append(f"{name}: larger than 25 MB, skipped")
                continue
            try:
                part = read_export(blob, cfg)
            except ValueError:
                skipped.append(f"{name}: not readable as Tally XML, skipped")
                continue
            if part is None:
                skipped.append(f"{name}: XML is not a Tally export, skipped")
                continue
            ledgers.extend(part["ledgers"])
            vouchers.extend(part["vouchers"])
            key = name if name not in raw else f"{len(raw) + 1}-{name}"
            raw[key] = blob
            downloaded.append(name)

        if not downloaded:
            return None

        all_vouchers = _dedupe_vouchers(vouchers)
        filtered = _filter_vouchers_window(all_vouchers, start, end)
        notes = [f"read {len(downloaded)} Tally XML file(s) from read-only shared folder: {', '.join(downloaded)}"]
        warnings = list(skipped)
        actual_start, actual_end = start, end

        if auto_window and not filtered and all_vouchers:
            vdates = sorted(d for v in all_vouchers if (d := v.get("date")) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d))
            filtered = all_vouchers
            if vdates:
                actual_start = date.fromisoformat(vdates[0])
                actual_end = date.fromisoformat(vdates[-1])
                notes.append(f"auto-expanded date window to match shared files ({actual_start} to {actual_end})")
        elif not filtered and all_vouchers:
            warnings.append(
                f"0 of {len(all_vouchers)} voucher(s) fell between {start} and {end}. "
                "Clear the date range to import all."
            )

        return {
            "mode": "shared_folder",
            "read_only": True,
            "company": self.company,
            "companies": [],
            "window": {"start": actual_start.isoformat(), "end": actual_end.isoformat()},
            "voucher_method": f"GET ({', '.join(downloaded[:4])}{'…' if len(downloaded) > 4 else ''})",
            "files": downloaded,
            "ledgers": ledgers,
            "vouchers": filtered,
            "raw": raw,
            "warnings": warnings,
            "notes": notes,
        }

    def _fetch_via_http_get(self, cfg: dict, start: date, end: date, *, auto_window: bool = True) -> dict:
        """Read-only HTTP GET handler for Windows shared folders, direct XML links, or JSON proxy endpoints."""
        blob, ctype, final_url = self._open_get(self.url)
        if _is_html(blob):
            folder = self._fetch_shared_folder(final_url, blob, cfg, start, end, auto_window=auto_window)
            if folder is not None:
                return folder
            raise TallyError(
                f"server at {self.url} answered with an HTML page containing no downloadable Tally XML files. "
                "Check that the shared folder contains daybook.xml / ledgers.xml or points to TallyPrime."
            )
        parsed_json = read_json_export(blob)
        if parsed_json is not None:
            all_v = _dedupe_vouchers(parsed_json["vouchers"])
            kept = all_v if auto_window else _filter_vouchers_window(all_v, start, end)
            return {
                "mode": "http_json",
                "read_only": True,
                "company": self.company or parsed_json.get("company", ""),
                "companies": parsed_json.get("companies") or [],
                "window": {"start": start.isoformat(), "end": end.isoformat()},
                "voucher_method": "GET (JSON)",
                "ledgers": parsed_json["ledgers"],
                "vouchers": kept,
                "raw": {"export.json": blob},
                "warnings": [],
                "notes": ["read from Windows server via read-only HTTP GET (JSON)"],
            }
        parsed_xml = read_export(blob, cfg)
        if parsed_xml is not None:
            all_v = _dedupe_vouchers(parsed_xml["vouchers"])
            kept = all_v if auto_window else _filter_vouchers_window(all_v, start, end)
            fname = Path(urllib.parse.urlparse(final_url).path).name or "export.xml"
            return {
                "mode": "http_xml_get",
                "read_only": True,
                "company": self.company,
                "companies": [],
                "window": {"start": start.isoformat(), "end": end.isoformat()},
                "voucher_method": f"GET ({fname})",
                "files": [fname],
                "ledgers": parsed_xml["ledgers"],
                "vouchers": kept,
                "raw": {fname: blob},
                "warnings": [],
                "notes": [f"read {fname} via read-only HTTP GET (XML)"],
            }
        raise TallyError(
            f"server at {self.url} answered ({ctype or 'unknown content-type'}), "
            "but the payload was neither Tally XML nor a supported JSON export"
        )

    def fetch_smart(self, cfg: dict, start: date, end: date, *, auto_window: bool = True) -> dict:
        """Smart strictly read-only fetch: supports native TallyPrime XML POST, Windows read-only shared folders
        (HTML directory index of Tally XML files), direct XML links, and read-only JSON proxies."""
        notes: list[str] = []
        warnings: list[str] = []
        companies: list[dict] = []

        # Fast path: URLs pointing at a shared folder (/share/...) or direct .xml file are read-only GET endpoints.
        path_low = urllib.parse.urlparse(self.url).path.lower()
        if "/share/" in path_low or path_low.endswith(".xml"):
            try:
                return self._fetch_via_http_get(cfg, start, end, auto_window=auto_window)
            except _MethodNotAllowed:
                pass

        # 1. Try read-only Tally XML POST (standard TallyPrime / tunnel to :9000)
        try:
            companies = self.companies()
            selected_company = self.company
            if not selected_company and companies:
                selected_company = companies[0]["name"]
                notes.append(f"auto-selected open Tally company: {selected_company}")
            active = self._with_company(selected_company)
            ledgers_blob = active.ledgers(cfg)
        except (_MethodNotAllowed, _TrailingSlashRedirect):
            return self._fetch_via_http_get(cfg, start, end, auto_window=auto_window)

        if _is_html(ledgers_blob):
            folder = self._fetch_shared_folder(self.url, ledgers_blob, cfg, start, end, auto_window=auto_window)
            if folder is not None:
                return folder
            raise TallyError(
                f"server at {self.url} answered with an HTML page instead of Tally XML. "
                "Check that the public tunnel is live and pointing at TallyPrime port 9000 or a folder with Tally XMLs."
            )

        # What if the Windows server answered POST with JSON directly?
        json_direct = read_json_export(ledgers_blob)
        if json_direct is not None:
            return {
                "mode": "http_json",
                "read_only": True,
                "company": selected_company or json_direct.get("company", ""),
                "companies": json_direct.get("companies") or companies,
                "window": {"start": start.isoformat(), "end": end.isoformat()},
                "voucher_method": "POST (JSON)",
                "ledgers": json_direct["ledgers"],
                "vouchers": _dedupe_vouchers(json_direct["vouchers"]),
                "raw": {"export.json": ledgers_blob},
                "warnings": warnings,
                "notes": ["read from Windows server JSON response"],
            }

        try:
            ledgers_root = parse_xml(ledgers_blob)
        except ValueError as e:
            raise TallyError(f"Tally ledgers response was not valid XML ({e})") from e

        l_err = line_error(ledgers_root)
        if l_err:
            raise TallyError(f"Tally refused the ledger export: {l_err}")
        if not looks_like_tally(ledgers_root):
            raise TallyError("Tally answered, but not with an export (is the company name right?)")

        ledgers = read_ledgers(ledgers_root, cfg)
        vouchers_blob, vouchers, v_method, v_notes = active._fetch_vouchers_xml(start, end, cfg)
        notes.extend(v_notes)
        actual_start, actual_end = start, end

        # 2. If 0 vouchers in default window, check the company's actual books period so older FY books aren't missed!
        if auto_window and not vouchers:
            alt = _company_books_window(companies, selected_company)
            if alt and alt != (start, end):
                alt_start, alt_end = alt
                alt_blob, alt_vouchers, alt_method, alt_notes = active._fetch_vouchers_xml(alt_start, alt_end, cfg)
                if alt_vouchers:
                    vouchers_blob, vouchers, v_method = alt_blob, alt_vouchers, alt_method
                    actual_start, actual_end = alt_start, alt_end
                    notes.extend(alt_notes)
                    notes.append(
                        f"no vouchers between {start} and {end}; automatically read the company's active books "
                        f"({alt_start} to {alt_end})"
                    )

        if not vouchers:
            warnings.append(
                f"0 vouchers found between {actual_start} and {actual_end}. "
                "Try widening the date range if this company's books are in another financial year."
            )

        return {
            "mode": "tally_xml",
            "read_only": True,
            "company": selected_company,
            "companies": companies,
            "window": {"start": actual_start.isoformat(), "end": actual_end.isoformat()},
            "voucher_method": v_method,
            "ledgers": ledgers,
            "vouchers": vouchers,
            "raw": {"ledgers.xml": ledgers_blob, "daybook.xml": vouchers_blob},
            "warnings": warnings,
            "notes": notes,
        }

    def probe(self, cfg: dict, start: date, end: date, *, auto_window: bool = True) -> dict:
        """Strictly read-only diagnostic probe: verifies reachability, discovers open companies & date ranges,
        summarizes supplier/voucher counts, and checks which tag variants matched without modifying any files."""
        t0 = time.monotonic()
        data = self.fetch_smart(cfg, start, end, auto_window=auto_window)
        latency_ms = int((time.monotonic() - t0) * 1000)

        creditor_groups = {g.lower() for g in cfg.get("creditor_groups") or []}
        ledgers = data["ledgers"]
        vouchers = data["vouchers"]
        suppliers = [lg for lg in ledgers if (lg.get("parent") or "").lower() in creditor_groups]
        with_gstin = sum(1 for lg in suppliers if lg.get("gstin"))
        with_udyam = sum(1 for lg in suppliers if lg.get("udyam") or lg.get("msme_type"))

        by_type: dict[str, int] = {}
        matched_kinds = {"purchase": 0, "payment": 0, "debit_note": 0, "other": 0}
        vtypes_cfg = cfg.get("voucher_types") or {}
        for v in vouchers:
            vt = v.get("type") or "Untyped"
            by_type[vt] = by_type.get(vt, 0) + 1
            low = vt.lower()
            kind = next(
                (k for k, names in vtypes_cfg.items() if any(n.lower() in low for n in names)),
                "other",
            )
            matched_kinds[kind] = matched_kinds.get(kind, 0) + 1

        dates = sorted(d for v in vouchers if (d := v.get("date")) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d))
        return {
            "ok": True,
            "read_only": True,
            "url": self.url,
            "mode": data["mode"],
            "voucher_method": data["voucher_method"],
            "files": data.get("files") or [],
            "latency_ms": latency_ms,
            "company": data["company"],
            "companies": data["companies"],
            "window": data["window"],
            "voucher_dates": {"earliest": dates[0], "latest": dates[-1]} if dates else None,
            "counts": {
                "ledgers": len(ledgers),
                "suppliers": len(suppliers),
                "suppliers_with_gstin": with_gstin,
                "suppliers_with_msme": with_udyam,
                "vouchers": len(vouchers),
                "purchases": matched_kinds["purchase"],
                "payments": matched_kinds["payment"],
                "debit_notes": matched_kinds["debit_note"],
                "other_vouchers": matched_kinds["other"],
            },
            "voucher_types": by_type,
            "sample_suppliers": [
                {"name": lg["name"], "gstin": lg.get("gstin", ""), "udyam": lg.get("udyam", ""),
                 "msme_type": lg.get("msme_type", "")}
                for lg in suppliers[:8]
            ],
            "sample_vouchers": [
                {"type": v["type"], "number": v["number"], "date": v["date"], "party": v["party"],
                 "reference": v.get("reference", "")}
                for v in vouchers[:8]
            ],
            "warnings": data["warnings"],
            "notes": data["notes"],
        }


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


def line_error(root: ET.Element) -> str:
    """Extract TallyPrime's <LINEERROR> text when a report or company name fails."""
    errs = [(el.text or "").strip() for el in root.iter("LINEERROR") if (el.text or "").strip()]
    return "; ".join(dict.fromkeys(errs))


def looks_like_tally(root: ET.Element) -> bool:
    if root.tag.upper() != "ENVELOPE":
        return False
    return any(el.tag in ("VOUCHER", "LEDGER", "COMPANY", "COLLECTION", "TALLYMESSAGE") for el in root.iter())


def _text(el: ET.Element, path: str) -> str:
    """A field by Tally tag path ('A/B' descends); the first non-empty match."""
    cur = [el]
    for part in path.split("/"):
        cur = [c for x in cur for c in x if c.tag == part]
    return next(((c.text or "").strip() for c in cur if (c.text or "").strip()), "")


def first(el: ET.Element, paths: list[str]) -> str:
    return next((v for p in paths if (v := _text(el, p))), "")


def amount(value: object) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    v = re.sub(r"[^\d.\-]", "", (str(value or "")).split("@")[0].split("=")[0])
    try:
        return float(v) if v not in ("", "-", ".") else 0.0
    except ValueError:
        return 0.0


def iso(value: object) -> str:
    v = (str(value or "")).strip()
    if not v:
        return ""
    if re.fullmatch(r"\d{8}", v):
        return f"{v[:4]}-{v[4:6]}-{v[6:]}"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return v
    for fmt in _MONTH_FORMATS:
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            continue
    return v


def _safe_date(s: str) -> date | None:
    try:
        return date.fromisoformat(s) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) else None
    except ValueError:
        return None


def _company_books_window(companies: list[dict], selected: str) -> tuple[date, date] | None:
    match = next((c for c in companies if c["name"].lower() == selected.lower()), companies[0] if companies else None)
    if not match:
        return None
    start = _safe_date(match.get("books_from", "")) or _safe_date(match.get("starting_from", ""))
    end = _safe_date(match.get("last_voucher_date", "")) or _safe_date(match.get("ending_at", ""))
    if start and end and start <= end:
        return start, end
    if start:
        fy_end = date(start.year + (1 if start.month >= 4 else 0), 3, 31)
        return start, max(fy_end, date.today())
    return None


def read_companies(root: ET.Element) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for el in root.iter("COMPANY"):
        name = (el.get("NAME") or _text(el, "NAME") or _text(el, "REMOTECMPINFO.LIST/REMOTECMPNAME")).strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append({
            "name": name,
            "guid": _text(el, "GUID"),
            "starting_from": iso(_text(el, "STARTINGFROM")),
            "books_from": iso(_text(el, "BOOKSFROM")),
            "ending_at": iso(_text(el, "ENDINGAT")),
            "last_voucher_date": iso(_text(el, "LASTVOUCHERDATE")),
        })
    return out


def read_ledgers(root: ET.Element, cfg: dict) -> list[dict]:
    out = []
    for el in root.iter("LEDGER"):
        name = (el.get("NAME") or _text(el, "NAME") or _text(el, "LANGUAGENAME.LIST/NAME.LIST/NAME")).strip()
        if not name:
            continue
        f = cfg["ledger_fields"]
        parent = _text(el, "PARENT") or _text(el, "PARENT.LIST/PARENT")
        out.append({
            "name": name,
            "parent": parent,
            "guid": _text(el, "GUID"),
            "gstin": first(el, f["gstin"]),
            "udyam": first(el, f["udyam_number"]).upper(),
            "msme_type": first(el, f["msme_type"]),
        })
    return out


def _entries(v: ET.Element) -> list[dict]:
    rows = []
    for tag in ("ALLLEDGERENTRIES.LIST", "LEDGERENTRIES.LIST"):
        for e in v.findall(tag):
            rows.append({
                "ledger": _text(e, "LEDGERNAME"),
                "amount": amount(_text(e, "AMOUNT")),
                "party": _text(e, "ISPARTYLEDGER").lower() == "yes",
                "bills": [
                    {"name": _text(b, "NAME"), "type": _text(b, "BILLTYPE"), "amount": amount(_text(b, "AMOUNT"))}
                    for b in e.findall("BILLALLOCATIONS.LIST")
                ],
            })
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
        vdate = iso(_text(v, "DATE") or _text(v, "EFFECTIVEDATE"))
        out.append({
            "guid": _text(v, "GUID") or v.get("REMOTEID", ""),
            "type": _text(v, "VOUCHERTYPENAME") or v.get("VCHTYPE", ""),
            "number": _text(v, "VOUCHERNUMBER"),
            "date": vdate,
            "party": _text(v, "PARTYLEDGERNAME"),
            "reference": _text(v, "REFERENCE"),
            "reference_date": iso(_text(v, "REFERENCEDATE")),
            "order_no": first(v, cfg.get("order_number_fields") or []),
            "narration": _text(v, "NARRATION"),
            "entries": _entries(v),
        })
    return out


def _dedupe_vouchers(vouchers: list[dict]) -> list[dict]:
    seen: set[tuple[str, ...]] = set()
    out: list[dict] = []
    for v in vouchers:
        key = (
            (v["guid"],)
            if v.get("guid")
            else (v.get("type", ""), v.get("number", ""), v.get("date", ""), v.get("party", ""))
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(v)
    return out


def read_export(data: bytes, cfg: dict | None = None) -> dict | None:
    """A Tally XML export (a server response or a file): {"ledgers": [...], "vouchers": [...]}. None if the XML is not
    from Tally; ValueError if it is not XML at all."""
    cfg = cfg or load_config()
    root = parse_xml(data)
    if not looks_like_tally(root):
        return None
    return {"ledgers": read_ledgers(root, cfg), "vouchers": _dedupe_vouchers(read_vouchers(root, cfg))}


def _pick(d: dict, *keys: str) -> object:
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return ""


def read_json_export(data: bytes) -> dict | None:
    """Parse a read-only JSON export from a custom Windows Tally proxy into our normalized ledger/voucher shape."""
    text = data.decode("utf-8-sig", "replace").strip()
    if not text or text[0] not in "{[":
        return None
    try:
        obj = json.loads(text)
    except ValueError:
        return None
    if isinstance(obj, dict) and isinstance(obj.get("data"), dict):
        obj = obj["data"]
    if not isinstance(obj, dict):
        return None
    raw_ledgers = obj.get("ledgers") or obj.get("suppliers") or obj.get("parties")
    raw_vouchers = obj.get("vouchers") or obj.get("daybook") or obj.get("entries")
    if raw_ledgers is None and raw_vouchers is None:
        return None

    ledgers = []
    for lg in raw_ledgers or []:
        if not isinstance(lg, dict):
            continue
        name = str(_pick(lg, "name", "ledger_name", "vendor_name", "party")).strip()
        if not name:
            continue
        ledgers.append({
            "name": name,
            "parent": str(_pick(lg, "parent", "group") or "Sundry Creditors").strip(),
            "guid": str(_pick(lg, "guid", "id")).strip(),
            "gstin": str(_pick(lg, "gstin", "party_gstin")).strip().upper(),
            "udyam": str(_pick(lg, "udyam", "udyam_number", "udyam_reg_number")).strip().upper(),
            "msme_type": str(_pick(lg, "msme_type", "enterprise_type", "msme_category")).strip(),
        })

    vouchers = []
    for v in raw_vouchers or []:
        if not isinstance(v, dict):
            continue
        raw_entries = v.get("entries") or v.get("ledger_entries") or []
        entries = []
        for e in raw_entries:
            if not isinstance(e, dict):
                continue
            bills = [
                {
                    "name": str(_pick(b, "name", "bill_name", "ref")).strip(),
                    "type": str(_pick(b, "type", "bill_type") or "New Ref").strip(),
                    "amount": amount(_pick(b, "amount")),
                }
                for b in (e.get("bills") or e.get("bill_allocations") or [])
                if isinstance(b, dict)
            ]
            entries.append({
                "ledger": str(_pick(e, "ledger", "ledger_name", "name")).strip(),
                "amount": amount(_pick(e, "amount")),
                "party": bool(e.get("party") or str(e.get("is_party_ledger", "")).lower() == "yes"),
                "bills": bills,
            })
        party = str(_pick(v, "party", "party_name", "party_ledger_name", "vendor_name")).strip()
        if not entries and _pick(v, "amount", "taxable_amount") != "":
            amt = amount(_pick(v, "taxable_amount", "amount"))
            ref_name = str(_pick(v, "reference", "bill_no", "invoice_no", "number")).strip()
            entries = [
                {"ledger": party, "amount": amt, "party": True,
                 "bills": [{"name": ref_name, "type": "New Ref", "amount": amt}] if ref_name else []},
                {"ledger": "Purchases", "amount": -amt, "party": False, "bills": []},
            ]
        vouchers.append({
            "guid": str(_pick(v, "guid", "id", "remote_id")).strip(),
            "type": str(_pick(v, "type", "voucher_type", "vch_type")).strip(),
            "number": str(_pick(v, "number", "voucher_number", "vch_no")).strip(),
            "date": iso(_pick(v, "date", "voucher_date")),
            "party": party,
            "reference": str(_pick(v, "reference", "bill_no", "invoice_no")).strip(),
            "reference_date": iso(_pick(v, "reference_date", "invoice_date")),
            "order_no": str(_pick(v, "order_no", "po_no")).strip(),
            "narration": str(_pick(v, "narration")).strip(),
            "entries": entries,
        })

    companies = []
    for c in obj.get("companies") or []:
        if isinstance(c, str) and c.strip():
            companies.append({"name": c.strip(), "guid": "", "starting_from": "", "books_from": "",
                              "ending_at": "", "last_voucher_date": ""})
        elif isinstance(c, dict) and c.get("name"):
            companies.append({
                "name": str(c["name"]).strip(),
                "guid": str(c.get("guid", "")),
                "starting_from": iso(c.get("starting_from", "")),
                "books_from": iso(c.get("books_from", "")),
                "ending_at": iso(c.get("ending_at", "")),
                "last_voucher_date": iso(c.get("last_voucher_date", "")),
            })

    return {
        "ledgers": ledgers,
        "vouchers": vouchers,
        "companies": companies,
        "company": str(obj.get("company") or ""),
    }
