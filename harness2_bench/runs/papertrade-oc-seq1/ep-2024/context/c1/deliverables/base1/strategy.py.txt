def candidate_strategy(dates, closes, params):
    lookback = int(params.get("lookback", 21))
    symbols = sorted(closes)
    n = len(symbols)
    weights = []
    for i in range(len(dates)):
        w = {s: 0.0 for s in symbols}
        if i >= lookback:
            rets = {}
            for s in symbols:
                if i >= lookback:
                    rets[s] = (closes[s][i] / closes[s][i - lookback]) - 1.0
                else:
                    rets[s] = 0.0
            best = max(rets, key=rets.get)
            second = min(rets, key=rets.get)
            if rets[best] > 0:
                w[best] = 0.7
                w[second] = 0.3
        total = w["SPY"] + w["QQQ"]
        if total > 0:
            for s in w:
                w[s] /= total
        weights.append(w)
    return weights