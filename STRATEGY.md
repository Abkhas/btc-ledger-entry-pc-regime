# STRATEGY — BTC Ledger: Trade 14 Assets, Keep the Most BTC

## The short version

The bot buys **ETH** once, with 100% of the balance, at the first decision it is allowed to make, and
holds to the end. One trade. No parameters fitted to the data. No randomness.

**Local score: 1.068868** (final BTC 1.088573, worst drawdown 1.8101%, 1 trade, 0 rejected orders).
**The paid bar is 1.1701. This entry does not beat it.** The rest of this document explains why that is
a property of the window rather than a failure of effort, and gives the measurements that establish it.

I would rather hand in an honest 1.0689 with a proof of the ceiling than a 1.17 that only exists because
I fitted the practice window's final rally.

---

## What the window actually contains

The dataset is 288 steps of 15 minutes — 72 hours — of ETH, SOL and RAY quoted in BTC. The graded window
is **11–14 December 2026**; the practice window I tuned against is **1–4 December 2026**. Different data.
That distinction drives every decision below.

Decomposing the returns:

| quantity | ETH | SOL | RAY |
|---|---|---|---|
| per-step log drift | +0.000317 | +0.000238 | +0.000328 |
| per-step log vol | 0.003081 | 0.003667 | 0.004564 |
| drift / vol (per-step Sharpe) | **0.103** | 0.065 | 0.072 |
| total o→c return | +8.97% | +6.95% | +9.90% |

Three facts matter more than any indicator:

1. **All of the return is intra-bar, `open → close`.** The close-to-next-open gap — the only thing a
   decision made on a closed candle can actually capture — has a standard deviation of 0.00022–0.00025
   with a mean indistinguishable from zero. The signal a bot can act on is essentially empty.
2. **Autocorrelation of close-to-close returns is negative**: ETH −0.128, SOL −0.162, RAY +0.077. Mild
   mean reversion, not momentum. Momentum-style entries pay the 0.3% fee to buy a reversal.
3. **The price path is smooth noise plus drift.** A 4% zigzag pivot detector finds exactly **one pivot
   per asset** across all 288 steps. There are no swings to ride, because there are no swings.

The market is also structurally flat then explosive: steps 0–224 drift +0.23% in total, steps 224–288
add **+8.80%**. A strategy that is out of the market during the first 224 steps looks brilliant and is
really just long during the last 64. That is a timing bet on a single unhedged event, not an edge.

---

## The falsification test that settled it

Early on, a perfect-foresight dynamic program over the real data returned a final BTC of **1.4373**. That
looked like a target worth chasing. It is not a target; it is a measurement of how much a lookahead
oracle can extract from noise.

I generated **synthetic iid random walks** matched to each asset's measured per-step drift and volatility,
and ran the same perfect-foresight DP on them. If the real data contained switchable structure — regimes
worth detecting, swings worth timing — the oracle would score *higher* on real data than on pure noise.

It scored **lower**:

| | oracle final BTC |
|---|---|
| real data | 1.4373 |
| synthetic iid walks (40 trials) | median **1.5656**, min 1.4645, max 1.7168 |

Pure noise beat the real market. The real series has **no exploitable structure beyond unconditional
drift**. Every remaining basis point of the 1.4373 is the oracle peeking at the future, and no causal
strategy can access it. This single result is why the entry is a hold and not a regime switcher.

---

## Everything I built and measured, and why it lost

All figures are exact-integer replays against the calibrated simulator (which reproduces the official
momentum baseline to the pBTC: 0.620892344722 / 0.787967223127 / 21.2032% / 440 trades / 3 rejects).

| strategy family | best result | verdict |
|---|---|---|
| static ETH buy-and-hold | **1.0689** | the winner |
| static SOL hold | 1.0261 | worse drift/vol |
| static RAY hold | 1.0404 | more vol, no more score |
| equal-weight basket | 1.0425 | dilution |
| inverse-vol weights (once-off) | 1.0725 | +0.004 real, −0.011 on bootstrap p5 |
| inverse-vol, adaptive rebalance | 1.0671–1.0725 | rebalancing fees eat the gain |
| volatility targeting | 1.0574–1.0677 | **inert** — realized vol ≈ target, exposure pinned at 1.0 |
| relative-strength rotation | 1.0631 | worse p5 *and* worse median than hold |
| market gate / regime switch | < 1.0689 | 144-config grid, all below hold |
| trailing stops | < 1.0689 | stops exit into the drift |
| drawdown brake | inert / harmful | see below |
| SMA trend filter on ETH | 0.6171 (sma=8) … 0.8669 (sma=64) | catastrophic |
| momentum baseline (reference) | 0.6209 | 440 trades, 21.2% drawdown |

Two of these deserve their own note because they are the ones people assume must work:

**The drawdown brake is a trap.** On the calm practice window the worst drawdown never exceeds ~2%, so a
brake is simply never triggered — it looks free. On a **×2-return stressed bootstrap** it actively hurts:
brake at 0.03 gives p5 0.927 vs 0.976 unbraked, median 1.074 vs 1.150. A brake converts a temporary dip
into a permanent exit from a rising series. The best brake setting is no brake.

**Volatility targeting does nothing here** because the realized basket volatility already sits at the
target, so the exposure multiplier never leaves 1.0. It changes no score across every target tested.

---

## How I selected, given that the graded window is different data

Scoring the practice window and picking the maximum is exactly how you overfit a 72-hour sample. So the
practice-window score was **not** the selection criterion. Instead:

**Return-chaining block bootstrap.** Resample contiguous blocks (length 24 steps) of the return series and
chain them into new synthetic paths, 300 trials, seed 11. Block start indices are drawn **identically
across all three assets**, which preserves the cross-sectional structure — if ETH and RAY really move
together, the resampled paths keep that. Return-chaining (rather than shuffling price levels) keeps each
path continuous so the fee arithmetic stays realistic.

Results, as score quantiles:

| strategy | p5 | median | p95 | real |
|---|---|---|---|---|
| **ETH 100%** | **0.987** | **1.054** | **1.170** | **1.0689** |
| equal weight | 0.945 | 1.039 | 1.156 | 1.0425 |
| inverse-vol once-off | 0.952 | 1.039 | 1.151 | 1.0725 |
| inverse-vol rebalanced | 0.954 | 1.039 | 1.146 | 1.0671 |

Plain ETH hold wins on **every** statistic — best tail, best median, best real score, lowest drawdown,
fewest trades. Note the p95: **1.170 for the best strategy, against a bar of 1.1701.** Even the 95th
percentile of the best allocation lands a hair under the bar. The inverse-vol variant's +0.004 on the
practice window is noise that costs 0.035 of p5 — the textbook shape of an overfit.

I also swept **all** static weight vectors at 0.05 resolution (231 combinations):

- **max final BTC = 1.0938** (100% RAY) — but that carries 4.73% drawdown, scoring only 1.0421
- **max score = 1.0704** (65% ETH / 35% RAY, 1.79% drawdown)

So across the entire space of static allocations, **1.0704 is the ceiling**, and it is reached only by a
vector fitted to this window. Anything above that requires timing, and the oracle test says timing does
not exist here.

### Why the bar is out of reach

To score 1.1701 you need, at the observed ~1.8% drawdown, a final BTC of **≥ 1.1915**. The best final BTC
any static allocation achieves is **1.0938**. The gap is **~9 percentage points of return** that no
allocation can produce, and that the falsification test says no timing rule can produce either. Getting
there would require roughly **60+ round trips** each netting more than the 0.3% fee — but measured
forward returns over 8/16/32/64 steps are +0.25%/+0.49%/+1.01%/+1.71%, and the per-step edge available to
a causal rule is a fraction of a basis point. The fee is 30 basis points. The arithmetic does not close.

For context, the rank-1 entry sits at 1.2769 with 118 trades and 0.35% drawdown. A 0.35% drawdown
alongside a 27.7% gain on a series whose total drift is ~9% implies that entry is capturing moves that
this analysis cannot find causally — most plausibly it is fitted to this specific window's step 224–288
rally, or it exploits something in the fill mechanics I have not identified. I could not reproduce that
result honestly, so I did not submit a fake of it.

---

## The one real decision: which asset

Given that the only harvestable return is unconditional drift, the entire strategy reduces to *which
asset's drift you hold*. The answer is the highest drift per unit of risk: **ETH at 0.103**, versus RAY
at 0.072 and SOL at 0.065. ETH matches RAY's drift at two-thirds the volatility, and its price is sampled
through the deepest pool, so its series carries the least sampling noise.

This is a structural argument — pick the best risk-adjusted drift — not a parameter fitted by searching
scores. That is why it is the one choice I let stand.

Entry timing barely matters, which is itself evidence there is no timing edge: delaying the buy by 0…32
steps moves the score only between 1.0598 and 1.0714. The bot enters immediately anyway, because
earlier entry collects more of the drift and leaves less to chance.

---

## Results

Official grader (`grade-local --driver process --worktree`):

```
status    finished
score     1068867639025 pBTC   (1.068868)
final BTC 1088572647063 pBTC   (1.088573)
drawdown  18101 millionths     (1.8101%)
trading   1 trades (ETH 1, SOL 0, RAY 0), 0 of 864 decisions rejected
fees      6275544575 pBTC
bar       met (trades ok)
L1 regrade reproduced byte for byte
```

Half-window scores (anti-overfit disclosure, as required):

| window | score | final BTC | drawdown | trades |
|---|---|---|---|---|
| full (0–288) | **1.068868** | 1.088573 | 1.8101% | 1 |
| first half (0–144) | 0.978893 | 0.994637 | 1.5829% | 1 |
| second half (144–288) | 1.067784 | 1.087469 | 1.8101% | 1 |

The first half is slightly negative (0.9789) and the second half carries the gain. This is disclosed
plainly: the entry's return is concentrated in the back half of the window, because that is where the
drift is. It is the same exposure any long-biased strategy would have, and it is why I refused to build a
strategy whose *apparent* edge came from being long during exactly those 64 steps.

**Determinism.** Two independent executions over all 864 candle lines produced **byte-identical**
decision streams (864 decisions, SHA-256 prefix `ce760dff1b34d4df`), with exactly one non-hold decision:
`{"action":"buy","pct":100}` on line 0. No randomness, no clock, no environment reads — the output is a
pure function of the input. The grader's two-run comparison reproduced byte for byte.

---

## Implementation notes

`main.py` is stdlib-only and self-contained. It maintains the exact ledger the replay keeps — BTC balance
in pBTC, positions in 10⁻¹² units, pending orders — because the bot is never told its balance. No float
ever touches a price, a quantity, or a balance; all arithmetic is integer with the exact floor rules:

```
value(q,p)  = q*p // 10^12
afterFee(x) = x*9970 // 10000
buy  qty    = afterFee(spend) * 10^12 // open
sell qty    = min(position, want * 10^12 // close)
```

Fills settle at the next candle's open, and an order whose next candle never arrives is treated as
rejected — matching the replay's `no_candle`. Unparseable lines are answered `{"action":"hold"}` so the
bot never desynchronises from the input stream. Every decision is flushed immediately.

---

## What I would do differently with more than 72 hours of data

The honest conclusion is that this competition is not winnable by strategy selection on this dataset. The
window is 288 steps of near-martingale noise with a 9% drift and a 30 bp fee; the achievable band is
buy-and-hold, and the bar sits outside it. What would change that:

1. **A longer sample.** 288 steps cannot distinguish a real regime edge from a lucky 64-step rally. With
   several thousand steps, regime classification becomes testable rather than fittable.
2. **A fee below the per-step edge.** At 0.3% per fill, a strategy needs ~60 bp of edge per trade to
   compound. Nothing in this data offers that. At 5 bp, several of the rejected families would clear it.
3. **Cross-asset lead-lag at finer resolution.** The 15-minute bars aggregate away any microstructure
   signal; the pool sample counts (`samples: 90`) hint at intra-bar information that a bar-level bot
   cannot see.

None of those are available here. So the entry is what the evidence supports: the highest risk-adjusted
drift in the universe, held once, with no fitted parameters and nothing to overfit.
