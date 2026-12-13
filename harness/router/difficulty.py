"""How hard an entity is for the model, from the first pass's flags. Weights come from the domain's `routing:` config
(no domain names here). Flags are combined as a noisy-or: score = 1 - prod(1 - w), so each extra flag adds less."""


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
