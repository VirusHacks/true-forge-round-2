"""A stand-in for TallyPrime's XML server, for the demo and the tests, plus writers for Tally-style XML.

  python -m harness.workspace.fake_tally --dir examples/client-demo/tally [--port 9000]

It answers Export requests only: the ledger collection with ledgers.xml and the Day Book with daybook.xml from
``--dir`` (vouchers outside the requested dates are left out, as Tally does). Any other request gets an error, so a
client that tried to write would fail loudly here too. The XML shape follows our reading of Tally's export format
(harness/workspace/tally.py); it is not a copy of Tally's output.
"""

from __future__ import annotations

import argparse
import re
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from xml.sax.saxutils import escape


def _el(tag: str, value: object) -> str:
    return f"<{tag}>{escape(str(value))}</{tag}>"


def envelope(body: str) -> str:
    return ("<ENVELOPE><HEADER><VERSION>1</VERSION><STATUS>1</STATUS></HEADER><BODY><DESC></DESC><DATA>"
            f"{body}</DATA></BODY></ENVELOPE>")


def ledgers_xml(ledgers: list[dict]) -> str:
    """ledgers: [{name, parent, gstin?, udyam?, msme_type?}]"""
    parts = []
    for lg in ledgers:
        msme = ""
        if lg.get("udyam") or lg.get("msme_type"):
            msme = ("<MSMEREGISTRATIONDETAILS.LIST>" + _el("MSMEENTERPRISETYPE", lg.get("msme_type", "")) +
                    _el("UDYAMREGNUMBER", lg.get("udyam", "")) + "</MSMEREGISTRATIONDETAILS.LIST>")
        parts.append(f'<LEDGER NAME="{escape(lg["name"], {chr(34): "&quot;"})}">' + _el("NAME", lg["name"]) +
                     _el("PARENT", lg.get("parent", "")) + _el("GUID", lg.get("guid", "")) +
                     (_el("PARTYGSTIN", lg["gstin"]) if lg.get("gstin") else "") + msme + "</LEDGER>")
    return envelope("<COLLECTION>" + "".join(parts) + "</COLLECTION>")


def _entry(ledger: str, amount: float, party: bool = False, bills: list[dict] | None = None) -> str:
    bill_xml = "".join("<BILLALLOCATIONS.LIST>" + _el("NAME", b["name"]) + _el("BILLTYPE", b["type"]) +
                       _el("AMOUNT", f"{b['amount']:.2f}") + "</BILLALLOCATIONS.LIST>" for b in bills or [])
    return ("<LEDGERENTRIES.LIST>" + _el("LEDGERNAME", ledger) +
            _el("ISDEEMEDPOSITIVE", "Yes" if amount < 0 else "No") + _el("ISPARTYLEDGER", "Yes" if party else "No") +
            _el("AMOUNT", f"{amount:.2f}") + bill_xml + "</LEDGERENTRIES.LIST>")


def voucher_xml(v: dict) -> str:
    """v: {type, number, date (YYYY-MM-DD), party, guid, reference?, reference_date?, order_no?, entries: [{ledger,
    amount (Tally sign: debit negative), party?, bills?}]}"""
    d = v["date"].replace("-", "")
    head = (_el("DATE", d) + _el("GUID", v["guid"]) + _el("VOUCHERTYPENAME", v["type"]) +
            _el("VOUCHERNUMBER", v["number"]) + _el("PARTYLEDGERNAME", v["party"]))
    if v.get("reference"):
        head += _el("REFERENCE", v["reference"])
    if v.get("reference_date"):
        head += _el("REFERENCEDATE", v["reference_date"].replace("-", ""))
    if v.get("order_no"):
        head += "<INVOICEORDERLIST.LIST>" + _el("BASICPURCHASEORDERNO", v["order_no"]) + "</INVOICEORDERLIST.LIST>"
    entries = "".join(_entry(e["ledger"], e["amount"], e.get("party", False), e.get("bills")) for e in v["entries"])
    return (f'<TALLYMESSAGE><VOUCHER REMOTEID="{escape(v["guid"])}" VCHTYPE="{escape(v["type"])}" ACTION="Create">'
            + head + entries + "</VOUCHER></TALLYMESSAGE>")


def daybook_xml(vouchers: list[dict]) -> str:
    return envelope("".join(voucher_xml(v) for v in vouchers))


def _between(daybook: str, start: str, end: str) -> str:
    """Keep only the vouchers dated from ``start`` to ``end`` (YYYYMMDD)."""
    root = ET.fromstring(daybook)
    data = root.find("BODY/DATA")
    for msg in list(data if data is not None else []):
        v = msg.find("VOUCHER")
        d = (v.findtext("DATE") or "") if v is not None else ""
        if d and not start <= d <= end:
            data.remove(msg)
    return ET.tostring(root, encoding="unicode")


def make_handler(folder: Path) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        requests: list[str] = []

        def log_message(self, *args) -> None:  # noqa: ANN002 - quiet
            pass

        def _reply(self, code: int, body: str) -> None:
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/xml; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:  # noqa: N802 - http.server's naming
            body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8", "replace")
            Handler.requests.append(body)
            if not re.search(r"<TALLYREQUEST>\s*Export\s*</TALLYREQUEST>", body, re.IGNORECASE):
                self._reply(400, envelope("<LINEERROR>only Export is allowed by this stand-in</LINEERROR>"))
                return
            if "CloseDeskLedgers" in body:
                self._reply(200, (folder / "ledgers.xml").read_text())
            elif "CloseDeskCompanies" in body or re.search(r"<ID>\s*List of Companies\s*</ID>", body):
                xml = (folder / "daybook.xml").read_text()
                dates = sorted(re.findall(r"<DATE>(\d{8})</DATE>", xml))
                start_d = dates[0] if dates else ""
                end_d = dates[-1] if dates else ""
                comp = (
                    "<COLLECTION><COMPANY NAME=\"Demo Company\">"
                    "<NAME>Demo Company</NAME>"
                    + (_el("STARTINGFROM", start_d) + _el("BOOKSFROM", start_d) if start_d else "")
                    + (_el("LASTVOUCHERDATE", end_d) if end_d else "")
                    + "</COMPANY></COLLECTION>"
                )
                self._reply(200, envelope(comp))
            elif re.search(r"<ID>\s*(?:DayBook|CloseDeskVouchers)\s*</ID>", body):
                start = re.search(r"<SVFROMDATE[^>]*>(\d{8})<", body)
                end = re.search(r"<SVTODATE[^>]*>(\d{8})<", body)
                xml = (folder / "daybook.xml").read_text()
                self._reply(200, _between(xml, start.group(1) if start else "0", end.group(1) if end else "99999999"))
            else:
                self._reply(200, envelope("<LINEERROR>unknown report</LINEERROR>"))

    return Handler


def serve(folder: Path, port: int = 9000, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(folder))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, help="folder with ledgers.xml and daybook.xml")
    ap.add_argument("--port", type=int, default=9000)
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 inside docker compose")
    args = ap.parse_args()
    folder = Path(args.dir)
    for f in ("ledgers.xml", "daybook.xml"):
        if not (folder / f).exists():
            raise SystemExit(f"{folder / f} is missing; make it with: make demo-client")
    print(f"stand-in Tally on http://{args.host}:{args.port} serving {folder} (Export requests only)", flush=True)
    serve(folder, args.port, args.host).serve_forever()


if __name__ == "__main__":
    main()
