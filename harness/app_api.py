"""REST routes for the web app, served by the same process as the MCP server (one active case, one review).

  GET  /api/cases                 case folders the app can load (samples, base, hard, judge set, uploads)
  POST /api/cases/upload          a judge's case as a ZIP (multipart field "file"); validated before it is loaded
  POST /api/active-case           {"case": "<folder>"}: load it; the next session reviews it
  GET  /api/run                   live progress (stage, vendors investigated) and, once verified, the result
  GET  /api/doc?path=...          a document or email of the active case, for citation links
  POST /api/start-review          {"agent": "<domain-agent>"}: open a TrueForge session on the loaded case and send
                                  the instruction; the app then shows that live session (approval happens there)
"""

import csv
import io
import json
import os
import shutil
import time
import urllib.request
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

import yaml
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse

from harness.ingest.normalize import read_table
from harness.ingest.validate import validate_case
from harness.plugin_api import plugin_ui_result

TRUEFORGE = os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790")
MAX_UPLOAD = 50 * 1024 * 1024
MAX_UNPACKED = 200 * 1024 * 1024     # a ZIP bomb is refused before anything is written
MAX_FILES = 2000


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


def register(server, run, cases_root: Path) -> None:  # noqa: ANN001 - MCPServer and harness Run
    root = cases_root.resolve()

    cfg_file = run.domain["input"]["config_file"]
    allowed_agents = set(run.domain.get("agents") or [f"{run.domain['name']}-review"])
    default_agent = (run.domain.get("agents") or [f"{run.domain['name']}-review"])[0]
    default_instruction = (
        run.domain.get("default_instruction") or f"Run the {run.domain['title']} review for this case."
    )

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
    async def cases(_: Request):
        return JSONResponse([_describe(root, d, run.domain) for d in _case_dirs(root, cfg_file)])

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
        return JSONResponse({"case": str(case_dir.relative_to(root)),
                             "fatal": [str(p) for p in problems if p.fatal],
                             "held": [str(p) for p in problems if not p.fatal][:50]})

    @server.custom_route("/api/active-case", methods=["GET", "POST"])
    async def active_case(request: Request):
        if request.method == "POST":
            body = await request.json()
            case = str(body.get("case", ""))
            target = (root / case).resolve()
            if root not in target.parents or not (target / cfg_file).exists():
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
    async def progress(_: Request):
        out = {"case": run.active_case, "stage": run.stage, "flagged": run.flagged() if run.drafts else [],
               "recorded": sorted(run.recorded), "timings": run.timings, "trace": [], "result": None,
               "filed": run.filed}
        if run.run_dir:
            trace = run.run_dir / "trace.jsonl"
            if trace.exists():
                out["trace"] = [json.loads(line) for line in trace.read_text().splitlines()[-40:]]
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

        def tf(path: str, body: dict) -> dict:
            req = urllib.request.Request(TRUEFORGE + path, data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read() or b"{}")
        try:
            session = tf("/api/v1/sessions", {"agent": {"name": agent},
                                              "metadata": {"case": run.active_case}})
            sid = (session.get("data") or session)["id"]
            tf(f"/api/v1/sessions/{sid}/turns", {"input": [{"type": "user.message", "content": default_instruction}]})
        except Exception as e:  # noqa: BLE001 - report TrueForge being down to the user, plainly
            return JSONResponse({"error": f"TrueForge did not start the session ({e.__class__.__name__}: {e})"},
                                status_code=502)
        run.session = {"id": sid, "started": time.time()}
        return JSONResponse({"session_id": sid})

    @server.custom_route("/api/trace", methods=["GET"])
    async def trace_route(request: Request):
        out = server.trace(request.query_params.get("id", ""))
        if isinstance(out, str):
            return JSONResponse({"error": out}, status_code=404 if out.startswith("Unknown") else 409)
        return JSONResponse(out)

    @server.custom_route("/api/doc", methods=["GET"])
    async def doc(request: Request):
        if not run.active_case:
            return JSONResponse({"error": "no case loaded"}, status_code=400)
        base = (root / run.active_case).resolve()
        target = (base / request.query_params.get("path", "")).resolve()
        if base not in target.parents or not target.is_file():
            return JSONResponse({"error": "not a file of the active case"}, status_code=404)
        media = "application/pdf" if target.suffix == ".pdf" else "text/plain; charset=utf-8"
        return FileResponse(target, media_type=media)
