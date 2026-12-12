"""Read a CSV table the way a person or a spreadsheet wrote it, and bring it to the one form the harness uses.

Used by both the validator and the reader, so what is checked is exactly what is reviewed. Every change is
reported, so the agent can tell the user what it normalised.

- headers: case, spaces and punctuation ignored (``Vendor ID`` = ``vendor_id``), plus the aliases in domain.yaml;
- cells: surrounding spaces removed;
- enums: matched ignoring case (``invoice`` = ``INVOICE``, ``y`` = ``Y``);
- amounts: ``₹``, ``Rs``, ``INR``, commas and spaces removed; ``240000.00`` = ``240000`` (paise other than .00
  are left as they are, so the validator holds that row);
- dates: any form ``parse_date`` reads becomes ISO (day first).
"""

import csv
import re
from pathlib import Path

from harness.fintools.dates import parse_date

_CURRENCY = re.compile(r"^(?:₹|rs\.?|inr)\s*|\s*(?:₹|rs\.?|inr)$", re.IGNORECASE)


def header_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.replace("\ufeff", "").strip().lower()).strip("_")


def amount(value: str) -> str:
    v = _CURRENCY.sub("", value.strip()).replace(",", "").replace(" ", "")
    return v[:-3] if re.fullmatch(r"\d+\.00", v) else v[:-2] if re.fullmatch(r"\d+\.0", v) else v


def read_table(path: Path, spec: dict) -> tuple[list[dict], list[str], list[str]]:
    """Return the rows (keyed by the spec's column names), the header as read, and what was normalised."""
    with path.open(newline="", encoding="utf-8-sig") as f:
        raw = list(csv.reader(f))
    if not raw:
        return [], [], []
    wanted = spec.get("columns", [])
    aliases = {header_key(a): col for col, names in (spec.get("aliases") or {}).items() for a in names}
    aliases |= {header_key(c): c for c in wanted}
    header = [aliases.get(header_key(h), h.strip()) for h in raw[0]]
    notes = []
    renamed = [f"{a!r}→{b}" for a, b in zip(raw[0], header, strict=True) if a.strip() != b]
    if renamed:
        notes.append(f"{path.name}: columns read as {', '.join(renamed)}")
    enums = {c: {str(a).lower(): a for a in allowed} for c, allowed in (spec.get("enums") or {}).items()}
    counts = {"amounts": 0, "dates": 0, "enums": 0}
    rows = []
    for cells in raw[1:]:
        if not any(c.strip() for c in cells):
            continue                                   # blank line
        row = {h: (cells[i].strip() if i < len(cells) else "") for i, h in enumerate(header)}
        for col in spec.get("positive_ints", []):
            if row.get(col) and (new := amount(row[col])) != row[col]:
                row[col], counts["amounts"] = new, counts["amounts"] + 1
        slash_cols: list[str] = []
        for col in spec.get("dates", []):
            if row.get(col):
                raw_val = row[col]
                try:
                    iso = parse_date(raw_val).isoformat()
                except ValueError:
                    continue                           # left as is: the validator holds that row
                if re.fullmatch(r"\d{1,2}[/.-]\d{1,2}[/.-](?:\d{4}|\d{2})", raw_val):
                    slash_cols.append(col)
                if iso != raw_val:
                    row[col], counts["dates"] = iso, counts["dates"] + 1
        if slash_cols:
            row["_slash_dates"] = ",".join(slash_cols)
        for col, table in enums.items():
            if col in row and row[col] not in table.values() and row[col].lower() in table:
                row[col], counts["enums"] = table[row[col].lower()], counts["enums"] + 1
        rows.append(row)
    done = [f"{n} {k}" for k, n in counts.items() if n]
    if done:
        notes.append(f"{path.name}: normalised {', '.join(done)}")
    return rows, header, notes
