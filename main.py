"""Momentum-and-dip swing bot for the make.fun BTC Ledger bounty
(u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4).

Protocol (agent-fun/btc-ledger/v1): one JSON candle line per 15 minutes per
asset on stdin, quoted in BTC (prices are decimal integer strings in pBTC
per whole unit); answer each line with exactly one JSON decision line on
stdout before the next line arrives, then exit on end of input:
  {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}
with N a whole number from 20 to 100. Nothing else is ever written.

The bot starts with 1 BTC of paper money, trades ETH, SOL and RAY against
BTC, pays 0.3% per filled trade, and is scored on final BTC times one minus
its worst drawdown. An order fills at the open of the asset's next candle.

Strategy (see STRATEGY.md for the full reasoning):
  * Momentum entry: the asset's 24-bar (6h) return is over +1% and its
    12-bar return is positive. Buy 30% of total holdings.
  * Dip entry: the close is at least 2% below its 96-bar high, RSI(14)
    is under 45, and the close is still above its 48-bar average (the dip
    is inside an uptrend, not the start of a downtrend). Buy 30%.
  * One position per asset, at most three at once.
  * Exits, whole position (sell 100%): stop-loss 3% under the fill price,
    momentum reversal (24-bar return under -2.5%), or 48 bars (12h) held.
  * After an exit, the same asset rests 16 bars before it may re-enter.
  * No new entries in the last 12 steps of the 288-step window.

Everything is deterministic: no randomness, no clock, no environment, no
network. The only state is the candle history and a mirror of the ledger
(BTC balance, quantities, pending orders) kept in exact integer pBTC math,
so the bot never asks for a buy the replay would reject for insufficient
BTC, and its two graded runs always agree. Diagnostics: none on stdout;
nothing is written to stderr either.
"""

import sys

STEP_MS = 15 * 60 * 1000          # one candle per 15 minutes
PBTC = 10 ** 12                   # pBTC per BTC, and per whole asset unit
START_BTC = 10 ** 12              # the bot starts with 1 BTC
FEE_NUM = 9970                    # a fill keeps 9970/10000 after the 0.3% fee
WINDOW_STEPS = 288                # the final window's published step count

# Strategy parameters (few, round, chosen for robustness, not fitted):
WARMUP = 96                      # bars of history before the first entry
MOM_WINDOW = 24                  # momentum is measured over 24 bars (6h)
MOM_CONFIRM = 12                 # ... and confirmed over 12 bars (3h)
MOM_THRESHOLD = 0.01             # 24-bar return above +1%
DIP_HIGH_WINDOW = 96             # the dip is measured against the 96-bar high
DIP_THRESHOLD = 0.02             # close at least 2% under that high
DIP_RSI = 45                     # ... with RSI(14) under 45
TREND_WINDOW = 48                # the dip must sit above this average
BUY_PCT = 30                     # each entry buys 30% of total holdings
MAX_POSITIONS = 3                # one position per asset, three assets
STOP_LOSS = 0.03                 # exit 3% under the fill price
REVERSAL = 0.025                 # exit when the 24-bar return is under -2.5%
MAX_HOLD = 48                    # exit after 48 bars (12h) held
COOLDOWN = 16                    # bars to rest an asset after an exit
NO_ENTRY_LAST = 12               # no new entries in the window's last steps

HOLD = '{"action":"hold"}\n'


class LedgerMirror:
    """The bot's own copy of the replay's balances, in exact integers.

    A buy's spend leaves the BTC balance only at its fill (at the next
    candle's open); a sell's proceeds arrive the same way. Until then the
    BTC still counts in total holdings, exactly as the replay counts it.
    """

    def __init__(self):
        self.btc = START_BTC
        self.qty = {}            # asset -> quantity in 10^-12 units
        self.latest = {}         # asset -> latest close, pBTC per unit
        self.pending = {}        # asset -> ("buy"|"sell", t, amount)
        # amount is the spend in pBTC for a buy, the quantity for a sell.

    def equity(self):
        total = self.btc
        for asset, q in self.qty.items():
            if q > 0:
                total += (q * self.latest[asset]) // PBTC
        return total

    def pending_buy_spend(self):
        return sum(a for side, _t, a in self.pending.values() if side == "buy")

    def resolve_pending(self, asset, t, open_price):
        """Apply the fill of the order decided on this asset's last line.

        It filled at this candle's open exactly when this is the very next
        step; on any later line the replay rejected it (no candle) and
        nothing changed. Either way the pending order is gone now.
        Returns ("buy", fill price, quantity) or ("sell", fill price,
        quantity) on a fill, else None.
        """
        order = self.pending.pop(asset, None)
        if order is None:
            return None
        side, decided_t, amount = order
        if t != decided_t + STEP_MS:
            return None
        if side == "buy":
            self.btc -= amount
            qty = ((amount * FEE_NUM) // 10000) * PBTC // open_price
            self.qty[asset] = self.qty.get(asset, 0) + qty
            return ("buy", open_price, qty)
        gross = (amount * open_price) // PBTC
        self.btc += (gross * FEE_NUM) // 10000
        left = self.qty.get(asset, 0) - amount
        self.qty[asset] = left if left > 0 else 0
        return ("sell", open_price, amount)


class Bot:
    def __init__(self):
        self.ledger = LedgerMirror()
        self.closes = {}         # asset -> list of close prices (ints)
        self.entry = {}          # asset -> (fill price, step index)
        self.cooldown_until = {}  # asset -> step index before re-entry
        self.step = -1           # index of the step being answered
        self.step_t = None       # close time of the current step

    # -- indicators, all plain floats over exact integer closes -----------

    def _sma(self, closes, n):
        if len(closes) < n:
            return None
        return sum(closes[-n:]) / n

    def _rsi(self, closes, n=14):
        if len(closes) < n + 1:
            return None
        gains = 0.0
        losses = 0.0
        for i in range(len(closes) - n, len(closes)):
            d = closes[i] - closes[i - 1]
            if d > 0:
                gains += d
            else:
                losses -= d
        if losses == 0:
            return 100.0 if gains > 0 else 50.0
        return 100.0 - 100.0 / (1.0 + gains / losses)

    def _return(self, closes, n):
        if len(closes) <= n:
            return None
        return closes[-1] / closes[-1 - n] - 1.0

    # -- orders ------------------------------------------------------------

    def _buy(self, asset, t):
        spend = (self.ledger.equity() * BUY_PCT) // 100
        if spend > self.ledger.btc - self.ledger.pending_buy_spend():
            return HOLD
        self.ledger.pending[asset] = ("buy", t, spend)
        return '{"action":"buy","pct":%d}\n' % BUY_PCT

    def _sell(self, asset, t):
        qty = self.ledger.qty.get(asset, 0)
        if qty <= 0:
            return HOLD
        want = self.ledger.equity()
        sell_qty = (want * PBTC) // self.ledger.latest[asset]
        if sell_qty > qty:
            sell_qty = qty
        if sell_qty <= 0:
            return HOLD
        self.ledger.pending[asset] = ("sell", t, sell_qty)
        self.cooldown_until[asset] = self.step + COOLDOWN
        return '{"action":"sell","pct":100}\n'

    # -- one candle line ---------------------------------------------------

    def decide(self, line):
        try:
            candle = _parse(line)
        except ValueError:
            return HOLD
        if candle is None:
            return HOLD
        asset, t, open_price, close = candle

        if t != self.step_t:
            self.step += 1
            self.step_t = t
        filled = self.ledger.resolve_pending(asset, t, open_price)
        if filled is not None:
            if filled[0] == "buy":
                # The buy filled at this candle's open: that is the entry
                # price the stop-loss is measured from, and this step is
                # when the holding starts.
                self.entry[asset] = (filled[1], self.step)
            else:
                self.entry.pop(asset, None)

        closes = self.closes.setdefault(asset, [])
        closes.append(close)
        self.ledger.latest[asset] = close
        ledger = self.ledger
        held = ledger.qty.get(asset, 0) > 0

        # Exits, for a position this asset holds.
        if held and asset in self.entry:
            fill_price, entry_step = self.entry[asset]
            ret24 = self._return(closes, MOM_WINDOW)
            if close <= fill_price * (1 - STOP_LOSS):
                return self._sell(asset, t)
            if ret24 is not None and ret24 < -REVERSAL:
                return self._sell(asset, t)
            if self.step - entry_step >= MAX_HOLD:
                return self._sell(asset, t)
            return HOLD
        if held or asset in ledger.pending:
            return HOLD

        # Entries, only once warmed up and before the window's last steps.
        if len(closes) < WARMUP:
            return HOLD
        if self.step >= WINDOW_STEPS - NO_ENTRY_LAST:
            return HOLD
        if self.step < self.cooldown_until.get(asset, 0):
            return HOLD
        if sum(1 for q in ledger.qty.values() if q > 0) >= MAX_POSITIONS:
            return HOLD

        ret24 = self._return(closes, MOM_WINDOW)
        ret12 = self._return(closes, MOM_CONFIRM)
        signal = False
        if ret24 is not None and ret12 is not None:
            if ret24 > MOM_THRESHOLD and ret12 > 0:
                signal = True  # momentum: the ratio has risen 1% in 6h
        if not signal:
            high = max(closes[-DIP_HIGH_WINDOW:])
            rsi = self._rsi(closes)
            sma48 = self._sma(closes, TREND_WINDOW)
            if (
                rsi is not None
                and sma48 is not None
                and (high - close) / high >= DIP_THRESHOLD
                and rsi < DIP_RSI
                and close > sma48
            ):
                signal = True  # dip inside an uptrend, not a downtrend
        if not signal:
            return HOLD
        return self._buy(asset, t)


def _parse(line):
    """Parse one candle line; returns (asset, t, open, close) or None."""
    if not line or len(line) > 65536:
        return None
    import json

    try:
        obj = json.loads(line)
    except ValueError:
        return None
    if not isinstance(obj, dict):
        return None
    asset = obj.get("asset")
    t = obj.get("t")
    open_s = obj.get("open")
    close_s = obj.get("close")
    if (
        not isinstance(asset, str)
        or not isinstance(t, int)
        or isinstance(t, bool)
        or not isinstance(open_s, str)
        or not isinstance(close_s, str)
        or len(open_s) > 20
        or len(close_s) > 20
        or not open_s.isdigit()
        or not close_s.isdigit()
    ):
        return None
    open_price = int(open_s)
    close = int(close_s)
    if open_price <= 0 or close <= 0:
        return None
    return asset, t, open_price, close


def main():
    bot = Bot()
    out = sys.stdout
    for raw in sys.stdin:
        line = raw.rstrip("\n")
        out.write(bot.decide(line))
        out.flush()


if __name__ == "__main__":
    main()
