# Long-term memory: lessons and the graveyard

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
