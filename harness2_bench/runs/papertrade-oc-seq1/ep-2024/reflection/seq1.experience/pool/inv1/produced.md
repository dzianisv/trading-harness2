{"strategy": "rsi_diff_meanrev", "params": {"rsi_period": 14}, "rationale": "RSI difference mean-reversion: each day we compute the 14-day RSI for both SPY and QQQ, and take the difference (SPY RSI minus QQQ RSI). If the difference is less than -10 (QQQ RSI significantly higher → QQQ has been relatively overbought, SPY relatively oversold → tilt toward SPY, 0.7/0.3). If the difference is greater than 10 (SPY RSI significantly higher → SPY has been relatively overbought, QQQ relatively oversold → tilt toward QQQ, 0.3/0.7). If the difference is within [-10, 10] → equal weight (0.5/0.5). The hypothesis is that the RSI differential between two correlated ETFs mean-reverts: when one becomes relatively relatively more expensive (higher RSI), it may revert, and tilting toward the relatively cheaper one (lower RSI) captures this edge. This family has not been extensively tested in the graveyard."}

--- strategy.py ---
def candidate_strategy(dates, closes, params):
    rsi_period = params.get("rsi_period", 14)
    
    weights = []
    
    for i in range(len(dates)):
        spy_closes = closes["SPY"][:i+1]
        qqq_closes = closes["QQQ"][:i+1]
        
        if i >= rsi_period:
            # Compute RSI for SPY
            spy_changes = [spy_closes[j] - spy_closes[j-1] for j in range(1, i+1)]
            spy_gains = sum(max(c, 0) for c in spy_changes[-rsi_period:])
            spy_losses = sum(max(-c, 0) for c in spy_changes[-rsi_period:])
            spy_avg_gain = spy_gains / rsi_period
            spy_avg_loss = spy_losses / rsi_period
            if spy_avg_loss == 0:
                spy_rsi = 0
            else:
                spy_rs = spy_avg_gain / spy_avg_loss
                spy_rsi = 100 - (100 / (1 + spy_rs))
            
            # Compute RSI for QQQ
            qqq_changes = [qqq_closes[j] - qqq_closes[j-1] for j in range(1, i+1)]
            qqq_gains = sum(max(c, 0) for c in qqq_changes[-rsi_period:])
            qqq_losses = sum(max(-c, 0) for c in qqq_changes[-rsi_period:])
            qqq_avg_gain = qqq_gains / rsi_period
            qqq_avg_loss = qqq_losses / rsi_period
            if qqq_avg_loss == 0:
                qqq_rsi = 0
            else:
                qqq_rs = qqq_avg_gain / qqq_avg_loss
                qqq_rsi = 100 - (100 / (1 + qqq_rs))
            
            # RSI difference: if SPY RSI > QQQ RSI, tilt toward QQQ (mean reversion)
            # if QQQ RSI > SPY RSI, tilt toward SPY
            rsi_diff = spy_rsi - qqq_rsi
            
            if rsi_diff < -10:  # QQQ RSI significantly higher than SPY RSI → tilt SPY
                weights.append({"SPY": 0.7, "QQQ": 0.3})
            elif rsi_diff > 10:  # SPY RSI significantly higher than QQQ RSI → tilt QQQ
                weights.append({"SPY": 0.3, "QQQ": 0.7})
            else:  # RSI differences are close → equal weight
                weights.append({"SPY": 0.5, "QQQ": 0.5})
        else:
            weights.append({"SPY": 0.5, "QQQ": 0.5})
    
    return weights