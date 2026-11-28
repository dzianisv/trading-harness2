# Tools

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
