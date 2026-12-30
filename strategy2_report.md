# Strategy 2 — Order-Block-Only XAUUSD Backtest (5m Scalp vs 15m Intraday)

## 1. Blunt verdict first

**No configuration tested here is a deployable, robust edge.** The attractive headline numbers survive neither out-of-sample validation, transaction-cost stress, target-definition changes, nor basic parameter sensitivity.

- **5m baseline (`all_swings`, all contexts):** 835 trades, **+$368.15**, PF **1.183**, max DD **24.48%**. Out-of-sample Aug–Oct: 262 trades, **+$8.27**, PF **1.018**, max DD **46.96%**. That is statistically indistinguishable from zero; an extra **$0.10/oz round-turn** makes OOS **−$17.93**.
- **Best-looking 5m subset (`sweep` context only):** 101 trades, **+$122.99**, PF **1.546**, max DD **17.93%**. OOS: 31 trades, **+$8.70**, PF **1.131**, max DD **20.52%**. Extra **$0.25/oz** leaves OOS **+$0.95**; extra **$0.50/oz** makes it **−$6.80**.
- **15m baseline (`all_swings`, all contexts):** 217 trades, **+$102.27**, PF **1.115**, max DD **45.88%**. OOS: 80 trades, **−$33.69**, PF **0.877**.
- **Sweep vs fakeout filtering did not work as a stable edge:** on 5m, `sweep` looked best; on 15m, `sweep` lost **−$107.83** (PF 0.498). On both timeframes the `none` bucket — excluding recent sweep/fakeout context — was stronger than the supposedly better setups.
- **Using genuinely untapped swing liquidity as TP destroys 5m:** 806 trades, **−$320.79**, PF **0.877**, max DD **132.28%** (account blown). The decent headline numbers rely on targeting *any historical confirmed swing* above/below entry, including levels already traded through.
- **The “valid OB” filters were not proven valuable:** removing displacement/FVG on 15m increased total profit from **+$102** to **+$453** (raw OB), and OOS from **−$34** to **+$259**. That raw variant still had **69.31% total max DD** and PF 1.192, and was found by ablation after seeing baseline results; it is not a validated promotion candidate.

**Bottom line:** Strategy 2 is at best a fragile, small sample of trades around breakeven after costs. There is no justification for risking a $200 account with 1 oz ($/oz P&L) on this version. Treat everything below as diagnostic evidence, not a recommendation to trade.

---

## 2. What was tested and how

### Data and instrument assumptions

- **Instrument:** XAUUSD only.
- **Data source:** Dukascopy historical bid + ask CSVs in `download/`.
- **Period:** first bar `2026-01-01 23:00 UTC`; last bar `2026-10-30 20:55 UTC` (5m) / `20:45 UTC` (15m). That is roughly ten months, not a full year.
- **Bars:** 59,123 on 5m; 19,708 on 15m.
- **Execution prices:** mid-price `(bid+ask)/2` is used only for chart/structure calculations (pivots, like-for-like structure, OB zones). Actual fills use the real historical bid/ask:
  - long entry at ask, long exit at bid;
  - short entry at bid, short exit at ask.
  - This means **spread is already embedded in every primary result**. No additional commission/slippage is in the primary number.
- **Observed Dukascopy spread (ask close − bid close, $/oz):**

| TF | Mean | Median | P90 | P99 | Max |
|---|---:|---:|---:|---:|---:|
| 5m | $0.724 | $0.677 | $0.900 | $2.115 | $9.95 |
| 15m | $0.737 | $0.680 | $0.920 | $2.350 | $9.65 |

- **Sizing/account convention:** fixed 1 oz per trade = assumed 0.01 lot; **$200** initial capital. 100:1 leverage only affects margin, not P&L; margin was not a binding constraint in the baseline. No compounding, no position sizing.
- **Session convention (explicit assumption):** no new entries at/after 20:00 UTC; open trades are forced flat at the last bar before 21:00 UTC (20:55 on 5m, 20:45 on 15m). This also removes Sunday 22:00–23:55 bars. No overnight/weekend carry, swaps, or news blackouts.
- **Holding limits:** 5m scalp max hold 24 bars (2 hours); 15m intraday max hold 32 bars (8 hours), plus the daily close rule.
- **Intrabar ambiguity:** if both SL and TP are inside the same bar, SL is assumed to be hit first. If entry limit and SL are both inside the fill bar, SL is assumed after fill. No tick data exists here to prove the path.
- **Limit-fill assumption:** long fills when ask low ≤ 50% OB level; short when bid high ≥ 50% level. If price gaps through the level at the bar open, the open is used. No queue priority/adverse selection beyond costs.
- **Split:** chronological 70/30 by *time*, not by trade count: **in-sample Jan–Jul 2026**, **out-of-sample Aug–Oct 2026**. Fixed split date `2026-08-01 00:00 UTC` so every variant is compared on the same period.
- **No-lookahead check:** `strategy2_validate.py` truncates the future bars, recomputes ATR/pivots on truncated history, and reruns. Trades exiting before the cutoff were identical:
  - 5m all: 446/446 identical;
  - 5m sweep: 53/53 identical;
  - 15m all: 101/101 identical.

---

## 3. Order block, liquidity, sweep, and fakeout definitions

These are the exact rules in `strategy2_ob_backtest.py`. They were fixed as an operational definition before the reported runs.

### Research basis

SMC/ICT terms have no single canonical mechanical definition. The rules below follow the common “sweep → block → displacement” framework and keep sweep and fakeout as operationally separate events:

- LiquidityScan, *The Core Order Block Validation Rule for SMC Traders*: describes the sequence sweep/liquidity engineering → order block → displacement with a fair value gap as evidence. https://liquidityscan.io/blog/the-core-order-block-validation-rule-for-smc-traders
- Tapeboard, *Liquidity Sweep vs Stop Hunt vs Fakeout*: distinguishes a sweep (liquidity taken) from a fakeout (break that fails and closes back inside). https://tapeboard.com/blog/liquidity-sweep-vs-stop-hunt-fakeout

The key point is that “OB” is not self-defining. A last opposite candle before any up-move is not enough. This test required both displacement and a 3-candle fair value gap before calling the candle a valid OB. We also tested ablations to see whether those conditions mattered.

### Structure and liquidity zones

- Structure is calculated on **mid-price** OHLC.
- Confirmed swing high: `high[j]` is strictly greater than the three highs on each side (`j-3..j-1` and `j+1..j+3`).
- Confirmed swing low: symmetric strict low.
- A pivot is only known at the close of bar `j+3`, so it cannot be used earlier. This is enforced by the no-lookahead test.
- **Active liquidity level:** a confirmed swing high/low that has not yet been traded through since confirmation.
- **Full swing map:** every confirmed swing level, whether already taken or not. This is used for the primary TP map (see Section 4).

### Liquidity events (all determined on bar close)

For an active swing high at price `L`:
- **Sweep high:** `high > L` and `close < L` — intrabar wick through the level, close back inside on the same bar.
- **Break of structure (BOS) high:** `close > L` — level consumed, close beyond it.
- **Fakeout high:** a bar closes above `L` (a BOS), then within the next 3 bars a bar closes back below `L`. The extreme used for stop placement is the highest high from the break bar through the confirmation bar. The level is already consumed at the first break; fakeout is a *late confirmation* label.
- Mirror rules for lows.

Important: sweep and fakeout are **mutually exclusive** in this code. A same-bar wick rejection is a sweep; a close-through followed by a close-back is a fakeout. A fakeout is not knowable until 1–3 bars after the break, so it is a lagging context label.

### Valid order block (OB)

For a **bullish BOS** bar `i`:
1. Find the last **down-close** candle (`close < open`) in bars `i-2` through `i-6` (default `ob_min_offset=2`, searchback 6 bars). This is the candidate bullish OB.
2. **Displacement:** `close[i] - close[ob] >= 1.5 * ATR14[ob]`.
3. **Fair value gap:** at least one bullish 3-candle gap between OB and BOS: some `k` in `ob+2..i` has `low[k] > high[k-2]`.
4. **Context:** look back 6 bars from BOS; find the most recent low-side liquidity event:
   - `sweep` if the latest is a low sweep;
   - `fakeout` if the latest is a low fakeout;
   - `none` if neither.
5. Strictly mirror for bearish OB: last up-close candle before bearish BOS, negative displacement ≥1.5 ATR, bearish FVG (`high[k] < low[k-2]`), high-side sweep/fakeout context.

### Entry, invalidation, SL, TP

- **OB zone:** full candle range `[low[ob], high[ob]]`.
- **Entry:** resting limit at the **50% mean threshold** of the OB range.
- **Freshness:** one fill per OB. If price closes beyond the far side of the OB before fill (close below OB low for bullish; close above OB high for bearish), the OB is invalidated. Unfilled OBs expire after 48 bars on 5m (4h) or 32 bars on 15m (8h).
- **Priority:** one position at a time; oldest live unfilled OB gets first fill check.
- **Stop:** beyond the OB extreme, and if sweep/fakeout context exists, beyond the event extreme as well, with a **0.15 × ATR14[ob]** buffer.
- **Target:** nearest opposing confirmed swing liquidity level that gives at least **1.5R** from fill. Primary `all_swings` map uses any confirmed swing level known before entry (even if previously swept). Stress `untapped` map uses only levels not yet consumed at entry.
- **Exit order:** SL/TP checked on each bar using bid/ask; otherwise time exit at max hold or forced EOD close.

---

## 4. Results — all variants side by side

Net P&L is after actual historical bid/ask spread, in USD for 1 oz. PF = profit factor. DD = max drawdown % of running equity peak, starting from $200.

### 5m (scalping mode)

| Target map | Context | N | WR | Net | PF | Max DD | IS N | IS Net | IS PF | OOS N | OOS Net | OOS PF | OOS DD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all_swings | all | 835 | 37.96% | +368.15 | 1.183 | 24.48% | 573 | +359.88 | 1.234 | 262 | +8.27 | 1.018 | 46.96% |
| all_swings | sweep | 101 | 42.57% | +122.99 | 1.546 | 17.93% | 70 | +114.29 | 1.719 | 31 | +8.70 | 1.131 | 20.52% |
| all_swings | fakeout | 113 | 38.05% | −20.44 | 0.947 | 42.57% | 83 | −21.92 | 0.930 | 30 | +1.48 | 1.020 | 12.30% |
| all_swings | none | 634 | 37.07% | +267.99 | 1.189 | 20.73% | 430 | +260.97 | 1.239 | 204 | +7.02 | 1.021 | 29.17% |
| untapped | all | 806 | 15.01% | −320.79 | 0.877 | 132.28% | 548 | −74.49 | 0.962 | 258 | −246.30 | 0.610 | 137.52% |
| untapped | sweep | 101 | 26.73% | +221.34 | 1.734 | 17.21% | 70 | +239.53 | 2.099 | 31 | −18.19 | 0.783 | 34.57% |
| untapped | fakeout | 111 | 26.13% | −14.37 | 0.967 | 53.12% | 81 | −19.64 | 0.945 | 30 | +5.27 | 1.061 | 16.23% |
| untapped | none | 614 | 11.24% | −528.94 | 0.725 | 222.50% | 413 | −314.61 | 0.784 | 201 | −214.34 | 0.541 | 115.18% |

### 15m (intraday mode)

| Target map | Context | N | WR | Net | PF | Max DD | IS N | IS Net | IS PF | OOS N | OOS Net | OOS PF | OOS DD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all_swings | all | 217 | 42.40% | +102.27 | 1.115 | 45.88% | 137 | +135.96 | 1.220 | 80 | −33.69 | 0.877 | 32.68% |
| all_swings | sweep | 30 | 30.00% | −107.83 | 0.498 | 53.92% | 18 | −34.38 | 0.738 | 12 | −73.45 | 0.121 | 38.77% |
| all_swings | fakeout | 24 | 58.33% | +30.09 | 1.349 | 14.25% | 11 | +20.56 | 1.540 | 13 | +9.53 | 1.197 | 11.45% |
| all_swings | none | 168 | 42.26% | +176.31 | 1.290 | 41.98% | 111 | +144.80 | 1.315 | 57 | +31.51 | 1.215 | 13.46% |
| untapped | all | 214 | 21.03% | +136.63 | 1.121 | 80.35% | 136 | +155.04 | 1.195 | 78 | −18.41 | 0.945 | 41.69% |
| untapped | sweep | 30 | 16.67% | −149.24 | 0.361 | 74.62% | 18 | −76.38 | 0.484 | 12 | −72.86 | 0.149 | 40.23% |
| untapped | fakeout | 24 | 20.83% | −46.88 | 0.657 | 38.32% | 11 | −40.02 | 0.408 | 13 | −6.86 | 0.900 | 18.31% |
| untapped | none | 167 | 21.56% | +323.73 | 1.411 | 70.03% | 110 | +257.11 | 1.434 | 57 | +66.62 | 1.341 | 27.44% |

### What the tables say

- **5m:** only `all_swings` produces many positive trades; `sweep` has the cleanest headline, but OOS edge is only **$0.28/trade** before extra cost and just 31 trades. `fakeout` is negative overall. `none` is not much worse than `all`, meaning the sweep/fakeout context is not carrying the edge.
- **15m:** `sweep` is decisively negative in both IS and OOS. `fakeout` is positive but only 24 trades total. `none` — excluding the event-context OBs — is the strongest 15m bucket (+$176 total, OOS +$31.51), which directly contradicts the idea that sweep/fakeout filtering is the edge. Its total DD is still 41.98%.
- **Untapped liquidity targets** are a disaster on 5m (−$321, 132% DD) and have 70–80% DD on 15m. The “smart TP” only looks viable when using old swing levels as targets, not when requiring genuinely untapped liquidity.
- **15m `untapped/none`** looks superficially great (+$323.73, PF 1.411), but 70.03% total DD, 12-trade losing streak, and its largest single trade is **+$166.52**; excluding the top 3 trades it is **−$34.96**. Not a real edge.

---

## 5. Cost stress: spread is already inside; additional cost kills the edge

Primary `net` already pays historical bid/ask spread. The table below adds **extra $/oz round-turn** on top of spread to approximate commission, slippage, or wider spreads. It is not double-counting spread; it is a stress overlay.

| Variant | Net (spread only) | +$0.10/oz RT | +$0.25/oz RT | +$0.50/oz RT | OOS net (0) | OOS +$0.10 | OOS +$0.25 | OOS +$0.50 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 5m all_swings all | +368.15 | +284.65 | +159.40 | −49.35 | +8.27 | −17.93 | −57.23 | −122.73 |
| 5m all_swings sweep | +122.99 | +112.89 | +97.74 | +72.49 | +8.70 | +5.60 | +0.95 | −6.80 |
| 15m all_swings all | +102.27 | +80.57 | +48.02 | −6.23 | −33.69 | −41.69 | −53.69 | −73.69 |
| 15m all_swings none | +176.31 | +159.51 | +134.31 | +92.31 | +31.51 | +25.81 | +17.26 | +3.01 |
| 15m untapped none | +323.73 | +307.03 | +281.98 | +240.23 | +66.62 | +60.92 | +52.37 | +38.12 |

OOS break-even extra cost per trade (OOS net ÷ OOS trades): 5m all **$0.03/oz**, 5m sweep **$0.28/oz**, 15m all negative already, 15m none **$0.55/oz**, 15m untapped none **$1.17/oz**.

Also, the historical spread drag itself is large relative to the gross edge:

| Variant | Spread drag proxy (total) | Per trade | Approx. net before spread |
|---|---:|---:|---:|
| 5m all_swings all | $601.79 | $0.721 | +$969.94 |
| 5m all_swings sweep | $70.34 | $0.696 | +$193.32 |
| 15m all_swings all | $161.77 | $0.745 | +$264.04 |
| 15m all_swings none | $126.73 | $0.754 | +$303.04 |
| 15m untapped none | $130.16 | $0.779 | +$453.89 |

So there is a pre-spread signal in some variants, but trading 1 oz across hundreds of trades at ~$0.72–0.75/oz round-trip spread consumes most or all of it. Account-specific commission and slippage are not known; at $0.25–$0.50/oz round-turn extra (plausible for a retail/ECN setup depending on account type) the OOS results are gone.

---

## 6. Statistical and tail-risk honesty

Bootstrap 95% confidence intervals (5,000 resamples of trade net P&L, OOS):

| Variant | OOS mean P&L/trade | OOS 95% CI mean | Interpretation |
|---|---:|---:|---|
| 5m all_swings all | +$0.032 | [−$0.487, +$0.550] | includes zero |
| 5m all_swings sweep | +$0.281 | [−$1.793, +$2.363] | includes zero |
| 15m all_swings all | −$0.421 | [−$2.074, +$1.252] | includes zero |
| 15m all_swings none | +$0.553 | [−$1.086, +$2.243] | includes zero |
| 15m untapped none | +$1.169 | [−$1.792, +$4.286] | includes zero |

Other diagnostics:
- **Max consecutive losing trades:** 5m all 13; 5m sweep 8; 15m all 8; 15m none 8; 15m untapped none 12.
- **Profit concentration:** 15m all excluding top 3 trades is **−$37.69**; 15m untapped none excluding top 3 is **−$34.96**; 5m all excluding top 5 is still +$157.19, but that is the only one with some breadth.
- **Drawdown vs account:** fixed 1 oz on $200 means typical risk per trade was ~$4.19 on 5m and ~$7.35 on 15m. Total DD 24.5–70% is far above the earlier ≤10% account-risk target; OOS 5m baseline DD 46.96% is far above even the 35% stress threshold.
- **Side/direction:** 5m all long +$197.32 / short +$170.83 (balanced); 15m all long −$22.62 / short +$124.89 (short-only tilt, but ex-post and not stable).
- **Sessions (UTC):** 5m all Asia +$148.72 (310), London +$80.89 (197), LDN/NY +$140.25 (220), NY 16–20 −$1.70 (108). 15m all London morning −$74.31 (32), LDN/NY +$131.03 (67); 15m none London morning −$86.41 (27). Subgroups are small; do not cherry-pick sessions from this sample.
- **Months:** 5m all positive in 7/10 months but OOS Aug −$15.49, Sep −$18.02, Oct +$41.78; 15m all positive in 6/10, OOS Aug −$23.26, Sep +$21.28, Oct −$31.71. The OOS “profit” is one month, not a trend.
- **Exit profile (5m all):** 516 SL (−$2,006.16), 308 TP (+$2,328.72), 10 max-hold (+$48.00), 1 EOD (−$2.41). Average win $7.50 vs average loss $3.88; the edge is thin and hit-rate dependent, so costs and spread widening hurt disproportionately.

---

## 7. Definition ablation and robustness checks

These runs are **not** used to promote a new “best” strategy. They test whether the stated OB validity conditions and parameters are doing real work.

### Order-block validation ablation (target = all_swings, context = all)

| TF | Rule set | N | Net | PF | Total DD | OOS N | OOS Net | OOS PF |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 5m | Baseline (disp ≥1.5 ATR + FVG) | 835 | +368.15 | 1.183 | 24.48% | 262 | +8.27 | 1.018 |
| 5m | No FVG requirement | 1,359 | +418.65 | 1.120 | 41.99% | 427 | −6.63 | 0.992 |
| 5m | No displacement requirement | 987 | +272.48 | 1.115 | 35.83% | 303 | +28.35 | 1.054 |
| 5m | Raw OB (no FVG, no displacement) | 2,000 | +353.64 | 1.070 | 43.50% | 609 | −74.47 | 0.937 |
| 5m | Include OB at offset 1 bar before BOS | 761 | +351.41 | 1.196 | 24.46% | 240 | +20.32 | 1.048 |
| 15m | Baseline (disp ≥1.5 ATR + FVG) | 217 | +102.27 | 1.115 | 45.88% | 80 | −33.69 | 0.877 |
| 15m | No FVG requirement | 389 | +255.44 | 1.160 | 60.62% | 140 | +140.32 | 1.311 |
| 15m | No displacement requirement | 272 | +250.17 | 1.234 | 40.31% | 102 | +68.05 | 1.220 |
| 15m | Raw OB (no FVG, no displacement) | 607 | +453.34 | 1.192 | 69.31% | 212 | +259.21 | 1.419 |
| 15m | Include OB at offset 1 bar before BOS | 197 | +82.04 | 1.102 | 36.38% | 74 | −30.95 | 0.882 |

**Interpretation:** On 5m the filters reduce trade count without improving OOS; raw OB is worse OOS. On 15m the “valid OB” filters **lowered** returns substantially; raw OB had a strong OOS run (+$259.21, PF 1.419, OOS DD 19.89%). But:
- raw OB has **69.31% total DD** and PF 1.192 (below the 1.2 total threshold);
- it was selected by looking at the same data after baseline;
- it still depends on the all-swing target map;
- its OOS average is +$1.22/trade and its OOS bootstrap mean CI was [+$0.06, +$2.34]/trade, so it is not pure noise in this sample — but the total path still had a 69.31% drawdown;
- it was found by looking at the same data after the baseline, so that OOS period is no longer an untouched holdout for the raw-OB variant.

So the rigorous validation rules are not automatically better. Do not confuse “more conditions” with edge.

### One-at-a-time parameter sensitivity (OOS direction)

For each group, six single-parameter changes were tested: `disp_mult` 1.0/2.5 (baseline 1.5), `min_rr` 1.0/2.5 (baseline 1.5), `ob_search_back` 4/8 (baseline 6). No combination search, no promotion.

| TF | Target/context | Configs with positive total | Configs with positive OOS | Total net range | OOS net range |
|---|---|---:|---:|---:|---:|
| 5m | all_swings / all | 5/6 | 3/6 | −249 to +471 | −149 to +67 |
| 5m | all_swings / sweep | 6/6 | 4/6 | +62 to +158 | −9 to +51 |
| 5m | all_swings / none | 5/6 | 2/6 | −290 to +281 | −139 to +4 |
| 5m | untapped / all | 0/6 | 0/6 | −482 to −305 | −254 to −95 |
| 15m | all_swings / all | 6/6 | 2/6 | +38 to +319 | −72 to +68 |
| 15m | all_swings / sweep | 0/6 | 0/6 | −127 to −3 | −73 to −5 |
| 15m | all_swings / none | 6/6 | 5/6 | +53 to +310 | −9 to +109 |
| 15m | untapped / all | 6/6 | 1/6 | +59 to +203 | −48 to +90 |

Key points:
- 5m `untapped/all` is negative under every parameter variation (0/6 OOS positive) and has enormous drawdowns. This is not a target settings artifact; genuinely untapped targets do not work here.
- 15m `sweep` is negative under every variation (0/6 total, 0/6 OOS). Sweep filtering is reliably bad on 15m in this sample.
- 15m `none` is the only group with broad stability (6/6 total positive, 5/6 OOS positive), but it is the *absence* of the requested sweep/fakeout context, and its baseline total DD is 42%. One sensitivity point (`min_rr=1.0`) reaches total DD 12.0% and OOS +$37.50, but that is a post-hoc parameter choice on the same data and its OOS bootstrap CI still includes zero. It cannot be presented as validated.
- 5m `sweep` is the most stable 5m group by sign, but the OOS dollar edge is small and breaks at +$0.50/oz extra cost. Stability of sign on 31 OOS trades is not statistical significance.

---

## 8. Failure modes / why this is not a trading system yet

1. **Cost edge is too thin.** Average trade is $0.44 on 5m baseline, $0.03 in OOS. Historical spread already eats ~$602 of the 5m baseline gross edge. Any real commission or slippage kills the OOS subset.
2. **Tiny effective OOS sample.** 5m sweep OOS has 31 trades; 15m fakeout has 13 OOS trades. That is far too little to separate skill from noise.
3. **Result depends on stale/any-swing TP map.** When requiring still-untapped liquidity levels, 5m collapses and 15m DD explodes. The “smart TP” is not robustly defined.
4. **Sweep vs fakeout filter does not transfer across timeframes.** 5m sweep positive, 15m sweep negative; `none` often better than both. The context label is either not measuring what the theory claims or is dominated by noise.
5. **Displacement + FVG validation did not help 15m.** Raw OB was better OOS; the conditions may be filtering out good trades or introducing late entries. More rules ≠ better edge.
6. **Drawdown is unacceptable for $200.** 24–47% baseline DD (and 70%+ in several variants) against a 10% target; 13 consecutive losses on 5m baseline.
7. **Outlier dependence.** 15m untapped none is half one +$166 trade; 15m all excludes top 3 = negative. A few large wins drive the headline.
8. **No multi-timeframe confirmation was tested in this batch.** The 5m run trades 5m structure/OBs and the 15m run trades 15m structure/OBs. A genuine 15m-structure + 5m-entry confluence variant is still untested and should be a separate pre-registered experiment, not patched on after seeing these results.
9. **Intrabar path and fills are assumptions.** OHLC cannot tell whether TP or SL was touched first; we conservatively assume SL first, but limit fills and stop gaps can still be optimistic. No news/session spread-spike model beyond historical bar bid/ask.
10. **No walk-forward/PBO yet.** The sensitivity grid is exploratory on one data file. Any promotion needs rolling walk-forward, purged/embargoed folds, and a fresh out-of-sample/forward period.

---

## 9. What would be needed before risking money

- Verify actual broker XAUUSD contract size, 0.01-lot mapping, live spread distribution, commission, and swap.
- Pre-register one rule set (preferably the simplest one that survives a fresh unseen period) and test on data not used for any of these choices.
- Require OOS PF ≥1.2, positive net after realistic cost stress, DD ≤10–15%, and ≥100 OOS trades (or accept it is unproven with fewer).
- Test 15m structure + 5m entry separately; do not mix it into the current baseline after the fact.
- Reduce size/risk until forward results justify 1 oz per $200; current fixed sizing risks several percent of equity per trade.
- Keep a live spread/commission log and paper-trade first.

---

## 10. Files and reproducible commands

| File | Purpose |
|---|---|
| `strategy2_ob_backtest.py` | Main Strategy 2 engine, definitions, execution, summaries, cost stress |
| `strategy2_validate.py` | No-lookahead truncation test |
| `strategy2_robustness.py` | OB ablation and one-at-a-time sensitivity |
| `strategy2_deep_stats.py` | Bootstrap, spread drag, concentration, stress overlays |
| `strategy2_make_charts.py` | Builds marked 5m/15m SVG charts |
| `strategy2_charts/strategy2_charts.html` | Viewable marked charts (also m5/m15 SVG) |
| `strategy2_results/all_summaries_m5.json`, `all_summaries_m15.json` | All variant summaries |
| `strategy2_results/deep_stats.json` | Deep diagnostics |
| `strategy2_results/robustness_m5.json`, `robustness_m15.json` | Ablation + sensitivity |
| `strategy2_results/trades_*.csv` | Individual trade lists |
| `strategy2_report.md` | This report |

Commands used:

```bash
python3 strategy2_ob_backtest.py --tf m5 --out-dir strategy2_results
python3 strategy2_ob_backtest.py --tf m15 --out-dir strategy2_results
python3 strategy2_validate.py
python3 strategy2_deep_stats.py
python3 strategy2_robustness.py --tf m5
python3 strategy2_robustness.py --tf m15
python3 strategy2_make_charts.py
```

Chart files: [strategy2_charts/strategy2_charts.html](strategy2_charts/strategy2_charts.html) (open in browser). The charts mark confirmed swing liquidity levels, OB zones, context labels, entries/exits, and SL/TP ticks for illustrative days that include all three context classes.
