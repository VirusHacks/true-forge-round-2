"""REST routes for the web app, served by the same process as the MCP server (one active case, one review).

  GET  /api/cases                 case folders the app can load (samples, base, hard, judge set, uploads)
  POST /api/cases/upload          a judge's case as a ZIP (multipart field "file"); validated before it is loaded
  POST /api/active-case           {"case": "<folder>"}: load it; the next session reviews it
  GET  /api/run                   live progress (stage, vendors investigated) and, once verified, the result
  GET  /api/doc?path=...          a document or email of the active case, for citation links
  POST /api/start-review          {"agent": "<domain-agent>"}: open a TrueForge session on the loaded case and send
                                  the instruction; the app then shows that live session (approval happens there)
  GET  /api/runs?limit=30         past reviews with a verified result, newest first
  GET  /api/report?run=<id>       everything about one review: result, display card, action batch, filing, action
                                  ledger, recorded facts, the entity table and the case settings
  GET  /api/export?run=<id>       the review's records as CSV (one row per record, with its sources)
  ?run=<id> on /api/doc and /api/trace serves a past review instead of the active one
  GET  /api/difficulty            how hard each flagged entity is, for the model router (harness/router)
"""

import asyncio
import contextlib
import csv
import io
import json
import os
import re
import shutil
import threading
import time
import urllib.request
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

import yaml
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse

from harness import auth
from harness.ingest.normalize import read_table
from harness.ingest.reader import load_case
from harness.ingest.validate import validate_case
from harness.plugin_api import plugin_record_citations, plugin_record_id, plugin_records, plugin_ui_result
from harness.router.difficulty import band as difficulty_band
from harness.router.difficulty import score as difficulty_score
from harness.router.log import decisions_for

TRUEFORGE = os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790")
MAX_UPLOAD = 50 * 1024 * 1024
MAX_UNPACKED = 200 * 1024 * 1024     # a ZIP bomb is refused before anything is written
MAX_FILES = 2000
RUNS_ROOT = Path(os.environ.get("HARNESS_RUNS_DIR", Path(__file__).resolve().parents[1] / "runs"))
RUN_ID = re.compile(r"^[A-Za-z0-9._-]+$")


def _case_dirs(cases_root: Path, config_file: str = "case.yaml") -> list[Path]:
    return sorted(p.parent for p in cases_root.rglob(config_file) if p.parent.name == "case")


def _describe(cases_root: Path, case_dir: Path, domain: dict | None = None) -> dict:
    rel = str(case_dir.relative_to(cases_root))
    cfg_file = (domain or {}).get("input", {}).get("config_file", "case.yaml")
    config = yaml.safe_load((case_dir / cfg_file).read_text()) or {}
    folder = case_dir.parent
    edit = (folder / "EDIT.md").read_text() if (folder / "EDIT.md").exists() else None
    kind = rel.split("/")[0]
    count = lambda sub: len(list((case_dir / sub).glob("*"))) if (case_dir / sub).is_dir() else 0  # noqa: E731
    if domain:
        ent_tbl = domain["graph"]["entity_table"]
        ent_spec = domain["input"]["tables"].get(ent_tbl, {})
        rec_cfg = domain["pack"]["records"]
        rec_tbl = rec_cfg["table"]
        rec_spec = domain["input"]["tables"].get(rec_tbl, {})
        rec_where = rec_cfg.get("where") or {}
        rec_label = rec_cfg.get("label", "records")
        ent_label = domain["entity"] + "s"
        entities = len(read_table(case_dir / ent_tbl, ent_spec)[0]) if (case_dir / ent_tbl).exists() else 0
        if (case_dir / rec_tbl).exists():
            rec_rows = read_table(case_dir / rec_tbl, rec_spec)[0]
            records = sum(1 for r in rec_rows if all(r.get(k) == v for k, v in rec_where.items()))
        else:
            records = 0
        counts_map = {"entities": entities, "records": records, ent_label: entities, rec_label: records}
    else:
        with (case_dir / "ledger.csv").open(newline="", encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
            hdr = [c.strip().lower().replace(" ", "_") for c in rows[0]] if rows else []
            t_idx = next((i for i, h in enumerate(hdr) if h in ("type", "entry_type", "voucher_type", "txn_type")), -1)
            records = sum(
                1 for r in rows[1:] if 0 <= t_idx < len(r) and r[t_idx].strip().upper() == "INVOICE"
            )
        with (case_dir / "vendor_master.csv").open(newline="", encoding="utf-8-sig") as f:
            entities = max(sum(1 for r in csv.reader(f) if any(c.strip() for c in r)) - 1, 0)
        counts_map = {"entities": entities, "records": records, "vendors": entities, "invoices": records}
    return {"case": rel, "case_id": config.get("case_id"), "kind": kind,
            "company": (config.get("company") or {}).get("name"), **counts_map,
            "documents": count("documents"), "emails": count("correspondence"), "edit": edit}


def session_usage(session: dict | None, ended: float | None = None) -> dict | None:
    """Time, tokens and cost of the review started from the app, read from TrueForge's own turn metrics."""
    if not session:
        return None
    try:
        with urllib.request.urlopen(f"{TRUEFORGE}/api/v1/sessions/{session['id']}/turns", timeout=5) as r:
            turns = json.loads(r.read()).get("data", [])
    except Exception:  # noqa: BLE001 - metrics are a nicety; never break the progress view
        return None
    m = [((t.get("state") or {}).get("metrics") or {}) for t in turns]
    return {"session_id": session["id"], "seconds": round((ended or time.time()) - session["started"]),
            "input_tokens": sum(x.get("total_input_tokens") or 0 for x in m),
            "cost_usd": round(sum(x.get("total_cost_in_usd") or 0 for x in m), 4)}


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def _json(path: Path, default=None):  # noqa: ANN001, ANN202
    return json.loads(path.read_text()) if path.exists() else default


def run_dirs(limit: int = 30) -> list[Path]:
    """Past reviews that reached a verified result, newest first."""
    if not RUNS_ROOT.is_dir():
        return []
    dirs = [d for d in RUNS_ROOT.iterdir() if d.is_dir() and (d / "result.json").exists()]
    return sorted(dirs, key=lambda d: (d / "result.json").stat().st_mtime, reverse=True)[:limit]


def run_summary(d: Path) -> dict:
    cp = _json(d / "checkpoint.json", {}) or {}
    result = _json(d / "result.json", {}) or {}
    totals = {k: v for k, v in result.items() if isinstance(v, int | float) and not isinstance(v, bool)}
    return {"id": d.name, "case": cp.get("case"), "case_id": result.get("case_id"), "stage": cp.get("stage"),
            "updated_at": cp.get("updated_at"), "hash": cp.get("hash"), "totals": totals,
            "actions": [a.get("action") for a in _jsonl(d / "actions.jsonl")],
            "session": (cp.get("session") or {}).get("id")}


def register(server, run, cases_root: Path) -> None:  # noqa: ANN001 - MCPServer and harness Run
    root = cases_root.resolve()

    cfg_file = run.domain["input"]["config_file"]
    allowed_agents = set(run.domain.get("agents") or [f"{run.domain['name']}-review"])
    default_agent = (run.domain.get("agents") or [f"{run.domain['name']}-review"])[0]
    default_instruction = (
        run.domain.get("default_instruction") or f"Run the {run.domain['title']} review for this case."
    )

    from harness.workspace import api as workspace_api
    workspace_api.register(server, run, root)          # client workspaces: intake, Tally, daily check, alerts

    @server.custom_route("/api/health", methods=["GET"])
    async def health(_: Request):
        return JSONResponse({
            "ok": True,
            "domain": run.domain["name"],
            "case": run.active_case,
            "stage": run.stage,
            "busy": run.busy(),
            "flagged_count": len(run.flagged()) if run.drafts else 0,
            "recorded_count": len(run.recorded),
            "timings": run.timings,
        })

    @server.custom_route("/api/cases", methods=["GET"])
    async def cases(request: Request):
        user = auth.user_of(request)
        dirs = [d for d in _case_dirs(root, cfg_file) if auth.can_see_case(user, str(d.relative_to(root)))]
        return JSONResponse([_describe(root, d, run.domain) for d in dirs])

    @server.custom_route("/api/cases/upload", methods=["POST"])
    async def upload(request: Request):
        form = await request.form()
        file = form.get("file")
        if file is None:
            return JSONResponse({"error": "send the ZIP as the multipart field 'file'"}, status_code=400)
        data = await file.read()
        if len(data) > MAX_UPLOAD:
            return JSONResponse({"error": "the ZIP is larger than 50 MB"}, status_code=400)
        stamp = f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
        dest = root / "uploads" / stamp
        raw_dir = dest / "_raw"
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                infos = z.infolist()
                if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_UNPACKED:
                    return JSONResponse({"error": f"the ZIP holds more than {MAX_FILES} files or "
                                                  f"{MAX_UNPACKED // 2**20} MB unpacked"}, status_code=400)
                for name in z.namelist():
                    target = (raw_dir / name).resolve()
                    if raw_dir.resolve() not in target.parents and target != raw_dir.resolve():
                        return JSONResponse({"error": f"unsafe path in ZIP: {name}"}, status_code=400)
                raw_dir.mkdir(parents=True, exist_ok=True)
                z.extractall(raw_dir)
        except zipfile.BadZipFile:
            return JSONResponse({"error": "not a ZIP file"}, status_code=400)
        found = [p.parent for p in raw_dir.rglob(cfg_file) if "__MACOSX" not in p.parts]
        if not found:
            shutil.rmtree(dest, ignore_errors=True)
            return JSONResponse({"error": f"no {cfg_file} in the ZIP"}, status_code=400)
        case_dir = dest / "case"
        found[0].rename(case_dir)
        shutil.rmtree(raw_dir, ignore_errors=True)
        problems = validate_case(case_dir, run.domain_path)
        await asyncio.to_thread(auth.claim, request, "case", f"uploads/{stamp}")   # this firm's upload, no one else's
        return JSONResponse({"case": str(case_dir.relative_to(root)),
                             "fatal": [str(p) for p in problems if p.fatal],
                             "held": [str(p) for p in problems if not p.fatal][:50]})

    @server.custom_route("/api/active-case", methods=["GET", "POST"])
    async def active_case(request: Request):
        if request.method == "POST":
            body = await request.json()
            case = str(body.get("case", ""))
            target = (root / case).resolve()
            if root not in target.parents or not (target / cfg_file).exists() \
                    or not auth.can_see_case(auth.user_of(request), case):
                return JSONResponse({"error": f"no case folder {case!r}"}, status_code=400)
            if run.busy() and not body.get("force"):     # one review at a time: never overwrite a live one
                return JSONResponse({"error": f"A review of {run.active_case} is in progress (stage {run.stage}). "
                                              "Finish it, or load again with reset.", "busy": True}, status_code=409)
            run.reset()
            run.session = None                    # the next Start review opens a new session
            run.active_case = case
        return JSONResponse({"case": run.active_case, "stage": run.stage, "busy": run.busy(),
                             "run_dir": str(run.run_dir) if run.run_dir else None})

    @server.custom_route("/api/run", methods=["GET"])
    async def progress(request: Request):
        if not auth.can_see_case(auth.user_of(request), run.active_case):   # another firm's review is running
            return JSONResponse({"case": None, "stage": "new", "flagged": [], "recorded": [], "trace": [],
                                 "result": None, "trace_total": 0, "busy": True})
        out = {"case": run.active_case, "stage": run.stage, "flagged": run.flagged() if run.drafts else [],
               "recorded": sorted(run.recorded), "timings": run.timings, "trace": [], "result": None,
               "filed": run.filed, "trace_total": 0, "session": (getattr(run, "session", None) or {}).get("id")}
        if run.run_dir:
            trace = run.run_dir / "trace.jsonl"
            if trace.exists():
                lines = trace.read_text().splitlines()
                since = request.query_params.get("since")      # the live view asks for the lines it has not shown yet
                start = max(0, min(int(since), len(lines))) if since and since.isdigit() else max(0, len(lines) - 40)
                out["trace"] = [json.loads(line) for line in lines[start:]]
                out["trace_from"], out["trace_total"] = start, len(lines)
            result = run.run_dir / "result.json"
            if result.exists() and run.stage in ("verified", "released"):
                res = json.loads(result.read_text())
                changed = json.loads((run.run_dir / "changed.json").read_text())
                out["result"] = plugin_ui_result(
                    run.plugin, res, changed, run.batch or {"items": [], "total": 0}, run.hash,
                )
        out["usage"] = session_usage(getattr(run, "session", None),
                                     run.last_activity if run.stage == "released" else None)
        return JSONResponse(out)

    @server.custom_route("/api/start-review", methods=["POST"])
    async def start_review(request: Request):
        agent = str((await request.json()).get("agent", default_agent))
        if agent not in allowed_agents:
            return JSONResponse({"error": f"unknown agent {agent!r}"}, status_code=400)
        if not run.active_case:
            return JSONResponse({"error": "load a case first"}, status_code=400)
        if run.stage != "new":
            return JSONResponse({"error": "this case was already reviewed; load it again for a new review"},
                                status_code=409)

        def tf(path: str, body: dict, timeout: float = 30) -> dict:
            req = urllib.request.Request(TRUEFORGE + path, data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read() or b"{}")

        # Never block this event loop on TrueForge: the turn makes TrueForge connect back to this same server for its
        # tools, so a blocking call here deadlocks until both sides time out (found in the 13 Dec dress rehearsal).
        try:
            session = await asyncio.to_thread(tf, "/api/v1/sessions", {"agent": {"name": agent},
                                                                      "metadata": {"case": run.active_case}})
            sid = (session.get("data") or session)["id"]
        except Exception as e:  # noqa: BLE001 - report TrueForge being down to the user, plainly
            return JSONResponse({"error": f"TrueForge did not start the session ({e.__class__.__name__}: {e})"},
                                status_code=502)

        def first_turn() -> None:
            # The session page shows the turn's own errors; a failure here must not take the server down.
            with contextlib.suppress(Exception):
                tf(f"/api/v1/sessions/{sid}/turns",
                   {"input": [{"type": "user.message", "content": default_instruction}]}, timeout=1800)
        threading.Thread(target=first_turn, daemon=True).start()
        run.session = {"id": sid, "started": time.time()}
        return JSONResponse({"session_id": sid})

    @server.custom_route("/api/trace", methods=["GET"])
    async def trace_route(request: Request):
        rid = request.query_params.get("id", "")
        try:
            d = past_run(request)
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=404)
        if d is not None:
            if not hasattr(run.plugin, "lineage"):
                return JSONResponse({"error": "this domain has no lineage"}, status_code=404)
            case, _ = case_of(d)
            rec = next((r for r in plugin_records(run.plugin, _json(d / "result.json", {}))
                        if plugin_record_id(run.plugin, r, run.domain) == rid), None)
            if rec is None:
                return JSONResponse({"error": f"Unknown record {rid!r}."}, status_code=404)
            return JSONResponse(run.plugin.lineage(case, _json(d / "facts.json", {}), rec))
        out = server.trace(rid)
        if isinstance(out, str):
            return JSONResponse({"error": out}, status_code=404 if out.startswith("Unknown") else 409)
        return JSONResponse(out)

    def past_run(request: Request) -> Path | None:
        """The run folder named by ?run=, or None when the request is about the active review."""
        rid = request.query_params.get("run")
        if not rid:
            return None
        d = RUNS_ROOT / rid
        if not RUN_ID.match(rid) or not (d / "result.json").exists():
            raise ValueError(f"no review {rid!r}")
        return d

    case_cache: dict[str, object] = {}

    def case_of(d: Path):  # noqa: ANN202 - CaseData
        rel = (_json(d / "checkpoint.json", {}) or {}).get("case")
        target = (root / str(rel)).resolve()
        if not rel or root not in target.parents:
            raise ValueError("this review's case folder is not available")
        if rel not in case_cache:
            case_cache.clear()
            case_cache[rel] = load_case(target, run.domain)
        return case_cache[rel], target

    @server.custom_route("/api/difficulty", methods=["GET"])
    async def difficulty(_: Request):
        """How hard each flagged entity of the current review is (domain `routing:` weights), for the router."""
        cfg = run.domain.get("routing") or {}
        ents = {}
        for e in (run.flagged() if run.drafts else []):
            value, codes = difficulty_score(run.drafts[e]["flags"], cfg)
            ents[e] = {"score": value, "band": difficulty_band(value, cfg), "reasons": codes,
                       "recorded": e in run.recorded}
        return JSONResponse({"case": run.active_case, "stage": run.stage, "entities": ents, "bands": cfg.get("bands"),
                             "run": run.run_dir.name if run.run_dir else None})

    @server.custom_route("/api/runs", methods=["GET"])
    async def runs(request: Request):
        limit = min(int(request.query_params.get("limit", 30) or 30), 200)
        user = auth.user_of(request)
        dirs = [d for d in run_dirs(2000) if auth.can_see_run(user, d)][:limit]
        return JSONResponse([run_summary(d) for d in dirs])

    def report_dir(request: Request) -> Path:
        d = past_run(request)
        if d is not None:
            return d
        user = auth.user_of(request)
        if run.run_dir and run.stage in ("verified", "released") and (run.run_dir / "result.json").exists() \
                and auth.can_see_run(user, run.run_dir):
            return run.run_dir
        latest = [d for d in run_dirs(2000) if auth.can_see_run(user, d)][:1]
        if not latest:
            raise ValueError("no review has been verified yet")
        return latest[0]

    @server.custom_route("/api/report", methods=["GET"])
    async def report(request: Request):
        try:
            d = report_dir(request)
            case, case_dir = case_of(d)
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=404)
        result = _json(d / "result.json", {})
        cp = _json(d / "checkpoint.json", {}) or {}
        batch = _json(d / "batch.json", cp.get("batch") or {"items": [], "total": 0})
        ent_table = run.domain["graph"]["entity_table"]
        return JSONResponse(json.loads(json.dumps({
            **run_summary(d), "active": bool(run.run_dir and run.run_dir.resolve() == d.resolve()),
            "config": case.config, "result": result,
            "ui": plugin_ui_result(run.plugin, result, _json(d / "changed.json", []), batch, cp.get("hash")),
            "batch": batch, "filing": _json(d / "filing.json", cp.get("filing")), "ledger": _jsonl(d / "actions.jsonl"),
            "facts": _json(d / "facts.json", {}), "entities": case.table(ent_table),
            "entity_key": run.domain["graph"]["entity_key"], "case_dir": str(case_dir.relative_to(root)),
            "trace": _jsonl(d / "trace.jsonl"), "timings": cp.get("timings") or {},
            "changed": _json(d / "changed.json", []),
            "routing": decisions_for(RUNS_ROOT / "router" / "decisions.jsonl", d, cp.get("case"), cp.get("updated_at")),
        }, default=str)))

    @server.custom_route("/api/export", methods=["GET"])
    async def export(request: Request):
        try:
            d = report_dir(request)
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=404)
        records = plugin_records(run.plugin, _json(d / "result.json", {}))
        cols = [k for k in dict.fromkeys(k for r in records for k, v in r.items()
                                         if not isinstance(v, list | dict))]
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([*cols, "sources"])
        for r in records:
            cites = plugin_record_citations(run.plugin, r)
            srcs = sorted({f"{c.get('doc_id')}{' p' + str(c['page']) if c.get('page') else ''}"
                           f"{' ' + str(c['row']) if c.get('row') else ''}" for c in cites})
            w.writerow([r.get(c, "") for c in cols] + ["; ".join(srcs)])
        from starlette.responses import Response
        return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{d.name}.csv"'})

    @server.custom_route("/api/doc", methods=["GET"])
    async def doc(request: Request):
        try:
            d = past_run(request)
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=404)
        if d is not None:
            try:
                base = case_of(d)[1]
            except ValueError as e:
                return JSONResponse({"error": str(e)}, status_code=404)
        elif not run.active_case:
            return JSONResponse({"error": "no case loaded"}, status_code=400)
        else:
            base = (root / run.active_case).resolve()
        target = (base / request.query_params.get("path", "")).resolve()
        if base not in target.parents or not target.is_file():
            return JSONResponse({"error": "not a file of the active case"}, status_code=404)
        media = "application/pdf" if target.suffix == ".pdf" else "text/plain; charset=utf-8"
        return FileResponse(target, media_type=media)
