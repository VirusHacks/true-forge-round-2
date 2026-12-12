"""Read a validated case folder into records that remember where they came from."""

from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pypdf import PdfReader

from harness.ingest.normalize import read_table


@dataclass
class Document:
    doc_id: str                    # path relative to the case folder, e.g. "documents/PO_P-101.pdf"
    kind: str                      # "pdf" | "email"
    pages: list[str]               # PDF pages; an email is one page (headers + body)
    headers: dict = field(default_factory=dict)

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

    def table(self, name: str) -> list[dict]:
        return self.tables.get(name, [])


def _email(path: Path, rel: str) -> Document:
    raw = path.read_text(errors="replace")
    head, _, body = raw.partition("\n\n")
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
    for f in sorted((root / "documents").glob("*.pdf")):
        rel = f"documents/{f.name}"
        try:
            pages = [p.extract_text() or "" for p in PdfReader(f).pages]
        except Exception:  # noqa: BLE001 - a broken PDF is reported by the validator, not a crash
            pages = [""]
        docs[rel] = Document(rel, "pdf", pages)
    for f in sorted((root / "correspondence").glob("*")):
        if f.suffix.lower() in (".txt", ".eml"):
            rel = f"correspondence/{f.name}"
            docs[rel] = _email(f, rel)
    return CaseData(root, config, tables, docs)
