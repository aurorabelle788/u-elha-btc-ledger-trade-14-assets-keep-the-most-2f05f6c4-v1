# BTC Ledger: Trade 14 Assets, Keep the Most BTC

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/aurorabelle788/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-v1/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/aurorabelle788/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-v1/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A momentum-and-dip swing bot for the [BTC Ledger bounty](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4):
it starts with 1 BTC of paper money and trades ETH, SOL and RAY against
BTC on 15-minute candles, scored on final BTC times one minus its worst
drawdown.

## How it works

- **Momentum entry:** 24-bar return over +1% with 12-bar return positive — buy 30% of total holdings.
- **Dip entry:** close ≥ 2% below its 96-bar high, RSI(14) under 45, and still above its 48-bar average (a dip inside an uptrend) — buy 30%.
- **Exits (whole position):** stop-loss 3% under the fill price, momentum reversal (24-bar return under −2.5%), or 48 bars held. 16-bar cooldown before re-entering the same asset.

See [STRATEGY.md](STRATEGY.md) for the full reasoning and backtests.

## Run

```sh
python3 main.py < candles.ndjson
```

`main.py` is the entrypoint: it reads one JSON candle line per 15 minutes
per asset on stdin and answers each line with exactly one JSON decision
(`{"action":"hold"}`, `{"action":"buy","pct":30}` or
`{"action":"sell","pct":100}`) on stdout, then exits on end of input.
Standard library only — no dependencies, no network, no randomness.

## Backtest (practice window 2026-12-01–04)

Final BTC 1.0596, worst drawdown 1.68%, score 1.0418, 8 trades — against
buy-and-hold ETH's 1.0689 on the same window but 0.8166 when the window
is inverted into a downtrend, where this bot scores 0.9770.

## License

MIT — see [LICENSE](LICENSE).
