"""A read-only view of one review while it runs, for the app's investigation screen.

Two sources are put side by side and never mixed up:
  - the harness's own state: what was flagged, which files are linked and why, the facts recorded so far, and
  - TrueForge's event log for the session running the review: the agents it created, their tool calls, the approvals.

An agent appears only once TrueForge has created its thread. Nothing here starts, changes or approves anything, and
the model's private reasoning is never passed on.
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from harness.plugin_api import (
    plugin_entity_exposure,
    plugin_record_entity,
    plugin_record_id,
    plugin_records,
)
from harness.router.difficulty import entity_profile, flag_code

PAGE = 500                  # TrueForge's own maximum for one page of events
FRESH_SECONDS = 0.7         # several open tabs share one read of the event log
TEXT_LIMIT = 1500
DATA_LIMIT = 2500
DEFERRED_CALL = "call_tool"  # TrueForge's wrapper when a tool was not preloaded: {mcp_server, tool_name, input}


def get_json(base: str, path: str, timeout: float = 5) -> dict:
    with urllib.request.urlopen(base.rstrip("/") + path, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


# ---------------- one TrueForge event -> one small, plain record ----------------

def _clip(value: Any, limit: int = TEXT_LIMIT) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _content_text(content: Any) -> str:
    if isinstance(content, list):
        return " ".join(str(p.get("text", "")) for p in content if isinstance(p, dict)).strip()
    return str(content or "").strip()


def _count_quotes(value: Any) -> int:
    if isinstance(value, dict):
        return ("quote" in value) + sum(_count_quotes(v) for v in value.values())
    if isinstance(value, list):
        return sum(_count_quotes(v) for v in value)
    return 0


def _call(call: dict) -> dict:
    """A tool call as the app shows it: the real tool (unwrapped), its plain arguments, and how many quotes it cites."""
    fn = call.get("function") or {}
    try:
        args = json.loads(fn.get("arguments") or "{}")
    except (TypeError, ValueError):
        args = {}
    args = args if isinstance(args, dict) else {}
    name, info = str(fn.get("name") or ""), call.get("tool_info") or {}
    server = info.get("server_name")
    if name == DEFERRED_CALL and args.get("tool_name"):
        name, server = str(args["tool_name"]), args.get("mcp_server")
        args = args.get("input") if isinstance(args.get("input"), dict) else {}
    plain = {k: (_clip(v, 200) if isinstance(v, str) else v) for k, v in args.items()
             if isinstance(v, str | int | float | bool)}
    return {"id": call.get("id"), "tool": name, "server": server, "args": plain, "quotes": _count_quotes(args)}


def _without_paths(value: Any) -> Any:
    """Tool results name files on the server's disk; those are not for the screen."""
    if isinstance(value, dict):
        return {k: _without_paths(v) for k, v in value.items() if not (isinstance(v, str) and v.startswith("/"))}
    if isinstance(value, list):
        return [_without_paths(v) for v in value if not (isinstance(v, str) and v.startswith("/"))]
    return value


def _result(content: Any, refusals: tuple[str, ...]) -> dict:
    """Did the tool do what was asked? A refusal keeps its reason; a small JSON result is passed on as data."""
    text = _content_text(content)
    data = None
    if text[:1] in "{[":
        try:
            data = json.loads(text)
        except ValueError:
            data = None
    if isinstance(data, dict) and "error" in data:
        err = data["error"]
        reason = "\n".join(str(e.get("text", e)) if isinstance(e, dict) else str(e) for e in err) \
            if isinstance(err, list) else str(err)
        return {"ok": False, "text": _clip(reason), "chars": len(text)}
    if text.startswith(refusals) or re.match(r"Tool \S+ not found", text):
        return {"ok": False, "text": _clip(text), "chars": len(text)}
    out: dict = {"ok": True, "chars": len(text)}
    if data is not None and len(text) <= DATA_LIMIT:
        out["data"] = _without_paths(data)
    return out


def project(event: dict, turn_id: str | None, refusals: tuple[str, ...] = ()) -> dict | None:
    """One TrueForge event as a small record, or None when the screen has no use for it."""
    kind, base = event.get("type"), {"id": event.get("id"), "at": event.get("created_at"),
                                     "thread": event.get("thread_id"), "turn": turn_id}
    state = event.get("state") or {}
    if kind == "turn.created":
        said = [_content_text(m.get("content")) for m in event.get("input") or [] if isinstance(m, dict)]
        return {**base, "kind": "turn", "status": "running", "text": _clip(" ".join(said), 400)}
    if kind in ("turn.update", "turn.done"):
        m = state.get("metrics") or {}
        return {**base, "kind": "turn", "status": state.get("status"),
                "text": _clip(state.get("message") or state.get("reason") or state.get("error") or "", 600),
                "tokens": m.get("total_tokens"), "cost_usd": m.get("total_cost_in_usd")}
    if kind == "thread.created":
        info, parent = event.get("agent_info") or {}, event.get("parent") or {}
        return {**base, "kind": "agent", "status": "created",
                "title": _clip(event.get("title") or info.get("name") or "", 160),
                "task": _clip(info.get("input") or ""),
                "parent": parent.get("thread_id"), "call": parent.get("tool_call_id")}
    if kind == "thread.done":
        failed = state.get("status") == "error"
        said = state.get("error") if failed else (state.get("output") or {}).get("content")
        return {**base, "kind": "agent", "status": "error" if failed else "done",
                "text": _clip(_content_text(said) if not isinstance(said, dict) else said)}
    if kind == "model.message":
        use = event.get("usage") or {}
        return {**base, "kind": "message", "text": _clip(_content_text(event.get("content"))),
                "calls": [_call(c) for c in event.get("tool_calls") or []],
                "model": (event.get("model") or {}).get("name"),
                "tokens_in": use.get("input_tokens"), "tokens_out": use.get("output_tokens")}
    if kind == "tool.response":
        return {**base, "kind": "result", "call": event.get("tool_call_id"), **_result(event.get("content"), refusals)}
    if kind == "tool.approval_required":
        return {**base, "kind": "approval", "status": "waiting",
                "calls": [c.get("id") for c in event.get("tool_calls") or []]}
    if kind == "user.tool_approval":
        ok = event.get("approval") or {}
        return {**base, "kind": "approval", "status": ok.get("status"), "call": event.get("tool_call_id"),
                "text": _clip(ok.get("reason") or "", 400)}
    if kind == "tool.response_required":
        return {**base, "kind": "question", "status": "waiting"}
    if kind in ("thread.context_compaction_started", "thread.context_compaction_finished"):
        return {**base, "kind": "compaction", "status": kind.rsplit("_", 1)[-1]}
    if kind == "thread.switch_model":
        return {**base, "kind": "model", "model": (event.get("model") or {}).get("name")}
    return None


# ---------------- the event log of one session ----------------

class Feed:
    """TrueForge's event log for one session, numbered in the order events became visible.

    TrueForge mints an event's id when a model call starts and stores it when the call ends, so with agents running in
    parallel an older id can appear after a newer one. Paging by id would lose those; this numbers them on arrival."""

    def __init__(self, session: str, refusals: tuple[str, ...] = ()) -> None:
        self.session, self.refusals = session, refusals
        self.epoch = f"{session}.{uuid.uuid4().hex[:8]}"
        self.seen: set[str] = set()
        self.events: list[dict] = []
        self.error: str | None = None
        self.gone = False
        self.checked = 0.0
        self.lock = threading.Lock()

    def refresh(self, fetch: Callable[[str], dict]) -> None:
        with self.lock:
            if time.monotonic() - self.checked < FRESH_SECONDS:
                return
            fresh: list[dict] = []
            token: str | None = None
            try:
                for _ in range(40):                       # 20,000 events; a 100-supplier review is about 1,500
                    page = fetch(f"/api/v1/sessions/{self.session}/events?limit={PAGE}"
                                 + (f"&page_token={token}" if token else ""))
                    new = [row for row in page.get("data") or []
                           if (row.get("event") or {}).get("id") not in self.seen]
                    fresh += new
                    token = (page.get("pagination") or {}).get("next_page_token")
                    if not new or not token:
                        break
                self.error, self.gone = None, False
            except urllib.error.HTTPError as e:
                self.gone = e.code == 404
                self.error = ("TrueForge no longer has this session" if self.gone
                              else f"TrueForge answered with an error (HTTP {e.code})")
            except Exception as e:  # noqa: BLE001 - keep what is already known and say what happened
                self.error = f"TrueForge is not answering ({e.__class__.__name__})"
            fresh.sort(key=lambda row: (row["event"].get("created_at") or "", row["event"].get("id") or ""))
            for row in fresh:
                event = row["event"]
                if event.get("id") in self.seen:
                    continue
                self.seen.add(event.get("id"))
                if (rec := project(event, row.get("turn_id"), self.refusals)) is not None:
                    self.events.append({"n": len(self.events) + 1, **rec})
            self.checked = time.monotonic()

    def view(self, since: int = 0, epoch: str | None = None) -> dict:
        with self.lock:
            start = min(max(since, 0), len(self.events)) if epoch == self.epoch else 0
            return {"state": "gone" if self.gone else "error" if self.error else "live", "error": self.error,
                    "session": self.session, "epoch": self.epoch, "from": start, "next": len(self.events),
                    "events": self.events[start:]}


class Feeds:
    """The last few sessions looked at, so a tab that reopens a review does not read its log again."""

    def __init__(self, base: str, refusals: tuple[str, ...], keep: int = 8) -> None:
        self.base, self.refusals, self.keep = base, refusals, keep
        self.feeds: dict[str, Feed] = {}
        self.found: dict[str, str | None] = {}            # run folder -> session found for it
        self.looked: dict[str, float] = {}
        self.lock = threading.Lock()

    def fetch(self, path: str) -> dict:
        return get_json(self.base, path)

    def view(self, session: str | None, since: int = 0, epoch: str | None = None) -> dict:
        if not session:
            return {"state": "none", "error": None, "session": None, "epoch": None, "from": 0, "next": 0, "events": []}
        with self.lock:
            feed = self.feeds.pop(session, None) or Feed(session, self.refusals)
            self.feeds[session] = feed                    # most recently used last
            while len(self.feeds) > self.keep:
                self.feeds.pop(next(iter(self.feeds)))
        feed.refresh(self.fetch)
        return feed.view(since, epoch)

    def find_session(self, run_name: str, started_at: str | None, agents: set[str]) -> str | None:
        """The session of a review that was started by typing in TrueForge instead of from the app.

        Matched on fact, not on guesswork: one of this domain's agents, whose start_case answered within two seconds
        of the moment this run folder was created."""
        if self.found.get(run_name):
            return self.found[run_name]
        if not started_at or time.monotonic() - self.looked.get(run_name, -60.0) < 3:
            return None
        self.looked[run_name] = time.monotonic()
        try:
            began = datetime.fromisoformat(started_at).astimezone().timestamp()
            for s in self.fetch("/api/v1/sessions?limit=10").get("data") or []:
                if (s.get("agent") or {}).get("name") not in agents or _epoch(s.get("updated_at")) < began - 2:
                    continue
                rows = self.fetch(f"/api/v1/sessions/{s['id']}/events?limit={PAGE}").get("data") or []
                starts = {c.get("id") for r in rows for c in (r.get("event") or {}).get("tool_calls") or []
                          if _call(c)["tool"] == "start_case"}
                if any(r["event"].get("type") == "tool.response" and r["event"].get("tool_call_id") in starts
                       and abs(_epoch(r["event"].get("created_at")) - began) <= 2 for r in rows):
                    self.found[run_name] = s["id"]
                    return s["id"]
        except Exception:  # noqa: BLE001 - a convenience: without it the screen still shows the harness's own log
            return None
        return None


def _epoch(iso: str | None) -> float:
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


# ---------------- what is being investigated, from the harness's own state ----------------

def document_label(domain: dict, doc: Any) -> str | None:
    """What kind of document this is, in the domain's own words: by file name first, then by what it says."""
    if doc.kind == "email":
        return None
    name, kinds = doc.doc_id.split("/")[-1], domain["pack"]["documents"]
    for kind in kinds:
        if name.startswith(kind["prefix"]):
            return kind["name"]
    for kind in kinds:
        if (pattern := kind.get("content_pattern")) and re.search(pattern, doc.text):
            return kind["name"]
    return None


def _plain(row: dict) -> dict:
    return {k: v for k, v in row.items() if v is None or isinstance(v, str | int | float | bool)}


def brief(domain: dict, plugin: Any, case: Any, graph: Any, drafts: dict[str, dict], anomalies: dict | None) -> dict:
    """The investigation as the harness set it up: the first pass, and for each flagged entity why it was flagged and
    which files belong to it (with the identifier that links each one). Facts are added by the caller as they arrive."""
    ent, key = domain["graph"], domain["graph"]["entity_key"]
    columns = domain["pack"].get("header_columns") or [key]
    rows = {r[key]: {c: r.get(c) for c in columns} for r in case.table(ent["entity_table"])}
    summary, result = plugin.compute(case, {e: d["facts"] for e, d in drafts.items()}, anomalies)
    records: dict[str, list[dict]] = {}
    for rec in plugin_records(plugin, result):
        records.setdefault(plugin_record_entity(plugin, rec, domain), []).append(
            {"id": plugin_record_id(plugin, rec, domain), **_plain(rec)})
    wanted = {e for e, d in drafts.items() if d["flags"]}
    links: dict[str, dict[str, list[dict]]] = {}
    for doc_id, page, entity, record, via, pattern in graph.db.execute(
            "SELECT DISTINCT doc_id, page, entity, record, via, value FROM links ORDER BY doc_id, page, via"):
        found = links.setdefault(entity, {}).setdefault(doc_id, [])
        if entity in wanted:                       # the exact words in the file that tie it to this entity
            hit = re.search(pattern, case.documents[doc_id].pages[page - 1], re.IGNORECASE)
            found.append({"via": via, "value": hit.group(0) if hit else None, "record": record, "page": page})
    routing = domain.get("routing") or {}
    flagged, settled = [], []
    for e, draft in drafts.items():
        if not draft["flags"]:
            settled.append({"id": e, "row": rows.get(e) or {key: e}, "documents": len(links.get(e) or {}),
                            "records": [{"id": r["id"], "status": r.get("status"), "reason": r.get("reason")}
                                        for r in records.get(e) or []]})
            continue
        documents = [{"doc_id": d, "label": document_label(domain, case.documents[d]), "kind": case.documents[d].kind,
                      "title": case.documents[d].title[:200], "date": case.documents[d].headers.get("Date"),
                      "ocr": bool(case.documents[d].ocr), "links": why}
                     for d, why in (links.get(e) or {}).items() if d in case.documents]
        flagged.append({"id": e, "row": rows.get(e) or {key: e},
                        "flags": [{"code": flag_code(f), "text": f.split(":", 1)[-1].strip()} for f in draft["flags"]],
                        "documents": documents, "records": records.get(e) or [],
                        "profile": entity_profile(draft["flags"], routing,
                                                  plugin_entity_exposure(plugin, case, e, domain))})
    return {"config": case.config, "graph": graph.stats(), "first_pass": summary, "entities": flagged,
            "settled": settled, "entity_key": key,
            "records": sum(len(v) for v in records.values()),
            "held_rows": {str(k): v for k, v in list(((anomalies or {}).get("holds") or {}).items())[:50]}}
