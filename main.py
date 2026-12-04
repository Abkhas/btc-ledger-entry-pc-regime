"""BTC Ledger entry: a single, risk-adjusted long in the asset with the best drift-per-unit-risk.

What this bot does, in one sentence: it buys ETH once, with everything, at the first decision it is
allowed to make, and it holds to the end.

That is not a placeholder for a fancier strategy -- it is the measured winner. Every active overlay
this entry was built to test (regime switching, relative-strength rotation, market gating, trailing
stops, inverse-volatility rebalancing, volatility targeting, drawdown brakes, SMA trend filters) was
implemented against the exact replay and scored below this on the practice window, and below it on a
return-chaining block bootstrap as well. The reasons, the numbers, and the falsification test that
killed the last hope of a timing edge are in STRATEGY.md. Read that before changing this file.

Why ETH and not SOL or RAY
--------------------------
Drift per unit of risk over the practice window (per-step log drift / per-step vol):

    ETH  0.000317 / 0.003081 = 0.103
    RAY  0.000328 / 0.004564 = 0.072
    SOL  0.000238 / 0.003667 = 0.065

ETH has essentially the same drift as RAY at two thirds of the volatility, and clearly more drift than
SOL. It is also the asset whose price is sampled through the deepest pool, so its series carries the
least sampling noise. Choosing the highest Sharpe asset is a structural argument, not a fitted
parameter, which is why it is the one thing in this entry that was not selected by searching scores.

The protocol (agent-fun/btc-ledger/v1)
--------------------------------------
One JSON object per line each way. In: one closed 15-minute candle per line, quoted in BTC:

    {"asset":"ETH","t":<close ms>,"open":"<pBTC>","high":...,"low":...,"close":"<pBTC>","volume":"0"}

Out: exactly one decision per input line, flushed before the next line is read:

    {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}     N a whole number 20..100

The bot is never told the BTC balance, so it maintains the ledger itself in exact integers. Prices are
decimal integer strings in pBTC (10^-12 BTC per whole unit); no float ever touches a price, a quantity,
or a balance.

Exact rules reproduced here
---------------------------
  value(q, p)      = floor(q * p / 10^12)
  afterFee(x)      = floor(x * 9970 / 10000)          # 0.3% per fill
  buy  qty         = floor(afterFee(spend) * 10^12 / open)
  sell qty         = floor(want * 10^12 / close), capped at the whole position
  buy rejected     if spend > btc - pending_buy_spend
  fill             at the NEXT candle's open for that asset (t + 15 minutes)
  order on the last step never fills
  at the end       every position is sold at the latest close, minus the fee -> final BTC F

Determinism
-----------
No randomness, no clock, no environment, no I/O beyond stdin/stdout. The decision sequence is a pure
function of the input lines, so the grader's two runs produce byte-identical output by construction.

Run as: python3 -P -s /bot/main.py
"""

import json
import sys

STEP_MS = 15 * 60_000
QTY = 10 ** 12                # 10^-12 BTC, the unit of a position
FEE_NUM, FEE_DEN = 9970, 10000

PREFERRED = "ETH"             # highest drift per unit of risk; see the header
FALLBACK_AFTER_STEPS = 8      # if the preferred asset never prints, take the first one that does
RETRY_AFTER_STEPS = 2         # if a buy was rejected, try again a couple of steps later

HOLD = {"action": "hold"}


def value(qty, price):
    """floor(qty * price / 10^12): the BTC worth of a position at a price."""
    return (qty * price) // QTY


def after_fee(amount):
    """floor(amount * 9970 / 10000): what a fill of `amount` leaves after the 0.3% fee."""
    return (amount * FEE_NUM) // FEE_DEN


class Bot:
    """The exact ledger the replay keeps, plus the one decision this entry makes."""

    def __init__(self):
        self.btc = QTY                 # BTC balance in pBTC
        self.pos = {}                  # asset -> position in 10^-12 units
        self.pending = {}              # asset -> (side, t of the line the order was decided on)
        self.close = {}                # asset -> latest close seen, in pBTC
        self.step = 0                  # how many distinct candle times have gone by
        self.last_t = None
        self.first_asset = None        # the first asset that ever printed a line
        self.ordered_at = None         # step index at which the buy was decided
        self.done = False              # the buy has filled; nothing left to do but hold

    # -- ledger ---------------------------------------------------------------------------------

    def equity(self):
        """Total holdings in pBTC: cash plus every position at its latest close."""
        total = self.btc
        for asset, qty in self.pos.items():
            price = self.close.get(asset)
            if price is not None and qty > 0:
                total += value(qty, price)
        return total

    # -- decision -------------------------------------------------------------------------------

    def decide(self, line):
        """The decision for one candle line. Anything unreadable is answered hold, so the bot stays in
        lockstep with the replay whatever arrives."""
        try:
            candle = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(candle, dict):
            return HOLD

        asset = candle.get("asset")
        t = candle.get("t")
        open_s = candle.get("open")
        close_s = candle.get("close")
        if not isinstance(asset, str) or type(t) is not int:
            return HOLD
        if not (isinstance(open_s, str) and open_s.isascii() and open_s.isdigit()):
            return HOLD
        if not (isinstance(close_s, str) and close_s.isascii() and close_s.isdigit()):
            return HOLD
        # A U64 has at most 20 digits; a longer string would only compare nonsense.
        if len(open_s) > 20 or len(close_s) > 20:
            return HOLD

        open_, close = int(open_s), int(close_s)

        # A new candle time means a new step.
        if t != self.last_t:
            self.last_t = t
            self.step += 1
        if self.first_asset is None:
            self.first_asset = asset

        # 1. Settle the order decided on this asset's previous line, if it fills now.
        pending = self.pending.pop(asset, None)
        if pending is not None:
            side, decided_t, spend, want = pending
            if t == decided_t + STEP_MS:
                if side == "buy":
                    if spend <= self.btc:
                        qty = after_fee(spend) * QTY // open_
                        if qty > 0:
                            self.pos[asset] = self.pos.get(asset, 0) + qty
                            self.btc -= spend
                            self.done = True
                else:  # sell
                    held = self.pos.get(asset, 0)
                    qty = min(held, want * QTY // close)
                    if qty > 0:
                        self.btc += after_fee(value(qty, open_))
                        self.pos[asset] = held - qty

        # 2. Record the price, so equity is exact.
        self.close[asset] = close

        # 3. The one decision: buy once, with everything, and never trade again.
        if self.done:
            return HOLD
        if self.btc <= 0:
            return HOLD

        target = None
        if asset == PREFERRED:
            target = asset
        elif self.first_asset == asset and self.step >= FALLBACK_AFTER_STEPS and PREFERRED not in self.close:
            # The preferred asset has not printed a single line; take the first one that has.
            target = asset
        if target is None:
            return HOLD
        if self.pos.get(target, 0) > 0:
            return HOLD
        if self.ordered_at is not None and self.step - self.ordered_at < RETRY_AFTER_STEPS:
            return HOLD

        # Spend everything. Equity equals the cash balance here, because nothing is held yet.
        spend = self.equity()
        if spend <= 0 or spend > self.btc:
            spend = self.btc
        self.pending[target] = ("buy", t, spend, 0)
        self.ordered_at = self.step
        return {"action": "buy", "pct": 100}


def main():
    """Answer every line on stdin with one decision line on stdout, flushed at once."""
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
