"""Read a validated case folder into records that remember where they came from."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pypdf import PdfReader

from harness.ingest.normalize import read_table

PARALLEL_PDF_THRESHOLD = 16


@dataclass
class Document:
    doc_id: str                    # path relative to the case folder, e.g. "documents/PO_P-101.pdf"
    kind: str                      # "pdf" | "email"
    pages: list[str]               # PDF/scan pages; an email is one page (headers + body)
    headers: dict = field(default_factory=dict)
    ocr: dict | None = None        # Vision OCR provenance when transcribed via TrueForge (session_id, model, ...)

    @property
    def text(self) -> str:
        return "\n".join(self.pages)

    @property
    def title(self) -> str:
        if self.kind == "email":
            return self.headers.get("Subject", "")
        first = self.pages[0].strip().splitlines() if self.pages and self.pages[0].strip() else [""]
        return first[0]


@dataclass
class CaseData:
    root: Path
    config: dict
    tables: dict[str, list[dict]]          # each row carries "_row" = its key value
    documents: dict[str, Document]
    _indexes: dict[tuple[str, str], dict[str, list[dict]]] = field(default_factory=dict, repr=False, compare=False)

    def table(self, name: str) -> list[dict]:
        return self.tables.get(name, [])

    def index(self, table_name: str, column: str) -> dict[str, list[dict]]:
        """Lazily build and cache an O(1) column-value -> rows index for a table."""
        key = (table_name, column)
        idx = self._indexes.get(key)
        if idx is None:
            idx = {}
            for row in self.tables.get(table_name, []):
                idx.setdefault(row.get(column, ""), []).append(row)
            self._indexes[key] = idx
        return idx

    def first_by(self, table_name: str, column: str, value: str) -> dict | None:
        rows = self.index(table_name, column).get(value)
        return rows[0] if rows else None


def read_pdf(path: Path) -> tuple[list[str], str | None]:
    """Extract selectable text page-by-page from one PDF; returns (pages, error_type_or_None)."""
    try:
        pages = [p.extract_text() or "" for p in PdfReader(path).pages]
        return pages, None
    except Exception as e:  # noqa: BLE001 - a broken PDF is reported by the validator, not a crash
        return [""], e.__class__.__name__


def load_pdfs(
    paths: list[Path],
    max_workers: int | None = None,
) -> tuple[list[tuple[Path, list[str], str | None]], bool]:
    """Read PDFs in deterministic order, parallelising across threads when the folder is large."""
    if len(paths) < PARALLEL_PDF_THRESHOLD:
        return [(p, *read_pdf(p)) for p in paths], False
    workers = max_workers or min(8, max(2, os.cpu_count() or 4))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(read_pdf, paths))
    return [(p, pages, err) for p, (pages, err) in zip(paths, results, strict=True)], True


def read_email(path: Path, rel: str) -> Document:
    raw = path.read_text(errors="replace")
    head, _, _ = raw.partition("\n\n")
    headers = {k.strip(): v.strip() for k, v in (ln.split(":", 1) for ln in head.splitlines() if ":" in ln)}
    return Document(rel, "email", [raw], headers)


def load_case(case_dir: str | Path, domain: dict) -> CaseData:
    root = Path(case_dir)
    spec = domain["input"]
    config = yaml.safe_load((root / spec["config_file"]).read_text())
    tables = {}
    for name, t in spec["tables"].items():
        rows, _, _ = read_table(root / name, t)        # the same normalisation the validator checked
        for r in rows:
            r["_row"] = r.get(t["key"], "")
        tables[name] = rows
    docs: dict[str, Document] = {}
    from harness.ingest.ocr import IMAGE_MIMES, ocr_file

    doc_dir = root / "documents"
    pdf_paths = sorted(doc_dir.glob("*.pdf")) if doc_dir.is_dir() else []
    pdf_results, _ = load_pdfs(pdf_paths)
    for f, pages, err in pdf_results:
        rel = f"documents/{f.name}"
        ocr_meta = None
        if err is None and not "".join(pages).strip():
            ocr_res = ocr_file(f)
            if ocr_res:
                pages = ocr_res["pages"]
                ocr_meta = {k: v for k, v in ocr_res.items() if k != "pages"}
        docs[rel] = Document(rel, "pdf", pages, ocr=ocr_meta)
    if doc_dir.is_dir():
        for f in sorted(doc_dir.glob("*")):
            if f.suffix.lower() in IMAGE_MIMES:
                rel = f"documents/{f.name}"
                ocr_res = ocr_file(f)
                if ocr_res:
                    docs[rel] = Document(rel, "pdf", ocr_res["pages"],
                                         ocr={k: v for k, v in ocr_res.items() if k != "pages"})
                else:
                    docs[rel] = Document(rel, "pdf", [""])
    if (root / "correspondence").is_dir():
        for f in sorted((root / "correspondence").glob("*")):
            if f.suffix.lower() in (".txt", ".eml"):
                rel = f"correspondence/{f.name}"
                docs[rel] = read_email(f, rel)
    return CaseData(root, config, tables, docs)
