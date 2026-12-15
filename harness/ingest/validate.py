"""Validate and ingest a case folder against a domain's input spec in a single pass.

Every problem names the file, the row and what is wrong, so a judge's bad edit gets a clear message.
Reading CSVs, PDFs and emails once (instead of once for validation and once for loading) cuts I/O
and PDF parsing work in half on large cases.
"""

from __future__ import annotations

import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import yaml

from harness.fintools.dates import parse_date
from harness.ingest.normalize import read_table
from harness.ingest.reader import CaseData, Document, load_pdfs, read_email

_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class Problem:
    file: str
    row: str | None
    message: str
    fatal: bool = False          # True: the case cannot be read at all. False: only this row is affected.

    def __str__(self) -> str:
        where = f"{self.file}" + (f" row {self.row}" if self.row else "")
        return f"{where}: {self.message}"


def _matches(row: dict, where: dict | None) -> bool:
    return all(row.get(k) == v for k, v in (where or {}).items())


def _is_date(value: str | None) -> bool:
    """The same parser the reader uses: ISO, or numeric day first (31/03/2027), or 31 Mar 2027."""
    try:
        parse_date(value or "")
        return True
    except ValueError:
        return False


def ingest_case(
    case_dir: str | Path,
    domain: dict | str | Path,
) -> tuple[CaseData | None, list[Problem], dict[str, int]]:
    """Validate and load a case folder in one pass.

    Returns ``(case_data_or_None, problems, metrics)``. When any problem is ``fatal``, ``case_data``
    is ``None`` so callers never proceed on an unreadable case.
    """
    t0 = time.perf_counter()
    case = Path(case_dir)
    domain_dict = domain if isinstance(domain, dict) else yaml.safe_load(Path(domain).read_text())
    spec = domain_dict["input"]
    problems: list[Problem] = []

    def add(file: str, row: str | None, message: str) -> None:
        # A problem without a row, outside the document folders, means the case can't be read at all.
        fatal = row is None and not file.startswith(("documents/", "correspondence/"))
        problems.append(Problem(file, row, message, fatal))

    cfg: dict = {}
    cfg_path = case / spec["config_file"]
    if not cfg_path.exists():
        add(spec["config_file"], None, "missing")
    else:
        cfg = yaml.safe_load(cfg_path.read_text()) or {}
        for key in spec.get("config_required", []):
            if key not in cfg:
                add(spec["config_file"], None, f"missing field '{key}'")
        after_modes = spec.get("config_after_modes")             # None: the ordering applies in every mode
        ordering = spec.get("config_after", {}) if after_modes is None or cfg.get("mode") in after_modes else {}
        for later, earlier in ordering.items():   # e.g. as_of after tax_year.end
            a_val, b_val = cfg.get(later), cfg
            for part in earlier.split("."):
                b_val = b_val.get(part) if isinstance(b_val, dict) else None
            if a_val and b_val and str(a_val) <= str(b_val):
                add(spec["config_file"], None, f"'{later}' ({a_val}) must be after {earlier} ({b_val})")
        for key, allowed in spec.get("config_enums", {}).items():
            if key in cfg and cfg[key] not in allowed:
                add(spec["config_file"], None, f"'{key}' must be one of {allowed}, got {cfg[key]!r}")

    for d in spec.get("required_dirs", []):
        if not (case / d).is_dir():
            add(d + "/", None, "folder missing")

    tables: dict[str, list[dict]] = {}
    for name, t in spec["tables"].items():
        path = case / name
        if not path.exists():
            add(name, None, "missing")
            continue
        rows, header, notes = read_table(path, t)
        problems += [Problem(name, None, note, False) for note in notes]   # reported, never fatal
        missing = [c for c in t["columns"] if c not in header]
        if missing:
            add(name, None, f"missing columns {missing}")
            continue
        for row in rows:
            row["_row"] = row.get(t["key"], "")
        tables[name] = rows
        seen = set()
        for n, row in enumerate(rows, 2):
            rid = row.get(t["key"]) or str(n)
            if row[t["key"]] in seen:
                add(name, rid, f"duplicate {t['key']}")
            seen.add(row[t["key"]])
            for col in t.get("dates", []):
                if not _is_date(row[col]):
                    add(name, rid, f"'{col}' must be a date like 2027-03-31 or 31/03/2027, got {row[col]!r}")
            for col in t.get("positive_ints", []):
                if not (row[col] or "").isdigit() or int(row[col]) <= 0:
                    add(name, rid, f"'{col}' must be a whole number of rupees above 0, got {row[col]!r}")
            for col, allowed in t.get("enums", {}).items():
                if row[col] not in allowed:
                    add(name, rid, f"'{col}' must be one of {[a for a in allowed if a]}, got {row[col]!r}")
            for col in t.get("required", []):
                if not (row.get(col) or "").strip():
                    add(name, rid, f"'{col}' is empty")
        for u in t.get("unique", []):
            seen_values: dict[str, str] = {}
            for row in rows:
                if not all(row.get(k) == v for k, v in (u.get("where") or {}).items()):
                    continue
                value = row.get(u["column"]) or ""
                if value in seen_values:
                    other = seen_values[value]
                    add(name, row.get(t["key"]), f"duplicate {u['column']} {value!r} (also in row {other})")
                else:
                    seen_values[value] = row.get(t["key"])

    for ref in spec.get("references", []):
        src_file, src_col = ref["from"].rsplit(".", 1)
        dst_file, dst_col = ref["to"].rsplit(".", 1)
        if src_file not in tables or dst_file not in tables:
            continue
        targets = {r[dst_col] for r in tables[dst_file] if _matches(r, ref.get("to_where"))}
        key = spec["tables"][src_file]["key"]
        for row in tables[src_file]:
            if not _matches(row, ref.get("from_where")):
                continue
            value = row.get(src_col) or ""
            if not value and ref.get("allow_blank"):
                continue
            if value not in targets:
                msg = ref.get("message") or f"'{src_col}' {value!r} not found in {dst_file} ({dst_col})"
                add(src_file, row.get(key), msg)

    for name, limit in spec.get("limits", {}).items():
        path = case / name
        count = (len(tables.get(name, [])) if name.endswith(".csv")
                 else len(list(path.iterdir())) if path.is_dir() else 0)
        if count > limit:
            add(name, None, f"{count} items exceeds the limit of {limit}")

    from harness.ingest.ocr import IMAGE_MIMES, ocr_file

    docs_spec = spec.get("documents", {})
    allowed_doc_exts = [e.lower() for e in docs_spec.get("extensions", [".pdf"])]
    documents: dict[str, Document] = {}
    pdf_files: list[Path] = []
    image_files: list[Path] = []
    if (case / "documents").is_dir():
        for f in sorted((case / "documents").glob("*")):
            ext = f.suffix.lower()
            if ext not in allowed_doc_exts:
                add(f"documents/{f.name}", None, f"unsupported file type (expected {docs_spec['extensions']})")
            elif ext == ".pdf":
                pdf_files.append(f)
            elif ext in IMAGE_MIMES:
                image_files.append(f)

    ocr_docs = 0
    pdf_results, used_parallel = load_pdfs(pdf_files)
    for f, pages, err in pdf_results:
        rel = f"documents/{f.name}"
        ocr_meta = None
        if err is not None:
            if docs_spec.get("require_text"):
                add(rel, None, f"unreadable PDF ({err})")
        elif not "".join(pages).strip():
            ocr_res = ocr_file(f)
            if ocr_res:
                pages = ocr_res["pages"]
                ocr_meta = {k: v for k, v in ocr_res.items() if k != "pages"}
                ocr_docs += 1
                problems.append(Problem(
                    rel, None,
                    f"transcribed via TrueForge Vision OCR (session {ocr_meta.get('session_id')}, "
                    f"model {ocr_meta.get('model')})",
                    fatal=False,
                ))
            elif docs_spec.get("require_text"):
                add(rel, None, "no selectable text (scanned PDF could not be transcribed; held)")
        documents[rel] = Document(rel, "pdf", pages, ocr=ocr_meta)

    for f in image_files:
        rel = f"documents/{f.name}"
        ocr_res = ocr_file(f)
        if ocr_res:
            ocr_meta = {k: v for k, v in ocr_res.items() if k != "pages"}
            ocr_docs += 1
            documents[rel] = Document(rel, "pdf", ocr_res["pages"], ocr=ocr_meta)
            problems.append(Problem(
                rel, None,
                f"image transcribed via TrueForge Vision OCR (session {ocr_meta.get('session_id')}, "
                f"model {ocr_meta.get('model')})",
                fatal=False,
            ))
        else:
            documents[rel] = Document(rel, "pdf", [""])
            if docs_spec.get("require_text"):
                add(rel, None, "image could not be transcribed via Vision OCR; held")

    mail_spec = spec.get("correspondence", {})
    email_count = 0
    if (case / "correspondence").is_dir():
        for f in sorted((case / "correspondence").glob("*")):
            if f.suffix.lower() not in mail_spec.get("extensions", [f.suffix]):
                add(f"correspondence/{f.name}", None, f"unsupported file type (expected {mail_spec['extensions']})")
                continue
            rel = f"correspondence/{f.name}"
            doc = read_email(f, rel)
            documents[rel] = doc
            email_count += 1
            for h in mail_spec.get("headers", []):
                if h not in doc.headers:
                    add(rel, None, f"missing header '{h}:'")
            if "Date" in doc.headers and not _is_date(doc.headers["Date"]):
                add(rel, None, f"Date must look like 2027-03-05, got {doc.headers['Date'].strip()!r}")

    metrics = {
        "tables": len(tables),
        "rows": sum(len(r) for r in tables.values()),
        "pdfs": len(pdf_files),
        "images": len(image_files),
        "ocr_docs": ocr_docs,
        "emails": email_count,
        "parallel_pdfs": int(used_parallel),
        "ingest_ms": round((time.perf_counter() - t0) * 1000),
    }
    if any(p.fatal for p in problems):
        return None, problems, metrics
    return CaseData(case, cfg, tables, documents), problems, metrics


def validate_case(case_dir: str | Path, domain_yaml: str | Path) -> list[Problem]:
    """Validate a case folder against a domain YAML spec and return all problems."""
    _, problems, _ = ingest_case(case_dir, domain_yaml)
    return problems


def main() -> None:
    case_dir, domain = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "domains/msme_43bh/domain.yaml"
    problems = validate_case(case_dir, domain)
    for p in problems:
        print(p)
    print("OK" if not problems else f"{len(problems)} problem(s)")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
