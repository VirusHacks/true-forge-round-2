"""Build the evidence graph in SQLite from a case and the domain's identifier list.

A document is linked to an entity (and to a record, such as an invoice) when one of that entity's
identifiers appears in its text as a whole word. Deterministic: no model calls.
"""

import re
import sqlite3

from harness.ingest.reader import CaseData

SCHEMA = """
CREATE TABLE docs (doc_id TEXT PRIMARY KEY, kind TEXT, title TEXT, date TEXT);
CREATE TABLE links (doc_id TEXT, page INTEGER, entity TEXT, record TEXT, via TEXT, value TEXT);
CREATE INDEX links_entity ON links(entity);
CREATE INDEX links_record ON links(record);
"""


def _matches(row: dict, where: dict | None) -> bool:
    return all(row.get(k) == v for k, v in (where or {}).items())


class EvidenceGraph:
    def __init__(self, case: CaseData, domain: dict):
        self.case = case
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.executescript(SCHEMA)
        g = domain["graph"]
        index: list[tuple[re.Pattern, str, str | None, str]] = []   # (pattern, entity, record, via)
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
                index.append((pattern, entity, record, ident["column"]))
        for doc in case.documents.values():
            date = doc.headers.get("Date") if doc.kind == "email" else None
            self.db.execute("INSERT INTO docs VALUES (?,?,?,?)", (doc.doc_id, doc.kind, doc.title, date))
            for page_no, text in enumerate(doc.pages, 1):
                for pattern, entity, record, via in index:
                    if pattern.search(text):
                        self.db.execute("INSERT INTO links VALUES (?,?,?,?,?,?)",
                                        (doc.doc_id, page_no, entity, record, via, pattern.pattern))
        self.db.commit()

    def docs_for_entity(self, entity: str) -> list[str]:
        rows = self.db.execute("SELECT DISTINCT doc_id FROM links WHERE entity=? ORDER BY doc_id", (entity,))
        return [r[0] for r in rows]

    def records_mentioned(self, doc_id: str) -> set[str]:
        rows = self.db.execute("SELECT DISTINCT record FROM links WHERE doc_id=? AND record IS NOT NULL", (doc_id,))
        return {r[0] for r in rows}

    def unlinked_docs(self) -> list[str]:
        rows = self.db.execute("SELECT doc_id FROM docs WHERE doc_id NOT IN (SELECT doc_id FROM links)")
        return [r[0] for r in rows]

    def stats(self) -> dict:
        q = lambda sql: self.db.execute(sql).fetchone()[0]  # noqa: E731
        return {"documents": q("SELECT COUNT(*) FROM docs"),
                "links": q("SELECT COUNT(*) FROM links"),
                "linked_documents": q("SELECT COUNT(DISTINCT doc_id) FROM links")}
