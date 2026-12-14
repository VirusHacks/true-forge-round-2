"""The routing decision for one model call, as a pure function: same request, same harness state, same route.

Inputs, none of them hard-coded: the model ladder (cheapest first) from config/router.yaml, the calibration table
(the cheapest model our own runs showed reliable for each difficulty band), and the harness's view of the entity.
Escalation happens only on evidence: a tool result the harness marked as a refusal, or a context too long for the
model. The gateway's own classifier routes on the wording of the request; this routes on measured signals."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field


@dataclass
class Decision:
    tier: int
    model: str
    model_id: str
    thread: str                      # "main" (the orchestrator) or "subagent"
    entity: str | None = None
    difficulty: float | None = None
    band: int | None = None
    refusals: int = 0
    reasons: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def _text(content) -> str:  # noqa: ANN001 - OpenAI content is a string or a list of parts
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(p.get("text", "") for p in content if isinstance(p, dict))
    return ""


def is_refusal(content, prefixes: tuple[str, ...]) -> bool:  # noqa: ANN001 - a tool result's content
    """A tool result the harness marked as an error. TrueForge passes a tool's isError result on as the JSON string
    {"error": [{"type": "text", "text": "Rejected; …"}]} (seen 14 Dec on hard-2); a plain refusal text counts too."""
    text = _text(content).lstrip()
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict) and "error" in parsed:
            return True
    return text.startswith(prefixes)


def refusals_in(messages: list[dict], prefixes: tuple[str, ...]) -> int:
    """Tool results that the harness marked as refusals: measured failures, not guesses."""
    return sum(1 for m in messages if m.get("role") == "tool" and is_refusal(m.get("content"), prefixes))


def entity_of(messages: list[dict], known: list[str]) -> str | None:
    """The entity a subagent works on: the first known entity id named as a whole token in its task."""
    first_user = next((_text(m.get("content")) for m in messages if m.get("role") == "user"), "")
    hits = [
        e for e in known
        if e and re.search(rf"(?<![A-Za-z0-9_-]){re.escape(e)}(?![A-Za-z0-9_-])", first_user)
    ]
    return max(hits, key=len) if hits else None


def decide(body: dict, ladder: list[dict], calibration: dict, harness: dict, cfg: dict) -> Decision:
    """body: the chat request; ladder: [{name, id, context}] cheapest first; calibration: {"bands": {"0": tier, …},
    "main": tier}; harness: {"entities": {id: {"score", "band", "reasons"}}}; cfg: router config."""
    messages = body.get("messages") or []
    tools = {(t.get("function") or {}).get("name") for t in body.get("tools") or []}
    thread = "main" if cfg.get("orchestrator_tool", "create_sub_agent") in tools else "subagent"
    reasons: list[str] = []
    entities = harness.get("entities") or {}
    entity = difficulty = bnd = None
    if thread == "main":
        tier = int(calibration.get("main", calibration.get("bands", {}).get("0", 0)))
        reasons.append(f"orchestrator: calibrated tier {tier}")
    else:
        entity = entity_of(messages, sorted(entities))
        info = entities.get(entity) if entity else None
        if info:
            difficulty, bnd = info.get("score"), int(info.get("band", 0))
            tier = int((calibration.get("bands") or {}).get(str(bnd), 0))
            why = ", ".join(info.get("reasons") or []) or "no flags"
            reasons.append(f"{entity}: difficulty {difficulty} (band {bnd}: {why}) → calibrated tier {tier}")
        else:
            tier = int((calibration.get("bands") or {}).get("0", 0))
            reasons.append("entity unknown to the harness → band 0")
    refused = refusals_in(messages, tuple(cfg.get("refusal_prefixes") or ("Rejected", "Refused")))
    if refused:
        step = min(refused, int(cfg.get("max_escalation", 2)))
        tier += step
        reasons.append(f"{refused} refused tool result(s) in this thread → up {step}")
    est_tokens = len(json.dumps(messages)) / float(cfg.get("chars_per_token", 3.5))
    tier = min(tier, len(ladder) - 1)
    while tier < len(ladder) - 1 and est_tokens > 0.9 * float(ladder[tier].get("context", 128000)):
        tier += 1
        reasons.append(f"context ≈{int(est_tokens)} tokens → up one")
    return Decision(tier=tier, model=ladder[tier]["name"], model_id=ladder[tier]["id"], thread=thread, entity=entity,
                    difficulty=difficulty, band=bnd, refusals=refused, reasons=reasons)
