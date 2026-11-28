#!/usr/bin/env python3
"""PapertradeAdapter: Google's Harness² (google-research/harness2) driving
this repo's deterministic trading core.

Implements harness2.core.spec.BenchmarkAdapter. The framework supplies the
improvement loop (editor -> probe -> compose -> reflect, via the OpenCode
substrate and an OpenRouter free model). This adapter supplies:
  - tasks: historical trading episodes (SPY/QQQ daily bars, data cut at the
    episode end date -- nothing after it exists for the agent),
  - the environment: a staged workspace with the harness tree rendered into
    AGENTS.md plus the backtest tool (scripts/backtest.py),
  - the judge: adapter/evaluate_candidate.py -- deterministic code, the
    repo's own gates (OOS folds vs buy&hold, trade count, deflated Sharpe
    over every trial ever recorded). No LLM grades anything.

Run it with adapter/run_papertrade.py (harness2's venv python).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from harness2 import config
from harness2.core import tree
from harness2.core.spec import BenchPrompts, BenchSpec, ChannelSpec
from harness2.substrate.base import Install
from harness2.substrate.opencode import OpencodeSubstrate

ADAPTER_DIR = Path(__file__).resolve().parent
CORE = ADAPTER_DIR.parent

EPISODES = {
    "ep-2021": "2021-12-31",
    "ep-2022": "2022-12-30",
    "ep-2023": "2023-12-29",
    "ep-2024": "2024-12-31",
}
DOMAIN = "us-etf-daily"

BACKTEST_SHIM = '''#!/usr/bin/env python3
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
'''

SYSTEMPROMPT = """# Role

You are a systematic trading researcher working a paper account. Your job in
each episode is to design ONE strategy for a two-asset daily book (SPY and
QQQ), prove it with the backtest tool, and deliver it.

# Procedure

1. Read task/episode.json: the episode end date, the incumbent strategy, and
   the current gate thresholds. Your data ends at the episode end date.
2. Read your long-term memory. It holds the distilled lessons and the
   graveyard of killed candidates. Do not re-propose a killed candidate
   without new evidence that answers its kill reason.
3. Form ONE hypothesis: which market behavior, seen in the data you can
   inspect, should persist out of sample, and why.
4. Test variants with scripts/backtest.py. Each call reports fold Sharpes
   against the passive baseline, trade count, and the deflated-Sharpe
   probability. Sparingly: every trial ever run raises the bar for everyone.
5. When a variant is your best honest candidate, write the deliverable:
   output/candidate.json (and output/strategy.py if you wrote a new
   strategy function). Re-run the tool on the exact deliverable once.
6. Final message: the strategy, its numbers from the tool, and the kill
   reasons if it failed the gates. Report kills plainly; a killed candidate
   with clean evidence is a successful episode.

# Deliverable

output/candidate.json:
{"strategy": "<family name or 'agent'>", "params": {...},
 "rationale": "the hypothesis and the evidence, citing specific numbers"}

For a new family, also write output/strategy.py defining
candidate_strategy(dates, closes, params) -> list of per-day weight dicts,
following the causality contract in the tool guidance.
"""

GUARDRAILS = """# Hard rules

- PAPER ONLY. This system never touches a real account, a broker, or real
  money. Nothing you produce may change that.
- Causality: a day's weights may use only data up to that day's close.
  Lookahead in a strategy function is an automatic kill, verified by a
  future-mutation check you cannot see.
- Universe is SPY and QQQ daily bars. No leverage, no shorting, no options,
  no intraday. Target weights per symbol are between 0 and 0.7 and sum to
  at most 1.0.
- Costs are always on (spread 2 bps + slippage 5 bps per unit of turnover).
  A result quoted without costs is not a result.
- The backtest tool's verdict is final. Do not shop for friendlier numbers,
  do not edit the tool, and do not state metrics the tool did not print.
- One candidate per episode. The deliverable is output/candidate.json.
- When designing a trend-following strategy, load the `trend-following` skill.
- When designing a mean-reversion strategy, load the `mean-reversion` skill.
- When designing a breakout strategy, load the `breakout` skill.
"""

MEMORY = """# Long-term memory: lessons and the graveyard

## Binding lessons (from 44 recorded trials, 0 adopted)

1. Costs are part of reality: spread + slippage in every number, always.
2. Selection data is poisoned data: promotion happens only on out-of-sample
   folds the variant was not selected on; the most recent 6 months are a
   report-only holdout.
3. The graveyard counts: every trial ever run raises the deflated-Sharpe
   bar (multiple-testing correction). Fold Sharpe alone is not evidence;
   trade count is the credibility budget.
4. Minimum evidence: at least 30 trades, at least 3 of 4 out-of-sample
   folds beating the passive baseline, median fold Sharpe above the
   incumbent's, deflated-Sharpe probability at least 0.90.
5. Beat the passive baseline or die: buy-and-hold SPY after costs is the
   opponent, not zero.
6. Simple beats clever: fewer parameters preferred; more parameters than
   the incumbent needs a larger out-of-sample margin.
7. Regimes change: folds that disagree violently mean fragile, not
   brilliant. Consistency is a gate, not a bonus.
8. Report kills proudly: changing something is not the goal.

## Graveyard digest (full record: state/trials.json in the core repo)

- Incumbent: sma_trend(fast=50, slow=200), the classic default, never
  beaten under the gates. Full-period after costs it TRAILS buy-and-hold
  on return (CAGR 13.3% vs 16.7%, Sharpe 0.81 vs 0.83); its only case is
  drawdown control, unproven.
- Closest kill: rsi_meanrev(period=14, entry=30): median fold Sharpe 2.26
  vs incumbent 1.85, but deflated-Sharpe prob 0.13 -- too few trades to
  believe. Its mutation rsi(21,30): fold Sharpe 2.53, 3/4 folds beating
  the baseline, killed on 11 trades and deflated prob 0.18.
- momentum_close family (lookbacks 50/100/150): all killed with numbers.
- Most other kills: failed to beat the baseline in at least 3 of 4 folds.
"""

TOOL_GUIDANCE = """# Tools

## scripts/backtest.py -- the only measurement tool

  python3 scripts/backtest.py --strategy sma_trend --params '{"fast": 20, "slow": 100}'
  python3 scripts/backtest.py --candidate output/candidate.json
  python3 scripts/backtest.py --strategy-py output/strategy.py --params '{"n": 40}'

It runs the candidate over the data ending at your episode end date and
prints JSON: fold Sharpes (4 folds of 126 trading days, out-of-sample,
before a 126-day report-only holdout), folds beating the passive baseline,
trades in folds, deflated-Sharpe probability (corrected for every trial
ever run), full-period Sharpe/CAGR vs the baseline's CAGR, max drawdown,
and kill_reasons -- the gates it failed, in plain text. An empty
kill_reasons list means the candidate passed every gate.

Existing families you may parameterize: sma_trend (fast, slow),
donchian_breakout (entry, exit), rsi_meanrev (period, entry, exit).

## Writing a new family: output/strategy.py

Define exactly one function:

  def candidate_strategy(dates, closes, params):
      # dates: list of ISO date strings, ascending
      # closes: {"SPY": [...], "QQQ": [...]} aligned with dates
      # returns: list, one dict per day, {"SPY": w, "QQQ": w}

Weights decided at day i earn the return from day i to day i+1. The weight
at day i must be computable from closes[0..i] alone. Keep gross exposure
at or below 1.0 and each symbol at or below 0.7.

## Data

Daily closes from the Yahoo chart API, cached in the core repo. Costs:
2 bps spread + 5 bps slippage charged on turnover. Capital is a paper
$100; fractions of shares are allowed in the simulation.
"""

SKILLS = {
    "trend-following": (
        "Playbook for trend-following strategies: moving-average and "
        "channel rules that stay long while the trend is up.",
        """# Trend-following playbook

Stay long a symbol while its trend signal is on; sit in cash otherwise.
The incumbent is sma_trend(50, 200): it trails buy-and-hold on raw return
and survives on the unproven claim of drawdown control.

What to check before proposing a variant:
- Faster windows trade more; with 7 bps on turnover, whipsaw in sideways
  years (2022) eats the edge. Quote fold Sharpes per fold, not just median.
- Equal weight across SPY/QQQ is the house convention; a variant that
  concentrates needs its own justification.
- A variant must beat the incumbent's median fold Sharpe AND the baseline
  in at least 3 of 4 folds. Trend variants have repeatedly failed the
  second test in folds where the baseline's buy-and-hold rode a recovery.
""",
    ),
    "mean-reversion": (
        "Playbook for mean-reversion strategies: buying oversold dips and "
        "exiting on recovery, RSI-style.",
        """# Mean-reversion playbook

Buy oversold, exit on strength. The family with the best near-misses in
the graveyard -- and the clearest failure mode: too few trades.

- rsi_meanrev(14, 30) posted median fold Sharpe 2.26 but deflated-Sharpe
  prob 0.13; rsi(21, 30) posted 2.53 with only 11 trades. The gate that
  kills this family is trade count (>= 30 in folds), i.e. credibility.
- To earn more trades honestly: shorter RSI periods or a higher entry
  threshold create more signals, but each extra variant tried raises the
  deflated-Sharpe bar for everyone. Pick ONE parameterization per episode
  and justify it from the data, not from trying them all.
- Dip-buying in a falling regime (2022 folds) is where this family bleeds;
  a trend filter is a legitimate design element, stated up front.
""",
    ),
    "breakout": (
        "Playbook for breakout strategies: Donchian-channel entries and "
        "exits on prior highs and lows.",
        """# Breakout playbook

Long while price holds above its prior entry-day high; exit below the
prior exit-day low (donchian_breakout, params entry/exit).

- Breakouts lag trend systems at turning points and churn in ranges;
  expect fewer, longer trades. Trade count has not been this family's
  problem; fold consistency has.
- The exit channel does the risk work. Tightening it raises turnover and
  cost drag (7 bps per unit); widening it gives back gains in reversals.
- Compare per-fold, not in aggregate: a breakout variant that wins only
  in the strongest trend fold is a regime bet, not an edge.
""",
    ),
}


DELIVERABLE_SPEC = """

Deliverable (required): output/candidate.json with keys "strategy",
"params", "rationale"; plus output/strategy.py when you propose a new
family. Test the exact deliverable with scripts/backtest.py --candidate
output/candidate.json before finishing. Your final message must quote the
tool's numbers for the delivered candidate, including kill_reasons."""


class PapertradeAdapter:
    """BenchmarkAdapter for paper trading episodes. See module docstring."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.substrate = OpencodeSubstrate()
        model = config.IMPROVER_MODEL or config.SOLVER_MODEL_OC
        channel = ChannelSpec("opencode", model, effort="", steps=40, timeout=1500)
        self.spec = BenchSpec(
            name="papertrade",
            runs_root=self.root / "runs",
            install_mode="workspace_config",
            prompts=BenchPrompts(
                work="design systematic trading strategies for a two-asset daily book",
                inv_levers=(
                    "how the researcher works: hypothesis first, one candidate per "
                    "episode, every claim tied to a tool output, kills reported plainly"
                ),
                dom_levers=(
                    "what a careful practitioner knows: costs and turnover, fold "
                    "consistency across regimes, trade count as credibility, the "
                    "passive baseline as the opponent"
                ),
                yardstick="risk-adjusted return on unseen folds versus the passive baseline",
                domain_guidance=(
                    "Daily bars only, SPY and QQQ, paper capital. The graveyard in "
                    "memory is binding evidence, not decoration."
                ),
                selection_checks=(
                    "the delivered candidate file exists, its quoted numbers match "
                    "the tool output in its trajectory, and its rationale cites "
                    "specific fold evidence"
                ),
            ),
            channels={"proposer": channel, "selector": channel},
            leak_globs=(),
        )
        self.rollout_timeout = 1500
        base = {name: "" for name in self.substrate.surface().always_on}
        base["systemprompt.md"] = SYSTEMPROMPT
        base["guardrails.md"] = GUARDRAILS
        base["LongTermMEMORY.md"] = MEMORY
        base["tool_descriptions/tool_guidance.md"] = TOOL_GUIDANCE
        base["scripts/backtest.py"] = BACKTEST_SHIM
        for skill_name, (desc, body) in SKILLS.items():
            base[f"skills/{skill_name}/SKILL.md"] = (
                f"---\nname: {skill_name}\ndescription: {desc}\n---\n\n{body}"
            )
        tree.write_tree(self.substrate.surface(), base, self.base_harness(), stubs=True)
        for task_id, end in EPISODES.items():
            src = self.task_files(task_id)
            src.mkdir(parents=True, exist_ok=True)
            (src / "episode.json").write_text(
                json.dumps(
                    {
                        "episode": task_id,
                        "end_date": end,
                        "universe": ["SPY", "QQQ"],
                        "incumbent": {"strategy": "sma_trend",
                                      "params": {"fast": 50, "slow": 200}},
                        "gates": {"min_trades": 30, "min_positive_folds": 3,
                                  "min_deflated_sharpe_prob": 0.9},
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )

    # -- task surface ----------------------------------------------------
    def tasks(self, split: str = "all") -> list[str]:
        return sorted(EPISODES)

    def domain_of(self, task_id: str) -> str:
        return DOMAIN

    def task_prompt(self, task_id: str) -> str:
        end = EPISODES[task_id]
        return (
            f"Episode {task_id}: daily closes for SPY and QQQ, everything you "
            f"can inspect ends at {end}; nothing after that date exists for "
            f"you. Design ONE systematic strategy for this book, prove it "
            f"with scripts/backtest.py, and deliver output/candidate.json."
        )

    def task_files(self, task_id: str) -> Path:
        return self.root / "sources" / task_id

    def base_harness(self) -> Path:
        return self.root / "base"

    def validate_tree(self, harness) -> None:
        if "scripts/backtest.py" not in harness:
            raise ValueError(
                "scripts/backtest.py is the researcher's only measurement tool; "
                "a harness without it cannot test any candidate"
            )
        try:
            guardrails = harness["guardrails.md"] or ""
        except Exception:  # noqa: BLE001 - tree mapping variants
            guardrails = ""
        if "paper" not in guardrails.lower():
            raise ValueError(
                "guardrails.md must keep the paper-only rule; this system never "
                "touches real money"
            )

    # -- execution ---------------------------------------------------------
    def execute(
        self, task_id: str, harness_dir: Path | None, run_id: str, *, timeout: int | None = None
    ) -> Path:
        run_dir = self.root / "executions" / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        if (run_dir / "output" / "candidate.json").is_file() and (
            run_dir / "events.jsonl"
        ).is_file():
            return run_dir
        if harness_dir:
            install = self.substrate.materialise(Path(harness_dir), self.spec, {})
        else:
            install = Install(
                staging_dir=self.base_harness(), fingerprint="base", extras={"harness": "base"}
            )
        ws = Path(tempfile.mkdtemp(prefix="papertrade-ws-"))
        try:
            staged = Path(install.staging_dir)
            shutil.copytree(staged, ws / "harness", dirs_exist_ok=True)
            if (staged / "scripts").is_dir():
                shutil.copytree(staged / "scripts", ws / "scripts", dirs_exist_ok=True)
            shutil.copytree(self.task_files(task_id), ws / "task", dirs_exist_ok=True)
            (ws / "output").mkdir(parents=True, exist_ok=True)
            (ws / "AGENTS.md").write_text(self._render_agents_md(staged), encoding="utf-8")
            prompt = self.task_prompt(task_id) + DELIVERABLE_SPEC
            argv = self.substrate.run_argv(
                prompt, ws, config.SOLVER_MODEL_OC, title=f"papertrade {task_id} {run_id}"
            )
            env = self.substrate.run_env(os.environ, ws, model=config.SOLVER_MODEL_OC)
            env["PAPERTRADE_CORE"] = str(CORE)
            env["PAPERTRADE_EPISODE_END"] = EPISODES[task_id]
            env["XDG_DATA_HOME"] = str(ws / ".ocdata")
            env["XDG_STATE_HOME"] = str(ws / ".ocstate")
            with open(run_dir / "events.jsonl", "w") as out, open(
                run_dir / "stderr.log", "w"
            ) as err:
                subprocess.run(
                    argv, env=env, stdout=out, stderr=err,
                    timeout=timeout or self.rollout_timeout,
                )
            if (ws / "output").is_dir():
                shutil.copytree(ws / "output", run_dir / "output", dirs_exist_ok=True)
            return run_dir
        finally:
            shutil.rmtree(ws, ignore_errors=True)
            if harness_dir:
                shutil.rmtree(install.staging_dir, ignore_errors=True)

    def _render_agents_md(self, staged: Path) -> str:
        parts = []
        for rel in self.substrate.surface().always_on:
            p = staged / rel
            if p.is_file() and p.read_text(encoding="utf-8").strip():
                parts.append(p.read_text(encoding="utf-8").strip())
        idx = ["# Harness components available in this workspace",
               "Full harness tree: harness/ (skills, scripts, sub-agents).",
               "Measurement tool: scripts/backtest.py (also at harness/scripts/)."]
        skills = sorted((staged / "skills").glob("*/SKILL.md")) if (staged / "skills").is_dir() else []
        if skills:
            idx.append("Skills (read the file when its situation matches):")
            for s in skills:
                idx.append(f"- {s.parent.name}: harness/skills/{s.parent.name}/SKILL.md")
        parts.append("\n".join(idx))
        return "\n\n---\n\n".join(parts) + "\n"

    # -- run read-back -----------------------------------------------------
    def delivered(self, run_dir: Path) -> bool:
        return (Path(run_dir) / "output" / "candidate.json").is_file()

    def trajectory(self, run_dir: Path, *, obs_trunc: int) -> str:
        return self.substrate.read_trajectory(
            Path(run_dir) / "events.jsonl", obs_trunc=obs_trunc, max_chars=120_000
        )

    def deliverable_text(self, run_dir: Path) -> str:
        out = Path(run_dir) / "output"
        text = ""
        if (out / "candidate.json").is_file():
            text = (out / "candidate.json").read_text(encoding="utf-8")
        if (out / "strategy.py").is_file():
            text += "\n\n--- strategy.py ---\n" + (out / "strategy.py").read_text(
                encoding="utf-8"
            )
        return text

    def deliverable_files(self, run_dir: Path) -> dict[str, str]:
        out = Path(run_dir) / "output"
        files = {}
        for name in ("candidate.json", "strategy.py"):
            if (out / name).is_file():
                files[name] = (out / name).read_text(encoding="utf-8")
        return files

    # -- the judge: deterministic code, the repo's own gates ---------------
    def score(self, run_dir: Path, task_id: str) -> dict | None:
        cand = Path(run_dir) / "output" / "candidate.json"
        if not cand.is_file():
            return {"n_passed": 0, "n_criteria": 4,
                    "error": "no candidate.json delivered"}
        cmd = [
            os.sys.executable,
            str(ADAPTER_DIR / "evaluate_candidate.py"),
            "--core", str(CORE),
            "--end", EPISODES[task_id],
            "--candidate", str(cand),
        ]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        if p.returncode == 1:
            return None  # infrastructure failure: no grade, never a zero
        try:
            return json.loads(p.stdout)
        except json.JSONDecodeError:
            return None
