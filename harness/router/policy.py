"""Finance-aware deterministic model routing policy: same request + same harness state -> same route.

Routes every TrueForge model call using domain-agnostic financial risk signals rather than prompt wording:
1. Calibrated baseline tier per difficulty band (from our own scored live runs).
2. Financial risk class (`routine`, `legal_judgment`, `adversarial`, `ocr_vision`) floor tiers.
3. Audit materiality (SA 320) boost: high/critical monetary exposure + ambiguity/adversarial risk escalates
   automatically while low-materiality routine work stays on the cheapest reliable model.
4. Multimodal / Vision detection: any image/PDF content part or `requires_vision` entity pins to the
   cheapest vision-capable model in the ladder (never sending scans to text-only models).
5. Closed-loop verification escalation: MCP tool refusals (`isError`) step up the ladder; context overflow
   steps up to a larger-context tier; soft per-run USD budget cap bounds discretionary boosts while never
   weakening required vision or refusal-driven safety escalations.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field


@dataclass
class Decision:
    tier: int
    model: str
    model_id: str
    thread: str                      # "main" (orchestrator) | "subagent" | "vision"
    entity: str | None = None
    difficulty: float | None = None
    band: int | None = None
    refusals: int = 0
    risk_class: str = "routine"
    materiality: str = "standard"
    exposure_amount: int | None = None
    at_risk_amount: int | None = None
    tax_at_risk: int | None = None
    near_boundary: bool = False
    flip_risk: bool = False
    requires_vision: bool = False
    provider: str | None = None
    reasons: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def _text(content) -> str:  # noqa: ANN001 - OpenAI content is a string or a list of parts
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(p.get("text", "") for p in content if isinstance(p, dict))
    return ""


def has_multimodal(messages: list[dict]) -> bool:
    """True when any OpenAI chat message carries an image or inline PDF part needing a vision model."""
    for m in messages:
        content = m.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if not isinstance(part, dict):
                continue
            ptype = str(part.get("type") or "").lower()
            if ptype in ("image_url", "input_image", "image", "file", "input_file"):
                return True
            if "image_url" in part or "file" in part:
                return True
    return False


def is_refusal(content, prefixes: tuple[str, ...]) -> bool:  # noqa: ANN001 - a tool result's content
    """A tool result the harness marked as an error. TrueForge passes a tool's isError result on as the JSON string
    {"error": [{"type": "text", "text": "Rejected; ..."}]}; a plain refusal text counts too."""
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


def _vision_tier(ladder: list[dict], current: int) -> int | None:
    """Cheapest tier >= current that supports vision/multimodal input, or None if ladder doesn't tag vision."""
    for i in range(current, len(ladder)):
        if ladder[i].get("vision"):
            return i
    return next((i for i, m in enumerate(ladder) if m.get("vision")), None)


def decide(
    body: dict,
    ladder: list[dict],
    calibration: dict,
    harness: dict,
    cfg: dict,
    run_spend_usd: float = 0.0,
) -> Decision:
    """Compute the routing decision for one OpenAI chat-completions request."""
    messages = body.get("messages") or []
    tools = {(t.get("function") or {}).get("name") for t in body.get("tools") or []}
    multimodal = has_multimodal(messages)
    thread = ("vision" if multimodal and not tools
              else "main" if cfg.get("orchestrator_tool", "create_sub_agent") in tools
              else "subagent")

    reasons: list[str] = []
    entities = harness.get("entities") or {}
    entity = difficulty = bnd = None
    risk_class = "ocr_vision" if multimodal else "routine"
    mat_level = "standard"
    exposure_amount: int | None = None
    at_risk_amount: int | None = None
    tax_at_risk: int | None = None
    near_boundary = False
    flip_risk = False
    requires_vision = multimodal

    fin_policy = cfg.get("finance_policy") or {}
    risk_floors = fin_policy.get("risk_floor") or {}
    mat_boost = fin_policy.get("materiality_boost") or {}
    boundary_boost = int(fin_policy.get("boundary_boost", 0))
    budget_cap = fin_policy.get("budget_cap_usd")
    over_budget = budget_cap is not None and run_spend_usd >= float(budget_cap)

    if thread == "vision":
        tier = int(risk_floors.get("ocr_vision", 0))
        reasons.append("multimodal document/OCR turn")
    elif thread == "main":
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
            if info.get("risk_class"):
                risk_class = str(info["risk_class"])
            if info.get("requires_vision"):
                requires_vision = True
            near_boundary = bool(info.get("near_boundary", False))
            flip_risk = bool(info.get("flip_risk", False))
            mat = info.get("materiality") or {}
            if isinstance(mat, dict) and mat.get("level"):
                mat_level = str(mat["level"])
                if mat.get("amount") is not None:
                    exposure_amount = int(mat["amount"])
                if mat.get("at_risk_amount") is not None:
                    at_risk_amount = int(mat["at_risk_amount"])
                if mat.get("tax_at_risk") is not None:
                    tax_at_risk = int(mat["tax_at_risk"])
            # 1. Risk-class floor (only active when finance_policy configures risk_floor)
            if risk_class in risk_floors and int(risk_floors[risk_class]) > tier:
                tier = int(risk_floors[risk_class])
                reasons.append(f"risk class {risk_class} → floor tier {tier}")
            # 2. SA 320 tax-at-risk materiality & asymmetric penalty escalation (soft-capped by budget_cap_usd)
            has_risk_money = at_risk_amount is None or at_risk_amount > 0
            if risk_class in ("legal_judgment", "adversarial") and has_risk_money:
                basis_amt = at_risk_amount if at_risk_amount is not None else exposure_amount
                if mat_level == "critical" and "critical_floor" in mat_boost:
                    target = int(mat_boost["critical_floor"])
                    if target > tier and not over_budget:
                        tier = target
                        tag = " + asymmetric flip risk" if flip_risk else ""
                        reasons.append(f"critical at-risk ({basis_amt}){tag} + {risk_class} → tier {tier}")
                    elif target > tier and over_budget:
                        reasons.append(f"budget cap (${budget_cap:.2f}) held materiality boost")
                elif mat_level == "high" and int(mat_boost.get("high_with_ambiguity", 0)) > 0:
                    if not over_budget:
                        step = int(mat_boost["high_with_ambiguity"])
                        tier += step
                        tag = " + asymmetric flip risk" if flip_risk else ""
                        reasons.append(f"high at-risk ({basis_amt}){tag} + {risk_class} → up {step}")
                    else:
                        reasons.append(f"budget cap (${budget_cap:.2f}) held materiality boost")
                # 2b. Statutory deadline boundary proximity (1-day misread flips ALLOWED <-> DISALLOWED)
                if near_boundary and boundary_boost > 0 and tier < int(mat_boost.get("critical_floor", 2)):
                    if not over_budget:
                        tier += boundary_boost
                        reasons.append(f"near statutory deadline boundary ({basis_amt} at risk) → up {boundary_boost}")
                    else:
                        reasons.append(f"budget cap (${budget_cap:.2f}) held boundary boost")
            elif risk_class in ("legal_judgment", "adversarial") and at_risk_amount == 0:
                reasons.append("0 at-risk exposure → no materiality escalation")
        else:
            tier = int((calibration.get("bands") or {}).get("0", 0))
            reasons.append("entity unknown to the harness → band 0")

    # 3. Closed-loop verification escalation: refused tool calls ALWAYS escalate regardless of budget cap.
    refused = refusals_in(messages, tuple(cfg.get("refusal_prefixes") or ("Rejected", "Refused")))
    if refused:
        step = min(refused, int(cfg.get("max_escalation", 2)))
        tier += step
        reasons.append(f"{refused} refused tool result(s) in this thread → up {step}")

    tier = min(tier, len(ladder) - 1)

    # 4. Modality safety: vision requests MUST land on a vision-capable model if the ladder declares any.
    if requires_vision:
        vt = _vision_tier(ladder, tier)
        if vt is not None and vt != tier:
            tier = vt
            reasons.append(f"vision modality required → {ladder[tier]['name']}")

    # 5. Context window guardrail.
    est_tokens = len(json.dumps(messages)) / float(cfg.get("chars_per_token", 3.5))
    while tier < len(ladder) - 1 and est_tokens > 0.9 * float(ladder[tier].get("context", 128000)):
        tier += 1
        if requires_vision and any(m.get("vision") for m in ladder[tier:]):
            while tier < len(ladder) - 1 and not ladder[tier].get("vision"):
                tier += 1
        reasons.append(f"context ≈{int(est_tokens)} tokens → up one")

    chosen = ladder[tier]
    return Decision(
        tier=tier,
        model=chosen["name"],
        model_id=chosen["id"],
        thread=thread,
        entity=entity,
        difficulty=difficulty,
        band=bnd,
        refusals=refused,
        risk_class=risk_class,
        materiality=mat_level,
        exposure_amount=exposure_amount,
        at_risk_amount=at_risk_amount,
        tax_at_risk=tax_at_risk,
        near_boundary=near_boundary,
        flip_risk=flip_risk,
        requires_vision=requires_vision,
        provider=chosen.get("provider"),
        reasons=reasons,
    )
