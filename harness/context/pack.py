"""Build a budgeted context pack for one entity, with a receipt that says what is in it and why.

Everything comes from the evidence graph and the domain's pack spec. No model calls.
"""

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


def build_pack(graph: EvidenceGraph, domain: dict, entity: str) -> dict:
    case, spec = graph.case, domain["pack"]
    g = domain["graph"]
    budget = spec.get("budget_chars", 12000)
    out: list[str] = []
    receipt = {"entity": entity, "included": [], "excluded": [], "gaps": []}

    master = next((r for r in case.table(g["entity_table"]) if r[g["entity_key"]] == entity), None)
    if master is None:
        return {"text": f"Unknown {domain['entity']} {entity!r}.", "receipt": receipt, "chars": 0}
    out.append(f"# Context pack: {domain['entity']} {entity}")
    out.append(f"## Master record [{g['entity_table']} row {entity}]")
    out.append(_row_line(master, spec["header_columns"]))
    receipt["included"].append({"doc_id": g["entity_table"], "why": "master record"})

    # Records (e.g. invoices or shipments) with joined columns and related rows that reference them.
    rs = spec["records"]
    period_key = spec.get("period_key", "tax_year")
    period = case.config.get(period_key) or {}
    lo, hi = _iso(str(period.get("start"))), _iso(str(period.get("end")))
    records = [r for r in case.table(rs["table"])
               if r.get(rs["entity_column"]) == entity and all(r.get(k) == v for k, v in rs["where"].items())]
    joined = {}
    for j in rs.get("joins", []):
        idx = {r[j["key_column"]]: r for r in case.table(j["table"])}
        for r in records:
            hit = idx.get(r[rs["id_column"]])
            if hit:
                joined.setdefault(r[rs["id_column"]], {}).update(
                    {c: hit[c] for c in j["columns"]} | {f"{j['table']} row": hit["_row"]})
    rel = rs.get("related", {})
    refs: dict[str, list[dict]] = {}
    for r in case.table(rel.get("table", "")):
        if r.get(rel.get("ref_column")):
            refs.setdefault(r[rel["ref_column"]], []).append(r)
    in_period = [r for r in records if lo is None or (lo <= (_iso(r.get("date")) or lo) <= hi)]
    out.append(f"## {rs['label'].capitalize()} in the period: {len(in_period)} [{rs['table']}]")
    for r in in_period:
        rid = r[rs["id_column"]]
        extra = joined.get(rid, {})
        line = (f"- {rid} | {_row_line(r, rs['columns'])} | {_row_line(extra, list(extra))}"
                f" | {rs['table']} row {r['_row']}")
        for x in refs.get(rid, []):
            line += (f"\n    · {x['type']} {x['doc_no']} on {x['date']} for {x['amount']}"
                     f" [{rel['table']} row {x['_row']}]")
        out.append(line)
    un = rs.get("unreferenced")
    if un:
        loose = [r for r in case.table(un["table"]) if r.get(rs["entity_column"]) == entity
                 and all(r.get(k, "") == v for k, v in un["where"].items())]
        if loose:
            un_label = un.get("label") or "Unreferenced related entries"
            out.append(f"## {un_label}")
            out += [f"- {_row_line(r, un['columns'])} [{un['table']} row {r['_row']}]" for r in loose]
    receipt["included"].append({"doc_id": rs["table"], "why": f"{len(in_period)} {rs['label']} in period"})

    # Documents linked to the entity, by expected kind (prefix match first, then content_pattern fallback).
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
    out.append("## Documents")
    for kind in spec["documents"]:
        mine = [d for d in pdfs if assigned.get(d) == kind["name"]]
        if not mine and kind.get("expected"):
            receipt["gaps"].append(f"no {kind['name']} found for {entity}")
        for d in mine:
            others = ", ".join(e for e in entity_shared.get(d, []) if e != entity)
            tag = f" [SHARED with {others}]" if others else ""
            for page_no, text in enumerate(case.documents[d].pages, 1):
                out.append(f"### [{d} p{page_no}] {kind['name']}{tag}\n{text.strip()}")
            receipt["included"].append({"doc_id": d, "why": kind["name"]})
    if entity_shared:
        receipt["shared_documents"] = entity_shared
    other = [d for d in pdfs if d not in assigned]
    receipt["excluded"] += [{"doc_id": d, "why": "linked, but not a kind this domain reads"} for d in other]

    # Communications: ranked by graph edge, time window and keyword BM25.
    cs = spec["communications"]
    mails = [d for d in linked if case.documents[d].kind == "email"]
    ids = {r[rs["id_column"]] for r in in_period}
    anchor = {r[rs["id_column"]]: _iso(joined.get(r[rs["id_column"]], {}).get(cs["window_anchor"]) or r.get("date"))
              for r in in_period}
    bm = BM25({d: case.documents[d].text for d in mails}) if mails else None
    query = [t for k in cs["keywords"] for t in tokens(k)]
    scored = []
    window_label = cs.get("window_label", "inside the review window")
    for d in mails:
        doc = case.documents[d]
        mentioned = graph.records_mentioned(d) & ids
        sent = _iso(doc.headers.get("Date"))
        in_window = any(sent and anchor.get(m) and anchor[m] <= sent <= anchor[m] + timedelta(days=cs["window_days"])
                        for m in mentioned)
        kw = bm.score(d, query) if bm else 0.0
        reasons = ([f"mentions {', '.join(sorted(mentioned))}"] if mentioned else []) + \
                  ([window_label] if in_window else []) + ([f"keywords {kw:.1f}"] if kw else [])
        scored.append((3.0 * bool(mentioned) + 2.0 * in_window + kw, d, reasons))
    scored.sort(key=lambda x: (-x[0], x[1]))
    out.append(f"## Correspondence: {len(scored)} linked, most relevant first (full text while the budget allows)")
    used = sum(len(x) for x in out)
    for rank, (s, d, reasons) in enumerate(scored):
        doc = case.documents[d]
        head = f"[{d}] {doc.headers.get('Date', '')} · {doc.headers.get('Subject', '')}"
        fits = used + len(doc.text) + 200 < budget * 0.9
        if s > 0 and (rank < cs["top_k"] or fits):
            used += len(doc.text) + len(head) + 40
            out.append(f"### {head}  (why: {'; '.join(reasons)})\n{doc.text.strip()}")
            receipt["included"].append({"doc_id": d, "why": "; ".join(reasons)})
        else:
            out.append(f"- stub {head}")
            receipt["excluded"].append({"doc_id": d, "why": "low relevance; use expand() to read"})

    if receipt["gaps"]:
        out.append("## Gaps (expected evidence not found)")
        out += [f"- {gap}" for gap in receipt["gaps"]]

    text = "\n".join(out)
    if len(text) > budget:
        text = text[:budget] + "\n… [pack truncated at budget; use expand(doc_id) for more]"
        receipt["truncated"] = True
    receipt["chars"] = len(text)
    receipt["budget"] = budget
    return {"text": text, "receipt": receipt, "chars": len(text)}
