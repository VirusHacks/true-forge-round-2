"""Build a budgeted context pack for one entity, with a receipt that says what is in it and why.

Everything comes from the evidence graph, CaseData's lazy O(1) table indexes, and the domain's
pack spec. No model calls. When an entity is unusually large (many records or multi-page PDFs),
budget is allocated per section with head+tail excerpting so critical sections (Master, top
Correspondence, and Gaps) are never silently sliced off.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from harness.context.bm25 import BM25, tokens
from harness.graph.store import EvidenceGraph


def _iso(s: str | None) -> date | None:
    try:
        return date.fromisoformat((s or "").strip()[:10])
    except ValueError:
        return None


def _row_line(row: dict, cols: list[str]) -> str:
    return " | ".join(f"{c}={row.get(c, '')}" for c in cols if row.get(c, "") != "")


def _excerpt(text: str, limit: int, hint: str) -> tuple[str, bool]:
    """Keep head (65%) + tail (25%) when a block exceeds its slice so bottom signatures survive."""
    if len(text) <= limit:
        return text, False
    marker = f"\n… [{hint}] …\n"
    usable = max(limit - len(marker), 80)
    head_n = int(usable * 0.65)
    tail_n = max(usable - head_n, 40)
    return text[:head_n].rstrip() + marker + text[-tail_n:].lstrip(), True


def build_pack(graph: EvidenceGraph, domain: dict, entity: str) -> dict:
    case, spec = graph.case, domain["pack"]
    g = domain["graph"]
    budget = spec.get("budget_chars", 12000)
    receipt: dict = {"entity": entity, "included": [], "excluded": [], "gaps": []}

    master = case.first_by(g["entity_table"], g["entity_key"], entity)
    if master is None:
        return {"text": f"Unknown {domain['entity']} {entity!r}.", "receipt": receipt, "chars": 0}

    master_sec = "\n".join([
        f"# Context pack: {domain['entity']} {entity}",
        f"## Master record [{g['entity_table']} row {entity}]",
        _row_line(master, spec["header_columns"]),
    ])
    receipt["included"].append({"doc_id": g["entity_table"], "why": "master record"})

    # 1. Records section via O(1) lazy table indexes.
    rs = spec["records"]
    period_key = spec.get("period_key", "tax_year")
    period = case.config.get(period_key) or {}
    lo, hi = _iso(str(period.get("start"))), _iso(str(period.get("end")))
    where = rs.get("where") or {}
    records = [
        r for r in case.index(rs["table"], rs["entity_column"]).get(entity, [])
        if all(r.get(k) == v for k, v in where.items())
    ]
    joined: dict[str, dict] = {}
    for j in rs.get("joins", []):
        for r in records:
            hit = case.first_by(j["table"], j["key_column"], r[rs["id_column"]])
            if hit:
                joined.setdefault(r[rs["id_column"]], {}).update(
                    {c: hit[c] for c in j["columns"]} | {f"{j['table']} row": hit["_row"]},
                )
    rel = rs.get("related") or {}
    rel_idx = case.index(rel["table"], rel["ref_column"]) if rel.get("table") and rel.get("ref_column") else {}
    in_period = [r for r in records if lo is None or (lo <= (_iso(r.get("date")) or lo) <= hi)]
    rec_lines = [f"## {rs['label'].capitalize()} in the period: {len(in_period)} [{rs['table']}]"]
    for r in in_period:
        rid = r[rs["id_column"]]
        extra = joined.get(rid, {})
        line = (f"- {rid} | {_row_line(r, rs['columns'])} | {_row_line(extra, list(extra))}"
                f" | {rs['table']} row {r['_row']}")
        for x in rel_idx.get(rid, []):
            line += (f"\n    · {x['type']} {x['doc_no']} on {x['date']} for {x['amount']}"
                     f" [{rel['table']} row {x['_row']}]")
        rec_lines.append(line)
    un = rs.get("unreferenced")
    if un:
        un_where = un.get("where") or {}
        loose = [
            r for r in case.index(un["table"], rs["entity_column"]).get(entity, [])
            if all(r.get(k, "") == v for k, v in un_where.items())
        ]
        if loose:
            un_label = un.get("label") or "Unreferenced related entries"
            rec_lines.append(f"## {un_label}")
            rec_lines += [f"- {_row_line(r, un['columns'])} [{un['table']} row {r['_row']}]" for r in loose]
    records_sec = "\n".join(rec_lines)
    receipt["included"].append({"doc_id": rs["table"], "why": f"{len(in_period)} {rs['label']} in period"})

    # 2. Documents linked to the entity (prefix match first, then content_pattern fallback).
    linked = graph.docs_for_entity(entity)
    pdfs = [d for d in linked if case.documents[d].kind != "email"]
    assigned: dict[str, str] = {}
    for d in pdfs:
        fname = d.split("/")[-1]
        for kind in spec["documents"]:
            if fname.startswith(kind["prefix"]):
                assigned[d] = kind["name"]
                break
        if d not in assigned:
            txt = case.documents[d].text
            for kind in spec["documents"]:
                pat = kind.get("content_pattern")
                if pat and re.search(pat, txt):
                    assigned[d] = kind["name"]
                    break
    shared = graph.shared_docs("pdf")
    entity_shared = {d: shared[d] for d in pdfs if d in shared}
    doc_blocks: list[tuple[str, int, str, str, bool]] = []  # (doc_id, page_no, header, body, expected)
    for kind in spec["documents"]:
        mine = [d for d in pdfs if assigned.get(d) == kind["name"]]
        if not mine and kind.get("expected"):
            receipt["gaps"].append(f"no {kind['name']} found for {entity}")
        for d in mine:
            others = ", ".join(e for e in entity_shared.get(d, []) if e != entity)
            ocr_info = getattr(case.documents[d], "ocr", None)
            ocr_tag = f" [Vision OCR: session {ocr_info.get('session_id')}]" if ocr_info else ""
            tag = (f" [SHARED with {others}]" if others else "") + ocr_tag
            for page_no, text in enumerate(case.documents[d].pages, 1):
                doc_blocks.append((d, page_no, f"### [{d} p{page_no}] {kind['name']}{tag}",
                                   text.strip(), bool(kind.get("expected"))))
            receipt["included"].append({"doc_id": d, "why": kind["name"] + (" (Vision OCR)" if ocr_info else "")})
    if entity_shared:
        receipt["shared_documents"] = entity_shared
    other = [d for d in pdfs if d not in assigned]
    receipt["excluded"] += [{"doc_id": d, "why": "linked, but not a kind this domain reads"} for d in other]

    # 3. Prepare Gaps section (always preserved in full).
    gaps_sec = ""
    if receipt["gaps"]:
        gaps_sec = "\n".join(["## Gaps (expected evidence not found)"] + [f"- {gap}" for gap in receipt["gaps"]])

    # 4. Score communications (graph edge + time window + BM25).
    cs = spec["communications"]
    mails = [d for d in linked if case.documents[d].kind == "email"]
    ids = {r[rs["id_column"]] for r in in_period}
    anchor = {r[rs["id_column"]]: _iso(joined.get(r[rs["id_column"]], {}).get(cs["window_anchor"]) or r.get("date"))
              for r in in_period}
    bm = BM25({d: case.documents[d].text for d in mails}) if mails else None
    query = [t for k in cs["keywords"] for t in tokens(k)]
    window_label = cs.get("window_label", "inside the review window")
    all_anchors = [dt for dt in anchor.values() if dt]
    scored = []
    for d in mails:
        doc = case.documents[d]
        mentioned = graph.records_mentioned(d) & ids
        sent = _iso(doc.headers.get("Date"))
        in_window = any(sent and anchor.get(m) and anchor[m] <= sent <= anchor[m] + timedelta(days=cs["window_days"])
                        for m in mentioned)
        near_any_delivery = (
            not in_window and bool(sent)
            and any(dt <= sent <= dt + timedelta(days=cs["window_days"]) for dt in all_anchors)
        )
        kw = bm.score(d, query) if bm else 0.0
        reasons = ([f"mentions {', '.join(sorted(mentioned))}"] if mentioned else []) + \
                  ([window_label] if in_window else
                   ["near delivery date (no invoice ID)"] if near_any_delivery else []) + \
                  ([f"keywords {kw:.1f}"] if kw else [])
        score_val = 3.0 * bool(mentioned) + (2.0 if in_window else 1.5 if near_any_delivery else 0.0) + kw
        scored.append((score_val, d, reasons))
    scored.sort(key=lambda x: (-x[0], x[1]))

    # 5. Structured budget allocation: preserve Master + Gaps, cap oversized Records/Docs before Comms.
    fixed_chars = len(master_sec) + len(gaps_sec) + 32
    available = max(budget - fixed_chars, 600)
    raw_docs_len = len("## Documents") + sum(len(h) + len(b) + 2 for _, _, h, b, _ in doc_blocks)
    est_comms_reserve = (
        min(int(available * 0.30), 260 + sum(len(case.documents[d].text) + 160 for _, d, _ in scored[:3]))
        if scored else 120
    )
    truncated_docs: list[str] = []

    if len(records_sec) + raw_docs_len + est_comms_reserve > available:
        rec_cap = max(int(available * 0.35), 800)
        if len(records_sec) > rec_cap:
            records_sec, _ = _excerpt(
                records_sec, rec_cap,
                f"{len(in_period)} {rs['label']} total — table excerpted at section budget",
            )
            receipt["truncated_records"] = True

    docs_budget = max(available - len(records_sec) - est_comms_reserve, 600)
    doc_lines = ["## Documents"]
    if raw_docs_len <= docs_budget or not doc_blocks:
        for _, _, hdr, body, _ in doc_blocks:
            doc_lines.append(f"{hdr}\n{body}")
    else:
        per_block = max(docs_budget // len(doc_blocks), 260)
        for d, page_no, hdr, body, _ in doc_blocks:
            body_cap = max(per_block - len(hdr) - 4, 160)
            clipped, was_clipped = _excerpt(body, body_cap, f"excerpted; call expand({d!r}, page={page_no})")
            if was_clipped and d not in truncated_docs:
                truncated_docs.append(d)
            doc_lines.append(f"{hdr}\n{clipped}")
    docs_sec = "\n".join(doc_lines)

    comms_lines = [f"## Correspondence: {len(scored)} linked, most relevant first (full text while the budget allows)"]
    used = fixed_chars + len(records_sec) + len(docs_sec) + len(comms_lines[0])
    for rank, (s, d, reasons) in enumerate(scored):
        doc = case.documents[d]
        head = f"[{d}] {doc.headers.get('Date', '')} · {doc.headers.get('Subject', '')}"
        body = doc.text.strip()
        block = f"### {head}  (why: {'; '.join(reasons)})\n{body}"
        remaining_for_mail = budget - used - 20
        fits_spare = len(block) <= remaining_for_mail
        if remaining_for_mail > 240 and ((s > 0 and (rank < cs["top_k"] or fits_spare)) or fits_spare):
            if len(block) > remaining_for_mail:
                block, _ = _excerpt(block, remaining_for_mail, f"excerpted; call expand({d!r})")
                if d not in truncated_docs:
                    truncated_docs.append(d)
            used += len(block) + 2
            comms_lines.append(block)
            receipt["included"].append({"doc_id": d, "why": "; ".join(reasons) or "fits within pack budget"})
        else:
            stub = f"- stub {head}"
            if used + len(stub) + 2 < budget:
                used += len(stub) + 2
                comms_lines.append(stub)
            receipt["excluded"].append({"doc_id": d, "why": "low relevance or budget; use expand() to read"})
    comms_sec = "\n".join(comms_lines)

    sections = [s for s in (master_sec, records_sec, docs_sec, comms_sec, gaps_sec) if s]
    text = "\n".join(sections)
    if truncated_docs:
        receipt["truncated_docs"] = truncated_docs
        receipt["truncated"] = True
    elif len(text) > budget:
        # Final safety guard only if even compact stubs exceeded tiny custom budgets; keep Gaps intact.
        overflow = len(text) - budget + 64
        if len(comms_sec) > overflow + 120:
            comms_sec = comms_sec[:-overflow] + "\n… [correspondence clipped; use expand(doc_id)]"
            text = "\n".join(s for s in (master_sec, records_sec, docs_sec, comms_sec, gaps_sec) if s)
        else:
            text = text[:budget] + "\n… [pack truncated at budget; use expand(doc_id) for more]"
        receipt["truncated"] = True

    receipt["sections"] = {
        "master": len(master_sec),
        "records": len(records_sec),
        "documents": len(docs_sec),
        "correspondence": len(comms_sec),
        "gaps": len(gaps_sec),
    }
    receipt["chars"] = len(text)
    receipt["budget"] = budget
    return {"text": text, "receipt": receipt, "chars": len(text)}
