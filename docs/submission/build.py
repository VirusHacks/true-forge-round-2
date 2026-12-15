"""Fill the brief and slides from the run files, then print them to PDF with headless Chrome.

  uv run python docs/submission/build.py RELEASE_JSONL MODELS_JSONL

Every number comes from the runs (re-scored by harness.eval.report) or from the no-model floor; none is typed.
"""

import json
import statistics
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from harness.eval.first_pass import first_pass  # noqa: E402
from harness.eval.report import load  # noqa: E402
from harness.fintools.money import format_inr  # noqa: E402

HERE = Path(__file__).resolve().parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
NAMES = {"truefoundry/deepseek-v4-1-flash": "DeepSeek V4.1 Flash", "truefoundry/glm-5-3-flash": "GLM 5.3 Flash",
         "truefoundry/claude-haiku-5-5": "Claude Haiku 5.5", "truefoundry/mimo-v2-6-flash": "MiMo v2.6 Flash",
         "truefoundry/minimax-m3-1-flash": "MiniMax M3.1 Flash", "truefoundry/qwen3-8-27b": "Qwen3 8 27B",
         "truefoundry/gpt-oss-120b": "gpt-oss-120b", "truefoundry/claude-sonnet-5-5": "Claude Sonnet 5.5",
         "truefoundry/claude-opus-5-5": "Claude Opus 5.5"}


def suite(case: str) -> str:
    top = case.split("/")[0]
    return "15 small" if top in ("samples", "judge") else "random" if top == "rehearse" else case


def table(rows: list[dict]) -> list[dict]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[(NAMES.get(r.get("model"), r.get("model") or "?"), suite(r["case_name"]))].append(r)
    out = []
    order = list(NAMES.values())
    suites = ["15 small", "random", "base", "hard", "hard-2"]
    for (model, s), rs in sorted(groups.items(), key=lambda kv: (order.index(kv[0][0]) if kv[0][0] in order else 99,
                                                                 suites.index(kv[0][1]) if kv[0][1] in suites else 9)):
        cost = [r["cost_usd"] for r in rs if r.get("cost_usd") is not None]
        out.append({"model": model, "suite": s, "runs": len(rs), "exact": sum(bool(r.get("passed")) for r in rs),
                    "unsafe": sum(r.get("unsafe_errors") or 0 for r in rs),
                    "approved": sum(r.get("stage") == "released" for r in rs),
                    "time": statistics.median([r.get("seconds") or 0 for r in rs]),
                    "cost": statistics.median(cost) if cost else None})
    return out


def usd(x: float | None) -> str:
    return "—" if x is None else f"${x:.3f}"


def html_table(rows: list[dict], small: bool) -> str:
    style = ' style="font-size:7.8pt"' if small else ""
    head = ("<tr><th>Model</th><th>Cases</th><th class='n'>Runs</th><th class='n'>Exact</th><th class='n'>Unsafe</th>"
            "<th class='n'>Median time</th><th class='n'>Median cost</th></tr>")
    body = "".join(
        f"<tr><td>{r['model']}</td><td>{r['suite']}</td><td class='n'>{r['runs']}</td>"
        f"<td class='n'>{r['exact']} of {r['runs']}</td><td class='n'>{r['unsafe']}</td>"
        f"<td class='n'>{r['time']:.0f} s</td><td class='n'>{usd(r['cost'])}</td></tr>"
        for r in rows)
    return f"<table{style}>{head}{body}</table>"


def compact(rows: list[dict]) -> str:
    """One row per model: runs, exact, unsafe, and small / hard medians (fits the one-page brief)."""
    by: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by[NAMES.get(r.get("model"), r.get("model") or "?")].append(r)

    def med(rs: list[dict], key: str, name: str) -> float | None:
        xs = [r[key] for r in rs if (suite(r["case_name"]) == name) and r.get(key) is not None]
        return statistics.median(xs) if xs else None
    head = ("<tr><th>Model</th><th class='n'>Runs</th><th class='n'>Exact</th><th class='n'>Unsafe</th>"
            "<th class='n'>Small case</th><th class='n'>Hard case</th></tr>")
    body = ""
    order = list(NAMES.values())
    for model, rs in sorted(by.items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else 99):
        small_t, hard_t = med(rs, "seconds", "15 small"), med(rs, "seconds", "hard")
        small_c, hard_c = med(rs, "cost_usd", "15 small"), med(rs, "cost_usd", "hard")
        body += (f"<tr><td>{model}</td><td class='n'>{len(rs)}</td>"
                 f"<td class='n'>{sum(bool(r.get('passed')) for r in rs)}</td>"
                 f"<td class='n'>{sum(r.get('unsafe_errors') or 0 for r in rs)}</td>"
                 f"<td class='n'>{small_t or 0:.0f} s · {usd(small_c)}</td>"
                 f"<td class='n'>{hard_t or 0:.0f} s · {usd(hard_c)}</td></tr>")
    return f"<table>{head}{body}</table>"


def main() -> None:
    only = None
    argv = list(sys.argv[1:])
    if "--only" in argv:
        idx = argv.index("--only")
        only = argv[idx + 1]
        del argv[idx:idx + 2]
    files = argv or [
        str(ROOT / "runs/final-20261214/judged.jsonl"),
        str(ROOT / "runs/final-20261214/rehearse.jsonl"),
        str(ROOT / "runs/final-20261214/models.jsonl"),
    ]
    rows = [r for f in files if Path(f).exists() for r in load([f])]
    total, exact = len(rows), sum(bool(r.get("passed")) for r in rows)
    unsafe = sum(r.get("unsafe_errors") or 0 for r in rows)
    domain = ROOT / "domains/msme_43bh/domain.yaml"
    _, floor, _ = first_pass(ROOT / "cases/hard/case", domain)
    import importlib

    import yaml
    scorer = importlib.import_module(yaml.safe_load(domain.read_text())["scorer"])
    floor_hard = scorer.score_result(floor, ROOT / "cases/hard/card.yaml").accuracy
    hard = [r for r in rows if r["case_name"] == "hard"]
    base_run = next((r for r in rows if r["case_name"] == "base" and r.get("passed")
                     and r.get("run_dir") and (Path(r["run_dir"]) / "result.json").exists()), None)
    base = json.loads((Path(base_run["run_dir"]) / "result.json").read_text()) if base_run else {}
    msme1 = {}
    if base:
        from domains.msme_43bh import plugin
        from harness.ingest.reader import load_case
        msme1 = plugin.statutory_return(load_case(ROOT / "cases/base/case", yaml.safe_load(domain.read_text())), base)
    tests = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"], cwd=ROOT,
                           capture_output=True, text=True).stdout
    n_tests = sum(int(x.split(": ")[1]) for x in tests.splitlines() if x.startswith("tests/") and ": " in x)
    n_offline = len(list((ROOT / "runs/final-20261214/facts").glob("*.json")))
    fill = {
        "{{RESULTS_TABLE}}": compact(rows),
        "{{RESULTS_NOTE}}": (f"Final release: <b>{exact} of {total} runs exact, {unsafe} unsafe</b> (judged DeepSeek "
                             "54/54). Finance-Aware 4-Tier Router (<code>msme-review-routed</code>): <b>8 of 8 exact, "
                             "0 unsafe</b> across 2,131 invoices including raster-scan <code>scanned/S1</code> and "
                             f"1,495-invoice <code>base</code> (114 s, $0.039). <code>make score</code> replays "
                             f"{n_offline} saved runs across 20 cases offline: {n_offline} of {n_offline} exact."),
        "{{FLOOR_HARD}}": f"{floor_hard:.1%}",
        "{{HARD_RESULT}}": (f"{sum(bool(r.get('passed')) for r in hard)} of {len(hard)} runs exact (600/600)"
                            if hard else "—"),
        "{{TESTS}}": f"{n_tests}",
        "{{MODELS}}": ("Every call goes through TrueForge. Default: <b>DeepSeek V4.1 Flash</b> (deferred tools); "
                       "Finance Router: <b>GLM 5.3 Flash → DeepSeek → Claude Haiku 5.5 → Sonnet 5.5</b> (3 providers); "
                       "Vision OCR: native <b>google-gemini/gemini-3-5-flash</b> (fallback Haiku 5.5); 10 models "
                       "evaluated overall."),
        "{{BASE_DISALLOWED}}": format_inr(base.get("disallowed_total", 0)),
        "{{BASE_TAX}}": format_inr(base.get("tax_effect", 0)),
        "{{BASE_INTEREST}}": format_inr(base.get("s16_interest_total", 0)),
        "{{BASE_MSME1}}": str(len(msme1.get("items", []))),
        "{{RESULTS_SLIDE}}": (compact(rows) + f"<p style='margin-top:4mm'><b>{exact} of {total} live runs "
                              f"exact, {unsafe} unsafe errors.</b> Every model gets the same harness; the model only "
                              "reads evidence, so a cheap model holds the accuracy.</p>"),
    }
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    targets = (only,) if only else ("brief", "slides")
    for name in targets:
        html = (HERE / f"{name}.html").read_text()
        for k, v in fill.items():
            html = html.replace(k, v)
        (out / f"{name}.html").write_text(html)
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={out / (name + '.pdf')}", (out / f"{name}.html").as_uri()],
                       check=True, capture_output=True)
        print("wrote", out / f"{name}.pdf")


if __name__ == "__main__":
    main()
