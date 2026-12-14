"""The harness router: difficulty from config, the routing policy, calibration, and the relay against a fake gateway."""

import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import yaml

from harness.router.calibrate import choose
from harness.router.difficulty import band, score
from harness.router.policy import decide, refusals_in
from harness.router.server import make_handler

LADDER = [{"name": "cheap", "id": "gw/cheap", "context": 1000}, {"name": "mid", "id": "gw/mid", "context": 100000},
          {"name": "strong", "id": "gw/strong", "context": 1000000}]
CFG = {"orchestrator_tool": "create_sub_agent", "refusal_prefixes": ["Rejected", "Refused"], "max_escalation": 2}
DOM = {"flag_weights": {"EASY": 0.1, "HARD": 0.5}, "default_flag_weight": 0.3, "bands": [0.34, 0.67]}


def body(task: str, tools: list[str], tool_results: tuple[str, ...] = ()) -> dict:
    msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": task}]
    msgs += [{"role": "tool", "tool_call_id": str(i), "content": t} for i, t in enumerate(tool_results)]
    return {"model": "harness-router", "messages": msgs, "tools": [{"function": {"name": n}} for n in tools]}


def test_difficulty_comes_from_config_not_code():
    assert score([], DOM) == (0.0, [])
    s, codes = score(["HARD: an email", "EASY: x", "HARD: another"], DOM)
    assert codes == ["EASY", "HARD"] and s == round(1 - 0.9 * 0.5, 3)
    assert band(0.2, DOM) == 0 and band(0.5, DOM) == 1 and band(0.9, DOM) == 2
    assert score(["NEW_KIND: y"], DOM)[0] == 0.3                       # unknown flags use the default weight
    assert score(["HARD: z"], {**DOM, "flag_weights": {"HARD": 0.9}})[0] == 0.9   # change the config, the score follows


def test_policy_routes_on_signals():
    cal = {"bands": {"0": 0, "1": 1, "2": 2}, "main": 0}
    harness = {"entities": {"V04": {"score": 0.5, "band": 1, "reasons": ["HARD"]}}}
    main = decide(body("Start.", ["create_sub_agent", "start_case"]), LADDER, cal, harness, CFG)
    assert (main.thread, main.model) == ("main", "cheap")
    sub = decide(body("Record the facts for supplier V04.", ["record_facts"]), LADDER, cal, harness, CFG)
    assert (sub.thread, sub.entity, sub.band, sub.model) == ("subagent", "V04", 1, "mid")
    again = decide(body("Record the facts for supplier V04.", ["record_facts"], ("Rejected; nothing recorded",)),
                   LADDER, cal, harness, CFG)
    assert again.model == "strong" and again.refusals == 1 and "refused" in again.reasons[-1]
    unknown = decide(body("Look at supplier X1.", ["record_facts"]), LADDER, cal, harness, CFG)
    assert unknown.model == "cheap" and unknown.entity is None
    long = body("Start.", ["create_sub_agent"])
    long["messages"].append({"role": "user", "content": "x" * 4000})                # beyond the cheap model's context
    assert decide(long, LADDER, cal, harness, CFG).model == "mid"
    same = [decide(body("Record the facts for supplier V04.", ["record_facts"]), LADDER, cal, harness, CFG).as_dict()
            for _ in range(2)]
    assert same[0] == same[1]                                         # deterministic


def test_only_marked_refusals_escalate():
    msgs = body("t", [], ("Rejected; nothing recorded", "Recorded V04", "Refused: hash", "all fine"))["messages"]
    assert refusals_in(msgs, ("Rejected", "Refused")) == 2
    # exactly how TrueForge 0.189.0 passed a refused record_facts on (hard-2, 14 Dec): the isError result as JSON
    wrapped = json.dumps({"error": [{"type": "text", "text": "Rejected; nothing recorded:\n- objection names "
                                                             "'PO-SE-709', which is not an invoice of H2V09"}]})
    ok_json = json.dumps({"recorded": "H2V09", "changes_from_first_pass": "none"})
    msgs = body("t", [], (wrapped, ok_json))["messages"]
    assert refusals_in(msgs, ("Rejected",)) == 1


def test_calibration_picks_the_cheapest_reliable_model_per_band():
    table = {"cheap": {"0": {"runs": 10, "exact": 10, "unsafe": 0}, "1": {"runs": 5, "exact": 4, "unsafe": 1}},
             "mid": {"0": {"runs": 3, "exact": 3, "unsafe": 0}, "1": {"runs": 3, "exact": 3, "unsafe": 0}}}
    cal = choose(table, LADDER, 3, 1.0, 3)
    assert cal["bands"] == {"0": 0, "1": 1, "2": 2}                 # band 2 has no evidence: the strongest
    assert cal["main"] == 1                                          # the cheap model failed somewhere
    inverted = choose({"cheap": {"0": {"runs": 3, "exact": 2, "unsafe": 0}, "1": {"runs": 3, "exact": 3, "unsafe": 0}},
                       "mid": {"0": {"runs": 3, "exact": 3, "unsafe": 0}}}, LADDER, 2, 1.0, 3)
    assert inverted["bands"] == {"0": 1, "1": 1}                     # a harder band never starts cheaper


def test_relay_rewrites_the_model_falls_back_and_logs(tmp_path):
    seen = []

    class Gateway(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):  # noqa: N802
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(req["model"])
            if req["model"] == "gw/cheap":                          # the cheap provider is down
                self.send_response(503)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            out = json.dumps({"choices": [{"message": {"content": "ok"}}],
                              "usage": {"prompt_tokens": 12, "completion_tokens": 2, "costInUSD": 0.0001}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            rules = {"routing_config": {"resolved_model": "prov/" + req["model"]}}
            self.send_header("x-tfy-applied-rules", json.dumps(rules))
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

    gw = ThreadingHTTPServer(("127.0.0.1", 0), Gateway)
    threading.Thread(target=gw.serve_forever, daemon=True).start()
    cfg = {**CFG, "ladder": LADDER, "upstream": f"http://127.0.0.1:{gw.server_port}", "harness": "http://127.0.0.1:9"}
    log = tmp_path / "decisions.jsonl"
    router = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cfg, {"bands": {"0": 0}, "main": 0}, log))
    threading.Thread(target=router.serve_forever, daemon=True).start()
    req = urllib.request.Request(f"http://127.0.0.1:{router.server_port}/chat/completions", method="POST",
                                 data=json.dumps(body("Start.", ["create_sub_agent"])).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer t"})
    with urllib.request.urlopen(req, timeout=10) as r:
        assert json.loads(r.read())["choices"][0]["message"]["content"] == "ok"
        assert r.headers["x-harness-route"].startswith("mid")
    assert seen == ["gw/cheap", "gw/mid"]                            # fell back one step on the 503
    rec = json.loads(log.read_text().splitlines()[-1])
    assert rec["model"] == "mid" and rec["served_by"] == "prov/gw/mid" and rec["cost_usd"] == 0.0001
    assert rec["attempts"] == ["cheap: HTTP 503"] and "harness unreachable" in rec["reasons"]
    gw.shutdown()
    router.shutdown()


def test_the_shipped_config_and_calibration_agree():
    from pathlib import Path
    cfg = yaml.safe_load(Path("config/router.yaml").read_text())
    cal = json.loads(Path("config/router.calibration.json").read_text())
    assert cal["ladder"] == [m["name"] for m in cfg["ladder"]]
    assert all(0 <= t < len(cfg["ladder"]) for t in cal["bands"].values())


def test_entity_matching_uses_token_boundaries():
    cal = {"bands": {"0": 0, "1": 1}, "main": 0}
    harness = {"entities": {"V1": {"score": 0.5, "band": 1, "reasons": ["HARD"]}}}
    # V100 is NOT V1; must not false-match V1's difficulty band.
    d = decide(body("Investigate supplier V100.", ["record_facts"]), LADDER, cal, harness, CFG)
    assert d.entity is None and d.model == "cheap"
    exact = decide(body("Investigate supplier V1.", ["record_facts"]), LADDER, cal, harness, CFG)
    assert exact.entity == "V1" and exact.model == "mid"
