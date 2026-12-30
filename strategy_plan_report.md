# Four Pre-Registered XAUUSD Strategies — Walk-Forward Report

**Scope:** 5m scalping and 15m intraday only, XAUUSD, Dukascopy bid/ask OHLC.  
**Test windows:** train 2024–2025, out-of-sample Jan–Oct 2026, locked holdout Nov 1–Dec 29 2026.  
**Data source:** Dukascopy bid/ask; no synthetic mid-price fills, no double-counted spread, no commission in the primary result.  
**Last updated:** 2026-12-30

---

## 1. Verdict first

**None of the four strategies passed the promotion gates. There is no validated “high win-rate” gold strategy in this work.**

- **No strategy made money across the full 2024–2026 test after real bid/ask spread except one fragile cell:** 15m London ORB was **+$123.45** overall (PF **1.031**, AvgR **+0.028**) on fixed 1 oz, but it lost in OOS (**−$216.58**) and holdout (**−$83.85**), its overall bootstrap 95% mean CI includes zero **[−$1.96, +$2.56]/trade**, excluding its top 3 trades turns it to **−$164.58**, and adding $0.50/oz turns it to **−$93.05**. That is not an edge.
- **No strategy reached a high win rate.** Overall win rates were **37.83%–44.05%**. The intended high-win-rate mean-reversion idea was only **39.74%** (5m) and **44.04%** (15m), and it lost in **every** period and timeframe. The highest holdout win rate was 57.14% on **21 trades** (5m ORB); that is a tiny sample, outlier-dependent, and contradicts 22 months of losing results.
- **Fixed 1 oz on a $200 account is not tradeable.** Average stop risk was **1.96%–10.29%** of starting capital per trade, with worst-case single-trade risk of **18.86%–54.63%**. Several equity curves went negative (account bust) even though position sizing was only 1 oz. Switching to a theoretical 0.5% fixed-fractional model improves the drawdowns but does not create a robust edge.
- **The apparent holdout winners are noise / regime luck, not validation:**
  - 5m sweep reversal: holdout **+$65.63** on **11 trades** (WR 54.55%, PF 2.49), bootstrap CI **[−$3.50, +$17.38]**, excluding top 3 trades **−$18.99**; it lost **−$67.50** in train and **−$65.31** in OOS.
  - 5m London ORB: holdout **+$104.78** on **21 trades** (WR 57.14%, PF 1.95), bootstrap CI **[−$3.06, +$13.55]**, excluding top 5 trades **−$48.99**; it lost **−$103.43** in train and **−$288.91** in OOS.
  - 15m trend pullback: holdout **+$99.45** on **32 trades** (WR 50.00%, PF 1.51), bootstrap CI **[−$3.02, +$9.09]**, excluding top 3 trades **−$1.96**; train was **+$220.31** but OOS was **−$755.46**.
- **Do not trade these rules live on the $200 account.** The burden of proof is now on a genuinely fixed forward sample with at least 100 trades per promoted variant, positive after all costs, and stable across regimes — none of these qualify.

---

## 2. Data and verification

### 2.1 Periods and coverage

| Period | Timeframe | Bars (merged bid/ask) | First bar UTC | Last bar UTC | Mean spread ($/oz) | Median | P90 | P99 |
|---|---|---:|---|---|---:|---:|---:|---:|
| Train 2024–2025 | 5m | 142,097 | 2024-01-01 23:00 | 2025-12-31 21:55 | 0.503 | 0.460 | 0.700 | 1.130 |
| Train 2024–2025 | 15m | 47,371 | 2024-01-01 23:00 | 2025-12-31 21:45 | 0.511 | 0.460 | 0.710 | 1.260 |
| OOS Jan–Oct 2026 | 5m | 59,123 | 2026-01-01 23:00 | 2026-10-30 20:55 | 0.724 | 0.677 | 0.900 | 2.115 |
| OOS Jan–Oct 2026 | 15m | 19,708 | 2026-01-01 23:00 | 2026-10-30 20:45 | 0.737 | 0.680 | 0.920 | 2.350 |
| Holdout Nov 1–Dec 29 2026 | 5m | 11,232 | 2026-11-01 23:00 | 2026-12-29 23:55 | 0.496 | 0.490 | 0.628 | 0.785 |
| Holdout Nov 1–Dec 29 2026 | 15m | 3,744 | 2026-11-01 23:00 | 2026-12-29 23:45 | 0.501 | 0.490 | 0.630 | 0.846 |

- Spread is `ask close − bid close` on each aggregated bar.
- The holdout had unusually low spreads (~$0.50 mean) versus Jan–Oct 2026 (~$0.72–$0.74), so holdout P&L is helped by a cheaper-spread regime. It still did not produce broad profitability.
- Flat closed-market bars (`open = high = low = close`) were removed from the 2024–2025 mirror before aggregation. No volume was available in that mirror; volume is not used in the strategy. VWAP is therefore an equal-weight session typical-price VWAP (`volume = 1`), applied identically to all periods.

### 2.2 Provenance and cross-check

- **2026 Jan–Oct:** existing direct Dukascopy 1-minute bid/ask aggregation used in the prior project.
- **2026 Nov–Dec holdout:** freshly downloaded direct from Dukascopy (`download_dukascopy_history.py`), 51 trading days × 2 sides = 102 raw `.bi5` files, cached and aggregated.
- **2024–2025 train:** Dukascopy-sourced monthly M1 bid/ask mirror from `github.com/kevingtlin/Market-Data-Lab` (generated with `dukascopy-node`), because direct Dukascopy was aggressively rate-limiting multi-year requests.
- **Cross-check against direct Dukascopy:** 428 directly cached Dukascopy day-side files (bid/ask across 216 dates in 2024–2025, from the aborted-but-cached direct download) were compared with the mirror: **486,643 overlapping 1-minute rows matched exactly, max absolute OHLC difference = 0.0000**, zero price mismatches. The only direct rows not in the filtered mirror (333 rows across those 428 day-side files) were flat `O=H=L=C` active-minute rows removed by the mirror cleanup. This confirms the training mirror and direct Dukascopy data are the same price source.
- The prior August 2026 fresh download also matched the existing Jan–Oct Dukascopy slice exactly on OHLC (max diff 0.0).

---

## 3. Exact strategy rules tested

All four strategies are a **single fixed specification** on each timeframe. No parameter grid search, no per-month tuning, and no cherry-picked day filters were applied. Subgroup splits below are diagnostics only, not new strategies.

### Execution rules (all strategies)

- Signals are evaluated at **bar close** using closed-bar data only.
- Entry is at the **next bar open**, only if the next bar timestamp is exactly the expected next bar (5m/15m); no stale fills across gaps.
- Long entry uses **ask open**; short entry uses **bid open**.
- Long exits use **bid OHLC**; short exits use **ask OHLC**.
- Intraday high/low assumed intrabar path is conservative: if both SL and TP are touched in the same bar, **SL is assumed first**.
- Gaps: if the bar opens beyond SL, exit is at that bar’s open (gap fill), not the theoretical stop.
- One position at a time. No pyramiding, no averaging, no compounding in the fixed-1-oz result.
- Forced flat at **20:55 UTC (5m) / 20:45 UTC (15m)** daily; entries are blocked outside each strategy’s session hours.
- Primary results include the real historical bid/ask spread. No commission or swap is in the primary result; extra round-turn cost stress is shown separately at **+$0.10, +$0.25, +$0.50 per oz**.
- **Stop buffer:** structurally placed beyond the relevant swing/extreme, plus **0.15 × ATR14** on the entry timeframe.
- **Risk cap at entry:** stop distance must be between `0.25 × ATR14` and `4 × ATR14` (except London ORB, which scales the cap to its 2-hour range stop).

### 3.1 HTF Trend Pullback

- Higher-timeframe trend bias: 15m EMA20/EMA50 for 5m entries; 60m EMA20/EMA50 for 15m entries.
  - Bullish: HTF close > HTF EMA50 and HTF EMA20 > HTF EMA50.
  - Bearish: HTF close < HTF EMA50 and HTF EMA20 < HTF EMA50.
- Require a directional break of the prior 20-bar high/low (BOS) within the last 20 bars.
- Pullback/rejection on the entry timeframe:
  - Long: low <= EMA20, close > EMA20, bullish close, close > EMA50.
  - Short: high >= EMA20, close < EMA20, bearish close, close < EMA50.
- Not overextended: `|close − session VWAP| <= 1.5 × ATR14`.
- Stop: 5-bar low/high of the pullback ± 0.15 ATR.
- Target: **1.5R** fixed.
- Hours: entries 07:00–19:59 UTC. Max hold: 24 bars (5m) / 32 bars (15m).

### 3.2 Liquidity Sweep Reversal

- Levels: prior-day high/low (PDH/PDL) plus Asian-session high/low (00:00–06:59 UTC, only used after 07:00 UTC).
- Sweep bar during 07:00–19:59 UTC:
  - Short: high > level, close < level, bearish close, wick extension <= 1.5 ATR.
  - Long: low < level, close > level, bullish close, wick extension <= 1.5 ATR.
  - One setup per level per trading day.
- Confirmation within the next 5 bars: **MSS with displacement** — close breaks the prior 3-bar opposite structure and directional close-to-close change is >= 0.5 ATR with a candle in the trade direction.
- Entry trigger within 8 bars after MSS: retest/rejection of the swept level:
  - Long: low <= level, close >= level, bullish close.
  - Short: high >= level, close <= level, bearish close.
- Stop: extreme of the sweep-to-retest move ± 0.15 ATR.
- Target: **1.2R** fixed.
- Hours: entries 07:00–19:59 UTC. Max hold: 24 bars (5m) / 16 bars (15m).

### 3.3 London Opening-Range Breakout + Retest

- London opening range: **07:00–08:59 UTC** (2 hours).
- Range-width filter: width between 0.5× and 2.5× the ATR-scaled 2-hour expected range:
  - `expected_range = ATR14 × sqrt(24)` on 5m, `ATR14 × sqrt(8)` on 15m.
- Trade window: 09:00–15:59 UTC.
- First close outside the range creates a directional setup; wait up to 8 bars for a retest/rejection:
  - Long: close > range high, later low <= range high, close > range high, bullish close.
  - Short: close < range low, later high >= range low, close < range low, bearish close.
- Setup invalidated if price closes back through the opposite side of the range or expires.
- Stop: opposite side of the London range ± 0.15 ATR.
- Target: **2.0R** fixed.
- Max hold: 24 bars (5m) / 32 bars (15m). One setup/retest attempt per day.

### 3.4 Range Mean-Reversion at Session VWAP

- Regime filter: ADX14 < 20 on the entry timeframe.
- Session VWAP: equal-weight cumulative typical price `(H+L+C)/3`, reset at the daily rollover (UTC+2 grouping); no volume weighting.
- Stretch/rejection:
  - Long: low <= VWAP − 1.2 ATR, close > VWAP − 1.2 ATR, bullish close.
  - Short: high >= VWAP + 1.2 ATR, close < VWAP + 1.2 ATR, bearish close.
- Stop: rejection-bar low/high ± 0.15 ATR.
- Target: **1.0R** fixed.
- Hours: entries before 20:00 UTC. Max hold: 12 bars (5m) / 8 bars (15m).

### 3.5 Exact R:R summary

| Strategy | Target R | Structural stop | Approx. break-even WR before costs |
|---|---:|---|---:|
| Trend Pullback | **1.50R** | 5-bar swing ± 0.15 ATR | ~40.0% |
| Sweep Reversal | **1.20R** | sweep-to-retest extreme ± 0.15 ATR | ~45.5% |
| London ORB | **2.00R** | opposite side London range ± 0.15 ATR | ~33.3% |
| Range Mean-Reversion | **1.00R** | rejection bar extreme ± 0.15 ATR | ~50.0% |

Because of EOD/max-hold exits, spread, and gap fills, realized payoff is not exactly fixed R; after-cost break-even win rates are higher than the table above.

---

## 4. Position sizing / lot-size convention

### 4.1 Primary result: fixed 1 oz

- **Position size:** fixed **1 troy ounce per trade**.
- **Broker lot interpretation:** 1 oz = **0.01 standard lot only if the broker’s XAUUSD contract is 100 oz per standard lot**. If your broker uses a different contract size, the lot conversion changes. Verify the contract specification before trading.
- **Starting equity:** **$200**. No compounding, no scaling.
- **P&L:** at 1 oz, **$1 move in XAUUSD = $1 P&L**. The results tables are in actual USD after bid/ask spread.
- **Risk per trade is not fixed 2%.** The structural stop distance varies, so dollar risk varies. Under fixed 1 oz:

| Timeframe / strategy | Mean risk/trade (1 oz, USD) | Mean % of $200 | Max % of $200 | $200 account bust? |
|---|---:|---:|---:|---|
| 5m Trend Pullback | ~$5.86 | 2.93% | 20.58% | Min equity $15.26 |
| 5m Sweep Reversal | ~$6.84 | 3.42% | 21.05% | Min equity $59.94 |
| 5m London ORB | ~$19.44 | 9.72% | 52.02% | **Busted (min −$280.26)** |
| 5m Range Mean-Reversion | ~$3.92 | 1.96% | 18.86% | **Busted (min −$2,337.04)** |
| 15m Trend Pullback | ~$10.46 | 5.23% | 33.23% | **Busted (min −$369.86)** |
| 15m Sweep Reversal | ~$11.52 | 5.76% | 37.55% | **Busted (min −$67.60)** |
| 15m London ORB | ~$20.58 | 10.29% | 54.63% | Min equity $110.72 |
| 15m Range Mean-Reversion | ~$6.84 | 3.42% | 25.13% | **Busted (min −$1,418.49)** |

*Mean risk/trade in dollars* is not printed directly in the summary; it equals `risk_pct_200_mean × $200 / 100`. The max-risk and bust columns are exact. This table shows why fixed 1 oz on $200 is not risk-managed.

### 4.2 Fixed-fractional 0.5% risk check

To separate strategy edge from fixed-size distortion, I also re-simulated each trade stream with **0.5% of current equity risked per trade** on a $10,000 starting account, allowing fractional ounces (the theoretical institutional/micro-lot case). Units per trade = `(0.5% × equity) / stop distance in $/oz`. This is **not** guaranteed to be executable at a retail broker with a 0.01 lot (1 oz) minimum.

| TF / strategy | 0.5%-risk return, spread only | 0.5%-risk max DD | 0.5%-risk return with +$0.25/oz |
|---|---:|---:|---:|
| 5m Trend Pullback | −25.64% | 27.93% | −37.27% |
| 5m Sweep Reversal | −7.19% | 11.65% | −12.59% |
| 5m London ORB | −12.08% | 15.52% | −15.40% |
| 5m Range Mean-Reversion | −98.85% | 98.85% | −99.90% |
| 15m Trend Pullback | −4.51% | 18.95% | −14.79% |
| 15m Sweep Reversal | −5.62% | 8.68% | −8.41% |
| 15m London ORB | +5.45% | 10.21% | +1.54% |
| 15m Range Mean-Reversion | −71.83% | 72.08% | −85.40% |

Only 15m London ORB is positive overall under 0.5% risk sizing (+5.45% across ~3 years, or +1.54% after +$0.25/oz stress), and it is negative in OOS and holdout. Position sizing does not rescue a non-existent edge.

---

## 5. Results — fixed 1 oz, net of historical bid/ask spread

All P&L below is actual USD for 1 oz, starting equity $200, no compounding. `DD%` is max drawdown from running equity peak relative to the starting-$200 framework; values over 100% mean the account went below zero.

### 5.1 Headline period tables — 5m scalping

| Strategy | Train 2024–2025 | OOS Jan–Oct 2026 | Holdout Nov–Dec 2026 | All periods |
|---|---|---|---|---|
| **Trend Pullback** | N303, WR 36.30%, Net **−$126.25**, PF 0.815 | N124, WR 41.13%, Net **+$77.92**, PF 1.129 | N25, WR 40.00%, Net **−$0.55**, PF 0.995 | N452, WR 37.83%, Net **−$48.89**, PF 0.965, AvgR −0.128, DD **92.52%** |
| **Sweep Reversal** | N149, WR 44.30%, Net **−$67.50**, PF 0.828 | N46, WR 36.96%, Net **−$65.31**, PF 0.765 | N11, WR 54.55%, Net **+$65.63**, PF 2.491 | N206, WR 43.20%, Net **−$67.18**, PF 0.906, AvgR −0.070, DD **72.45%** |
| **London ORB** | N269, WR 40.52%, Net **−$103.43**, PF 0.891 | N116, WR 39.66%, Net **−$288.91**, PF 0.733 | N21, WR 57.14%, Net **+$104.78**, PF 1.950 | N406, WR 41.13%, Net **−$287.56**, PF 0.866, AvgR −0.062, DD **216.77%** |
| **Range Mean-Reversion** | N2988, WR 39.19%, Net **−$1,182.63**, PF 0.734 | N1102, WR 40.38%, Net **−$1,195.54**, PF 0.705 | N238, WR 43.70%, Net **−$155.13**, PF 0.784 | N4328, WR 39.74%, Net **−$2,533.30**, PF 0.725, AvgR −0.204, DD **1249.13%** |

### 5.2 Headline period tables — 15m intraday

| Strategy | Train 2024–2025 | OOS Jan–Oct 2026 | Holdout Nov–Dec 2026 | All periods |
|---|---|---|---|---|
| **Trend Pullback** | N371, WR 45.01%, Net **+$220.31**, PF 1.166 | N153, WR 31.37%, Net **−$755.46**, PF 0.541 | N32, WR 50.00%, Net **+$99.45**, PF 1.508 | N556, WR 41.55%, Net **−$435.70**, PF 0.862, AvgR −0.013, DD **184.80%** |
| **Sweep Reversal** | N114, WR 44.74%, Net **−$58.02**, PF 0.873 | N50, WR 46.00%, Net **−$143.23**, PF 0.686 | N4, WR 0.00%, Net **−$35.29**, PF 0.000 | N168, WR 44.05%, Net **−$236.54**, PF 0.751, AvgR −0.066, DD **129.90%** |
| **London ORB** | N294, WR 44.56%, Net **+$423.88**, PF 1.233 | N121, WR 41.32%, Net **−$216.58**, PF 0.885 | N18, WR 44.44%, Net **−$83.85**, PF 0.663 | N433, WR 43.65%, Net **+$123.45**, PF 1.031, AvgR +0.028, DD **83.24%** |
| **Range Mean-Reversion** | N1357, WR 43.55%, Net **−$728.46**, PF 0.774 | N559, WR 45.08%, Net **−$771.20**, PF 0.755 | N121, WR 44.63%, Net **−$23.18**, PF 0.961 | N2037, WR 44.04%, Net **−$1,522.84**, PF 0.781, AvgR −0.122, DD **785.11%** |

### 5.3 Overall statistics — streaks, bootstrap, equity

| TF | Strategy | Trades | WR | Net | PF | AvgR | Max DD% | Min equity | Max loss streak | Bootstrap 95% mean P&L/trade | P(mean ≤ 0) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| 5m | Trend Pullback | 452 | 37.83% | −$48.89 | 0.965 | −0.128 | 92.52% | $15.26 | 10 | [−$0.858, +$0.682] | 60.9% |
| 5m | Sweep Reversal | 206 | 43.20% | −$67.18 | 0.906 | −0.070 | 72.45% | $59.94 | 8 | [−$1.477, +$0.913] | 70.0% |
| 5m | London ORB | 406 | 41.13% | −$287.56 | 0.866 | −0.062 | 216.77% | −$280.26 | 8 | [−$2.238, +$0.883] | 80.7% |
| 5m | Range Mean-Reversion | 4328 | 39.74% | −$2,533.30 | 0.725 | −0.204 | 1249.13% | −$2,337.04 | 13 | [−$0.728, −$0.442] | 100.0% |
| 15m | Trend Pullback | 556 | 41.55% | −$435.70 | 0.862 | −0.013 | 184.80% | −$369.86 | 13 | [−$1.974, +$0.369] | 90.8% |
| 15m | Sweep Reversal | 168 | 44.05% | −$236.54 | 0.751 | −0.066 | 129.90% | −$67.60 | 9 | [−$3.325, +$0.473] | 92.7% |
| 15m | London ORB | 433 | 43.65% | +$123.45 | 1.031 | +0.028 | 83.24% | $110.72 | 11 | [−$1.956, +$2.557] | 40.6% |
| 15m | Range Mean-Reversion | 2037 | 44.04% | −$1,522.84 | 0.781 | −0.122 | 785.11% | −$1,418.49 | 9 | [−$1.105, −$0.411] | 100.0% |

**Every strategy has a bootstrap 95% mean CI that includes zero, except the two range mean-reversion cells whose CIs are entirely negative.** In other words: the losing mean-reversion result is statistically clear; no positive result is statistically distinguishable from zero.

### 5.4 Cost stress — extra round-turn cost on top of historical bid/ask spread

| TF | Strategy | Spread only | +$0.10/oz RT | +$0.25/oz RT | +$0.50/oz RT |
|---|---|---:|---:|---:|---:|
| 5m | Trend Pullback | −$48.89 | −$94.09 | −$161.89 | −$274.89 |
| 5m | Sweep Reversal | −$67.18 | −$87.78 | −$118.68 | −$170.18 |
| 5m | London ORB | −$287.56 | −$328.16 | −$389.06 | −$490.56 |
| 5m | Range Mean-Reversion | −$2,533.30 | −$2,966.10 | −$3,615.30 | −$4,697.30 |
| 15m | Trend Pullback | −$435.70 | −$491.30 | −$574.70 | −$713.70 |
| 15m | Sweep Reversal | −$236.54 | −$253.34 | −$278.54 | −$320.54 |
| 15m | London ORB | +$123.45 | +$80.15 | +$15.20 | −$93.05 |
| 15m | Range Mean-Reversion | −$1,522.84 | −$1,726.54 | −$2,032.09 | −$2,541.34 |

Only 15m London ORB is positive overall at +$0.25/oz stress, and it flips negative by +$0.50/oz. All other overall cells are negative at spread-only and get monotonically worse. (Some tiny holdout subsets survive stress because they are small/short and happened in a low-spread month; see Section 6.)

### 5.5 Profit concentration and monthly consistency

| TF | Strategy | Largest win | Ex-top1 net | Ex-top3 net | Ex-top5 net | Positive months |
|---|---|---:|---:|---:|---:|---:|
| 5m | Trend Pullback | +$40.87 | −$89.76 | −$153.70 | −$212.33 | 13/36 (36%) |
| 5m | Sweep Reversal | +$50.52 | −$117.69 | −$172.93 | −$213.37 | 15/35 (43%) |
| 5m | London ORB | +$124.74 | −$412.31 | −$571.19 | −$674.85 | 14/36 (39%) |
| 5m | Range Mean-Reversion | +$27.47 | −$2,560.77 | −$2,613.07 | −$2,660.94 | 2/36 (6%) |
| 15m | Trend Pullback | +$72.57 | −$508.27 | −$594.31 | −$673.77 | 16/36 (44%) |
| 15m | Sweep Reversal | +$34.36 | −$270.90 | −$329.91 | −$376.69 | 13/36 (36%) |
| 15m | London ORB | +$107.55 | +$15.90 | −$164.58 | −$317.69 | 17/36 (47%) |
| 15m | Range Mean-Reversion | +$50.27 | −$1,573.10 | −$1,656.01 | −$1,712.05 | 10/36 (28%) |

No strategy has broad monthly consistency. Even the only positive overall cell (15m London ORB) turns negative after removing its top 3 trades and is positive in only 47% of months.

### 5.6 Side / session observations (diagnostic only)

- **5m Trend Pullback:** Long 247 trades −$84.17; Short 205 trades +$35.28. Sessions: LDN/NY 12–16 +$45.23 (190); London 07–12 −$4.47 (181); NY 16–20 −$89.64 (81).
- **5m Sweep Reversal:** Long 86 −$52.76; Short 120 −$14.41. NY 16–20 +$26.16 (27); London 07–12 −$63.42 (101).
- **5m London ORB:** Long 220 −$235.73; Short 186 −$51.83. LDN/NY 12–16 +$165.64 (83); London 07–12 −$453.21 (323).
- **15m Trend Pullback:** Long 319 −$268.15; Short 237 −$167.55. London 07–12 +$67.04 (280); LDN/NY 12–16 −$365.94 (180); NY 16–20 −$136.80 (96).
- **15m London ORB:** Long 237 +$225.16; Short 196 −$101.72. LDN/NY 12–16 +$512.94 (164); London 07–12 −$389.49 (269). This long/session skew is exactly the kind of subgroup that should not be promoted after seeing the data; it is not stable across the full sample.
- **15m Sweep Reversal:** Short +$72.16 (97) vs Long −$308.71 (71), but overall still negative and holdout 0/4.
- Full detailed side/session/month breakdowns are in `plan_results/analysis.txt`.

---

## 6. The only positive holdout cells — and why they are not a win

| Cell | N | WR | Net | PF | DD% | Bootstrap 95% mean CI ($/trade) | Ex-top3 net | Ex-top5 net | Verdict |
|---|---:|---:|---:|---:|---:|---|---:|---:|---|
| 5m Sweep Reversal | 11 | 54.55% | +$65.63 | 2.491 | 8.81% | [−$3.50, +$17.38] | −$18.99 | −$39.01 | Tiny sample; top trade +$50.52; lost train/OOS |
| 5m London ORB | 21 | 57.14% | +$104.78 | 1.950 | 18.92% | [−$3.06, +$13.55] | −$13.77 | −$48.99 | Tiny sample; top trade +$52.89; lost train/OOS |
| 15m Trend Pullback | 32 | 50.00% | +$99.45 | 1.508 | 12.81% | [−$3.02, +$9.09] | −$1.96 | −$46.01 | Only 32 trades; OOS was −$755.46; holdout does not repair instability |

Additional facts:

- **15m London ORB** is the only table cell that is overall profitable (+$123.45), but its train +$423.88 collapses to OOS −$216.58 and holdout −$83.85; the overall bootstrap CI includes zero; ex-top3 is −$164.58; +$0.50/oz stress gives −$93.05.
- **5m Trend Pullback** OOS is +$77.92, but its AvgR is **−$0.025/R** (negative expectation per unit risk) and its bootstrap 95% mean CI includes zero **[−$1.56, +$2.88]/trade**; excluding its top 3 trades turns OOS to **−$26.02**. Its holdout is essentially flat/slightly negative.
- **15m Range Mean-Reversion** is negative in all periods, but its win rate (43.6%–45.1%) illustrates the exact “high win rate is not enough” trap: with 1R targets, spread, and 0.15 ATR stop buffers, it needs closer to ~50%+ after costs and never gets there.
- **No parameter optimization was done on the holdout.** These positive cells are presented because they are the only positive cells in the table; they do not meet sample-size, confidence, concentration, or consistency gates.

---

## 7. Promotion-gate scorecard

| Gate | Result |
|---|---|
| Positive after real spread **and** +$0.25/oz stress | Only 15m London ORB overall (+$15.20); not robust (fails consistency, turns negative at +$0.50) |
| Profit factor ≥ 1.30 | None overall (best overall 1.031); only tiny holdout cells exceed it |
| Expectancy ≥ +0.15R/trade | None overall; only holdout subsets 5m sweep (+0.200R, 11 trades) and 15m trend (+0.272R, 32 trades) and 5m ORB (+0.173R, 21 trades) — all below 100 trades and unstable |
| Max DD ≤ 15–20% | Fails on fixed 1 oz (all 72%–1249%; best is 15m ORB at 83.24%, still far above 20%); 0.5%-risk version passes DD for some but those are still negative/unstable |
| ≥100 OOS trades | Train/OOS pass for some cells, but winning holdout cells have only 11–32 trades; 15m sweep holdout only 4 |
| Bootstrap 95% CI above zero | Fails for every positive candidate; range mean-reversion CIs are clearly negative |
| Profit not driven by top 1–3 trades | Fails for every positive cell and for overall 15m London ORB |
| Consistent across train / OOS / holdout | Fails for every strategy |

**Scorecard result: 0 of 4 strategies promoted. 0 of 4 are deployable.**

---

## 8. Why the “high win rate” idea did not survive gold costs

1. **Break-even math is ruthless at small R:** 1.0R needs >50% before costs; 1.2R needs >45.5%; 1.5R needs >40%; 2R needs >33.3%. Range mean-reversion never approached 50% after realistic filters; sweep reversal sat near 43–44%; trend pullback near 38–42%.
2. **Spread and stop buffer eat the edge:** mean spread was $0.50–$0.74/oz, and the 0.15 ATR stop buffer increases risk. A strategy that looks marginally positive on mid-price can be negative on real bid/ask.
3. **Fixed 1 oz is oversized for a $200 account:** average stops are roughly $4–21, or 2%–10.3% of equity. Two normal losses can take a large chunk of the account; the 1 oz results show several accounts going below zero.
4. **High win rate alone is not a strategy:** many small max-hold/EOD wins with occasional full stop losses produced 40%+ win rates and still lost. London ORB had 41–44% win rates with a 2R target and still lost on 5m and overall except a fragile overall 15m cell.
5. **Regime flips are large:** 15m trend pullback made +$220 in 2024–2025, lost −$755 in Jan–Oct 2026, then made +$99 in Nov–Dec 2026. That is not a stable edge; it is regime exposure with small samples.
6. **No lookahead, but still optimistic execution assumptions:** truncation tests passed (Section 9), yet intrabar OHLC cannot resolve exact tick order; SL-first is conservative but real fills can still be worse (news, requotes, gaps, broker spread spikes). No swap/financing or news filter is modeled.

---

## 9. Validation and reproducibility

### 9.1 No-lookahead validation

`strategy_plan_validate.py` rebuilds every indicator/state machine on a truncated history and verifies that all trades completed well before the cutoff are identical to the full-history run:

```
m15 trend_pullback  cut=30000: full_early=248 trunc_early=248 identical=True
m15 sweep_reversal  cut=30000: full_early=71  trunc_early=71  identical=True
m15 london_orb      cut=30000: full_early=184 trunc_early=184 identical=True
m15 range_meanrev   cut=30000: full_early=864 trunc_early=864 identical=True
m5  trend_pullback  cut=100000: full_early=217 trunc_early=217 identical=True
m5  sweep_reversal  cut=100000: full_early=111 trunc_early=111 identical=True
m5  london_orb      cut=100000: full_early=192 trunc_early=192 identical=True
m5  range_meanrev   cut=100000: full_early=2099 trunc_early=2099 identical=True
ALL_PLAN_LOOKAHEAD_CHECKS_PASSED= True
```

### 9.2 Files

| File / folder | Purpose |
|---|---|
| `strategy_plan_backtest.py` | Four fixed strategies, execution, bid/ask fills, cost stress, period/bootstrap diagnostics |
| `strategy_plan_validate.py` | Truncation/no-lookahead verification |
| `strategy_plan_analyze.py` | Summary printer including 0.5%-risk sizing check |
| `download_dukascopy_history.py` | Robust cached direct Dukascopy downloader |
| `download_github_history.py` | 2024–2025 Dukascopy-sourced mirror downloader, flat-bar cleanup, direct-cache verification |
| `plan_results/all_summaries_m5.json` | Full 5m summaries/diagnostics |
| `plan_results/all_summaries_m15.json` | Full 15m summaries/diagnostics |
| `plan_results/trades_*.csv` | Every trade, both timeframes, all four strategies |
| `plan_results/analysis.txt` | Full detailed metrics output |
| `download/xauusd-m5-{bid,ask}-2024-01-01-2026-01-01.csv` | 2024–2025 train 5m |
| `download/xauusd-m15-{bid,ask}-2024-01-01-2026-01-01.csv` | 2024–2025 train 15m |
| `download/xauusd-m5-{bid,ask}-2026-01-01-2026-11-01.csv` | 2026 Jan–Oct OOS 5m (existing direct Dukascopy) |
| `download/xauusd-m15-{bid,ask}-2026-01-01-2026-11-01.csv` | 2026 Jan–Oct OOS 15m |
| `download/xauusd-m5-{bid,ask}-2026-11-01-2026-12-30.csv` | 2026 Nov–Dec holdout 5m (fresh direct Dukascopy) |
| `download/xauusd-m15-{bid,ask}-2026-11-01-2026-12-30.csv` | 2026 Nov–Dec holdout 15m |
| `download/history_2024-2025_manifest.json` | Train source, row counts, hashes, direct-cache verification |
| `download/history_2026-11-12_manifest.json` | Holdout download metadata and hashes |

Reproduce:

```bash
python3 download_github_history.py
python3 strategy_plan_backtest.py --out-dir plan_results
python3 strategy_plan_validate.py
python3 strategy_plan_analyze.py
```

### 9.3 Honest limitations

- 2024–2025 uses a public Dukascopy mirror, not the direct Dukascopy HTTP endpoint, because direct multi-year requests were rate-limited. It was verified exactly on 486,643 overlapping M1 rows across 428 direct-cached day-side files.
- Train/holdout sample sizes for the higher-timeframe/specific strategies are modest (some holdout cells only 4–32 trades). The study cannot prove absence of all possible edges; it only says these fixed rules do not have a validated edge.
- No commission, swap/financing, news-event filter, or broker-specific slippage is modeled beyond historical bid/ask bars and the stated extra-cost stress.
- The April–October 2026 OOS period was partly known from prior Strategy 1/2 work; the Nov–Dec 2026 holdout was not used for parameter selection. One London ORB implementation defect was corrected before the final run and holdout analysis: its width/stop scaling was based on the two-hour London range (`sqrt(24)` 5m / `sqrt(8)` 15m) rather than a single-bar range. No strategy parameters were tuned on the holdout. Results should still be treated as research, not a live-trading guarantee.
- Dukascopy spreads are institutional/retail-feed spreads and may be tighter than a specific broker’s live XAUUSD account, especially around news and rollover.

---

## 10. Bottom line

**Do not deploy any of these four strategies live on a $200 retail account.** The data says the opposite of a high-win-rate gold edge:

- 15m London ORB: +$123 overall on fixed 1 oz but OOS negative, holdout negative, CI includes zero, top-3-dependent, and turns negative at +$0.50/oz stress.
- 15m Trend Pullback: profitable in train and holdout but catastrophic in OOS; overall −$435.70.
- 5m Trend Pullback: mildly positive in OOS but negative overall, negative holdout, negative AvgR in OOS, and top-3-dependent.
- 5m Sweep Reversal: tiny positive holdout only; negative train/OOS/overall.
- 15m Sweep Reversal: negative everywhere, 0/4 holdout.
- Range Mean-Reversion: positive only 2/36 (5m) and 10/36 (15m) months; clearly negative with bootstrap CI below zero.

The honest next step is **not** to tweak these four until 2024–2025 plus holdout look good. That would be curve-fitting. If you want to continue, freeze a new rule set and collect a genuinely forward sample (or test on a separate cost model/broker feed) with **at least 100 OOS trades per candidate**, fixed-fractional risk ≤0.5–1%, and a pre-set pass/fail rule.
