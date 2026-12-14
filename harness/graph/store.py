"""Build the evidence graph in SQLite from a case and the domain's identifier list.

A document is linked to an entity (and to a record, such as an invoice) when one of that entity's
identifiers appears in its text as a whole word. Deterministic: no model calls.

To scale cleanly to thousands of documents and identifiers without O(Pages * Identifiers) regex
scans, every identifier is bucketed by its rarest alphanumeric 3-gram (or 2-gram for 2-char IDs).
Because stripping non-alphanumeric characters preserves match substrings for both exact and loose
patterns, the prefilter is mathematically lossless: every candidate that passes is verified with
the exact boundary regex.
"""

from __future__ import annotations

import re
import sqlite3
import time
from collections import Counter

from harness.ingest.reader import CaseData

SCHEMA = """
CREATE TABLE docs (doc_id TEXT PRIMARY KEY, kind TEXT, title TEXT, date TEXT);
CREATE TABLE links (doc_id TEXT, page INTEGER, entity TEXT, record TEXT, via TEXT, value TEXT);
CREATE INDEX links_entity ON links(entity);
CREATE INDEX links_record ON links(record);
CREATE INDEX links_doc ON links(doc_id);
"""

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def _compact(text: str) -> str:
    return _NON_ALNUM.sub("", text.lower())


def _matches(row: dict, where: dict | None) -> bool:
    return all(row.get(k) == v for k, v in (where or {}).items())


class EvidenceGraph:
    def __init__(self, case: CaseData, domain: dict):
        t0 = time.perf_counter()
        self.case = case
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.executescript(SCHEMA)
        self._shared_cache: dict[str | None, dict[str, list[str]]] = {}

        g = domain["graph"]
        # Each entry: (pattern, compact_val, entity, record, via)
        entries: list[tuple[re.Pattern, str, str, str | None, str]] = []
        for ident in g["identifiers"]:
            for row in case.table(ident["table"]):
                if not _matches(row, ident.get("where")):
                    continue
                value = (row.get(ident["column"]) or "").strip()
                if len(value) < ident.get("min_length", 2):
                    continue
                entity = row[ident.get("entity_column", g["entity_key"])]
                record = row[ident["record_column"]] if ident.get("record_column") else None
                flags = re.IGNORECASE if ident.get("ignore_case") or ident.get("loose") else 0
                if ident.get("loose"):    # "AWI18/001" also matches "AWI18-001" and "AWI18 001"
                    body = r"[\s/\-_.]*".join(re.escape(p) for p in re.findall(r"[A-Za-z0-9]+", value))
                else:
                    body = re.escape(value)
                pattern = re.compile(rf"(?<![\w/-]){body}(?![\w/-])", flags)
                entries.append((pattern, _compact(value), entity, record, ident["column"]))

        # Build rarest-trigram / bigram inverted index over compact identifier forms.
        trigram_freq: Counter[str] = Counter()
        for _, cv, _, _, _ in entries:
            if len(cv) >= 3:
                for i in range(len(cv) - 2):
                    trigram_freq[cv[i:i + 3]] += 1

        trigram_idx: dict[str, list[int]] = {}
        bigram_idx: dict[str, list[int]] = {}
        always_check: list[int] = []
        for idx, (_, cv, _, _, _) in enumerate(entries):
            if len(cv) >= 3:
                rarest = min((cv[i:i + 3] for i in range(len(cv) - 2)), key=trigram_freq.__getitem__)
                trigram_idx.setdefault(rarest, []).append(idx)
            elif len(cv) == 2:
                bigram_idx.setdefault(cv, []).append(idx)
            else:
                always_check.append(idx)

        doc_rows: list[tuple[str, str, str, str | None]] = []
        link_rows: list[tuple[str, int, str, str | None, str, str]] = []
        pages_scanned = 0
        regex_checks = 0

        for doc in case.documents.values():
            date = doc.headers.get("Date") if doc.kind == "email" else None
            doc_rows.append((doc.doc_id, doc.kind, doc.title, date))
            for page_no, text in enumerate(doc.pages, 1):
                pages_scanned += 1
                cp = _compact(text)
                if not cp and not always_check:
                    continue
                candidates: set[int] = set(always_check)
                if bigram_idx and len(cp) >= 2:
                    for bg in {cp[i:i + 2] for i in range(len(cp) - 1)}:
                        if hit := bigram_idx.get(bg):
                            candidates.update(hit)
                if trigram_idx and len(cp) >= 3:
                    for tg in {cp[i:i + 3] for i in range(len(cp) - 2)}:
                        if hit := trigram_idx.get(tg):
                            candidates.update(hit)
                for idx in sorted(candidates):
                    pattern, cv, entity, record, via = entries[idx]
                    if cv and cv not in cp:
                        continue
                    regex_checks += 1
                    if pattern.search(text):
                        link_rows.append((doc.doc_id, page_no, entity, record, via, pattern.pattern))

        self.db.executemany("INSERT INTO docs VALUES (?,?,?,?)", doc_rows)
        self.db.executemany("INSERT INTO links VALUES (?,?,?,?,?,?)", link_rows)
        self.db.commit()
        self.build_ms = round((time.perf_counter() - t0) * 1000)
        self.total_pairs = pages_scanned * len(entries)
        self.regex_checks = regex_checks

    def docs_for_entity(self, entity: str) -> list[str]:
        rows = self.db.execute("SELECT DISTINCT doc_id FROM links WHERE entity=? ORDER BY doc_id", (entity,))
        return [r[0] for r in rows]

    def records_mentioned(self, doc_id: str) -> set[str]:
        rows = self.db.execute("SELECT DISTINCT record FROM links WHERE doc_id=? AND record IS NOT NULL", (doc_id,))
        return {r[0] for r in rows}

    def entities_for_doc(self, doc_id: str) -> list[str]:
        rows = self.db.execute("SELECT DISTINCT entity FROM links WHERE doc_id=? ORDER BY entity", (doc_id,))
        return [r[0] for r in rows]

    def shared_docs(self, kind: str | None = "pdf") -> dict[str, list[str]]:
        """Documents linked to more than one entity (useful to warn against cross-entity bleed)."""
        if kind in self._shared_cache:
            return self._shared_cache[kind]
        sql = ("SELECT l.doc_id, l.entity FROM links l JOIN docs d ON d.doc_id = l.doc_id "
               + ("WHERE d.kind = ? " if kind else "")
               + "GROUP BY l.doc_id, l.entity ORDER BY l.doc_id, l.entity")
        rows = self.db.execute(sql, (kind,) if kind else ())
        by_doc: dict[str, list[str]] = {}
        for doc_id, ent in rows:
            by_doc.setdefault(doc_id, []).append(ent)
        shared = {d: ents for d, ents in by_doc.items() if len(ents) > 1}
        self._shared_cache[kind] = shared
        return shared

    def link_reasons(self, entity: str, doc_id: str) -> list[dict]:
        rows = self.db.execute(
            "SELECT DISTINCT via, page FROM links WHERE entity=? AND doc_id=? ORDER BY page, via",
            (entity, doc_id),
        )
        return [{"via": r[0], "page": r[1]} for r in rows]

    def unlinked_docs(self) -> list[str]:
        rows = self.db.execute("SELECT doc_id FROM docs WHERE doc_id NOT IN (SELECT doc_id FROM links)")
        return [r[0] for r in rows]

    def stats(self) -> dict:
        q = lambda sql: self.db.execute(sql).fetchone()[0]  # noqa: E731
        return {"documents": q("SELECT COUNT(*) FROM docs"),
                "links": q("SELECT COUNT(*) FROM links"),
                "linked_documents": q("SELECT COUNT(DISTINCT doc_id) FROM links"),
                "unlinked_documents": len(self.unlinked_docs()),
                "shared_documents": len(self.shared_docs()),
                "build_ms": self.build_ms,
                "prefilter_skips": max(self.total_pairs - self.regex_checks, 0)}
