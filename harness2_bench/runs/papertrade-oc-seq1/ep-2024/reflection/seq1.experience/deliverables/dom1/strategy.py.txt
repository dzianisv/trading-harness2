"""RSI mean reversion: buy oversold, exit on overbought.

Causality: RSI at day i uses only closes[0..i-1]. No lookahead.
"""
def candidate_strategy(dates, closes, params):
    period = int(params.get("period", 21))
    entry = float(params.get("entry", 30))
    exit_ = float(params.get("exit", 70))
    symbols = sorted(closes)
    n = len(symbols)
    series = {}
    for s in symbols:
        r = _rsi(closes[s], period)
        w = [0.0] * len(dates)
        state = 0.0
        for i in range(len(dates)):
            if r[i] is not None:
                if state == 0.0 and r[i] < entry:
                    state = 1.0
                elif state > 0 and r[i] > exit_:
                    state = 0.0
            w[i] = state
        series[s] = w
    return [{s: series[s][i] / n for s in symbols} for i in range(len(dates))]


def _rsi(values, period):
    out = [None] * len(values)
    gains, losses = [], []
    for i in range(1, len(values)):
        d = values[i] - values[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    for i in range(period, len(values)):
        g = gains[i - period:i]
        l = losses[i - period:i]
        avg_l = sum(l) / period
        avg_g = sum(g) / period
        if avg_l == 0:
            out[i] = 100.0
        else:
            out[i] = 100.0 - 100.0 / (1.0 + avg_g / avg_l)
    return out