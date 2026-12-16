"""A client workspace on disk: settings, the living case, the originals as received, and what each ingest added.

    <workspaces>/<client-id>/
      workspace.yaml      the client's settings (who may send documents, who gets alerts, Tally)
      live/               the living case, in the same format as any case folder (case.yaml, CSVs, documents/,
                          correspondence/): the harness reads it exactly as it reads a judge's case
      inbox/<ingest>/     every original exactly as it arrived (an email, a Tally response, an uploaded file)
      ingests.jsonl       one line per ingest: where it came from, what it added, what needs attention
      provenance.json     which ingest added each document and each table row
      status.json         the latest daily check; alerts.jsonl the alerts already sent (never sent twice)
      outbox/             every email sent (or, with no mail server configured, written here instead)
      reviews/<stamp>/case  a frozen copy of the live case for a year-end review

Every write takes the workspace's file lock, so the web app, the mail poller and the daily check never interleave.
"""

from __future__ import annotations

import contextlib
import csv
import fcntl
import hashlib
import importlib
import io
import json
import os
import re
import shutil
import tempfile
import threading
import uuid
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from harness.ingest.normalize import read_table

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DOMAIN = ROOT / "domains" / "msme_43bh" / "domain.yaml"
IST = ZoneInfo("Asia/Kolkata")
ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SENDER_RULE = re.compile(r"^(?:[^@\s]+@[^@\s]+\.[^@\s]+|@[^@\s]+\.[^@\s]+)$")   # an address, or @domain
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def workspaces_root() -> Path:
    return Path(os.environ.get("HARNESS_WORKSPACES_DIR", ROOT / "cases" / "workspaces"))


def now() -> datetime:
    return datetime.now(IST)


def today() -> date:
    return now().date()


def stamp() -> str:
    return now().isoformat(timespec="seconds")


def tax_year_of(d: date) -> tuple[date, date]:
    """The Indian tax year (1 April to 31 March) that contains ``d``."""
    start = date(d.year if d.month >= 4 else d.year - 1, 4, 1)
    return start, date(start.year + 1, 3, 31)


def slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower())
    s = re.sub(r"-(pvt|private|ltd|limited|llp)\b", "", s).strip("-")
    return (s[:32].strip("-") or "client")


def safe_name(name: str, limit: int = 48) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).stem).strip("._-")
    return stem[:limit] or "file"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def intake_address(client_id: str) -> str | None:
    """The address a client forwards documents to: the intake mailbox with the client id as a plus tag
    (INTAKE_ADDRESS=closedesk@example.com gives closedesk+acme@example.com)."""
    base = os.environ.get("INTAKE_ADDRESS", "").strip()
    if not EMAIL.match(base):
        return None
    local, domain = base.split("@", 1)
    return f"{local}+{client_id}@{domain}"


DEFAULTS: dict = {
    "tax_rate": "0.25168",           # 22% + 10% surcharge + 4% cess (s.115BAA); the client can change it
    "bank_rate": "0.0625",
    "intake": {"allowed_senders": []},
    "alerts": {"recipients": [], "lead_days": 7, "send_hour": 9, "weekly_day": "mon", "paused": False,
               "webhook_url": ""},
    "tally": {"enabled": False, "url": "http://127.0.0.1:9000", "company": "", "every_hours": 6,
              "receipt_date_from": "voucher_date", "unmarked_suppliers": "unknown"},
}


def _merge(base: dict, extra: dict) -> dict:
    out = dict(base)
    for k, v in (extra or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def check_settings(s: dict) -> list[str]:
    """Problems with a settings dict, in plain words; empty when it is valid."""
    errors = []
    if not str(s.get("name", "")).strip():
        errors.append("the client needs a name")
    gstin = str(s.get("gstin") or "")
    if gstin and not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]", gstin):
        errors.append(f"GSTIN {gstin!r} is not 15 characters in the GSTIN format")
    for rule in s["intake"].get("allowed_senders") or []:
        if not SENDER_RULE.match(str(rule)):
            errors.append(f"allowed sender {rule!r} must be an address or @domain")
    for r in s["alerts"].get("recipients") or []:
        if not EMAIL.match(str(r)):
            errors.append(f"alert recipient {r!r} is not an email address")
    a = s["alerts"]
    if not (isinstance(a.get("lead_days"), int) and 1 <= a["lead_days"] <= 45):
        errors.append("alert lead time must be 1 to 45 days")
    if not (isinstance(a.get("send_hour"), int) and 0 <= a["send_hour"] <= 23):
        errors.append("the alert hour must be 0 to 23")
    if a.get("weekly_day") not in WEEKDAYS:
        errors.append(f"the weekly summary day must be one of {WEEKDAYS}")
    if a.get("webhook_url"):
        from harness.workspace.mailer import validate_webhook_url
        try:
            validate_webhook_url(str(a["webhook_url"]))
        except ValueError as e:
            errors.append(str(e))
    t = s["tally"]
    if t.get("enabled"):
        if not re.match(r"^https?://[^\s/?#]+(:\d+)?(/[^\s?#]*)?$", str(t.get("url", ""))):
            errors.append("the Tally address must look like http://host:9000 or https://tunnel-host")
        else:
            from harness.workspace.tally import TallyError, validate_tally_url
            try:
                validate_tally_url(str(t.get("url", "")))
            except TallyError as e:
                errors.append(str(e))
    if not (isinstance(t.get("every_hours"), int) and 1 <= t["every_hours"] <= 168):
        errors.append("Tally sync interval must be 1 to 168 hours")
    if t.get("receipt_date_from") not in ("voucher_date", "none"):
        errors.append("receipt dates from Tally must be 'voucher_date' or 'none'")
    if t.get("unmarked_suppliers") not in ("unknown", "not_msme"):
        errors.append("suppliers with no MSME details in Tally must be 'unknown' or 'not_msme'")
    try:
        if not 0 <= float(s.get("tax_rate", "")) < 1:
            raise ValueError
    except ValueError:
        errors.append("the tax rate must be a fraction such as 0.25168")
    return errors


class Workspace:
    def __init__(self, root: Path, domain_path: Path = DEFAULT_DOMAIN):
        self.root = root
        self.id = root.name
        self.domain_path = domain_path
        self._domain: dict | None = None
        self._local = threading.local()          # lock re-entrancy is per thread

    # ---- paths and settings ----------------------------------------------------------------------------------
    @property
    def live(self) -> Path:
        return self.root / "live"

    @property
    def domain(self) -> dict:
        if self._domain is None:
            self._domain = yaml.safe_load(self.domain_path.read_text())
        return self._domain

    @property
    def module(self):  # noqa: ANN201 - the domain's workspace module (domain.yaml `workspace:`), or None
        name = self.domain.get("workspace")
        return importlib.import_module(name) if name else None

    @property
    def settings(self) -> dict:
        raw = yaml.safe_load((self.root / "workspace.yaml").read_text()) or {}
        return _merge(DEFAULTS, raw)

    def save_settings(self, changes: dict) -> dict:
        """Apply ``changes`` (only known keys) and save; raises ValueError naming every problem."""
        with self.lock():
            s = self.settings
            for key in ("name", "gstin", "tax_rate", "bank_rate"):
                if key in changes:
                    s[key] = str(changes[key]).strip()
            for section in ("intake", "alerts", "tally"):
                for k, v in (changes.get(section) or {}).items():
                    if k in DEFAULTS[section]:
                        s[section][k] = v
            errors = check_settings(s)
            if errors:
                raise ValueError("; ".join(errors))
            self._write_yaml(self.root / "workspace.yaml", s)
            self.write_case_config()
            return s

    def update_state(self, section: str, **values) -> None:  # noqa: ANN003 - bookkeeping fields such as last_sync
        with self.lock():
            raw = yaml.safe_load((self.root / "workspace.yaml").read_text()) or {}
            raw.setdefault(section, {}).update(values)
            self._write_yaml(self.root / "workspace.yaml", raw)

    @staticmethod
    def _write_yaml(path: Path, data: dict) -> None:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
        os.replace(tmp, path)

    @contextlib.contextmanager
    def lock(self) -> Iterator[None]:
        """An exclusive lock across processes. Re-entrant within one thread of one process."""
        held = getattr(self._local, "held", 0)
        if held:
            self._local.held = held + 1
            try:
                yield
            finally:
                self._local.held -= 1
            return
        with (self.root / ".lock").open("a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self._local.held = 1
            try:
                yield
            finally:
                self._local.held = 0
                fcntl.flock(f, fcntl.LOCK_UN)

    # ---- the living case -------------------------------------------------------------------------------------
    def write_case_config(self, as_of: date | None = None) -> None:
        """case.yaml for the living case: this tax year, checked as of today (or ``as_of``)."""
        s = self.settings
        as_of = as_of or today()
        start, end = tax_year_of(as_of)
        cfg = {"case_id": f"{self.id}-live", "company": {"name": s["name"], "gstin": s.get("gstin") or ""},
               "tax_year": {"start": start.isoformat(), "end": end.isoformat()}, "mode": "year_round",
               "as_of": as_of.isoformat(), "tax_rate": str(s["tax_rate"]), "bank_rate": str(s["bank_rate"])}
        self.live.mkdir(parents=True, exist_ok=True)
        self._write_yaml(self.live / self.domain["input"]["config_file"], cfg)

    def ensure_case(self) -> None:
        spec = self.domain["input"]
        for d in spec.get("required_dirs", []):
            (self.live / d).mkdir(parents=True, exist_ok=True)
        for name, t in spec["tables"].items():
            path = self.live / name
            if not path.exists():
                with path.open("w", newline="") as f:
                    csv.writer(f).writerow(t["columns"])
        if not (self.live / spec["config_file"]).exists():
            self.write_case_config()

    def table(self, name: str) -> list[dict]:
        t = self.domain["input"]["tables"][name]
        path = self.live / name
        return read_table(path, t)[0] if path.exists() else []

    def _write_table(self, name: str, rows: list[dict]) -> None:
        cols = self.domain["input"]["tables"][name]["columns"]
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(cols)
        for r in rows:
            w.writerow([r.get(c, "") for c in cols])
        tmp = self.live / f".{name}.tmp"
        tmp.write_text(buf.getvalue())
        os.replace(tmp, self.live / name)

    def merge_rows(self, name: str, rows: list[dict], ingest_id: str) -> dict:
        """Upsert ``rows`` (already in the table's column names) by the table's key. Returns what changed."""
        t = self.domain["input"]["tables"][name]
        key, cols = t["key"], t["columns"]
        out = {"added": 0, "updated": 0, "unchanged": 0, "skipped": []}
        with self.lock():
            existing = self.table(name)
            mod = self.module
            if mod is not None and hasattr(mod, "supersede"):
                kept = mod.supersede(name, existing, rows)
                out["replaced"] = len(existing) - len(kept)
                existing = kept
            index = {r.get(key, ""): i for i, r in enumerate(existing)}
            prov = self.provenance()
            pinned = (self.overrides().get(name) or {})
            for r in rows:
                clean = {c: str(r.get(c, "") or "").strip() for c in cols}
                for col, value in (pinned.get(clean.get(key, "")) or {}).items():
                    if col in clean:
                        clean[col] = value          # a decision made in the app outlives the next sync
                k = clean.get(key, "")
                if not k:
                    out["skipped"].append(f"{name}: a row without {key}")
                    continue
                if k in index:
                    old = {c: existing[index[k]].get(c, "") for c in cols}
                    if old == clean:
                        out["unchanged"] += 1
                        continue
                    existing[index[k]] = clean
                    out["updated"] += 1
                else:
                    index[k] = len(existing)
                    existing.append(clean)
                    out["added"] += 1
                prov.setdefault("rows", {}).setdefault(name, {})[k] = ingest_id
            if out["added"] or out["updated"] or out.get("replaced"):
                self._write_table(name, existing)
                self._save_provenance(prov)
        return out

    def overrides(self) -> dict:
        """Values a person set in the app: {table: {key: {column: value}}}. Applied to every later merge."""
        p = self.root / "overrides.json"
        return json.loads(p.read_text()) if p.exists() else {}

    def set_override(self, name: str, key: str, column: str, value: str, why: str, subject: str | None = None) -> dict:
        """Pin one cell (e.g. a supplier's msme_flag) and apply it now; recorded as an ingest from the app."""
        t = self.domain["input"]["tables"][name]
        if column not in t["columns"] or column == t["key"]:
            raise ValueError(f"{column!r} is not a column that can be set in {name}")
        allowed = (t.get("enums") or {}).get(column)
        if allowed is not None and value not in allowed:
            raise ValueError(f"{column} must be one of {[a for a in allowed if a]}")
        with self.lock():
            rows = self.table(name)
            target = next((r for r in rows if r.get(t["key"]) == key), None)
            if target is None:
                raise KeyError(f"no {t['key']} {key!r} in {name}")
            ov = self.overrides()
            ov.setdefault(name, {}).setdefault(key, {})[column] = value
            tmp = self.root / ".overrides.tmp"
            tmp.write_text(json.dumps(ov, indent=1, sort_keys=True))
            os.replace(tmp, self.root / "overrides.json")
            was = target.get(column, "")
            target[column] = value
            self._write_table(name, rows)
            return self.add_ingest({"id": self.new_ingest_id(), "at": stamp(), "source": "app", "status": "added",
                                    "subject": subject or f"{key}: {column} set to {value!r} (was {was!r})",
                                    "notes": [why] if why else [],
                                    "added": [], "attention": [], "rows": {name: {"added": 0, "updated": 1,
                                                                                  "unchanged": 0}}})

    def merge_csv(self, data: bytes, filename: str, ingest_id: str) -> dict | None:
        """A CSV attachment: find which table it is by its columns (aliases allowed), normalise, and upsert.
        Returns None when it matches no table."""
        tables = self.domain["input"]["tables"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "in.csv"
            path.write_bytes(data)
            best = None
            for name, t in tables.items():
                rows, header, notes = read_table(path, t)
                score = len(set(header) & set(t["columns"]))
                if score == len(t["columns"]) and (best is None or score > best[0]):
                    best = (score, name, rows, notes)
        if best is None:
            return None
        _, name, rows, notes = best
        result = self.merge_rows(name, rows, ingest_id)
        return {"table": name, "file": filename, **result, "notes": notes}

    def add_document(self, data: bytes, filename: str, ingest_id: str, prefix: str = "DOC",
                     ext: str = ".pdf") -> tuple[str, bool]:
        """Store a PDF or scanned image in live/documents. Returns (path in the case, already_had_it)."""
        digest = sha256(data)
        suffix = ext if ext.startswith(".") else f".{ext}"
        with self.lock():
            prov = self.provenance()
            for rel, meta in (prov.get("docs") or {}).items():
                if meta.get("sha256") == digest and (self.live / rel).exists():
                    return rel, True
            stem = safe_name(filename)
            stem = stem[len(prefix) + 1:] if stem.upper().startswith(prefix + "_") else stem
            rel = f"documents/{prefix}_{stem or 'file'}_{digest[:8]}{suffix}"
            (self.live / rel).write_bytes(data)
            prov.setdefault("docs", {})[rel] = {"ingest": ingest_id, "sha256": digest, "original": filename}
            self._save_provenance(prov)
        return rel, False

    def add_correspondence(self, text: str, ingest_id: str, original: str = "") -> tuple[str, bool]:
        """Store one email as live/correspondence/EM-*.txt (headers, blank line, body). Dedupes by content."""
        data = text.encode()
        digest = sha256(data)
        with self.lock():
            prov = self.provenance()
            for rel, meta in (prov.get("docs") or {}).items():
                if meta.get("sha256") == digest and (self.live / rel).exists():
                    return rel, True
            rel = f"correspondence/EM-{ingest_id[-12:]}-{digest[:6]}.txt"
            (self.live / rel).write_text(text)
            prov.setdefault("docs", {})[rel] = {"ingest": ingest_id, "sha256": digest, "original": original}
            self._save_provenance(prov)
        return rel, False

    # ---- bookkeeping -----------------------------------------------------------------------------------------
    def provenance(self) -> dict:
        p = self.root / "provenance.json"
        return json.loads(p.read_text()) if p.exists() else {}

    def _save_provenance(self, prov: dict) -> None:
        tmp = self.root / ".provenance.tmp"
        tmp.write_text(json.dumps(prov, indent=1, sort_keys=True))
        os.replace(tmp, self.root / "provenance.json")

    def new_ingest_id(self) -> str:
        return f"{now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"

    def keep_original(self, ingest_id: str, filename: str, data: bytes) -> str:
        d = self.root / "inbox" / ingest_id
        d.mkdir(parents=True, exist_ok=True)
        name = safe_name(filename, 80) + (Path(filename).suffix.lower()[:8] if Path(filename).suffix else "")
        (d / name).write_bytes(data)
        return str((d / name).relative_to(self.root))

    def add_ingest(self, record: dict) -> dict:
        with self.lock(), (self.root / "ingests.jsonl").open("a") as f:
            f.write(json.dumps(record, default=str) + "\n")
        return record

    def ingests(self, limit: int = 200) -> list[dict]:
        p = self.root / "ingests.jsonl"
        lines = p.read_text().splitlines() if p.exists() else []
        return [json.loads(x) for x in reversed(lines) if x.strip()][:limit]

    def documents(self) -> list[dict]:
        prov = (self.provenance().get("docs") or {})
        out = []
        for sub in ("documents", "correspondence"):
            for f in sorted((self.live / sub).glob("*")) if (self.live / sub).is_dir() else []:
                rel = f"{sub}/{f.name}"
                meta = prov.get(rel, {})
                out.append({"path": rel, "kind": "email" if sub == "correspondence" else "pdf",
                            "ingest": meta.get("ingest"), "original": meta.get("original") or f.name,
                            "bytes": f.stat().st_size})
        return out

    def status(self) -> dict | None:
        p = self.root / "status.json"
        return json.loads(p.read_text()) if p.exists() else None

    def save_status(self, status: dict) -> None:
        tmp = self.root / ".status.tmp"
        tmp.write_text(json.dumps(status, indent=1, default=str))
        os.replace(tmp, self.root / "status.json")

    def summary(self) -> dict:
        s = self.settings
        st = self.status() or {}
        last = self.ingests(1)
        return {"id": self.id, "name": s["name"], "gstin": s.get("gstin"), "intake_address": intake_address(self.id),
                "checked_at": st.get("checked_at"), "headline": st.get("headline"),
                "last_ingest": last[0]["at"] if last else None, "tally": bool(s["tally"].get("enabled"))}

    # ---- the year-end review ---------------------------------------------------------------------------------
    def snapshot_for_review(self, cases_root: Path, tax_year_end: date, as_of: date | None = None) -> Path:
        """Copy the living case into reviews/<stamp>/case as a year-end review of the tax year ending
        ``tax_year_end``, reviewed as of ``as_of`` (default today). Returns the new case folder."""
        as_of = as_of or today()
        if as_of <= tax_year_end:
            raise ValueError(f"a year-end review needs a date after the tax year ends ({tax_year_end})")
        if cases_root.resolve() not in self.root.resolve().parents:
            raise ValueError("the workspaces folder must be inside the cases folder to review a snapshot")
        with self.lock():
            dest = self.root / "reviews" / now().strftime("%Y%m%d-%H%M%S") / "case"
            shutil.copytree(self.live, dest)
            cfg_file = dest / self.domain["input"]["config_file"]
            cfg = yaml.safe_load(cfg_file.read_text())
            start = date(tax_year_end.year - 1, 4, 1)
            cfg.update({"case_id": f"{self.id}-FY{start.year}-{str(tax_year_end.year)[2:]}",
                        "tax_year": {"start": start.isoformat(), "end": tax_year_end.isoformat()},
                        "mode": "year_end_review", "as_of": as_of.isoformat()})
            self._write_yaml(cfg_file, cfg)
        return dest


def get(client_id: str, root: Path | None = None) -> Workspace:
    if not ID.match(client_id or ""):
        raise KeyError(f"no client {client_id!r}")
    path = (root or workspaces_root()) / client_id
    if not (path / "workspace.yaml").exists():
        raise KeyError(f"no client {client_id!r}")
    return Workspace(path)


def all_workspaces(root: Path | None = None) -> list[Workspace]:
    base = root or workspaces_root()
    if not base.is_dir():
        return []
    return [Workspace(p) for p in sorted(base.iterdir()) if (p / "workspace.yaml").exists()]


def create(name: str, root: Path | None = None, client_id: str | None = None, **settings) -> Workspace:  # noqa: ANN003
    base = root or workspaces_root()
    base.mkdir(parents=True, exist_ok=True)
    cid = client_id or slug(name)
    if not ID.match(cid):
        raise ValueError(f"client id {cid!r} must be 2-40 lower-case letters, digits or hyphens")
    n, candidate = 2, cid
    while (base / candidate).exists():
        candidate, n = f"{cid}-{n}", n + 1
    s = {"id": candidate, "name": name.strip(), "gstin": str(settings.get("gstin") or "").strip().upper(),
         "created": stamp(), **_merge(DEFAULTS, {k: v for k, v in settings.items() if k in DEFAULTS})}
    errors = check_settings(s)
    if errors:
        raise ValueError("; ".join(errors))
    root_dir = base / candidate
    root_dir.mkdir(parents=True)
    ws = Workspace(root_dir)
    Workspace._write_yaml(root_dir / "workspace.yaml", s)
    ws.ensure_case()
    return ws
