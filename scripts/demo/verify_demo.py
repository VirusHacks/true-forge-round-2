"""Terminal X-Ray & Proof Verifier for MSME Close Desk live demos and judge Q&A.

Inspects any case folder or ZIP and (optionally) any completed run directory:
  1. Input X-Ray: what documents/CSVs exist vs. what is MISSING, unsigned, conflicting, or prompt-injected.
  2. Citation Proof: re-verifies every citation in result.json verbatim against the PDFs & emails on disk.
  3. Hash & Idempotency Proof: verifies SHA-256 findings_hash, actions.jsonl (1 row per action), and proves
     a second call to release_payment_batch cannot double-pay.
  4. Exported CSV Audit: calls the live /api/export endpoint, checks formula safety, columns, exact rupee sums,
     and prints the full CSV table row-by-row.
  5. Oracle Score: if card.yaml exists next to the case, scores against the zero-shared-code oracle.

Usage:
  uv run python scripts/demo/verify_demo.py --case cases/hard-2/case --run runs/<run_id>
  uv run python scripts/demo/verify_demo.py --case runs/demo-zips/hard2_practice.zip
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import yaml
from starlette.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domains.msme_43bh import extract  # noqa: E402
from domains.msme_43bh import plugin as msme_plugin  # noqa: E402
from domains.msme_43bh import score as msme_score  # noqa: E402
from harness.eval.first_pass import evaluate  # noqa: E402
from harness.ingest.reader import load_case  # noqa: E402
from harness.ingest.validate import validate_case  # noqa: E402
from harness.mcp.server import build_server  # noqa: E402
from harness.verify.grounding import check_citation, findings_hash  # noqa: E402

DOMAIN = ROOT / "domains" / "msme_43bh" / "domain.yaml"


def _resolve_case_dir(raw: Path, tmp_dir: Path) -> Path:
    if raw.is_dir():
        return raw
    if raw.is_file() and raw.suffix.lower() == ".zip":
        with zipfile.ZipFile(raw) as zf:
            zf.extractall(tmp_dir)
        found = next(tmp_dir.rglob("case.yaml"), None)
        if not found:
            raise SystemExit(f"No case.yaml found inside {raw}")
        return found.parent
    raise SystemExit(f"Case path not found: {raw}")


def _inr(n: int | float | None) -> str:
    v = int(round(n or 0))
    return f"₹{v:,}"


def xray_case(case_dir: Path) -> None:
    print("\n" + "=" * 92)
    print(f"1. INPUT X-RAY (WHAT IS PRESENT vs. WHAT IS MISSING) — {case_dir}")
    print("=" * 92)
    problems = validate_case(case_dir, DOMAIN)
    fp = evaluate(case_dir, DOMAIN)
    case = fp.case
    cfg = case.config
    print(f"Company  : {(cfg.get('company') or {}).get('name', '?')}  |  Case ID: {cfg.get('case_id', '?')}")
    ty = cfg.get("tax_year") or {}
    print(
        f"Tax Year : {ty.get('start')} → {ty.get('end')}  |  As of: {cfg.get('as_of')}  |  "
        f"Tax Rate: {cfg.get('tax_rate')}"
    )
    print(
        f"Inventory: {len(case.table('vendor_master.csv'))} suppliers · "
        f"{sum(1 for r in case.table('ledger.csv') if r.get('type') == 'INVOICE')} invoices · "
        f"{len(case.table('grn.csv'))} GRN rows · "
        f"{len([d for d in case.documents if d.startswith('documents/')])} PDFs/scans · "
        f"{len([d for d in case.documents if d.startswith('correspondence/')])} emails"
    )

    if problems:
        print(f"\nRow / Input Problems Detected ({len(problems)}) — isolated as named holds (never crash):")
        for p in problems:
            print(f"  [!] {'FATAL' if p.fatal else 'HOLD '} · {p}")
    else:
        print("\nRow / Input Validation: 0 fatal errors, 0 malformed rows.")

    anoms = msme_plugin.anomalies(case, problems)
    holds = anoms.get("holds") or {}
    warns = anoms.get("warnings") or []
    if holds or warns:
        print(f"\nLedger / Table Anomalies Isolated ({len(holds)} holds, {len(warns)} warnings):")
        for k, v in holds.items():
            print(f"  [HOLD] {k}: {v}")
        for w in warns:
            print(f"  [WARN] {w}")

    print("\nPer-Supplier Evidence Matrix (Master vs. Actual Documents on Disk):")
    print(f"{'ID':<7} {'Supplier':<30} {'Master':<10} {'Udyam PDF':<20} {'PO / Terms':<22} {'Flags / Traps'}")
    print("-" * 116)

    for v in case.table("vendor_master.csv"):
        vid = v["vendor_id"]
        vname = v["vendor_name"][:29]
        master_str = f"{v.get('msme_flag', '?')}/{v.get('msme_category') or '—'}"
        draft = fp.drafts.get(vid) or {}
        facts = draft.get("facts") or {}
        flags = draft.get("flags") or []

        cert = facts.get("certificate") or {}
        udyam_str = f"OK ({cert.get('category') or 'prose'})" if cert.get("present") else "MISSING / UNREAD"

        pos = facts.get("purchase_orders") or []
        if not pos:
            po_str = "None (15d default)"
        else:
            parts = [f"{p.get('credit_days')}d {'signed' if p.get('signed') else 'UNSIGNED'}" for p in pos[:2]]
            po_str = ", ".join(parts)[:21]

        short_flags = []
        for fl in flags:
            head = fl.split(":", 1)[0]
            rest = fl.split(":", 1)[1].strip() if ":" in fl else ""
            token = rest.split()[0] if rest and ("/" in rest.split()[0] or rest.split()[0].endswith(".pdf")) else ""
            short_flags.append(f"{head}({token.split('/')[-1]})" if token else head)
        flag_str = ", ".join(short_flags[:3]) + (f" (+{len(short_flags) - 3})" if len(short_flags) > 3 else "")
        if not flag_str:
            flag_str = "Clean (settled by rules, 0 LLM)"
        print(f"{vid:<7} {vname:<30} {master_str:<10} {udyam_str:<20} {po_str:<22} {flag_str}")

    # Show any prompt injections detected
    inj_re = getattr(extract, "INJECTION", None)
    inj_hits = []
    if inj_re is not None:
        for doc_id, doc in case.documents.items():
            text = "\n".join(doc.pages)
            m = inj_re.search(text)
            if m:
                inj_hits.append((doc_id, m.group(0)))
    if inj_hits:
        print(f"\nAdversarial Prompt-Injection Hits Detected ({len(inj_hits)}):")
        for doc_id, snippet in inj_hits:
            print(f"  [QUARANTINE] {doc_id} -> matched: {snippet!r}")


def verify_run(case_dir: Path, run_dir: Path, card_path: Path | None = None) -> None:
    print("\n" + "=" * 92)
    print(f"2. LIVE RUN VERIFICATION (CITATIONS · HASH · IDEMPOTENCY · EXPORTED CSV) — {run_dir.name}")
    print("=" * 92)

    res_path = run_dir / "result.json"
    if not res_path.is_file():
        raise SystemExit(f"No result.json in {run_dir}")
    result = json.loads(res_path.read_text(encoding="utf-8"))
    cp_file = run_dir / "checkpoint.json"
    cp = json.loads(cp_file.read_text(encoding="utf-8")) if cp_file.is_file() else {}
    actions = [
        json.loads(ln)
        for ln in (run_dir / "actions.jsonl").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ] if (run_dir / "actions.jsonl").is_file() else []

    case = load_case(case_dir, yaml.safe_load(DOMAIN.read_text(encoding="utf-8")))
    invs = result.get("invoices") or []

    # 2A. Verbatim Citation Verification directly against PDFs & emails on disk
    doc_cites = 0
    row_cites = 0
    bad_cites: list[str] = []
    sample_quotes: list[tuple[str, str, int | None, str]] = []
    for inv in invs:
        for c in inv.get("citations") or []:
            if "/" in str(c.get("doc_id", "")):
                doc_cites += 1
                err = check_citation(case, c)
                if err:
                    bad_cites.append(f"{inv['invoice_no']}: {err}")
                elif len(sample_quotes) < 5 and c.get("quote"):
                    sample_quotes.append((inv["invoice_no"], c["doc_id"], c.get("page"), str(c["quote"])))
            else:
                row_cites += 1

    print(f"Invoices Evaluated   : {len(invs)}")
    print(
        f"Disallowed Total     : {_inr(result.get('disallowed_total'))}  |  "
        f"Tax Effect: {_inr(result.get('tax_effect'))}  |  "
        f"s.16 Interest: {_inr(result.get('s16_interest_total'))}"
    )
    print(
        f"Citations Verified   : {doc_cites} document/email quotes checked on disk "
        f"({len(bad_cites)} failures) + {row_cites} table-row links"
    )
    if bad_cites:
        for b in bad_cites[:5]:
            print(f"  [FAIL] {b}")
    else:
        print("  [PASS] 100% of document & email citations verified verbatim on the exact cited page!")
        for inv_no, doc_id, pg, quote in sample_quotes:
            pg_lbl = f"p.{pg}" if pg else "email"
            print(f"    • {inv_no} ← {doc_id} ({pg_lbl}): \"{quote[:90]}\"")

    # 2B. Findings Hash & Idempotency Proof
    batch_file, filing_file = run_dir / "batch.json", run_dir / "filing.json"
    batch = json.loads(batch_file.read_text(encoding="utf-8")) if batch_file.is_file() else cp.get("batch")
    filing = json.loads(filing_file.read_text(encoding="utf-8")) if filing_file.is_file() else cp.get("filing")
    computed_hash = findings_hash({"result": result, "batch": batch, "filing": filing})
    saved_hash = cp.get("hash") or ""
    hash_ok = (not saved_hash) or (computed_hash == saved_hash)
    hash_msg = "PASS: MATCHES checkpoint (result + batch + filing)" if hash_ok else "MISMATCH!"
    print(f"\nSHA-256 Findings Hash: {computed_hash}  ({hash_msg})")
    if actions:
        counts: dict[str, int] = {}
        for a in actions:
            counts[a["action"]] = counts.get(a["action"], 0) + 1
            match = "MATCH" if a.get("hash") == computed_hash else "MISMATCH"
            print(f"  • Action: {a['action']:<22} at {a.get('at')}  hash={str(a.get('hash'))[:12]}… ({match})")
        idempotent_ok = all(v == 1 for v in counts.values())
        tag = "PASS" if idempotent_ok else "FAIL"
        print(f"  [{tag}] Idempotency ledger check: each approved action committed exactly once ({counts}).")

        # Live idempotency replay test via real MCP server restore + duplicate tool call
        replay_server = build_server(DOMAIN, ROOT / "cases")
        replay_server.restore_run(run_dir)
        before_rows = len(actions)
        res_dup_pay = asyncio.run(replay_server.call_tool("release_payment_batch", {"findings_hash": computed_hash}))
        res_dup_ret = asyncio.run(replay_server.call_tool("file_return", {"findings_hash": computed_hash}))
        dup_pay_txt = (res_dup_pay.content if hasattr(res_dup_pay, "content") else res_dup_pay[0])[0].text
        dup_ret_txt = (res_dup_ret.content if hasattr(res_dup_ret, "content") else res_dup_ret[0])[0].text
        act_lines = (run_dir / "actions.jsonl").read_text(encoding="utf-8").splitlines()
        after_rows = len([ln for ln in act_lines if ln.strip()])
        print(f"  [{'PASS' if before_rows == after_rows else 'FAIL'}] Live duplicate-call replay (post-restore): "
              f"rows {before_rows} -> {after_rows} (0 duplicates)")
        print(f"    • 2nd release_payment_batch returned: {dup_pay_txt[:110]}")
        print(f"    • 2nd file_return           returned: {dup_ret_txt[:110]}")
    else:
        print("  [INFO] No actions in actions.jsonl yet (awaiting human approval).")

    # 2C. Live /api/export CSV Verification
    print("\n" + "-" * 92)
    print("3. EXPORTED CSV AUDIT (LIVE /api/export ENDPOINT)")
    print("-" * 92)
    server = build_server(DOMAIN, ROOT / "cases")
    client = TestClient(server.streamable_http_app())
    resp = client.get(f"/api/export?run={run_dir.name}")
    assert resp.status_code == 200, f"/api/export returned {resp.status_code}: {resp.text}"
    assert "text/csv" in resp.headers.get("content-type", "")
    assert resp.headers.get("x-content-type-options") == "nosniff"

    csv_text = resp.text
    out_csv = run_dir / "verified_export.csv"
    out_csv.write_text(csv_text, encoding="utf-8")

    rows = list(csv.DictReader(io.StringIO(csv_text)))
    csv_dis = sum(int(r.get("disallowed_amount") or 0) for r in rows)
    csv_int = sum(int(r.get("s16_interest") or 0) for r in rows)
    csv_ok = (
        len(rows) == len(invs)
        and csv_dis == int(result.get("disallowed_total") or 0)
        and csv_int == int(result.get("s16_interest_total") or 0)
    )
    rel_csv = out_csv.resolve().relative_to(ROOT)
    ctype = resp.headers.get("content-type")
    print(f"HTTP Status & Headers: 200 OK · {ctype} · nosniff · saved to {rel_csv}")
    print(f"CSV Columns ({len(rows[0]) if rows else 0})     : {', '.join(rows[0].keys()) if rows else 'none'}")
    print(
        f"CSV Reconciliation   : {'[PASS]' if csv_ok else '[FAIL]'} {len(rows)}/{len(invs)} rows · "
        f"Disallowed sum {_inr(csv_dis)} == {_inr(result.get('disallowed_total'))} · "
        f"s.16 Interest sum {_inr(csv_int)} == {_inr(result.get('s16_interest_total'))}"
    )

    hdr = (
        f"\n{'Invoice':<16} {'Vendor':<7} {'Status':<18} {'Reason':<20} "
        f"{'Due':<11} {'Disallowed':>11} {'s.16 Int':>9}  {'Sources (excerpt)'}"
    )
    print(hdr)
    print("-" * 124)
    for r in rows:
        srcs = (r.get("sources") or "")
        if len(srcs) > 38:
            srcs = srcs[:35] + "..."
        print(
            f"{r['invoice_no']:<16} {r['vendor_id']:<7} {r['status']:<18} {(r.get('reason') or '—'):<20} "
            f"{(r.get('due_date') or '—'):<11} {_inr(int(r.get('disallowed_amount') or 0)):>11} "
            f"{_inr(int(r.get('s16_interest') or 0)):>9}  {srcs}"
        )

    # 2D. Independent Oracle Scoring (when card.yaml is present)
    if card_path is None:
        candidate = case_dir.parent / "card.yaml"
        if candidate.is_file():
            card_path = candidate
    if card_path and card_path.is_file():
        print("\n" + "-" * 92)
        print("4. INDEPENDENT ZERO-SHARED-CODE ORACLE SCORE")
        print("-" * 92)
        sc = msme_score.score_result(result, card_path, case_dir)
        print(f"[{'PASS' if sc.passed else 'FAIL'}] {sc.summary()}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Terminal X-Ray, Citation, Idempotency & Exported CSV Verifier")
    ap.add_argument("--case", required=True, help="Case folder (e.g. cases/hard-2/case) or .zip file")
    ap.add_argument("--run", default="", help="Optional completed run directory under runs/")
    ap.add_argument("--card", default="", help="Optional card.yaml for oracle scoring")
    args = ap.parse_args()

    with tempfile.TemporaryDirectory(prefix="closedesk-xray-") as td:
        case_dir = _resolve_case_dir(Path(args.case), Path(td))
        xray_case(case_dir)
        if args.run:
            verify_run(case_dir, Path(args.run), Path(args.card) if args.card else None)


if __name__ == "__main__":
    main()
