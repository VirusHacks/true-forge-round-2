"""Verify all local relative Markdown links in top-level docs resolve on disk."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def _check_file(doc_path: Path) -> list[str]:
    text = doc_path.read_text(encoding="utf-8")
    missing: list[str] = []
    for raw_target in LINK_RE.findall(text):
        target = raw_target.strip()
        if not target or target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        rel = target.split("#", 1)[0]
        if not rel:
            continue
        resolved = (doc_path.parent / rel).resolve()
        if not resolved.exists():
            missing.append(f"{doc_path.relative_to(ROOT)} -> {target}")
    return missing


def test_top_level_doc_links_exist() -> None:
    missing: list[str] = []
    targets = [ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "CONTRIBUTING.md", *sorted((ROOT / "docs").glob("*.md"))]
    for doc in targets:
        assert doc.exists(), f"Missing {doc}"
        missing.extend(_check_file(doc))
    assert not missing, f"Broken local doc links: {missing}"


def test_consolidated_core_docs_exist() -> None:
    required = [
        "AGENTS.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "docs/PROBLEM.md",
        "docs/PRODUCT.md",
        "docs/ARCHITECTURE.md",
        "docs/ROUTING.md",
        "docs/RUBRIC.md",
        "docs/CONTEXT_ENGINEERING.md",
        "docs/HARDNESS.md",
        "docs/FAILURE_MODES.md",
        "docs/EVALUATION.md",
        "docs/RUNS.md",
        "docs/JUDGES.md",
        "docs/DEMO.md",
    ]
    missing = [p for p in required if not (ROOT / p).exists()]
    assert not missing, f"Missing required docs: {missing}"
