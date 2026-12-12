"""Run a TrueForge agent headlessly on a case and collect the metrics the benchmark needs.

Approvals are answered by policy (for benchmarks only; in the demo a person clicks Approve).

  python -m harness.eval.runner --case samples/G2/case --agent msme-review [--approve] [--repeat 5]
"""

import argparse
import json
import os
import time
import urllib.request
from collections import Counter
from pathlib import Path

from trueforge_sdk import TrueForge
from trueforge_sdk.events import is_event_delta, merge_event_delta

INSTRUCTION = "Run the year-end MSME review for this case."
NO_ANSWER = "I can't provide that document right now. Keep that vendor on hold and continue with the rest."


def _http(method: str, url: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(url, method=method, headers={"Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def run_once(client: TrueForge, agent: str, mcp_base: str, case: str, approve: bool, instruction: str) -> dict:
    _http("POST", f"{mcp_base}/api/active-case", {"case": case, "force": True})   # the benchmark owns the server
    started = time.time()
    session = client.sessions.create(agent={"name": agent})
    sid = session.data.id
    events: dict = {}
    turn_id = last = None
    final, metrics, status = None, None, None
    pauses = Counter()
    answers: list[dict] = []
    first = True
    while True:
        pending = []
        if first:
            cm = client.sessions.create_turn_stream(
                session_id=sid, input=[{"type": "user.message", "content": instruction}])
        else:
            cm = client.sessions.subscribe_to_turn(session_id=sid, turn_id=turn_id, after_event_id=last,
                                                   request_options={"timeout": 900})
        with cm as stream:
            # A stream can also end without a pause (idle timeout); then there is nothing to answer, just listen again.
            if not first and answers:
                client.sessions.create_turn_events(session_id=sid, turn_id=turn_id, events=answers)
            first = False
            for event in stream:
                last = event.id
                if is_event_delta(event):
                    if (base := events.get(event.id)) is not None:
                        merge_event_delta(base, event)
                else:
                    events[event.id] = event
                if event.type == "turn.created":
                    turn_id = event.turn_id
                if event.type in ("tool.approval_required", "tool.response_required"):
                    pending.append(event)
                if event.type == "turn.done":
                    status = event.state.status
                    metrics = getattr(event.state, "metrics", None)
                    final = getattr(event.state, "output", None)
                if event.type == "turn.update" and event.state.status == "paused":
                    break
        if status is not None:
            break
        answers = []
        for p in pending:
            for ref in p.tool_calls:
                msg = events.get(ref.source_event_id)
                call = next((tc for tc in (getattr(msg, "tool_calls", None) or []) if tc.id == ref.id), None)
                if p.type == "tool.approval_required":
                    pauses["approval:" + (call.tool_info.name if call else "?")] += 1
                    answers.append({"type": "user.tool_approval", "thread_id": p.thread_id, "tool_call_id": ref.id,
                                    "approval": {"status": "allow"} if approve else
                                    {"status": "deny", "reason": "denied by benchmark policy"}})
                else:
                    pauses["question"] += 1
                    answers.append({"type": "user.tool_response", "thread_id": p.thread_id,
                                    "tool_call_id": ref.id, "content": NO_ANSWER})

    msgs = [e for e in events.values() if e.type == "model.message"]
    tools = Counter(tc.tool_info.name for m in msgs for tc in (m.tool_calls or []))
    threads = Counter(getattr(m, "thread_id", "root") for m in msgs)
    usage_in = sum((getattr(m.usage, "input_tokens", 0) or 0) for m in msgs if getattr(m, "usage", None))
    usage_out = sum((getattr(m.usage, "output_tokens", 0) or 0) for m in msgs if getattr(m, "usage", None))
    server_state = _http("GET", f"{mcp_base}/api/active-case")
    return {
        "case": case, "agent": agent, "session_id": sid, "status": status,
        "seconds": round(time.time() - started, 1), "model_calls": len(msgs), "threads": len(threads),
        "tool_calls": dict(tools), "input_tokens": usage_in, "output_tokens": usage_out,
        "turn_metrics": metrics.model_dump() if hasattr(metrics, "model_dump") else metrics,
        "pauses": dict(pauses), "run_dir": server_state.get("run_dir"), "stage": server_state.get("stage"),
        "final_text": (getattr(final, "content", None) or "")[:3000] if final else None,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--agent", default="msme-review")
    ap.add_argument("--approve", action="store_true")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--mcp", default="http://127.0.0.1:8765")
    ap.add_argument("--out", default="runs/bench.jsonl")
    ap.add_argument("--instruction", default=INSTRUCTION)
    args = ap.parse_args()
    client = TrueForge(base_url=os.environ.get("TRUEFORGE_BASE_URL", "http://localhost:8790"), timeout=900)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    for _ in range(args.repeat):
        rec = run_once(client, args.agent, args.mcp, args.case, args.approve, args.instruction)
        with open(args.out, "a") as f:
            f.write(json.dumps(rec, default=str) + "\n")
        print(json.dumps({k: rec[k] for k in ("status", "seconds", "model_calls", "input_tokens",
                                                "tool_calls", "pauses", "stage", "run_dir")}, default=str))


if __name__ == "__main__":
    main()
