# Quiet Carry Perps — strategy and dev gates

Scoring is annualized MPPM(gamma=10) over UTC daily splits, paid places
require MPPM > 0. Gamma 10 punishes variance hard, so the book is sized
tiny: gross cap 3.6% of equity across BTC/ETH/SOL perps, per-asset cap
1.4%, clips of at most 0.6% of equity per asset per 6-hour tick, deadband
0.3% before rebalancing. A liquidation scores the floor (-100); at this
size liquidation is unreachable barring a venue error.

Signal (target_weights in bot.py):
- 7-day relative strength across the three assets (market-neutral core,
  weight 0.7 of a ±1.4% clip on (r7_i - mean) * 0.25);
- trend tilt r7_i * 0.05;
- funding carry tilt: short into positive funding / long into negative,
  at most ±0.3% per asset, only when |funding_8h| > 0.005%.

Risk stops: flatten + 24h halt if equity drawdown from peak > 0.4%;
flatten if the UTC day's loss > 0.25%; flatten in the last 6 hours before
the deadline to lock the curve. Every race order is tagged
mf1.<commit8>.<n>; planned fills are the entry clips plus rebalances and
the final flatten, comfortably above the 10-fill gate if signals move at
all, with 100% tagged orders (the bind order is excluded by the venue).

## Backtest (backtest.py, Coinbase daily closes 2022-2026, funding excluded)

Exact target_weights rule, deadband rebalancing, 1,813 days:

| cost | total | max DD | 2022 | 2023 | 2024 | 2025 | 2026 | roll-7d median | roll-7d worst | pos 7d |
|---|---|---|---|---|---|---|---|---|---|---|
| 5bp | +3.70% | 1.15% | +1.16% | +1.35% | +0.49% | -0.42% | +1.08% | 0.0000% | -0.56% | 50.1% |
| 10bp (2x) | +3.03% | 1.41% | +1.02% | +1.23% | +0.34% | -0.56% | +0.98% | -0.0022% | -0.57% | 48.6% |

Four trading gates, honestly:
1. Multiple windows incl. down/chop: 4 of 5 calendar years positive
   (2022 bear and 2023 chop both positive; 2025 negative). Not all
   windows positive — stated, not hidden.
2. Max drawdown 1.15% over five years at race size; worst rolling
   7-day window -0.56%. A one-week race drawdown above 1% would need a
   move far outside the backtest's worst week.
3. Positive at 2x fees: yes (+3.03% total, same year pattern).
4. Live trade count vs dev: live ticks every 6h with the same deadband;
   expected order count is the same order as the daily backtest's
   rebalances (turnover 13.0x equity over 5 years, i.e. tiny clips).

The honest expectation: median rolling week is about flat; the edge is
variance control. Under gamma=10 a flat-to-slightly-positive week with
near-zero daily swings beats a loud week, and the paid line is MPPM > 0.
