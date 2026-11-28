---
name: trend-following
description: Playbook for trend-following strategies: moving-average and channel rules that stay long while the trend is up.
---

# Trend-following playbook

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
