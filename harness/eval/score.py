"""Generic scorer: compare per-entity results and totals exactly, and check every citation.

Domain-agnostic. A domain supplies the expected answers (from its oracle), which fields to compare,
and which totals must match.
"""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Score:
    total_entities: int = 0
    correct_entities: int = 0
    totals_correct: bool = True
    cited_entities: int = 0
    mismatches: list[str] = field(default_factory=list)
    citation_problems: list[str] = field(default_factory=list)
    unsafe: list[str] = field(default_factory=list)       # a definite answer that is wrong, or a missed hold
    safe_holds: list[str] = field(default_factory=list)   # held where the rules could decide: "safely flagged"
    categories: dict = field(default_factory=dict)        # {category: [correct, total]} when the case plants them

    @property
    def safe(self) -> bool:
        """No silent wrong answer: every mismatch is a hold. Totals may then differ by the held amounts."""
        return not self.unsafe and len(self.safe_holds) == len(self.mismatches)

    @property
    def accuracy(self) -> float:
        return self.correct_entities / self.total_entities if self.total_entities else 1.0

    @property
    def citation_coverage(self) -> float:
        return self.cited_entities / self.total_entities if self.total_entities else 1.0

    @property
    def passed(self) -> bool:
        return self.accuracy == 1.0 and self.totals_correct and self.citation_coverage == 1.0

    def summary(self) -> str:
        lines = [
            f"{'PASS' if self.passed else 'FAIL'}: {self.correct_entities}/{self.total_entities} correct "
            f"({self.accuracy:.1%}), totals {'exact' if self.totals_correct else 'WRONG'}, "
            f"citations {self.cited_entities}/{self.total_entities} ({self.citation_coverage:.1%})"
        ]
        lines += [f"  - {m}" for m in self.mismatches[:25]]
        lines += [f"  - citation: {c}" for c in self.citation_problems[:25]]
        hidden = len(self.mismatches) + len(self.citation_problems) - 50
        if hidden > 0:
            lines.append(f"  … and {hidden} more")
        return "\n".join(lines)


def _located(c: dict) -> bool:
    return c.get("page") is not None or bool(c.get("row")) or bool(c.get("quote"))


def score(expected: dict[str, dict], got: dict[str, dict], fields: list[str],
          expected_totals: dict, got_totals: dict, case_dir: str | Path | None = None) -> Score:
    """Compare ``got`` with ``expected`` entity by entity on ``fields``; totals must match exactly.

    Each entity in ``got`` should carry ``citations``: a list of {doc_id, page?, row?, quote?}. A citation
    counts when its doc_id exists in ``case_dir`` (if given) and it points somewhere specific.
    """
    s = Score(total_entities=len(expected))
    for key, want in sorted(expected.items()):
        have = got.get(key)
        if have is None:
            s.mismatches.append(f"{key}: missing from the result")
            continue
        diffs = [f"{f} expected {want.get(f)!r}, got {have.get(f)!r}" for f in fields if want.get(f) != have.get(f)]
        if diffs:
            s.mismatches.append(f"{key}: " + "; ".join(diffs))
        else:
            s.correct_entities += 1
        cites = have.get("citations") or []
        bad = [c for c in cites if not _located(c)
               or (case_dir is not None and not (Path(case_dir) / str(c.get("doc_id", ""))).exists())]
        if cites and not bad:
            s.cited_entities += 1
        else:
            s.citation_problems.append(f"{key}: " + ("no citations" if not cites else f"{len(bad)} invalid"))
    for extra in sorted(set(got) - set(expected)):
        s.mismatches.append(f"{extra}: not expected in the result")
    for name, want in expected_totals.items():
        if got_totals.get(name) != want:
            s.totals_correct = False
            s.mismatches.append(f"total {name} expected {want}, got {got_totals.get(name)}")
    return s
