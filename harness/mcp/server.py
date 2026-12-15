"""The harness as MCP tools. Domain-agnostic: everything specific comes from domain.yaml and its plugin.

Workflow (enforced): start_case → [get_context_pack / expand / record_facts for flagged entities]
→ compute_review → verify_findings → release_payment_batch (needs the hash, and TrueForge approval).

Run:  python -m harness.mcp.server --domain domains/msme_43bh/domain.yaml --port 8765
"""

import argparse
import functools
import hmac
import importlib
import inspect
import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

import yaml
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent, ToolAnnotations

from harness import app_api, auth
from harness.actions.ledger import ActionLedger
from harness.context.pack import build_pack
from harness.graph.store import EvidenceGraph
from harness.ingest.validate import ingest_case
from harness.plugin_api import (
    plugin_batch_extras,
    plugin_changed_view,
    plugin_record_citations,
    plugin_record_entity,
    plugin_record_id,
    plugin_records,
    plugin_verify_extras,
    validate_domain_spec,
    validate_plugin,
)
from harness.state import load_checkpoint, save_checkpoint
from harness.verify.grounding import check_citation, findings_hash

ROOT = Path(__file__).resolve().parents[2]
READ_ONLY = ToolAnnotations(readOnlyHint=True)


class Run:
    """Everything known about the case being reviewed. One active case per server."""

    def __init__(self, domain_path: Path):
        self.domain_path = domain_path
        self.domain = yaml.safe_load(domain_path.read_text())
        validate_domain_spec(self.domain)
        self.evidence_rules = load_rules_text(self.domain.get("evidence_rules"))
        self.plugin = importlib.import_module(self.domain["plugin"])
        validate_plugin(self.plugin, self.domain["name"])
        self.lock = threading.RLock()
        self.reset()

    def reset(self) -> None:
        with self.lock:
            self.case = self.graph = None
            self.drafts: dict[str, dict] = {}
            self.recorded: dict[str, dict] = {}
            self.provisional: dict[str, str] = {}
            self.stage = "new"
            self.hash: str | None = None
            self.batch: dict | None = None
            self.filing: dict | None = None       # the domain's statutory return, built at verification
            self.filed: dict | None = None        # the ledger entry once filed (idempotent)
            self.released: dict | None = None     # the release once made (idempotent: never a second payment)
            self.run_dir: Path | None = None
            self.anomalies: dict | None = None
            self.pack_cache: dict[str, str] = {}
            self.pack_stubbed: dict[str, set[str]] = {}
            self.expanded_docs: set[str] = set()
            self.timings: dict[str, int] = {}
            self.last_activity = 0.0
            self.starting = False
            self.start_error: str | None = None

    active_case: str = ""

    def busy(self, idle_after: float = 600) -> bool:
        """A review is in progress (starting, or started and not released) within the last ``idle_after`` seconds."""
        if getattr(self, "starting", False):
            return True
        return self.stage in ("started", "computed", "verified") and time.time() - self.last_activity < idle_after

    def facts(self) -> dict[str, dict]:
        return {e: self.recorded.get(e, d["facts"]) for e, d in self.drafts.items()}

    def flagged(self) -> list[str]:
        return [e for e, d in self.drafts.items() if d["flags"]]

    def flagged_docs(self, entity_id: str) -> set[str]:
        """Document IDs explicitly referenced in an entity's investigation flags."""
        if not self.case or not self.graph or entity_id not in self.drafts:
            return set()
        flags_text = "\n".join(self.drafts[entity_id].get("flags") or [])
        if not flags_text:
            return set()
        return {d for d in self.graph.docs_for_entity(entity_id) if d in flags_text}

    def unread_flagged_docs(self, entity_id: str) -> list[str]:
        """Flagged documents that were stubbed in the context pack and not yet inspected via expand()."""
        stubbed = self.pack_stubbed.get(entity_id)
        if not stubbed:
            return []
        return sorted((self.flagged_docs(entity_id) & stubbed) - self.expanded_docs)

    def checkpoint(self) -> None:
        if self.run_dir is None:
            return
        save_checkpoint(self.run_dir, {
            "domain": self.domain["name"],
            "case": self.active_case,
            "stage": self.stage,
            "recorded": self.recorded,
            "hash": self.hash,
            "batch": self.batch,
            "filing": self.filing,
            "filed": self.filed,
            "released": self.released,
            "pack_stubbed": {k: sorted(v) for k, v in self.pack_stubbed.items() if v},
            "expanded_docs": sorted(self.expanded_docs),
            "timings": self.timings,
            "session": getattr(self, "session", None),      # the TrueForge session that ran this review, if any
        })

    def restore(self, run_dir: Path, cases_root: Path) -> dict:
        """Recover a review after a server restart from ``run_dir/checkpoint.json``."""
        cp = load_checkpoint(run_dir)
        if cp is None:
            raise FileNotFoundError(f"No checkpoint.json in {run_dir}")
        if cp.get("domain") != self.domain["name"]:
            raise ValueError(f"Checkpoint domain {cp.get('domain')!r} != server domain {self.domain['name']!r}")
        case_rel = str(cp["case"])
        case_dir = (cases_root / case_rel).resolve()
        if cases_root.resolve() not in case_dir.parents and case_dir != cases_root.resolve():
            raise ValueError("Refused: checkpoint case path escapes cases folder")
        case_data, problems, ingest_metrics = ingest_case(case_dir, self.domain)
        if case_data is None or any(p.fatal for p in problems):
            raise ValueError("Checkpoint case failed validation on restore")
        with self.lock:
            self.reset()
            self.active_case = case_rel
            self.case = case_data
            row_problems = [p for p in problems if not p.fatal]
            self.anomalies = (
                self.plugin.anomalies(self.case, row_problems) if hasattr(self.plugin, "anomalies")
                else {"holds": {}, "skip_entries": set(), "warnings": [str(p) for p in row_problems]}
            )
            self.graph = EvidenceGraph(self.case, self.domain)
            ent = self.domain["graph"]
            for row in self.case.table(ent["entity_table"]):
                self.drafts[row[ent["entity_key"]]] = self.plugin.draft(self.graph, row[ent["entity_key"]])
            _, provisional_res = self.plugin.compute(self.case, self.facts(), self.anomalies)
            self.provisional = self.plugin.statuses(provisional_res)
            self.recorded = dict(cp.get("recorded") or {})
            self.stage = str(cp.get("stage") or "started")
            self.hash = cp.get("hash")
            self.batch = cp.get("batch")
            self.filing = cp.get("filing")
            self.filed = cp.get("filed")
            self.released = cp.get("released")
            self.pack_stubbed = {k: set(v) for k, v in (cp.get("pack_stubbed") or {}).items()}
            self.expanded_docs = set(cp.get("expanded_docs") or [])
            self.run_dir = Path(run_dir)
            self.timings = {**ingest_metrics, **(cp.get("timings") or {})}
            self.last_activity = time.time()
        return cp

    def log(self, tool: str, args: dict, output: str, started: float) -> None:
        with self.lock:
            self.last_activity = time.time()
            if self.run_dir:
                line = {"tool": tool, "args": args, "chars_out": len(output),
                        "ms": round((time.time() - started) * 1000),
                        "at": datetime.now().isoformat(timespec="milliseconds")}
                if output.startswith(ERROR_PREFIXES):      # the reason a step was refused, for the live view
                    line["note"] = output[:240]
                with (self.run_dir / "trace.jsonl").open("a") as f:
                    f.write(json.dumps(line) + "\n")


# Tool replies that mean "this did not happen": returned with isError so TrueForge and the model both see a failure.
ERROR_PREFIXES = ("Rejected", "Refused", "Not yet", "Unknown", "No document", "Verification failed",
                  "The case cannot", "No case is loaded")


def flag_errors(fn, arg_types: dict | None = None):  # noqa: ANN001, ANN201
    """Wrap a tool so a refusal comes back as an MCP error result (isError: true), not as ordinary text."""
    sig = inspect.signature(fn)
    if arg_types:
        sig = sig.replace(parameters=[p.replace(annotation=arg_types.get(n, p.annotation))
                                      for n, p in sig.parameters.items()])

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        out = fn(*args, **kwargs)
        if isinstance(out, CallToolResult):
            return out
        return CallToolResult(content=[TextContent(type="text", text=out)], is_error=out.startswith(ERROR_PREFIXES))

    wrapper.__signature__ = sig.replace(return_annotation=CallToolResult)
    wrapper.__annotations__ = {**{n: p.annotation for n, p in sig.parameters.items()}, "return": CallToolResult}
    return wrapper


def load_rules_text(rel: str | None) -> str:
    """The domain's judgement rules (a SKILL.md-style file), without its YAML front matter."""
    if not rel:
        return ""
    text = (ROOT / rel).read_text()
    if text.startswith("---"):
        text = text.split("---", 2)[2]
    return text.strip()


def _dump(obj) -> str:
    return json.dumps(obj, indent=1, default=str)


def build_server(domain_path: Path, cases_root: Path) -> MCPServer:
    run = Run(domain_path)
    entity = run.domain["entity"]
    server = MCPServer(name=f"{run.domain['name']}-harness",
                       instructions=f"Tools for: {run.domain['title']}. Call start_case first.")

    def tool(arg_types: dict | None = None, **kwargs):  # noqa: ANN003, ANN202
        """Register the error-flagging wrapper with MCP; keep the plain function for in-process callers."""
        def register(fn):  # noqa: ANN001, ANN202
            server.tool(**kwargs)(flag_errors(fn, arg_types))
            return fn
        return register

    facts_type = getattr(run.plugin, "FactsModel", None)

    CLOSED = "Refused: this review is closed (the action was released). Load the case again for a new review."

    def need(stage: str) -> str | None:
        order = ["new", "started", "computed", "verified", "released"]
        if order.index(run.stage) < order.index(stage):
            nxt = {"started": "start_case", "computed": "compute_review", "verified": "verify_findings"}[stage]
            return f"Not yet: call {nxt} first (current stage: {run.stage})."
        return None

    def open_case(case: str) -> str:
        """Load a case by folder name (used by tests and the /active-case route, never by the model)."""
        run.reset()
        run.active_case = case
        return start_case()

    @tool(annotations=READ_ONLY)
    def start_case() -> str:
        """Load and validate the case the user loaded, build the evidence graph, and run the deterministic
        first pass. Returns the case summary, provisional results, and the entities flagged for investigation."""
        t = time.time()
        case = run.active_case or os.environ.get("HARNESS_CASE") or os.environ.get("MSE_CASE", "")
        if run.stage != "new" and run.case is not None:
            # Never throw work away: calling start_case again returns where the review stands.
            pending = [e for e in run.flagged() if e not in run.recorded]
            out = _dump({"already_started": True, "stage": run.stage, "recorded": sorted(run.recorded),
                         "flagged_not_yet_recorded": pending,
                         "next": "record facts for the pending entities" if pending else "compute_review"})
            run.log("start_case", {"repeat": True}, out, t)
            return out
        run.reset()
        run.active_case = case
        if not case:
            return "No case is loaded. Ask the user to load a case first."
        case_dir = (cases_root / case).resolve()
        if cases_root.resolve() not in case_dir.parents and case_dir != cases_root.resolve():
            return "Refused: the case must be inside the cases folder."
        case_data, problems, ingest_metrics = ingest_case(case_dir, run.domain)
        fatal = [p for p in problems if p.fatal]
        if fatal or case_data is None:
            return "The case cannot be read; nothing was reviewed.\n" + "\n".join(f"- {p}" for p in fatal[:30])
        run.case = case_data
        row_problems = [p for p in problems if not p.fatal]
        run.anomalies = (run.plugin.anomalies(run.case, row_problems) if hasattr(run.plugin, "anomalies")
                         else {"holds": {}, "skip_entries": set(), "warnings": [str(p) for p in row_problems]})
        t_graph = time.perf_counter()
        run.graph = EvidenceGraph(run.case, run.domain)
        graph_ms = round((time.perf_counter() - t_graph) * 1000)
        t_fp = time.perf_counter()
        ent = run.domain["graph"]
        for row in run.case.table(ent["entity_table"]):
            run.drafts[row[ent["entity_key"]]] = run.plugin.draft(run.graph, row[ent["entity_key"]])
        summary, result = run.plugin.compute(run.case, run.facts(), run.anomalies)
        first_pass_ms = round((time.perf_counter() - t_fp) * 1000)
        run.timings = {
            **ingest_metrics,
            "graph_ms": graph_ms,
            "first_pass_ms": first_pass_ms,
            "total_ms": round((time.time() - t) * 1000),
        }
        run.provisional = run.plugin.statuses(result)
        run.stage = "started"
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = ROOT / "runs" / f"{run.case.config['case_id']}-{stamp}"
        base.parent.mkdir(parents=True, exist_ok=True)
        for n in range(1, 1000):                  # two reviews started in the same second never share a ledger
            run.run_dir = base if n == 1 else base.with_name(f"{base.name}-{n}")
            try:
                run.run_dir.mkdir()
                break
            except FileExistsError:
                continue
        run.checkpoint()
        flagged = {e: run.drafts[e]["flags"] for e in run.flagged()}
        out = _dump({
            "case": run.case.config, "graph": run.graph.stats(), "timings_ms": run.timings,
            "entities": len(run.drafts), "flagged_for_investigation": flagged,
            "resolved_deterministically": len(run.drafts) - len(flagged),
            "provisional_result": summary,
            "data_problems_held": {k: v for k, v in list(run.anomalies["holds"].items())[:25]},
            "next": (f"For each flagged {entity}, read get_context_pack and record_facts "
                     "(use one subagent per flagged entity). Then compute_review."),
        })
        run.log("start_case", {"case": case}, out, t)
        return out

    @tool(annotations=READ_ONLY)
    def get_context_pack(entity_id: str, refresh: bool = False) -> str:
        """The budgeted evidence pack for one entity, its draft facts from the first pass, its flags,
        and a receipt saying what was included and why. Read this before recording facts."""
        t = time.time()
        if err := need("started"):
            return err
        if entity_id not in run.drafts:
            return f"Unknown {entity}: {entity_id!r}."
        # Always return the full pack. A short "already sent" reply looked cheaper, but subagents have their own
        # context: they got the stub for a pack only the main thread had seen and then fetched it again.
        if entity_id in run.pack_cache and not refresh:
            out = run.pack_cache[entity_id]
            run.log("get_context_pack", {"entity_id": entity_id, "cached": True}, out, t)
            return out
        pack = build_pack(run.graph, run.domain, entity_id)
        d = run.drafts[entity_id]
        stubbed = {e["doc_id"] for e in pack["receipt"].get("excluded", [])
                   if e.get("doc_id") in run.case.documents}
        with run.lock:
            run.pack_stubbed[entity_id] = stubbed
        unread = run.unread_flagged_docs(entity_id)
        coverage_sec = (
            "\n\n## Coverage required before record_facts\n"
            "The following flagged document(s) were stubbed due to pack budget. "
            "Call expand(doc_ids=[...]) to inspect them before calling record_facts:\n"
            + "\n".join(f"- {doc}" for doc in unread)
            if unread else ""
        )
        out = (pack["text"] + "\n\n## Draft facts from the first pass (check and correct)\n" + _dump(d["facts"])
               + "\n\n## Flags\n" + "\n".join(f"- {f}" for f in d["flags"] or ["none"])
               + coverage_sec
               + "\n\n## Receipt\n" + _dump({k: v for k, v in pack["receipt"].items() if k != "included"}
                                         | {"included": [i["doc_id"] for i in pack["receipt"]["included"]]})
               + "\n\n## Documents linked to this entity (the complete list; everything else belongs to others)\n"
               + "\n".join(f"- {doc}" for doc in run.graph.docs_for_entity(entity_id))
               + "\n\n## Fact schema for record_facts\n" + run.plugin.FACT_SCHEMA
               + (f"\n\n## Evidence rules (follow these)\n{run.evidence_rules}" if run.evidence_rules else ""))
        run.pack_cache[entity_id] = out
        run.log("get_context_pack", {"entity_id": entity_id}, out, t)
        return out

    @tool(annotations=READ_ONLY)
    def expand(doc_id: str = "", page: int = 0, doc_ids: list[str] | None = None) -> str:
        """Full text of one document (or one page of it), or a batch via `doc_ids` (up to 10 docs).
        Use when a pack excerpt is cut short or a flagged document was stubbed."""
        t = time.time()
        if err := need("started"):
            return err
        if doc_ids:
            ids = [str(x) for x in doc_ids if x]
            if not ids:
                return "Pass a doc_id or a non-empty list of doc_ids from your context pack."
            blocks: list[str] = []
            returned: list[str] = []
            deferred: list[str] = []
            missing_ids: list[str] = []
            used = 0
            limit = 12000
            for did in ids[:10]:
                doc = run.case.documents.get(did)
                if doc is None:
                    missing_ids.append(did)
                    continue
                body = doc.text.strip()
                block = f"### [{did}]\n{body}"
                if blocks and used + len(block) + 2 > limit:
                    deferred.append(did)
                    continue
                if len(block) > limit:
                    block = block[:limit]
                blocks.append(block)
                returned.append(did)
                used += len(block) + 2
            deferred.extend(ids[10:])
            with run.lock:
                run.expanded_docs.update(returned)
            if missing_ids:
                blocks.append(f"Unknown doc_id(s): {', '.join(missing_ids)}. Use only doc_ids listed in your pack.")
            if deferred:
                blocks.append(
                    f"Remaining doc_ids did not fit in this 12K batch — call expand(doc_ids={deferred!r}) next."
                )
            out = "\n\n".join(blocks)
            run.log("expand", {"doc_ids": returned, "deferred": len(deferred)}, out, t)
            return out
        doc = run.case.documents.get(doc_id)
        if doc is None:
            return (f"No document {doc_id!r} in this case. Use only the doc_ids listed in your context pack "
                    "under 'Documents linked to this entity'; never guess file names.")
        if page and not 1 <= page <= len(doc.pages):
            return f"{doc_id} has {len(doc.pages)} page(s); pages are numbered from 1 (0 means the whole document)."
        text = doc.pages[page - 1] if page else doc.text
        with run.lock:
            run.expanded_docs.add(doc_id)
        run.log("expand", {"doc_id": doc_id, "page": page}, text, t)
        return text[:12000]

    @tool(arg_types={"facts": (facts_type | None) if facts_type else (dict | None)})
    def record_facts(entity_id: str, facts: dict | None = None, facts_json: str = "") -> str:
        """Record the verified facts for one entity: pass them as `facts` (an object in the schema below; it is
        also in the context pack). `facts_json`, the same object as a JSON string, is still accepted.

        Every fact must cite a quote that appears on the cited page; ungrounded facts are rejected with the list
        of problems to fix. Returns how this entity's results changed from the provisional first pass.
        """
        t = time.time()
        with run.lock:
            if err := need("started"):
                return err
            if entity_id not in run.drafts:
                return f"Unknown {entity}: {entity_id!r}."
            if run.stage == "released":
                return CLOSED
            unread = run.unread_flagged_docs(entity_id)
            if unread:
                out = (
                    "Rejected; coverage incomplete — the following flagged document(s) were stubbed in the "
                    "context pack and not yet inspected. Call expand(doc_ids=[...]) on them before recording facts:\n"
                    + "\n".join(f"- {doc}" for doc in unread)
                )
                run.log("record_facts", {"entity_id": entity_id, "ok": False, "unread": unread}, out, t)
                return out
            if facts is None:
                if not facts_json:
                    return "Rejected: pass the facts as `facts` (an object in the fact schema)."
                try:
                    facts = json.loads(facts_json)
                except json.JSONDecodeError as e:
                    return f"Rejected: facts_json is not valid JSON ({e})."
            elif hasattr(facts, "model_dump"):
                facts = facts.model_dump(exclude_none=True)
            if not isinstance(facts, dict):
                return "Rejected: facts must be an object in the fact schema."
            entity_key = run.domain["graph"]["entity_key"]
            facts[entity_key] = entity_id
            facts["source"] = "agent"
            errors = run.plugin.validate_facts(run.case, entity_id, facts, run.graph)
            if not errors:
                # Run verify_findings' citation check now, on this entity's results, so anything verification would
                # refuse is refused here, to the subagent that can fix it (a late refusal cost a respawn per round).
                _, trial = run.plugin.compute(run.case, run.facts() | {entity_id: facts}, run.anomalies)
                for rec in plugin_records(run.plugin, trial):
                    if plugin_record_entity(run.plugin, rec, run.domain) == entity_id:
                        rid = plugin_record_id(run.plugin, rec, run.domain)
                        errors += [f"{rid}: {p}" for c in plugin_record_citations(run.plugin, rec)
                                   if (p := check_citation(run.case, c)) is not None]
                errors = list(dict.fromkeys(errors))[:15]
            if errors:
                out = "Rejected; nothing recorded:\n" + "\n".join(f"- {e}" for e in errors)
                run.log("record_facts", {"entity_id": entity_id, "ok": False}, out, t)
                return out
            run.recorded[entity_id] = facts
            if run.stage in ("computed", "verified"):
                run.stage, run.hash = "started", None          # new facts invalidate earlier results
            run.checkpoint()
            _, result = run.plugin.compute(run.case, run.facts(), run.anomalies)
            now = run.plugin.statuses(result)
            own = [plugin_record_id(run.plugin, rec, run.domain) for rec in plugin_records(run.plugin, result)
                   if plugin_record_entity(run.plugin, rec, run.domain) == entity_id]
            changes = [f"{k}: {run.provisional.get(k)} → {now[k]}" for k in own if run.provisional.get(k) != now[k]]
            out = _dump({"recorded": entity_id, "changes_from_first_pass": changes or "none"})
            run.log("record_facts", {"entity_id": entity_id, "ok": True}, out, t)
            return out

    @tool(annotations=READ_ONLY)
    def compute_review() -> str:
        """Apply the domain's rules (deterministic code, never the model) to all entities. Lists any
        flagged entity whose facts were not recorded yet."""
        t = time.time()
        with run.lock:
            if err := need("started"):
                return err
            if run.stage == "released":   # recomputing would drop the stage and reopen the review
                return CLOSED
            summary, result = run.plugin.compute(run.case, run.facts(), run.anomalies)
            pending = [e for e in run.flagged() if e not in run.recorded]
            run.stage = "computed"
            run.checkpoint()
            out = _dump({"result": summary, "flagged_not_yet_recorded": pending,
                         "next": "verify_findings" if not pending else
                         "start one subagent per pending entity, all at once, then call compute_review again"})
            run.log("compute_review", {}, out, t)
            return out

    @tool(annotations=READ_ONLY)
    def verify_findings() -> str:
        """Independent checks before any action: every flagged entity reviewed, every citation grounded.
        Writes result.json and returns the findings hash plus the proposed action for approval."""
        t = time.time()
        with run.lock:
            if err := need("computed"):
                return err
            if run.stage == "released":   # recomputing would drop the stage and reopen the review
                return CLOSED
            problems = [f"{e}: flagged but no facts recorded" for e in run.flagged() if e not in run.recorded]
            for e in run.flagged():
                if unread := run.unread_flagged_docs(e):
                    problems.append(f"{e}: coverage incomplete — unread flagged doc(s): {', '.join(unread)}")
            _, result = run.plugin.compute(run.case, run.facts(), run.anomalies)
            records = plugin_records(run.plugin, result)
            for rec in records:
                rid = plugin_record_id(run.plugin, rec, run.domain)
                for c in plugin_record_citations(run.plugin, rec):
                    if (p := check_citation(run.case, c)) is not None:
                        problems.append(f"{rid}: {p}")
            if problems:
                out = "Verification failed; no action is possible:\n" + "\n".join(f"- {p}" for p in problems[:30])
                run.log("verify_findings", {"ok": False, "problems": problems[:10]}, out, t)
                return out
            (run.run_dir / "result.json").write_text(_dump(result))
            (run.run_dir / "facts.json").write_text(_dump(run.facts()))
            now = run.plugin.statuses(result)
            changed = [
                plugin_changed_view(run.plugin, rec, run.provisional.get(rid))
                for rec in records
                if run.provisional.get(rid := plugin_record_id(run.plugin, rec, run.domain)) != now.get(rid)
            ]
            run.batch = run.plugin.action_batch(result)
            run.filing = (run.plugin.statutory_return(run.case, result)
                          if hasattr(run.plugin, "statutory_return") else None)
            run.hash = findings_hash({"result": result, "batch": run.batch, "filing": run.filing})
            run.stage = "verified"
            run.checkpoint()
            (run.run_dir / "changed.json").write_text(_dump(changed))
            (run.run_dir / "batch.json").write_text(_dump(run.batch))
            batch_extras = plugin_batch_extras(run.batch)
            batch_view = {"items": len(run.batch["items"]), "total": run.batch["total"],
                          "first_items": run.batch["items"][:10], **batch_extras}
            card = (run.plugin.evidence_card(result, changed, run.batch)
                    if hasattr(run.plugin, "evidence_card") else None)
            filing_view = ({k: v for k, v in run.filing.items() if k != "items"}
                           | {"items": len(run.filing.get("items", [])), "first_items": run.filing.get("items", [])[:5]}
                           if run.filing else None)
            if card is not None and filing_view:
                card["statutory_return"] = {k: v for k, v in filing_view.items() if k != "first_items"}
            out = _dump({"verified": True, "findings_hash": run.hash, "evidence_card": card,
                         **plugin_verify_extras(run.plugin, result),
                         "coverage": {
                             "flagged_entities": len(run.flagged()),
                             "stubbed_flagged_docs": sum(
                                 len(run.flagged_docs(e) & run.pack_stubbed.get(e, set())) for e in run.flagged()
                             ),
                             "expanded_docs": len(run.expanded_docs),
                             "complete": True,
                         },
                         "changed_after_investigation": changed[:20],
                         "changed_count": len(changed),
                         "warnings": result.get("warnings", [])[:10],
                         "proposed_action": batch_view, "proposed_filing": filing_view,
                         "result_file": str(run.run_dir / "result.json"),
                         "full_lists": [str(run.run_dir / "changed.json"), str(run.run_dir / "batch.json")],
                         "note": "Quote dates and amounts exactly as given here; do not recompute or restate them."})
            run.log("verify_findings", {"ok": True}, out, t)
            return out

    def trace(record_id: str) -> dict | str:
        if err := need("started"):
            return err
        if not hasattr(run.plugin, "lineage"):
            return f"Unknown: this domain has no lineage for {record_id!r}."
        _, result = run.plugin.compute(run.case, run.facts(), run.anomalies)
        rec = next((r for r in plugin_records(run.plugin, result)
                    if plugin_record_id(run.plugin, r, run.domain) == record_id), None)
        if rec is None:
            return f"Unknown record {record_id!r}."
        return run.plugin.lineage(run.case, run.facts(), rec)

    @tool(annotations=READ_ONLY)
    def trace_figure(record_id: str) -> str:
        """How one record's result was derived (for example an invoice number): the evidence, the facts, the rule
        applied at each step and the resulting figures, each with its source. Use it to explain a figure."""
        t = time.time()
        out = trace(record_id)
        if isinstance(out, str):
            return out
        text = _dump({"record": out["record"], "steps": out["steps"],
                      "sources": {n["id"]: n["cite"] for n in out["nodes"] if n["cite"]}})
        run.log("trace_figure", {"record_id": record_id}, text, t)
        return text

    @tool(annotations=ToolAnnotations(destructiveHint=True))
    def release_payment_batch(findings_hash: str) -> str:
        """Release the proposed payment batch (mock). Requires the hash from verify_findings and a
        human's approval in TrueForge. Refuses if the findings changed since verification."""
        t = time.time()
        with run.lock:
            if err := need("verified"):
                return err
            if findings_hash != run.hash:
                return "Refused: the findings hash does not match the latest verification. Call verify_findings again."
            if run.released is None:              # a second call returns the first release; it never pays twice
                entry = ActionLedger(run.run_dir).record("release_payment_batch", {"hash": run.hash, **run.batch})
                run.released = {"released": True, "items": len(run.batch["items"]), "total": run.batch["total"],
                                **plugin_batch_extras(run.batch),
                                "ledger": str(run.run_dir / "actions.jsonl"), "at": entry["at"]}
                run.stage = "released"
                run.checkpoint()
            out = _dump(run.released)
            run.log("release_payment_batch", {"hash": findings_hash}, out, t)
            return out

    @tool(annotations=ToolAnnotations(destructiveHint=True))
    def file_return(findings_hash: str) -> str:
        """File the statutory return built from the verified findings (mock filing), after the person approves it
        in TrueForge. Requires the hash from verify_findings; refuses if the findings changed. Filing twice returns
        the first filing."""
        t = time.time()
        with run.lock:
            if err := need("verified"):
                return err
            if not run.filing:
                return "Unknown: this domain has no statutory return to file."
            if findings_hash != run.hash:
                return "Refused: the findings hash does not match the latest verification. Call verify_findings again."
            if run.filed is None:
                entry = ActionLedger(run.run_dir).record("file_return", {"hash": run.hash, **run.filing})
                (run.run_dir / "filing.json").write_text(_dump(run.filing))
                run.filed = {"filed": True, "form": run.filing.get("form"), "items": len(run.filing.get("items", [])),
                             "total_due": run.filing.get("total_due"), "period": run.filing.get("period"),
                             "late_at_review": run.filing.get("late_at_review"),
                             "ledger": str(run.run_dir / "actions.jsonl"), "at": entry["at"]}
                run.checkpoint()
            out = _dump(run.filed)
            run.log("file_return", {"hash": findings_hash}, out, t)
            return out

    def restore_run(run_dir: str | Path) -> dict:
        """Restore a review after server restart from its saved checkpoint.json."""
        return run.restore(Path(run_dir), cases_root)

    app_api.register(server, run, cases_root)   # REST routes for the web app (same process, same active case)
    auth.register(server)                       # sign-in routes (on only when DATABASE_URL is set)
    server.open_case = open_case          # for tests and in-process callers
    server.trace = trace                  # lineage graph for the app (/api/trace)
    server.restore_run = restore_run      # crash-recovery helper
    server.run_state = run                # inspectable state handle for tests and health telemetry
    return server


def require_token(app, token: str):  # noqa: ANN001, ANN201 - ASGI app in, ASGI app out
    """Refuse MCP calls without ``Authorization: Bearer <token>``. TrueForge sends it as the connector's header
    (agent/register.py), so only TrueForge can call the tools; TrueForge's approval then guards the payment."""
    expected = f"Bearer {token}".encode()

    async def guarded(scope, receive, send):  # noqa: ANN001
        if scope["type"] == "http" and scope["path"].startswith("/mcp"):
            got = dict(scope.get("headers") or []).get(b"authorization", b"")
            if not hmac.compare_digest(got, expected):
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"text/plain")]})
                await send({"type": "http.response.body", "body": b"missing or wrong bearer token"})
                return
        await app(scope, receive, send)
    return guarded


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain", default=str(ROOT / "domains/msme_43bh/domain.yaml"))
    ap.add_argument("--cases", default=str(ROOT / "cases"))
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 inside docker compose")
    args = ap.parse_args()
    import uvicorn
    server = build_server(Path(args.domain), Path(args.cases))
    if (every := int(os.environ.get("WORKSPACE_LOOP_SECONDS", "0") or 0)) > 0:
        from harness.workspace.daemon import start_in_background
        start_in_background(every)            # the year-round loop inside this process (no separate watch program)
        print(f"client workspaces: checked every {every} s in this process")
    app = server.streamable_http_app(host=args.host)
    app = auth.gate(app, app_api.RUNS_ROOT)     # /api/* needs a signed-in user when DATABASE_URL is set
    if auth.enabled():
        print("web app sign-in is on (DATABASE_URL)")
    if token := os.environ.get("MCP_TOKEN"):
        app = require_token(app, token)
        print("MCP tools require the bearer token (MCP_TOKEN)")
    elif args.host not in ("127.0.0.1", "localhost"):
        print("WARNING: MCP_TOKEN is not set and the server is not on localhost: anyone who can reach it "
              "can call the tools")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
