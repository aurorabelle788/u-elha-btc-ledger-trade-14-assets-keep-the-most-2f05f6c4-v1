# Strategy: momentum-and-dip swing bot

## The game

The bot starts with 1 BTC of paper money and trades ETH, SOL and RAY
against BTC on 15-minute candles. Every trade pays a 0.3% fee and must be
at least 20% of total holdings; an order fills at the open of the asset's
next candle. The score is **final BTC × (1 − worst drawdown)**, so a
strategy that gains 5% while suffering a 5% drawdown scores the same as
holding BTC outright — drawdown control matters exactly as much as gains.
There is no shorting: the only defence in a falling market is to be out
of it, in BTC.

## How it decides

One position per asset, at most three at once, each entry 30% of total
holdings. No entry before 96 bars (24h) of history, none in the window's
last 12 steps.

**Entries** (buy 30%):

1. **Momentum.** The asset's 24-bar (6h) return is over +1% *and* its
   12-bar (3h) return is positive. On the practice window this was the
   strongest signal: forward 12-bar returns after it averaged about
   +1.1% with two-thirds of cases beating the 0.3% fee, and forward
   24-bar returns about +2.0%.
2. **Dip inside an uptrend.** The close is at least 2% below its 96-bar
   high, RSI(14) is under 45, *and* the close is still above its 48-bar
   average. Dips only pay when the trend is still up: buying dips in a
   downtrend is catching a falling knife, so the 48-bar average gates it.
   (A deeper 7.5% capitulation rule was tested and dropped: it never
   fired on the practice window and lost money on every downtrend
   stress test.)

**Exits** (sell 100%, the whole position):

- **Stop-loss:** 3% under the fill price.
- **Momentum reversal:** the 24-bar return falls under −2.5%.
- **Time:** 48 bars (12h) held — positions are not left to drift through
  a regime change.
- After an exit the same asset rests 16 bars before it may re-enter,
  which stops whipsaw re-buys.

## What it does not do

- No fitted schedule and no memorised prices: every decision is a
  function of the candles seen so far, so the same logic runs unchanged
  on the unseen final window. (Fitted schedules were the lesson of the
  earlier btc-race entries: dev gains of +$106 did not reproduce live.)
- No leverage, no martingale, no averaging down: one entry per asset,
  fixed 30% size, fixed exits.
- No randomness, no clock, no network, no environment: the two graded
  runs always give identical answers.

## Position tracking

The bot mirrors the replay's ledger in exact integer pBTC math (BTC
balance, quantities, pending orders), so it knows its own total holdings
and never asks for a buy the replay would reject for insufficient BTC.
A pending order is treated as filled exactly when the asset's next line
arrives one step later, at that candle's open — the fill price the
stop-loss is measured from.

## Backtests (practice window, 2026-12-01–04, 288 steps)

Run against the kit's frozen practice dataset with an exact integer
replay of the house engine, plus three stress windows (the practice
returns inverted into a downtrend, and three return-shuffled
zero-drift windows):

| window | final BTC | worst drawdown | score | trades |
| --- | --- | --- | --- | --- |
| practice | 1.0596 | 1.68% | 1.0418 | 8 |
| inverted (downtrend) | 0.9899 | 1.30% | 0.9770 | 6 |
| shuffled, zero drift (seed 7) | 1.0154 | 1.34% | 1.0017 | 15 |
| shuffled, zero drift (seed 21) | 0.9901 | 2.65% | 0.9638 | 12 |
| shuffled, zero drift (seed 42) | 0.9908 | 2.65% | 0.9646 | 14 |

For comparison on the same window: buy-and-hold ETH 100% scores 1.0689
on practice — but 0.8166 on the inverted window (final 0.9077, drawdown
10.04%); holding BTC scores 1.0000 but takes no prize (no trade). This
bot gives up some of the uptrend to keep the downtrend survivable: its
worst regime in testing is 0.964, against buy-and-hold's 0.79–0.84.

## Parameters

All round numbers, deliberately few: momentum 24-bar > +1% with
12-bar > 0; dip ≥ 2% under the 96-bar high with RSI(14) < 45 and close
above the 48-bar average; buy 30%; stop-loss 3%; reversal exit at
24-bar < −2.5%; max hold 48 bars; 16-bar cooldown; no entries in the
last 12 steps. Neighbouring parameter values score within ~0.005 of
each other on every test window, so the result is not balanced on a
knife-edge value.
