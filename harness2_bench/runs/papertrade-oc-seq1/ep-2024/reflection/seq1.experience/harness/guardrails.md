# Hard rules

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
