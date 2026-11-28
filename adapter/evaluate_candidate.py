#!/usr/bin/env python3
"""Evaluate ONE trading candidate on one episode, through the repo's gates.

Shared by the agent-facing tool (scripts/backtest.py in the harness tree)
and by the Harness² adapter's code judge (adapter/papertrade.py score()).
The judge path never trusts workspace code: an agent-supplied strategy.py
is loaded here, in this subprocess, and must pass a future-mutation
causality check before its numbers count.

Usage:
  evaluate_candidate.py --core DIR --end YYYY-MM-DD \
      (--candidate output/candidate.json | --strategy NAME --params JSON) \
      [--strategy-py PATH]

Prints one JSON object: gate verdict + metrics. Exit 0 on a completed
evaluation (pass or kill); exit 2 on an invalid candidate; exit 1 on an
infrastructure failure (data/core), which the judge treats as "no grade",
never as a zero.
"""
import argparse
import importlib.util
import json
import os
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--core", required=True)
    ap.add_argument("--end", required=True, help="episode end date (inclusive)")
    ap.add_argument("--candidate", help="candidate.json path")
    ap.add_argument("--strategy")
    ap.add_argument("--params")
    ap.add_argument("--strategy-py")
    args = ap.parse_args()

    core = os.path.abspath(args.core)
    sys.path.insert(0, os.path.join(core, "src"))
    try:
        from harness import data
        from harness import strategies as strat_mod
        from harness.backtest import evaluate, gate_failures
    except Exception as e:  # noqa: BLE001 - infra failure -> exit 1
        print(json.dumps({"error": f"core import failed: {e}"}))
        return 1

    with open(os.path.join(core, "config.json")) as f:
        cfg = json.load(f)
    trials_path = os.path.join(core, "state", "trials.json")
    trials = []
    if os.path.exists(trials_path):
        with open(trials_path) as f:
            trials = json.load(f)
    n_trials = len(trials) + 1

    if args.candidate:
        try:
            with open(args.candidate) as f:
                cand = json.load(f)
            name, params = cand["strategy"], cand.get("params", {})
        except Exception as e:  # noqa: BLE001 - invalid candidate -> exit 2
            print(json.dumps({"error": f"bad candidate.json: {e}", "n_passed": 0, "n_criteria": 4}))
            return 2
    else:
        name, params = args.strategy, json.loads(args.params or "{}")

    strategy_py = args.strategy_py
    if not strategy_py and args.candidate:
        sibling = os.path.join(os.path.dirname(os.path.abspath(args.candidate)), "strategy.py")
        if os.path.exists(sibling):
            strategy_py = sibling

    try:
        dates, closes = data.load_universe(cfg["universe"])
    except Exception as e:  # noqa: BLE001 - infra failure -> exit 1
        print(json.dumps({"error": f"data load failed: {e}"}))
        return 1
    keep = [i for i, d in enumerate(dates) if d <= args.end]
    if not keep:
        print(json.dumps({"error": f"no data on or before {args.end}"}))
        return 1
    last = keep[-1] + 1
    dates, closes = dates[:last], {s: c[:last] for s, c in closes.items()}
    cap = int(cfg["evaluation"]["history_years"]) * 252 + 1
    if len(dates) > cap:
        dates, closes = dates[-cap:], {s: c[-cap:] for s, c in closes.items()}

    lookahead_ok = None
    if strategy_py:
        try:
            spec = importlib.util.spec_from_file_location("agent_strategy", strategy_py)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            fn = mod.candidate_strategy
        except Exception as e:  # noqa: BLE001 - invalid candidate -> exit 2
            print(json.dumps({"error": f"strategy.py load failed: {e}",
                              "n_passed": 0, "n_criteria": 4}))
            return 2
        # Causality check: weights up to day i must not change when the
        # future is mutated. Probe two cut points.
        try:
            base_w = fn(dates, closes, params)
            lookahead_ok = True
            for probe in (len(dates) // 2, (3 * len(dates)) // 4):
                mutated = {s: [c if j <= probe else c * 1.5 for j, c in enumerate(v)]
                           for s, v in closes.items()}
                w2 = fn(dates, mutated, params)
                for i in range(probe + 1):
                    for s in closes:
                        if abs(base_w[i].get(s, 0.0) - w2[i].get(s, 0.0)) > 1e-12:
                            lookahead_ok = False
        except Exception as e:  # noqa: BLE001
            print(json.dumps({"error": f"strategy.py run failed: {e}",
                              "n_passed": 0, "n_criteria": 4}))
            return 2
        if not lookahead_ok:
            print(json.dumps({"error": "causality check failed: weights change when "
                                       "future prices are mutated",
                              "lookahead_ok": False, "n_passed": 0, "n_criteria": 4}))
            return 0
        strat_mod.STRATEGIES["agent_candidate"] = fn
        name = "agent_candidate"
    elif name not in strat_mod.STRATEGIES or name == "buy_hold":
        print(json.dumps({"error": f"unknown strategy: {name}", "n_passed": 0, "n_criteria": 4}))
        return 2

    cand_eval = evaluate(name, params, dates, closes, cfg, n_trials)
    inc = cfg["incumbent"]
    inc_eval = evaluate(inc["strategy"], inc["params"], dates, closes, cfg, n_trials)
    reasons = gate_failures(cand_eval, inc_eval, cfg)

    out = {
        "strategy": name,
        "params": params,
        "episode_end": args.end,
        "n_days": len(dates),
        "lookahead_ok": lookahead_ok,
        "kill_reasons": reasons,
        "n_passed": 4 - len(reasons),
        "n_criteria": 4,
        "median_fold_sharpe": round(cand_eval["median_fold_sharpe"], 3),
        "incumbent_median_fold_sharpe": round(inc_eval["median_fold_sharpe"], 3),
        "fold_sharpes": cand_eval["fold_sharpes"],
        "folds_beating_benchmark": cand_eval["folds_beating_benchmark"],
        "n_folds": cand_eval["n_folds"],
        "trades_in_folds": cand_eval["trades_in_folds"],
        "deflated_sharpe_prob": round(cand_eval["deflated_sharpe_prob"], 3),
        "full_sharpe": round(cand_eval["full"]["sharpe"], 3),
        "full_cagr_pct": round(cand_eval["full"]["cagr"] * 100, 2),
        "benchmark_cagr_pct": round(cand_eval["benchmark_full"]["cagr"] * 100, 2),
        "max_drawdown_pct": round(cand_eval["full"]["max_drawdown"] * 100, 2),
    }
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
