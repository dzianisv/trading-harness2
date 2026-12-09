#!/usr/bin/env python3
"""Run the Harness² improvement loop for paper trading.

    ~/workspace/harness2/.venv/bin/python adapter/run_papertrade.py \
        [--tasks ep-2024] [--k 1] [--mode sequential] [--skip-paper]

Flow: run_domain (the framework's Propose-Probe-Compose-Reflect loop,
OpenCode substrate, OpenRouter free model) -> judge the selections with
the adapter's code judge -> record every judged candidate in
state/trials.json -> adopt a candidate into config.json only if it passed
every gate -> advance the live paper account one bar (scripts/run_paper.py,
which respects the risk halt on its own).

Prints a JSON digest at the end. Exit 0 when the loop completed (kills are
a successful outcome); exit 1 when the loop itself failed.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

ADAPTER_DIR = Path(__file__).resolve().parent
CORE = ADAPTER_DIR.parent
sys.path.insert(0, str(ADAPTER_DIR))

KEY_FILE = Path.home() / ".config" / "rfs" / "openrouter.key"
if "OPENROUTER_API_KEY" not in os.environ and KEY_FILE.is_file():
    os.environ["OPENROUTER_API_KEY"] = KEY_FILE.read_text(encoding="utf-8").strip()

from harness2 import config  # noqa: E402
from harness2.core import judge as judge_mod  # noqa: E402
from harness2.core.proposer import Proposer  # noqa: E402
from harness2.core.schedule import run_domain  # noqa: E402
from papertrade import DOMAIN, EPISODES, PapertradeAdapter  # noqa: E402

BENCH_ROOT = CORE / "harness2_bench"


def find_selections(runs_root: Path, *, since: float | None = None) -> list[dict]:
    """Selections from summaries written during THIS run only.

    Without the `since` filter a later run re-judges (and re-records) an
    older run's selection -- that minted duplicate trial #46 on 2026-12-10
    when ep-2021's base rollout failed and no new selection existed.
    """
    out = []
    for summary in sorted(runs_root.rglob("summary.json")):
        if since is not None and summary.stat().st_mtime < since:
            continue
        try:
            data = json.loads(summary.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        sels = data.get("selections")
        if isinstance(sels, dict):
            for sel in sels.values():
                if isinstance(sel, dict) and sel.get("chosen_run_dir"):
                    out.append(sel)
    return out


def record_and_maybe_adopt(adapter: PapertradeAdapter, scored_rows) -> list[dict]:
    """Record judged candidates in the graveyard; adopt only on all-pass.

    Adoption mirrors scripts/probe.py: existing families become the config
    incumbent directly. An agent-authored family is installed into
    src/harness/strategies.py and verified with the integrity tests; any
    failure reverts the install and the adoption.
    """
    trials_path = CORE / "state" / "trials.json"
    trials = json.loads(trials_path.read_text(encoding="utf-8")) if trials_path.is_file() else []
    seen = {
        (t.get("strategy"), json.dumps(t.get("params", {}), sort_keys=True),
         t.get("episode"))
        for t in trials
    }
    cfg_path = CORE / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    results = []
    for row in scored_rows:
        if row.chosen_is_base or not row.raw or row.error:
            continue
        run_dir = None
        cand_path = None
        for summary_sel in find_selections(adapter.spec.runs_root):
            if summary_sel.get("chosen_run_id") == row.run_id:
                run_dir = Path(summary_sel["chosen_run_dir"])
                cand_path = run_dir / "output" / "candidate.json"
        if cand_path is None or not cand_path.is_file():
            continue
        cand = json.loads(cand_path.read_text(encoding="utf-8"))
        key = (cand.get("strategy"), json.dumps(cand.get("params", {}), sort_keys=True),
               row.task_id)
        if key in seen:
            # Already recorded (e.g. this run re-judged an older selection);
            # a re-judgement must not mint a new trial or inflate the
            # deflated-Sharpe multiple-testing count.
            print(f"skip duplicate trial: {key}", flush=True)
            continue
        seen.add(key)
        raw = row.raw
        record = {
            "date": date.today().isoformat(),
            "strategy": cand.get("strategy"),
            "params": cand.get("params", {}),
            "channel": "harness2",
            "rationale": cand.get("rationale", ""),
            "verdict": "adopted" if row.all_pass else "killed",
            "kill_reasons": raw.get("kill_reasons", []),
            "median_fold_sharpe": raw.get("median_fold_sharpe"),
            "fold_sharpes": raw.get("fold_sharpes"),
            "folds_beating_benchmark": raw.get("folds_beating_benchmark"),
            "trades_in_folds": raw.get("trades_in_folds"),
            "deflated_sharpe_prob": raw.get("deflated_sharpe_prob"),
            "full_sharpe": raw.get("full_sharpe"),
            "full_cagr_pct": raw.get("full_cagr_pct"),
            "benchmark_cagr_pct": raw.get("benchmark_cagr_pct"),
            "episode": row.task_id,
        }
        adopted = None
        if row.all_pass:
            adopted = adopt(cfg, cfg_path, cand, run_dir)
            if adopted is None:
                record["verdict"] = "killed"
                record["kill_reasons"] = record["kill_reasons"] + [
                    "adoption failed integrity verification; install reverted"
                ]
        trials.append(record)
        results.append({"task": row.task_id, "verdict": record["verdict"],
                        "strategy": record["strategy"], "params": record["params"],
                        "kill_reasons": record["kill_reasons"], "adopted": adopted})
    trials_path.write_text(json.dumps(trials, indent=2), encoding="utf-8")
    return results


def adopt(cfg: dict, cfg_path: Path, cand: dict, run_dir: Path) -> dict | None:
    name, params = cand.get("strategy"), cand.get("params", {})
    strat_path = CORE / "src" / "harness" / "strategies.py"
    if name == "agent":
        src = run_dir / "output" / "strategy.py"
        if not src.is_file():
            return None
        new_name = "agent_" + str(abs(hash(src.read_text(encoding="utf-8"))) % 10**8)
        body = src.read_text(encoding="utf-8").replace(
            "def candidate_strategy(", f"def {new_name}(", 1
        )
        original = strat_path.read_text(encoding="utf-8")
        patched = original.replace(
            "STRATEGIES = {", f"{body}\n\nSTRATEGIES = {{\n    \"{new_name}\": {new_name},", 1
        )
        if patched == original:
            return None
        strat_path.write_text(patched, encoding="utf-8")
        test = subprocess.run(
            [sys.executable, str(CORE / "tests" / "run_tests.py")],
            capture_output=True, text=True, timeout=600,
        )
        if test.returncode != 0:
            strat_path.write_text(original, encoding="utf-8")
            return None
        name = new_name
    cfg["incumbent"] = {"strategy": name, "params": params}
    cfg_path.write_text(json.dumps(cfg, indent=2, sort_keys=True), encoding="utf-8")
    return cfg["incumbent"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="ep-2024", help="comma list of episode ids")
    ap.add_argument("--k", type=int, default=1)
    ap.add_argument("--mode", choices=("sequential", "parallel"), default="sequential")
    ap.add_argument("--skip-paper", action="store_true")
    args = ap.parse_args()

    tasks = [t.strip() for t in args.tasks.split(",") if t.strip()]
    unknown = [t for t in tasks if t not in EPISODES]
    if unknown:
        print(json.dumps({"error": f"unknown episodes: {unknown}"}))
        return 1
    if not config.SOLVER_MODEL_OC:
        print(json.dumps({"error": "HARNESS2_SOLVER_MODEL unset; write "
                                   "~/workspace/harness2/.env first"}))
        return 1

    adapter = PapertradeAdapter(BENCH_ROOT)
    adapter.substrate.preflight()
    prop = Proposer(
        adapter.spec.channels["proposer"],
        audit_dir=adapter.spec.runs_root / "_audit" / "papertrade",
    )
    mode_token = "seq" if args.mode == "sequential" else "agg"
    run_started = time.time()
    result = run_domain(
        DOMAIN,
        tasks,
        args.k,
        adapter=adapter,
        prop=prop,
        runs_root=adapter.spec.runs_root,
        library_root=BENCH_ROOT / "library" / f"k{args.k}",
        modes=(mode_token,),
    )

    selections = find_selections(adapter.spec.runs_root, since=run_started - 120)
    scored = judge_mod.judge_selections(adapter, selections) if selections else []
    if scored:
        judge_mod.write(scored, adapter.spec.runs_root / "scores.json")
    adoptions = record_and_maybe_adopt(adapter, scored)

    paper = None
    if not args.skip_paper:
        p = subprocess.run(
            [sys.executable, str(CORE / "scripts" / "run_paper.py")],
            capture_output=True, text=True, timeout=900,
        )
        try:
            paper = json.loads(p.stdout)
        except Exception:  # noqa: BLE001
            paper = {"error": (p.stdout or p.stderr)[-300:]}

    digest = {
        "loop": result,
        "judged": [
            {"task": s.task_id, "label": s.label, "chosen_is_base": s.chosen_is_base,
             "n_passed": s.n_passed, "n_criteria": s.n_criteria,
             "all_pass": s.all_pass, "error": s.error,
             "raw": {k: s.raw.get(k) for k in (
                 "median_fold_sharpe", "deflated_sharpe_prob", "trades_in_folds",
                 "folds_beating_benchmark", "kill_reasons")}}
            for s in scored
        ],
        "adoptions": adoptions,
        "paper": paper,
        "solver_model": config.SOLVER_MODEL_OC,
        "improver_model": config.IMPROVER_MODEL,
    }
    print(json.dumps(digest, indent=2, default=str))
    return 0 if result.get("failed", 1) == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
