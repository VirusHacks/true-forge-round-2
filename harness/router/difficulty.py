"""Financial difficulty and audit-materiality scoring for an entity, driven by domain.yaml `routing:` config.

Domain-agnostic: combines three independent signals without hard-coding any domain names:
1. Flag difficulty (noisy-or over first-pass flag weights: 1 - prod(1 - w)).
2. Financial risk class (`ocr_vision` > `adversarial` > `legal_judgment` > `routine`).
3. Audit materiality (SA 320): monetary exposure and share of total case value.
"""

from __future__ import annotations

RISK_PRIORITY = ("ocr_vision", "adversarial", "legal_judgment", "routine")


def flag_code(flag: str) -> str:
    return flag.split(":", 1)[0].strip()


def score(flags: list[str], cfg: dict) -> tuple[float, list[str]]:
    weights = cfg.get("flag_weights") or {}
    default = float(cfg.get("default_flag_weight", 0.3))
    codes = sorted({flag_code(f) for f in flags})
    remaining = 1.0
    for c in codes:
        remaining *= 1.0 - float(weights.get(c, default))
    return round(1.0 - remaining, 3), codes


def band(value: float, cfg: dict) -> int:
    """0 for the easiest band; thresholds from config, e.g. [0.34, 0.67] gives bands 0, 1, 2."""
    return sum(value >= t for t in (cfg.get("bands") or [0.34, 0.67]))


def risk_class(codes: list[str], cfg: dict) -> str:
    """Classify flag codes into the highest-priority financial risk class declared in domain.yaml."""
    classes = cfg.get("risk_classes") or {}
    code_set = set(codes)
    for name in RISK_PRIORITY:
        if code_set & set(classes.get(name) or ()):
            return name
    return "routine"


def materiality(exposure: dict | None, cfg: dict) -> dict:
    """Score financial materiality (SA 320) from actual at-risk exposure (not gross paid volume)."""
    exp = exposure or {}
    amount = int(exp.get("amount") or 0)
    has_at_risk = exp.get("at_risk_amount") is not None
    at_risk = int(exp["at_risk_amount"]) if has_at_risk else amount
    tax_at_risk = int(exp["tax_at_risk"]) if exp.get("tax_at_risk") is not None else None
    share = float(exp.get("at_risk_share") if exp.get("at_risk_share") is not None else (exp.get("share") or 0.0))
    mcfg = cfg.get("materiality") or {}
    high_amt = int(mcfg.get("high_amount", 1_000_000))
    crit_amt = int(mcfg.get("critical_amount", 2_500_000))
    high_share = float(mcfg.get("high_share", 0.25))
    crit_share = float(mcfg.get("critical_share", 0.50))
    # When the domain separates at-risk exposure from already-settled volume, score materiality strictly on at-risk!
    basis = at_risk if has_at_risk else amount
    if basis <= 0:
        level = "standard"
    elif basis >= crit_amt or (share >= crit_share and basis >= high_amt // 2):
        level = "critical"
    elif basis >= high_amt or (share >= high_share and basis >= high_amt // 4):
        level = "high"
    else:
        level = "standard"
    amt_ratio = min(basis / max(crit_amt, 1), 1.0) if basis > 0 else 0.0
    share_ratio = min(share / max(crit_share, 0.01), 1.0) if basis > 0 else 0.0
    m_score = round(min(max(amt_ratio, share_ratio), 1.0), 3)
    return {
        "level": level,
        "score": m_score,
        "amount": amount,
        "at_risk_amount": at_risk,
        "tax_at_risk": tax_at_risk,
        "share": round(share, 4),
        "near_boundary": bool(exp.get("near_boundary", False)),
        "currency": exp.get("currency", ""),
    }


def entity_profile(flags: list[str], cfg: dict, exposure: dict | None = None) -> dict:
    """Full routing signal bundle for one entity."""
    val, codes = score(flags, cfg)
    rclass = risk_class(codes, cfg)
    mat = materiality(exposure, cfg)
    vision_codes = set((cfg.get("risk_classes") or {}).get("ocr_vision") or ())
    flip_codes = set(cfg.get("flip_risk_flags") or ())
    return {
        "score": val,
        "band": band(val, cfg),
        "reasons": codes,
        "risk_class": rclass,
        "requires_vision": bool(set(codes) & vision_codes),
        "near_boundary": bool(mat.get("near_boundary")),
        "flip_risk": bool(set(codes) & flip_codes) and mat["at_risk_amount"] > 0,
        "materiality": mat,
    }
