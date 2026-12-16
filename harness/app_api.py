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
  GET  /api/activity?since=&epoch=  one review as it runs: stage, what is recorded, and TrueForge's own events for the
                                  session (agents, tool calls, approvals), numbered so a poll only gets what is new
  GET  /api/investigation         what is being investigated: flagged entities, why, their linked files, facts so far
                                  (both also take ?run=<id> for a past review; both are read-only, harness/telemetry.py)
"""

import asyncio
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

from harness import auth, telemetry
from harness.graph.store import EvidenceGraph
from harness.ingest.normalize import read_table
from harness.ingest.reader import load_case
from harness.ingest.validate import validate_case
from harness.plugin_api import (
    plugin_entity_exposure,
    plugin_record_citations,
    plugin_record_id,
    plugin_records,
    plugin_ui_result,
)
from harness.router.difficulty import entity_profile
from harness.router.log import decisions_for

TRUEFORGE = os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790")
MAX_UPLOAD = 50 * 1024 * 1024
MAX_UNPACKED = 200 * 1024 * 1024     # a ZIP bomb is refused before anything is written
MAX_FILES = 2000
RUNS_ROOT = Path(os.environ.get("HARNESS_RUNS_DIR", Path(__file__).resolve().parents[1] / "runs"))
RUN_ID = re.compile(r"^[A-Za-z0-9._-]+$")


def _csv_safe(val) -> object:  # noqa: ANN001 - neutralize spreadsheet formula injection on string cells
    if isinstance(val, str) and val and val[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + val
    return val


def _drain_turn_stream(req: urllib.request.Request, timeout: float = 1800) -> str | None:
    """Consume a TrueForge /turns SSE or JSON response cleanly; return error text only on actual failure."""
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read() or b""
        ctype = (r.headers.get("Content-Type") or "").lower()
        if "text/event-stream" in ctype or raw.lstrip().startswith((b"event:", b"data:")):
            for block in raw.decode("utf-8", errors="replace").split("\n\n"):
                data_lines = [ln[5:].strip() for ln in block.splitlines() if ln.startswith("data:")]
                if not data_lines:
                    continue
                try:
                    evt = json.loads("\n".join(data_lines))
                except ValueError:
                    continue
                if isinstance(evt, dict) and evt.get("type") == "turn.error":
                    err = (evt.get("state") or {}).get("error") or evt.get("error") or "TrueForge turn error"
                    return str(err)
            return None
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            return None
        if isinstance(body, dict) and body.get("error"):
            return str(body["error"])
        return None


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


def _company(config: Path) -> str | None:
    """Whose review this was, for a list a person can read. The case may have been moved or deleted since."""
    try:
        return ((yaml.safe_load(config.read_text()) or {}).get("company") or {}).get("name")
    except (OSError, ValueError, AttributeError, yaml.YAMLError):
        return None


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
        with run.lock:
            payload = {
                "ok": True,
                "domain": run.domain["name"],
                "case": run.active_case,
                "stage": run.stage,
                "busy": run.busy(),
                "starting": bool(getattr(run, "starting", False)),
                "flagged_count": len(run.flagged()) if run.drafts else 0,
                "recorded_count": len(run.recorded),
                "timings": dict(run.timings),
            }
        return JSONResponse(payload)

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
            try:
                body = await request.json()
            except ValueError:
                return JSONResponse({"error": "invalid JSON body"}, status_code=400)
            if not isinstance(body, dict):
                return JSONResponse({"error": "JSON object expected"}, status_code=400)
            case = str(body.get("case", ""))
            target = (root / case).resolve()
            if root not in target.parents or not (target / cfg_file).exists() \
                    or not auth.can_see_case(auth.user_of(request), case):
                return JSONResponse({"error": f"no case folder {case!r}"}, status_code=400)
            with run.lock:
                if run.busy() and not body.get("force"):     # one review at a time: never overwrite a live one
                    msg = (f"A review of {run.active_case} is in progress (stage {run.stage}). "
                           "Finish it, or load again with reset.")
                    return JSONResponse({"error": msg, "busy": True}, status_code=409)
                run.reset()
                run.session = None                    # the next Start review opens a new session
                run.active_case = case
        with run.lock:
            snap = {"case": run.active_case, "stage": run.stage, "busy": run.busy(),
                    "run_dir": str(run.run_dir) if run.run_dir else None}
        return JSONResponse(snap)

    @server.custom_route("/api/run", methods=["GET"])
    async def progress(request: Request):
        with run.lock:
            active_snap = run.active_case
        if not auth.can_see_case(auth.user_of(request), active_snap):   # another firm's review is running
            return JSONResponse({"case": None, "stage": "new", "flagged": [], "recorded": [], "trace": [],
                                 "result": None, "trace_total": 0, "busy": True})
        with run.lock:
            session_snap = getattr(run, "session", None)
            out = {"case": run.active_case, "stage": run.stage, "flagged": run.flagged() if run.drafts else [],
                   "recorded": sorted(run.recorded), "timings": dict(run.timings), "trace": [], "result": None,
                   "filed": run.filed, "trace_total": 0, "session": (session_snap or {}).get("id"),
                   "starting": bool(getattr(run, "starting", False)),
                   "start_error": getattr(run, "start_error", None)}
            run_dir_snap = run.run_dir
            stage_snap = run.stage
            batch_snap = run.batch or {"items": [], "total": 0}
            hash_snap = run.hash
            ended_snap = run.last_activity if stage_snap == "released" else None
        if run_dir_snap:
            trace = run_dir_snap / "trace.jsonl"
            if trace.exists():
                lines = [ln for ln in trace.read_text().splitlines() if ln.strip()]
                since = request.query_params.get("since")      # the live view asks for the lines it has not shown yet
                start = max(0, min(int(since), len(lines))) if since and since.isdigit() else max(0, len(lines) - 40)
                out["trace"] = [json.loads(line) for line in lines[start:]]
                out["trace_from"], out["trace_total"] = start, len(lines)
            result = run_dir_snap / "result.json"
            if result.exists() and stage_snap in ("verified", "released"):
                res = json.loads(result.read_text())
                changed = json.loads((run_dir_snap / "changed.json").read_text())
                out["result"] = plugin_ui_result(run.plugin, res, changed, batch_snap, hash_snap)
        out["usage"] = await asyncio.to_thread(session_usage, session_snap, ended_snap)   # never block the loop on it
        return JSONResponse(out)

    @server.custom_route("/api/start-review", methods=["POST"])
    async def start_review(request: Request):
        try:
            body = await request.json()
        except ValueError:
            return JSONResponse({"error": "invalid JSON body"}, status_code=400)
        if not isinstance(body, dict):
            return JSONResponse({"error": "JSON object expected"}, status_code=400)
        agent = str(body.get("agent", default_agent))
        if agent not in allowed_agents:
            return JSONResponse({"error": f"unknown agent {agent!r}"}, status_code=400)
        with run.lock:
            if not run.active_case:
                return JSONResponse({"error": "load a case first"}, status_code=400)
            if run.stage != "new" or getattr(run, "starting", False):
                return JSONResponse(
                    {"error": "a review is already starting or finished; load the case again for a new review"},
                    status_code=409,
                )
            run.starting = True
            run.start_error = None
            active_case_snapshot = run.active_case

        def tf(path: str, payload: dict, timeout: float = 30) -> dict:
            req = urllib.request.Request(TRUEFORGE + path, data=json.dumps(payload).encode(), method="POST",
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read() or b"{}")

        # Never block this event loop on TrueForge: the turn makes TrueForge connect back to this same server for its
        # tools, so a blocking call here deadlocks until both sides time out (found in the 13 Dec dress rehearsal).
        try:
            session = await asyncio.to_thread(tf, "/api/v1/sessions", {"agent": {"name": agent},
                                                                      "metadata": {"case": active_case_snapshot}})
            sid = (session.get("data") or session)["id"]
        except Exception as e:  # noqa: BLE001 - report TrueForge being down to the user, plainly
            with run.lock:
                run.starting = False
                run.start_error = f"{e.__class__.__name__}: {e}"
            hint = ""
            if isinstance(e, urllib.error.URLError) or "Connection refused" in str(e):
                hint = (f" — cannot reach TrueForge at {TRUEFORGE}. Start it with 'make trueforge' "
                        "(and 'make router' if using Finance Router), then try again.")
            return JSONResponse({"error": f"TrueForge did not start the session ({e.__class__.__name__}: {e}){hint}"},
                                status_code=502)

        def first_turn() -> None:
            turn_err: str | None = None
            try:
                req = urllib.request.Request(
                    f"{TRUEFORGE}/api/v1/sessions/{sid}/turns",
                    data=json.dumps({"input": [{"type": "user.message", "content": default_instruction}]}).encode(),
                    method="POST",
                    headers={"Content-Type": "application/json"},
                )
                turn_err = _drain_turn_stream(req, timeout=1800)
            except Exception as e:  # noqa: BLE001 - surface genuine turn errors via /api/run
                turn_err = f"{e.__class__.__name__}: {e}"
            finally:
                with run.lock:
                    # Only mutate state if this session is still the active one (never clobber a newer reset/review).
                    if getattr(run, "session", None) and run.session.get("id") == sid:
                        run.starting = False
                        if turn_err:
                            run.start_error = turn_err

        with run.lock:
            run.session = {"id": sid, "started": time.time()}
        threading.Thread(target=first_turn, daemon=True).start()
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
        if not rel or root not in target.parents or not target.is_dir():
            raise ValueError("this review's case folder is not available")
        if rel not in case_cache:
            case_cache.clear()
            case_cache[rel] = load_case(target, run.domain)
        return case_cache[rel], target

    @server.custom_route("/api/difficulty", methods=["GET"])
    async def difficulty(_: Request):
        """Financial risk & difficulty profile for each flagged entity (for harness/router)."""
        cfg = run.domain.get("routing") or {}
        with run.lock:
            ents = {}
            for e in (run.flagged() if run.drafts else []):
                exposure = plugin_entity_exposure(run.plugin, run.case, e, run.domain) if run.case else None
                profile = entity_profile(run.drafts[e]["flags"], cfg, exposure)
                ents[e] = {**profile, "recorded": e in run.recorded}
            payload = {"case": run.active_case, "stage": run.stage, "entities": ents, "bands": cfg.get("bands"),
                       "run": run.run_dir.name if run.run_dir else None}
        return JSONResponse(payload)

    from harness.mcp.server import ERROR_PREFIXES
    feeds = telemetry.Feeds(TRUEFORGE, ERROR_PREFIXES)
    briefs: dict[str, dict] = {}                          # run folder -> its first pass and links (they never change)

    def visible_run(request: Request) -> Path | None:
        d = past_run(request)
        if d is not None and not auth.can_see_run(auth.user_of(request), d):
            raise ValueError(f"no review {d.name!r}")
        return d if d is None or run.run_dir is None or d.resolve() != run.run_dir.resolve() else None

    def past_brief(d: Path) -> dict:
        if d.name not in briefs:
            case, case_dir = case_of(d)
            ent = run.domain["graph"]
            graph = EvidenceGraph(case, run.domain)
            drafts = {r[ent["entity_key"]]: run.plugin.draft(graph, r[ent["entity_key"]])
                      for r in case.table(ent["entity_table"])}
            rows = [p for p in validate_case(case_dir, run.domain_path) if not p.fatal]
            holds = run.plugin.anomalies(case, rows) if hasattr(run.plugin, "anomalies") else None
            remember(d.name, telemetry.brief(run.domain, run.plugin, case, graph, drafts, holds))
        return briefs[d.name]

    def remember(name: str, value: dict) -> None:
        briefs[name] = value
        while len(briefs) > 6:
            briefs.pop(next(iter(briefs)))

    @server.custom_route("/api/investigation", methods=["GET"])
    async def investigation(request: Request):
        """What is being investigated and what has been found, from the harness's own state (never from the model)."""
        try:
            d = visible_run(request)
            if d is not None:
                base = await asyncio.to_thread(past_brief, d)
                facts = {e: f for e, f in (_json(d / "facts.json", {}) or {}).items() if f.get("source") == "agent"}
                name, stage = d.name, (_json(d / "checkpoint.json", {}) or {}).get("stage")
            else:
                with run.lock:
                    if run.run_dir is None or run.graph is None \
                            or not auth.can_see_case(auth.user_of(request), run.active_case):
                        return JSONResponse({"run": None, "entities": [], "settled": []})
                    name, stage, facts = run.run_dir.name, run.stage, dict(run.recorded)
                    if name not in briefs:
                        remember(name, telemetry.brief(run.domain, run.plugin, run.case, run.graph, run.drafts,
                                                       run.anomalies))
                    base = briefs[name]
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=404)
        out = {**base, "run": name, "stage": stage,
               "entities": [{**e, "recorded": e["id"] in facts, "facts": facts.get(e["id"])} for e in base["entities"]]}
        return JSONResponse(json.loads(json.dumps(out, default=str)))

    @server.custom_route("/api/activity", methods=["GET"])
    async def activity(request: Request):
        """One poll for the investigation screen: the harness's stage and TrueForge's events, read together."""
        q = request.query_params
        since = int(q["since"]) if q.get("since", "").isdigit() else 0
        try:
            d = visible_run(request)
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=404)
        if d is not None:
            cp = _json(d / "checkpoint.json", {}) or {}
            facts = _json(d / "facts.json", {}) or {}
            trace = _jsonl(d / "trace.jsonl")
            sid, stage = (cp.get("session") or {}).get("id"), cp.get("stage")
            out = {"run": d.name, "active": False, "case": cp.get("case"), "stage": stage, "starting": False,
                   "start_error": None, "recorded": sorted(e for e, f in facts.items() if f.get("source") == "agent"),
                   "timings": cp.get("timings") or {}, "hash": cp.get("hash"), "released": cp.get("released"),
                   "filed": cp.get("filed"), "started": (cp.get("session") or {}).get("started")}
            run_name = d.name
        else:
            with run.lock:
                if not auth.can_see_case(auth.user_of(request), run.active_case):
                    return JSONResponse({"run": None, "active": True, "case": None, "stage": "new", "busy": True,
                                         "recorded": [], "trace": [], "now": time.time(), "feed": feeds.view(None)})
                session = getattr(run, "session", None) or {}
                sid, stage, run_dir = session.get("id"), run.stage, run.run_dir
                out = {"run": run_dir.name if run_dir else None, "active": True, "case": run.active_case,
                       "stage": stage, "starting": bool(getattr(run, "starting", False)),
                       "start_error": getattr(run, "start_error", None), "recorded": sorted(run.recorded),
                       "timings": dict(run.timings), "hash": run.hash, "released": run.released, "filed": run.filed,
                       "started": session.get("started")}
            trace, run_name = (_jsonl(run_dir / "trace.jsonl") if run_dir else []), out["run"]
        if not sid and run_name:                           # started by typing in TrueForge instead of from the app
            sid = await asyncio.to_thread(feeds.find_session, run_name, (trace[0] if trace else {}).get("at"),
                                          allowed_agents)
        out["feed"] = await asyncio.to_thread(feeds.view, sid, since, q.get("epoch"))
        for k in ("released", "filed"):
            out[k] = {a: b for a, b in out[k].items() if a != "ledger"} if isinstance(out[k], dict) else None
        return JSONResponse(json.loads(json.dumps({**out, "trace": trace, "now": time.time()}, default=str)))

    @server.custom_route("/api/runs", methods=["GET"])
    async def runs(request: Request):
        raw_limit = request.query_params.get("limit", "30") or "30"
        try:
            limit = max(1, min(int(raw_limit), 200))
        except ValueError:
            return JSONResponse({"error": f"invalid limit {raw_limit!r}"}, status_code=400)
        user = auth.user_of(request)
        dirs = [d for d in run_dirs(2000) if auth.can_see_run(user, d)][:limit]
        out = [run_summary(d) for d in dirs]
        return JSONResponse([{**r, "company": _company(root / str(r["case"]) / cfg_file)} for r in out])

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
            w.writerow([_csv_safe(r.get(c, "")) for c in cols] + [_csv_safe("; ".join(srcs))])
        from starlette.responses import Response
        return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{d.name}.csv"',
                                 "X-Content-Type-Options": "nosniff"})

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
        media = {
            ".pdf": "application/pdf",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
        }.get(target.suffix.lower(), "text/plain; charset=utf-8")
        return FileResponse(target, media_type=media, headers={"X-Content-Type-Options": "nosniff"})
