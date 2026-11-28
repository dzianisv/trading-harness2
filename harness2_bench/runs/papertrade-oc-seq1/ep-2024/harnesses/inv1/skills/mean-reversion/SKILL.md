---
name: mean-reversion
description: Playbook for mean-reversion strategies: buying oversold dips and exiting on recovery, RSI-style.
---

# Mean-reversion playbook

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
