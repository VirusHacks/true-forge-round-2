"""The investigation screen's read-only view: TrueForge's events as small records, and what the harness knows."""

import asyncio
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from harness import telemetry
from harness.mcp.server import ERROR_PREFIXES, build_server

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = ROOT / "domains/msme_43bh/domain.yaml"


def ev(i: str, kind: str, at: str = "2026-12-15T20:28:00.000Z", **fields) -> dict:
    return {"turn_id": "t1", "event": {"id": i, "type": kind, "created_at": at, **fields}}


def call(cid: str, name: str, args: dict) -> dict:
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)},
            "tool_info": {"type": "mcp", "name": name, "server_name": "msme-harness"}}


def test_an_agent_appears_only_when_trueforge_creates_its_thread():
    rec = telemetry.project(ev("e1", "thread.created", thread_id="T1", title="Investigate V04",
                               agent_info={"type": "dynamic", "name": "Investigate V04", "input": "Facts for V04."},
                               parent={"thread_id": "main", "tool_call_id": "c9"})["event"], "t1")
    assert rec["kind"] == "agent" and rec["status"] == "created" and rec["thread"] == "T1"
    assert (rec["task"], rec["parent"], rec["call"]) == ("Facts for V04.", "main", "c9")
    done = telemetry.project(ev("e2", "thread.done", thread_id="T1", state={
        "status": "done", "output": {"content": "Recorded V04"}})["event"], "t1")
    failed = telemetry.project(ev("e3", "thread.done", thread_id="T1", state={
        "status": "error", "error": "model unavailable"})["event"], "t1")
    assert (done["status"], done["text"]) == ("done", "Recorded V04")
    assert (failed["status"], failed["text"]) == ("error", "model unavailable")


def test_a_deferred_call_is_shown_as_the_real_tool_and_reasoning_is_never_passed_on():
    objection = {"cite_raised": {"quote": "a"}, "cite_removed": {"quote": "b"}}
    wrapped = {"mcp_server": "msme-harness", "tool_name": "record_facts",
               "input": {"entity_id": "V04", "facts": {"objections": [objection]}}}
    rec = telemetry.project(ev("e1", "model.message", thread_id="T1", reasoning_content="my private thoughts",
                               tool_calls=[call("c1", "call_tool", wrapped)], model={"name": "p/m"},
                               usage={"input_tokens": 10, "output_tokens": 2})["event"], "t1")
    assert rec["calls"] == [{"id": "c1", "tool": "record_facts", "server": "msme-harness",
                             "args": {"entity_id": "V04"}, "quotes": 2}]
    assert "private thoughts" not in json.dumps(rec)


@pytest.mark.parametrize(("content", "ok"), [
    ('{"error":[{"type":"text","text":"Rejected; nothing recorded:\\n- ungrounded citation"}]}', False),
    ("Rejected; nothing recorded", False),
    ("Tool expand not found in tool mapping", False),
    ('{"recorded": "V04", "changes_from_first_pass": ["D1: DISALLOWED → ALLOWED"]}', True),
    ("# Context pack: vendor V04\nRejected goods are mentioned later", True),
])
def test_a_refused_tool_call_is_recognised_in_every_form_trueforge_passes_it_on(content, ok):
    rec = telemetry.project(ev("e1", "tool.response", thread_id="T1", tool_call_id="c1", content=content)["event"],
                            "t1", ERROR_PREFIXES)
    assert rec["ok"] is ok and bool(rec.get("text")) is not ok


def test_server_paths_stay_on_the_server():
    body = json.dumps({"released": True, "items": 2, "ledger": "/srv/runs/G2/actions.jsonl"})
    rec = telemetry.project(ev("e1", "tool.response", thread_id="main", tool_call_id="c1", content=body)["event"], "t1")
    assert rec["data"] == {"released": True, "items": 2}


def test_an_event_that_appears_late_with_an_older_id_is_not_lost():
    """TrueForge mints ids when a model call starts and stores it when it ends; parallel agents finish out of order."""
    log = [ev("01C", "tool.response", thread_id="B", tool_call_id="x", content="ok")]
    feed = telemetry.Feed("s1")
    feed.refresh(lambda _: {"data": log, "pagination": {}})
    first = feed.view()
    assert first["next"] == 1 and first["state"] == "live"
    log.insert(0, ev("01A", "model.message", thread_id="A", content="finished late"))     # an older id, stored later
    feed.checked = 0.0
    feed.refresh(lambda _: {"data": log, "pagination": {}})
    later = feed.view(first["next"], first["epoch"])
    assert [(e["n"], e["id"]) for e in later["events"]] == [(2, "01A")]
    assert feed.view(1, "another-epoch")["from"] == 0               # after a restart the app starts again from zero


def test_when_trueforge_stops_answering_the_last_events_stay_and_the_reason_is_given():
    feed = telemetry.Feed("s1")
    feed.refresh(lambda _: {"data": [ev("01A", "turn.created", input=[])], "pagination": {}})

    def down(_: str) -> dict:
        raise ConnectionRefusedError("no")
    feed.checked = 0.0
    feed.refresh(down)
    v = feed.view()
    assert v["state"] == "error" and "not answering" in v["error"] and len(v["events"]) == 1


def test_a_review_started_in_trueforge_itself_is_found_by_its_start_case():
    began = datetime.now(UTC)
    iso = began.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    sessions = {"data": [{"id": "other", "agent": {"name": "something-else"}, "updated_at": iso},
                         {"id": "mine", "agent": {"name": "msme-review"}, "updated_at": iso}]}
    log = {"data": [ev("2", "tool.response", at=iso, thread_id="main", tool_call_id="c1", content="{}"),
                    ev("1", "model.message", at=iso, thread_id="main", tool_calls=[call("c1", "start_case", {})])]}
    asked = []

    def fetch(path: str) -> dict:
        asked.append(path)
        return sessions if path.startswith("/api/v1/sessions?") else log
    feeds = telemetry.Feeds("http://trueforge.invalid", ERROR_PREFIXES)
    feeds.fetch = fetch
    local = began.astimezone().replace(tzinfo=None).isoformat(timespec="milliseconds")     # as the harness logs it
    assert feeds.find_session("G2-1", local, {"msme-review"}) == "mine"
    assert not any("other" in p for p in asked)                                            # another agent's session
    assert feeds.find_session("G2-2", "2020-01-01T00:00:00.000", {"msme-review"}) is None  # not this review's moment


def _review(srv, case: str) -> dict:
    start = json.loads(srv.open_case(case))

    def tool(name: str, **args) -> str:
        return "".join(getattr(c, "text", "") for c in asyncio.run(srv.call_tool(name, args)).content)
    return {"start": start, "tool": tool}


def test_the_investigation_says_why_each_supplier_is_flagged_and_what_links_each_file():
    srv = build_server(DOMAIN, ROOT / "cases")
    r = _review(srv, "samples/G2/case")
    with TestClient(srv.streamable_http_app()) as http:
        inv = http.get("/api/investigation").json()
        assert [e["id"] for e in inv["entities"]] == ["V04"] and {s["id"] for s in inv["settled"]} == {"V05", "V06"}
        v04 = inv["entities"][0]
        assert v04["row"]["vendor_name"] == "Precision Bearings Works" and not v04["recorded"] and v04["facts"] is None
        assert inv["first_pass"]["disallowed_total"] == 750_000 and inv["records"] == 4
        docs = {d["doc_id"]: d for d in v04["documents"]}
        assert len(docs) == 9 and docs["documents/AMD_P-401_1.pdf"]["label"] == "PO amendment"
        assert {"via": "po_no", "value": "P-401", "record": None, "page": 1} in docs["documents/PO_P-401.pdf"]["links"]
        assert {f["code"] for f in v04["flags"]} == {"OBJECTION_CANDIDATE"}

        act = http.get("/api/activity").json()
        assert act["stage"] == "started" and act["feed"]["state"] == "none" and act["recorded"] == []
        assert [t["tool"] for t in act["trace"]] == ["start_case"]

        pack = r["tool"]("get_context_pack", entity_id="V04")
        draft = pack.split("(check and correct)\n")[1].split("\n\n## Flags")[0]
        r["tool"]("record_facts", entity_id="V04", facts_json=draft)
        after = http.get("/api/investigation").json()["entities"][0]
        assert after["recorded"] and after["facts"]["certificate"]["udyam_number"] == "UDYAM-MH-26-0040004"
        assert http.get("/api/activity").json()["recorded"] == ["V04"]

        r["tool"]("compute_review")
        verified = json.loads(r["tool"]("verify_findings"))
        r["tool"]("release_payment_batch", findings_hash=verified["findings_hash"])
        act = http.get("/api/activity").json()
        assert act["stage"] == "released" and act["released"]["released"] and act["filed"] is None    # two approvals
        assert "ledger" not in act["released"]
        run_id = act["run"]

    later = build_server(DOMAIN, ROOT / "cases")             # after a restart the same review can be reopened
    with TestClient(later.streamable_http_app()) as http:
        inv = http.get("/api/investigation", params={"run": run_id}).json()
        assert inv["run"] == run_id and inv["entities"][0]["recorded"]
        act = http.get("/api/activity", params={"run": run_id}).json()
        assert act["active"] is False and act["stage"] == "released" and act["recorded"] == ["V04"]
        assert http.get("/api/activity", params={"run": "no-such-run"}).status_code == 404
        assert http.get("/api/investigation").json()["run"] is None


def test_another_firms_review_is_not_visible(monkeypatch):
    srv = build_server(DOMAIN, ROOT / "cases")
    _review(srv, "samples/G2/case")
    from harness import auth
    monkeypatch.setattr(auth, "can_see_case", lambda user, rel: False)
    monkeypatch.setattr(auth, "can_see_run", lambda user, d: False)
    with TestClient(srv.streamable_http_app()) as http:
        act = http.get("/api/activity").json()
        assert act["case"] is None and act["trace"] == [] and act["feed"]["events"] == []
        assert http.get("/api/investigation").json()["entities"] == []


def test_a_review_whose_case_was_deleted_says_so(tmp_path):
    shutil.copytree(ROOT / "cases/samples/G2/case", tmp_path / "gone/case")
    r = _review(build_server(DOMAIN, tmp_path), "gone/case")
    draft = r["tool"]("get_context_pack", entity_id="V04").split("(check and correct)\n")[1].split("\n\n## Flags")[0]
    r["tool"]("record_facts", entity_id="V04", facts_json=draft)
    r["tool"]("compute_review")
    r["tool"]("verify_findings")
    later = build_server(DOMAIN, tmp_path)
    with TestClient(later.streamable_http_app()) as http:
        run_id = http.get("/api/runs").json()[0]["id"]
        assert http.get("/api/report", params={"run": run_id}).status_code == 200
        shutil.rmtree(tmp_path / "gone")
    with TestClient(build_server(DOMAIN, tmp_path).streamable_http_app()) as http:
        for path in ("report", "investigation", "doc"):
            res = http.get(f"/api/{path}", params={"run": run_id, "path": "ledger.csv"})
            assert res.status_code == 404 and "not available" in res.json()["error"], path
