# Strategy Candidate Results

## Candidate Summary
- **Strategy**: agent_candidate (relative momentum)
- **Params**: lookback=30 days
- **Episode end**: 2024-12-31
- **Universe**: SPY and QQQ daily bars

## Backtest Results

| Metric | Value |
|---|---|
| Days | 2017 |
| Trades in folds | 34 |
| Folds beating benchmark | 3/4 |
| Median fold Sharpe | 2.803 (incumbent: 2.541) |
| Full Sharpe | 0.759 |
| Full CAGR | 14.21% |
| Benchmark CAGR | 16.3% |
| Max drawdown | -30.28% |
| Lookahead OK | True |
| Deflated Sharpe prob | 0.38 (threshold: 0.9) |

## Gate Results

| Gate | Requirement | Result | Status |
|---|---|---|---|
| Trades in folds | >= 30 | 34 | PASS |
| Folds beating benchmark | >= 3/4 | 3/4 | PASS |
| Median fold Sharpe | > 2.541 | 2.803 | PASS |
| Deflated Sharpe prob | >= 0.9 | 0.38 | FAIL |

## Fold Sharpe Ratios
- Fold 1: -0.126
- Fold 2: 2.967
- Fold 3: 1.097
- Fold 4: 2.803

## Strategy Description
The candidate_strategy function implements a relative momentum strategy:
- Each day, computes the lookback-period (30 days) total return for each asset
- Allocates 0.7 to the asset with the higher return and 0.3 to the other
- If returns are equal, allocates 0.5/0.5 equally
- Weights are normalized so gross exposure <= 1.0 and each symbol <= 0.7
- Weight at day i is computed from closes[0..i] (causality contract satisfied)