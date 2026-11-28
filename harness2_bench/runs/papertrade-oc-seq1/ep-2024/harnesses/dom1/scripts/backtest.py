#!/usr/bin/env python3
"""Test one candidate on this episode, through the same gates the judge
uses. Usage:
  python3 scripts/backtest.py --strategy NAME --params '{"k": v}'
  python3 scripts/backtest.py --candidate output/candidate.json
  python3 scripts/backtest.py --strategy-py output/strategy.py --params '{}'
Every call is a real trial: it counts toward the multiple-testing bar."""
import os
import subprocess
import sys

core = os.environ.get("PAPERTRADE_CORE", os.path.expanduser("~/workspace/trading-harness2"))
end = os.environ.get("PAPERTRADE_EPISODE_END", "2024-12-31")
cmd = [sys.executable, os.path.join(core, "adapter", "evaluate_candidate.py"),
       "--core", core, "--end", end] + sys.argv[1:]
sys.exit(subprocess.run(cmd).returncode)
