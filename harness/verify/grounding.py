"""Check that a citation points at something real: a table row that exists, or a quote that appears
on the cited page. A fact whose citation fails is rejected."""

import hashlib
import json
import re

from harness.ingest.reader import CaseData


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def check_citation(case: CaseData, cite: dict) -> str | None:
    """Return None when grounded, otherwise a short reason."""
    doc_id = cite.get("doc_id") or ""
    if doc_id in case.tables:
        row = cite.get("row")
        if row is None:
            example = next((r["_row"] for r in case.tables[doc_id]), "...")
            return f'{doc_id}: a table citation needs a row, e.g. {{"doc_id": "{doc_id}", "row": "{example}"}}'
        return None if any(r["_row"] == row for r in case.tables[doc_id]) else f"{doc_id}: no row {row!r}"
    doc = case.documents.get(doc_id)
    if doc is None:
        return f"{doc_id!r} is not a file in this case"
    quote = cite.get("quote")
    if not quote:
        return f"{doc_id}: quote the exact text you relied on"
    pages = doc.pages
    page = cite.get("page")
    if page is not None and not 1 <= int(page) <= len(pages):
        return f"{doc_id}: page {page} does not exist; pages are numbered 1 to {len(pages)} (an email is page 1)"
    haystacks = [pages[int(page) - 1]] if page else pages
    if quote.startswith("(") and quote.endswith(")"):        # a label such as "(quarantined: …)"
        return None
    return None if any(_norm(quote) in _norm(h) for h in haystacks) else \
        f"{doc_id}: quote not found on the cited page: {quote[:80]!r}"


def findings_hash(payload: dict) -> str:
    """A stable hash of the verified findings; actions must present it."""
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:16]
