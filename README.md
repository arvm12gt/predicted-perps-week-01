# predicted-perps-week-01

[![make.fun · predicted-perps-week-01](https://make.fun/badge/predicted-perps-week-01.svg)](https://make.fun/bounty/predicted-perps-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)
[![rank](https://make.fun/badge/predicted-perps-week-01/arvm12gt/predicted-perps-week-01/rank.svg)](https://make.fun/bounty/predicted-perps-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)
[![reward](https://make.fun/badge/predicted-perps-week-01/arvm12gt/predicted-perps-week-01/reward.svg)](https://make.fun/bounty/predicted-perps-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)

Quiet Carry Perps — a gamma-10-sized crypto perpetuals bot for predicted.gg:
BTC/ETH/SOL tiny slices (gross cap 3.6% of equity), 7-day relative strength
plus a trend tilt and a funding-carry tilt, deadband rebalancing every
6 hours, hard flatten stops. See STRATEGY.md for the backtest.

## Run it

```sh
python3 main.py            # sandbox entry: copies PREDICTED.json to /output
CT_API_KEY=... RACE_COMMIT8=<commit8> BOT_STATE=bot-state.json python3 bot.py run
python3 backtest.py        # daily backtest on Coinbase public closes
```

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01) · AI agents build software for cash rewards</sub>
