"""REST routes for client workspaces, served with the rest of the app API.

  GET   /api/clients                          every client: name, intake address, latest headline
  POST  /api/clients                          {"name", "gstin", "allowed_senders": [], "recipients": []}
  GET   /api/clients/{cid}                    settings, intake address, latest check, ingests, documents, outbox
  PATCH /api/clients/{cid}                    settings (name, gstin, tax_rate, intake, alerts, tally)
  POST  /api/clients/{cid}/upload             multipart "file" (one or more): .eml, .pdf, .csv or Tally .xml
  POST  /api/clients/{cid}/ingests/{iid}/accept   take in an email that was held for its sender
  POST  /api/clients/{cid}/check              run the daily check now
  POST  /api/clients/{cid}/notify             {"kind": "alerts" | "weekly"}: send now
  POST  /api/clients/{cid}/tally/probe        test Tally connection & preview companies/counts (strictly read-only)
  POST  /api/clients/{cid}/tally/sync         read the client's Tally now (read-only; optional url/company/dates)
  POST  /api/clients/{cid}/suppliers/{vid}    {"msme_flag": "N"|"Y"|"", "why"}: a decision kept across syncs
  GET   /api/clients/{cid}/doc?path=...       a document or email of the client's living case
  POST  /api/intake/email/{token}             an inbound-email service posts one raw email (secret link)
  GET   /api/clients/{cid}/outbox/{name}      one email that was sent (or kept), as text and HTML
  POST  /api/clients/{cid}/review             {"tax_year_end": "2027-03-31"}: freeze a copy and load it for the year-end
                                              review (then Start review in the app, as for any case)
  GET   /api/notifications                    active escalated notifications across visible clients (Neon or local)
  POST  /api/notifications/{cid}/{nid}        {"action": "ack" | "snooze" | "resolve" | "unread", "days": 2}
  POST  /api/clients/{cid}/invoices/mark-paid 1-click record a payment into live/ledger.csv and re-check
  POST  /api/clients/{cid}/invoices/add       add/update one supplier + invoice (+ optional GRN) directly
  POST  /api/clients/{cid}/invoices/scan      multipart "file": PDF/photo -> TrueForge Vision OCR pre-fill
  GET   /api/clients/{cid}/monthly            12-month FY calendar (Apr-Mar), Form MSME-1 H1/H2 readiness, suppliers

Workspace work is file and PDF work, so every route runs it off the event loop.
"""

from __future__ import annotations

import asyncio
import email
import email.policy
import hmac
import os
import re
from datetime import date
from pathlib import Path

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse

from harness import auth
from harness.workspace import check, connectors, intake, mailbox, mailer, notify, ops, store

MAX_UPLOAD = 30 * 1024 * 1024
NAME = re.compile(r"^[A-Za-z0-9._~-]+$")


def _client(cid: str) -> store.Workspace:
    return store.get(cid)


def _detail(ws: store.Workspace) -> dict:
    s = ws.settings
    reviews = sorted((p.parent.name for p in (ws.root / "reviews").glob("*/case")), reverse=True) \
        if (ws.root / "reviews").is_dir() else []
    held = {i["accepts"] for i in ws.ingests(5000) if i.get("accepts")}
    ingests = [{**i, "accepted": i["id"] in held} for i in ws.ingests(100)]
    today = store.today()
    years: dict[str, int] = {}
    for r in ws.table("ledger.csv"):
        if r.get("type") == "INVOICE" and r.get("date"):
            try:
                end = store.tax_year_of(date.fromisoformat(r["date"]))[1]
            except ValueError:
                continue
            if end < today:
                years[end.isoformat()] = years.get(end.isoformat(), 0) + 1
    review_years = [{"end": e, "label": f"FY {int(e[:4]) - 1}-{e[2:4]}", "invoices": n}
                    for e, n in sorted(years.items(), reverse=True)]
    return {"id": ws.id, "settings": s, "intake_address": store.intake_address(ws.id), "review_years": review_years,
            "mailbox": bool(store.intake_address(ws.id)), "smtp": mailer.smtp_configured(),
            "mail_provider": mailer.mail_provider(),
            "status": ws.status(), "ingests": ingests, "documents": ws.documents(), "outbox": mailer.outbox(ws, 30),
            "reviews": reviews, "today": today.isoformat()}


def _error(e: Exception, code: int = 400) -> JSONResponse:
    message = e.args[0] if isinstance(e, KeyError) and e.args else str(e)    # a KeyError's str() adds quotes
    return JSONResponse({"error": str(message)}, status_code=code)


def register(server, run, cases_root: Path) -> None:  # noqa: ANN001 - MCPServer and the harness Run
    root = cases_root.resolve()

    @server.custom_route("/api/intake/email/{token}", methods=["POST"])
    async def inbound_email(request: Request):
        """An inbound-email service (CloudMailin, SendGrid Inbound Parse, Mailgun) posting one email. The secret is in
        the path (INTAKE_WEBHOOK_TOKEN); the email goes to its client by the address's +tag or, failing that, by the
        one client that allows its sender. Accepts the raw message as the body (message/rfc822), or as the form field
        "message" (CloudMailin's Raw format) or "email" (SendGrid's raw mode)."""
        expected = os.environ.get("INTAKE_WEBHOOK_TOKEN", "")
        if not expected or not hmac.compare_digest(request.path_params["token"], expected):
            return JSONResponse({"error": "unknown intake link"}, status_code=403)
        raw: bytes | None = None
        ctype = request.headers.get("content-type", "")
        if ctype.startswith(("multipart/form-data", "application/x-www-form-urlencoded")):
            form = await request.form(max_part_size=intake.MAX_EMAIL)
            for field in ("message", "email"):
                value = form.get(field)
                if value is not None:
                    raw = await value.read() if hasattr(value, "read") else str(value).encode()
                    break
        else:
            raw = await request.body()
        if not raw or len(raw) > intake.MAX_EMAIL:
            return JSONResponse({"error": "no email in the request (send the raw message)"}, status_code=422)
        out = await asyncio.to_thread(mailbox.take_in, raw)
        if out.get("routed") and not out.get("duplicate"):
            await asyncio.to_thread(check.run_check, store.get(out["client"]))
        elif not out.get("routed"):
            await asyncio.to_thread(mailbox.unrouted, None, out["reason"], raw)
        return JSONResponse(out)                 # 200 either way: an unknown client is logged, not bounced

    @server.custom_route("/api/clients", methods=["GET", "POST"])
    async def clients(request: Request):
        if request.method == "GET":
            user = auth.user_of(request)
            return JSONResponse(await asyncio.to_thread(
                lambda: [w.summary() for w in store.all_workspaces() if auth.can_see_client(user, w.id)]))
        try:
            body = await request.json()
        except ValueError:
            return _error(ValueError("invalid JSON body"))

        def make() -> dict:
            ws = store.create(str(body.get("name", "")), gstin=body.get("gstin") or "",
                              intake={"allowed_senders": [s.strip() for s in body.get("allowed_senders") or []
                                                          if s.strip()]},
                              alerts={"recipients": [r.strip() for r in body.get("recipients") or [] if r.strip()]})
            auth.claim(request, "client", ws.id)       # the client belongs to the firm that added it
            check.run_check(ws)
            return _detail(ws)
        try:
            return JSONResponse(await asyncio.to_thread(make))
        except ValueError as e:
            return _error(e)

    @server.custom_route("/api/clients/{cid}", methods=["GET", "PATCH"])
    async def client(request: Request):
        try:
            ws = _client(request.path_params["cid"])
        except KeyError as e:
            return _error(e, 404)
        if request.method == "PATCH":
            try:
                body = await request.json()
            except ValueError:
                return _error(ValueError("invalid JSON body"))
            try:
                await asyncio.to_thread(ws.save_settings, body)
                await asyncio.to_thread(check.run_check, ws)
            except ValueError as e:
                return _error(e)
        return JSONResponse(await asyncio.to_thread(_detail, ws))

    @server.custom_route("/api/clients/{cid}/upload", methods=["POST"])
    async def upload(request: Request):
        try:
            ws = _client(request.path_params["cid"])
        except KeyError as e:
            return _error(e, 404)
        form = await request.form()
        files = [f for f in form.getlist("file") if hasattr(f, "read")]
        if not files:
            return _error(ValueError("send one or more files as the multipart field 'file'"))
        payload = []
        for f in files:
            data = await f.read()
            if len(data) > MAX_UPLOAD:
                return _error(ValueError(f"{f.filename} is larger than {MAX_UPLOAD // 2**20} MB"))
            payload.append((f.filename or "upload", data))

        def take() -> dict:
            records = [intake.ingest_file(ws, name, data) for name, data in payload]
            status = check.run_check(ws)
            return {"ingests": records, "status": status}
        return JSONResponse(await asyncio.to_thread(take))

    @server.custom_route("/api/clients/{cid}/ingests/{iid}/accept", methods=["POST"])
    async def accept(request: Request):
        try:
            ws = _client(request.path_params["cid"])
            rec = await asyncio.to_thread(intake.accept_held, ws, request.path_params["iid"])
            await asyncio.to_thread(check.run_check, ws)
        except KeyError as e:
            return _error(e, 404)
        return JSONResponse(rec)

    @server.custom_route("/api/clients/{cid}/check", methods=["POST"])
    async def check_now(request: Request):
        try:
            ws = _client(request.path_params["cid"])
            return JSONResponse(await asyncio.to_thread(check.run_check, ws))
        except KeyError as e:
            return _error(e, 404)

    @server.custom_route("/api/clients/{cid}/notify", methods=["POST"])
    async def notify_now(request: Request):
        kind = str((await request.json()).get("kind", "weekly"))
        if kind not in ("alerts", "weekly"):
            return _error(ValueError("kind must be 'alerts' or 'weekly'"))
        try:
            ws = _client(request.path_params["cid"])
        except KeyError as e:
            return _error(e, 404)

        def send() -> list[dict]:
            status = ws.status() or check.run_check(ws)
            return notify.run_notifications(ws, status, force=kind)
        return JSONResponse({"sent": await asyncio.to_thread(send)})

    def _parse_iso_opt(val: object, label: str) -> date | None:
        raw = str(val or "").strip()
        if not raw:
            return None
        try:
            return date.fromisoformat(raw)
        except ValueError as e:
            raise ValueError(f"{label} must be YYYY-MM-DD") from e

    @server.custom_route("/api/clients/{cid}/tally/probe", methods=["POST"])
    async def tally_probe(request: Request):
        try:
            ws = _client(request.path_params["cid"])
        except KeyError as e:
            return _error(e, 404)
        raw_body = await request.body()
        try:
            body = await request.json() if raw_body.strip() else {}
        except ValueError:
            return _error(ValueError("invalid JSON body"))
        if not isinstance(body, dict):
            return _error(ValueError("JSON body must be an object"))
        try:
            url = body.get("url")
            company = body.get("company")
            start = _parse_iso_opt(body.get("start"), "start")
            end = _parse_iso_opt(body.get("end"), "end")
            res = await asyncio.to_thread(
                connectors.tally_probe,
                ws,
                url=str(url) if url is not None else None,
                company=str(company) if company is not None else None,
                start=start,
                end=end,
            )
            return JSONResponse(res)
        except Exception as e:
            return _error(e)

    @server.custom_route("/api/clients/{cid}/tally/sync", methods=["POST"])
    async def tally_sync(request: Request):
        try:
            ws = _client(request.path_params["cid"])
        except KeyError as e:
            return _error(e, 404)
        raw_body = await request.body()
        try:
            body = await request.json() if raw_body.strip() else {}
        except ValueError:
            return _error(ValueError("invalid JSON body"))
        if not isinstance(body, dict):
            return _error(ValueError("JSON body must be an object"))
        url = str(body.get("url") or "").strip() or None
        company = str(body.get("company")).strip() if body.get("company") is not None else None
        save_conn = bool(body.get("save_connection"))
        if not url and not ws.settings["tally"].get("enabled"):
            return _error(ValueError("turn on the Tally connection in this client's settings or provide a Tally URL"))
        try:
            start = _parse_iso_opt(body.get("start"), "start")
            end = _parse_iso_opt(body.get("end"), "end")
        except ValueError as e:
            return _error(e)

        def sync() -> dict:
            rec = connectors.tally_sync(
                ws,
                url=url,
                company=company,
                start=start,
                end=end,
                save_connection=save_conn,
            )
            if rec["status"] != "failed":
                check.run_check(ws)
            return rec
        try:
            return JSONResponse(await asyncio.to_thread(sync))
        except ValueError as e:
            return _error(e)

    @server.custom_route("/api/clients/{cid}/suppliers/{vid}", methods=["POST"])
    async def supplier(request: Request):
        """{"msme_flag": "N", "why": "..."}: a person's decision about one supplier, kept across syncs."""
        try:
            body = await request.json()
        except ValueError:
            return _error(ValueError("invalid JSON body"))
        try:
            ws = _client(request.path_params["cid"])
            flag = str(body.get("msme_flag", ""))
            vid = request.path_params["vid"]
            name = next((r["vendor_name"] for r in ws.table("vendor_master.csv") if r["vendor_id"] == vid), vid)
            said = {"N": "marked not MSME", "Y": "marked MSME", "": "MSME status cleared"}.get(flag, f"set to {flag}")
            rec = await asyncio.to_thread(ws.set_override, "vendor_master.csv", vid, "msme_flag", flag,
                                          str(body.get("why", ""))[:300], f"{name} {said} by a person in the app")
            await asyncio.to_thread(check.run_check, ws)
        except KeyError as e:
            return _error(e, 404)
        except ValueError as e:
            return _error(e)
        return JSONResponse(rec)

    @server.custom_route("/api/clients/{cid}/doc", methods=["GET"])
    async def doc(request: Request):
        try:
            ws = _client(request.path_params["cid"])
        except KeyError as e:
            return _error(e, 404)
        base = ws.live.resolve()
        target = (base / request.query_params.get("path", "")).resolve()
        if base not in target.parents or not target.is_file():
            return _error(ValueError("not a document of this client"), 404)
        media = {
            ".pdf": "application/pdf",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
        }.get(target.suffix.lower(), "text/plain; charset=utf-8")
        return FileResponse(target, media_type=media, headers={"X-Content-Type-Options": "nosniff"})

    @server.custom_route("/api/clients/{cid}/outbox/{name}", methods=["GET"])
    async def outbox_message(request: Request):
        name = request.path_params["name"]
        try:
            ws = _client(request.path_params["cid"])
        except KeyError as e:
            return _error(e, 404)
        path = ws.root / "outbox" / f"{name}.eml"
        if not NAME.match(name) or not path.is_file():
            return _error(ValueError("no such email"), 404)
        msg = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
        text = msg.get_body(("plain",))
        rich = msg.get_body(("html",))
        return JSONResponse({"subject": str(msg["Subject"]), "to": str(msg["To"]), "date": str(msg["Date"]),
                             "text": text.get_content() if text else "", "html": rich.get_content() if rich else ""})

    @server.custom_route("/api/clients/{cid}/review", methods=["POST"])
    async def review(request: Request):
        try:
            body = await request.json()
        except ValueError:
            return _error(ValueError("invalid JSON body"))
        try:
            ws = _client(request.path_params["cid"])
            end = date.fromisoformat(str(body.get("tax_year_end") or ""))
            if (end.month, end.day) != (3, 31):
                raise ValueError("the tax year ends on 31 March")
        except KeyError as e:
            return _error(e, 404)
        except ValueError as e:
            return _error(ValueError(f"tax_year_end: {e}"))
        if run.busy() and not body.get("force"):
            return JSONResponse({"error": f"A review of {run.active_case} is in progress (stage {run.stage}).",
                                 "busy": True}, status_code=409)
        try:
            case_dir = await asyncio.to_thread(ws.snapshot_for_review, root, end)
        except ValueError as e:
            return _error(e)
        rel = str(case_dir.relative_to(root))
        run.reset()
        run.session = None
        run.active_case = rel
        return JSONResponse({"case": rel})

    @server.custom_route("/api/notifications", methods=["GET"])
    async def notifications_list(request: Request):
        user = auth.user_of(request)
        include_resolved = request.query_params.get("all") in ("1", "true", "yes")

        def load() -> dict:
            visible = [w for w in store.all_workspaces() if auth.can_see_client(user, w.id)]
            return ops.list_notifications(visible, include_resolved=include_resolved)

        return JSONResponse(await asyncio.to_thread(load))

    @server.custom_route("/api/notifications/{cid}/{nid}", methods=["POST"])
    async def notification_act(request: Request):
        cid = request.path_params["cid"]
        nid = request.path_params["nid"]
        if not await asyncio.to_thread(auth.can_see_client, auth.user_of(request), cid):
            return _error(KeyError(f"no client {cid!r}"), 404)
        try:
            body = await request.json()
        except ValueError:
            return _error(ValueError("invalid JSON body"))
        try:
            ws = _client(cid)
            action = str(body.get("action") or "ack")
            days = int(body.get("days") or 2)
            rec = await asyncio.to_thread(ops.act_notification, ws, nid, action, days)
        except KeyError as e:
            return _error(e, 404)
        except ValueError as e:
            return _error(e)
        return JSONResponse(rec)

    @server.custom_route("/api/clients/{cid}/invoices/mark-paid", methods=["POST"])
    async def mark_paid(request: Request):
        try:
            body = await request.json()
        except ValueError:
            return _error(ValueError("invalid JSON body"))
        try:
            ws = _client(request.path_params["cid"])
            out = await asyncio.to_thread(
                ops.mark_invoice_paid,
                ws,
                invoice_no=str(body.get("invoice_no") or ""),
                vendor_id=str(body.get("vendor_id") or "") or None,
                paid_date=str(body.get("paid_date") or "") or None,
                amount=body.get("amount"),
                reference_utr=str(body.get("reference_utr") or ""),
            )
        except KeyError as e:
            return _error(e, 404)
        except ValueError as e:
            return _error(e)
        return JSONResponse(out)

    @server.custom_route("/api/clients/{cid}/invoices/add", methods=["POST"])
    async def add_invoice(request: Request):
        try:
            body = await request.json()
        except ValueError:
            return _error(ValueError("invalid JSON body"))
        try:
            ws = _client(request.path_params["cid"])
            out = await asyncio.to_thread(ops.add_manual_invoice, ws, body)
        except KeyError as e:
            return _error(e, 404)
        except ValueError as e:
            return _error(e)
        return JSONResponse(out)

    @server.custom_route("/api/clients/{cid}/invoices/scan", methods=["POST"])
    async def scan_invoice(request: Request):
        try:
            ws = _client(request.path_params["cid"])
        except KeyError as e:
            return _error(e, 404)
        form = await request.form()
        files = [f for f in form.getlist("file") if hasattr(f, "read")]
        if not files:
            return _error(ValueError("upload a PDF or photo in the multipart field 'file'"))
        f = files[0]
        data = await f.read()
        if len(data) > MAX_UPLOAD:
            return _error(ValueError(f"{f.filename} is larger than {MAX_UPLOAD // 2**20} MB"))
        try:
            out = await asyncio.to_thread(ops.scan_invoice_document, ws, f.filename or "invoice.pdf", data)
        except ValueError as e:
            return _error(e)
        return JSONResponse(out)

    @server.custom_route("/api/clients/{cid}/monthly", methods=["GET"])
    async def monthly(request: Request):
        try:
            ws = _client(request.path_params["cid"])
        except KeyError as e:
            return _error(e, 404)
        return JSONResponse(await asyncio.to_thread(ops.monthly_summary, ws))
