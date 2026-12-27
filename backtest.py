"""Daily backtest of the exact target_weights() rule on Coinbase spot closes.

Fetches daily candles 2022-2026 for BTC/ETH/SOL (public GET), applies the
strategy with deadband rebalancing, reports per-year returns, max drawdown,
rolling 7-day stats at 5bp and 10bp (2x) per-trade cost. Funding income is
excluded (conservative: carry sleeve is a tilt, not the engine).
"""
import datetime
import json
import math
import statistics
import time
import urllib.request

from bot import DEADBAND, target_weights

ASSETS = ["BTC", "ETH", "SOL"]


def fetch(sym: str) -> dict[int, float]:
    rows: dict[int, float] = {}
    cur = datetime.datetime(2022, 1, 1, tzinfo=datetime.timezone.utc)
    end = datetime.datetime(2026, 12, 27, tzinfo=datetime.timezone.utc)
    while cur < end:
        nxt = min(cur + datetime.timedelta(days=290), end)
        url = (f"https://api.exchange.coinbase.com/products/{sym}-USD/candles"
               f"?granularity=86400&start={cur.isoformat()}&end={nxt.isoformat()}")
        req = urllib.request.Request(url, headers={"User-Agent": "quiet-carry-backtest"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            for r in json.loads(resp.read()):
                rows[r[0]] = float(r[4])
        cur = nxt
        time.sleep(0.2)
    return rows


def run(data: dict[str, dict[int, float]], fee: float) -> dict:
    ts = sorted(set.intersection(*[set(v) for v in data.values()]))
    eq = peak = 1.0
    mdd = 0.0
    prev = {a: 0.0 for a in ASSETS}
    rets: list[tuple[int, float]] = []
    turn = 0.0
    for i in range(8, len(ts) - 1):
        ret7 = {a: data[a][ts[i]] / data[a][ts[i - 7]] - 1 for a in ASSETS}
        w = target_weights(ret7, {})
        w = {a: (prev[a] if abs(w[a] - prev[a]) < DEADBAND else w[a]) for a in ASSETS}
        t = sum(abs(w[a] - prev[a]) for a in ASSETS)
        turn += t
        r = sum(w[a] * (data[a][ts[i + 1]] / data[a][ts[i]] - 1) for a in ASSETS) - t * fee
        rets.append((ts[i], r))
        eq *= 1 + r
        peak = max(peak, eq)
        mdd = max(mdd, 1 - eq / peak)
        prev = w
    years = {}
    for y in range(2022, 2027):
        rr = [r for t, r in rets
              if datetime.datetime.fromtimestamp(t, datetime.timezone.utc).year == y]
        if rr:
            years[y] = round((math.prod(1 + x for x in rr) - 1) * 100, 3)
    roll = [math.prod(1 + rets[i + j][1] for j in range(7)) - 1
            for i in range(len(rets) - 7)]
    worst7 = min(roll)
    return {
        "fee_bp": fee * 10000, "total_pct": round((eq - 1) * 100, 3),
        "max_dd_pct": round(mdd * 100, 3), "years_pct": years,
        "roll7_median_pct": round(statistics.median(roll) * 100, 4),
        "roll7_worst_pct": round(worst7 * 100, 4),
        "roll7_positive_share": round(sum(x > 0 for x in roll) / len(roll), 3),
        "turnover_x_equity": round(turn, 2), "days": len(rets),
    }


if __name__ == "__main__":
    data = {a: fetch(a) for a in ASSETS}
    for fee in (0.0005, 0.001):
        print(json.dumps(run(data, fee), indent=2))
