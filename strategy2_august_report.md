# Strategy 2 — August 2026 XAUUSD Report (5m Scalping & 15m Intraday Only)

## 1. Verdict first

**August 2026 was a losing month for Strategy 2 on both styles tested: 5m scalping and 15m intraday.** The freshly downloaded Dukascopy bid/ask data confirms the earlier result — this order-block strategy does not have a deployable edge.

| Style | Run | Trades | Win rate | Net P&L (1 oz) | PF | Max DD | Max losing streak |
|---|---|---:|---:|---:|---:|---:|---:|
| **5m scalping** | Warm-start (same strategy, history through July) | 82 | 34.15% | **−$15.49** | 0.912 | 26.75% | 9 |
| **5m scalping** | Fresh August-only file, cold start | 75 | 26.67% | **−$49.80** | 0.720 | 36.66% | 11 |
| **15m intraday** | Warm-start (same strategy, history through July) | 28 | 35.71% | **−$23.26** | 0.786 | 22.55% | 8 |
| **15m intraday** | Fresh August-only file, cold start | 25 | 28.00% | **−$37.76** | 0.656 | 28.63% | 8 |

- **No baseline `all_swings / all` variant made money in August**, whether warm-started or cold-started.
- **5m scalping:** all four context buckets were negative (all −$15.49, sweep −$2.60, fakeout −$6.06, none −$3.40). Using genuinely untapped liquidity targets was much worse: **−$94.00**, PF 0.568, **53.96% DD**, and **29 consecutive losses**.
- **15m intraday:** sweep was **−$19.96** on 4 trades and fakeout was **−$14.05** on 4 trades. Only the `none` context was mildly positive: **+$10.75** on 20 trades, PF 1.178 — but removing its single best trade turns it to **−$2.81**, and its bootstrap 95% CI of mean P&L includes zero **[−$2.45, +$3.63]**. That is not an edge.
- **Costs make it worse.** The warm-start 5m baseline made about **+$43.43 before the historical spread proxy** and lost **−$15.49 after spread** (spread drag ≈ **$58.92**). The 15m baseline was already negative before spread (**−$4.86** mid-price proxy) and fell to **−$23.26** after spread. Adding even $0.10/oz round-turn makes every baseline worse.
- **Do not trade this live on a $200 account.** Trade-level risk averaged 1.71% (5m) and 2.82% (15m) of starting equity, with extremes of 7.67% and 5.14% per trade, and August drawdowns of 22–54% across variants.

---

## 2. August 2026 data downloaded and verified

### Download

- **Source:** Dukascopy datafeed, XAUUSD 1-minute BID and ASK candles, 1–31 August 2026 (URL month is zero-indexed: `2026/07/**`).
- The canonical `https://datafeed.dukascopy.com` host returned HTTP 503 from this environment. The HTTP alias `http://datafeed.66proxymity88.net` (same Dukascopy datafeed IP) returned the `.bi5` payloads successfully. Files were decoded with LZMA and Dukascopy's 24-byte OHLCV record format, price scale ÷1000.
- 1-minute bars with zero volume/price (the daily 21:00–22:00 UTC maintenance break) were excluded, then bars were aggregated to 5m and 15m per side: open = first, high = max, low = min, close = last, volume = sum.
- **Saved files:**
  - `download/xauusd-m5-bid-2026-08-01-2026-09-01.csv`
  - `download/xauusd-m5-ask-2026-08-01-2026-09-01.csv`
  - `download/xauusd-m15-bid-2026-08-01-2026-09-01.csv`
  - `download/xauusd-m15-ask-2026-08-01-2026-09-01.csv`
  - `download/august_2026_download_manifest.json` (URLs, row counts, timestamps, SHA-256)
- Downloader script: `download_dukascopy_august.py`.

### Coverage / integrity

| TF | Rows per side | First bar UTC | Last bar UTC | Unique dates |
|---|---:|---|---|---:|
| 5m | 5,820 | 2026-08-02 22:00 | 2026-08-31 23:55 | 26 |
| 15m | 1,940 | 2026-08-02 22:00 | 2026-08-31 23:45 | 26 |

- August 1, 8, 15, 22, 29 were Saturdays (market closed); Sunday opens at 22:00 UTC and each day has the 21:00–22:00 UTC maintenance break. No other missing sessions were found.
- **Verification against the existing Dukascopy Jan–Oct dataset:** all August timestamps matched exactly; **open/high/low/close max absolute difference = 0.000000** for both bid/ask and both timeframes; volume differed only by ≤0.0001 due to 4-decimal rounding order.
- **August observed spread (ask close − bid close, $/oz):**

| TF | Mean | Median | P90 | P99 | Max |
|---|---:|---:|---:|---:|---:|
| 5m | $0.689 | $0.630 | $0.840 | $2.690 | $9.950 |
| 15m | $0.709 | $0.630 | $0.840 | $2.766 | $9.500 |

### Two ways the month was tested

1. **Warm-start / continuation (primary):** run the exact same Strategy 2 engine on data from January through 31 August 2026, counting only trades whose entry is in August. ATR, confirmed swing levels, liquidity state and live OB book are built causally from prior data, as they would be in live trading. Because the strategy forces flat at Friday 20:55 UTC and the next trading day is Sunday 22:00 UTC / Monday, no July position carries into August. This matches how the original backtest would have traded August (and reproduces the earlier August monthly figure).
2. **Fresh August-only standalone:** run the engine from an empty state on the new August-only files. First bars are indicator warm-up and there is no pre-August swing map. This is the literal “apply it to the downloaded August file” check. It is harsher and is included so the conclusion is not hidden behind warm-up assumptions.

---

## 3. Exact RR ratio, lot size, and risk details

### R:R (reward-to-risk)

- **Configured minimum R:R = 1.50R.** This is not a fixed 1:2 target.
- Entry is a limit at the **50% of the order-block range**. Stop-loss is beyond the OB extreme (or the sweep/fakeout extreme when that context exists) plus **0.15 × ATR14 at the OB**. Take-profit is the **nearest opposing confirmed swing level that gives at least 1.5× the entry-to-SL risk**.
- Because the next qualifying swing can be farther away, **actual planned R:R varies trade by trade**:

| August warm-start baseline | Planned R:R min | Median | Mean | Max | Trades ≥2R | Avg win | Avg loss | Payoff (avg win / avg loss) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 5m scalping | 1.502 | 1.575 | **1.643** | 2.466 | 4.88% | $5.71 | −$3.25 | 1.76 |
| 15m intraday | 1.501 | 1.593 | **1.656** | 2.646 | 7.14% | $8.54 | −$6.04 | 1.41 |

- With an average ~1.65R target, the approximate break-even win rate before costs is **~37.7%**. August actual win rates were **34.15% (5m)** and **35.71% (15m)**; spread pushes break-even higher, so both lost.
- The `untapped` target map pushes planned R:R much higher (mean **7.2R** on 5m and **5.8R** on 15m), but those far targets were rarely reached; win rates collapsed to **10–12%** and results were much worse.

### Lot size / position size

- **Fixed position size = 1 troy ounce per trade**, used as **0.01 lot** under the standard XAUUSD contract convention (1 standard lot = 100 oz, so 0.01 lot = 1 oz).
- **Starting capital = $200.** No compounding, no lot scaling, no pyramiding. One position at a time. The same 0.01 lot is used on every trade.
- At 1 oz, **$1 move in XAUUSD = $1 P&L**.
- **Broker contract-size warning:** this P&L assumes your broker's XAUUSD contract is 100 oz per lot (so 0.01 lot = 1 oz). If your broker uses a different contract size (e.g. 10 oz or 1 oz per lot), the lot size and USD P&L must be converted accordingly. 100:1 leverage only affects margin requirement (~$40–$48 per oz at the August gold prices), not the P&L; margin was not the binding constraint in these backtests.

### Dollar risk per trade (not fixed 2% risk)

Risk is determined by the structural stop distance, so it varies per trade:

| August warm-start baseline | Mean risk | Median risk | Min risk | Max risk | Mean % of $200 | Max % of $200 | Mean planned reward |
|---|---:|---:|---:|---:|---:|---:|---:|
| 5m scalping | **$3.42** | $2.62 | $1.29 | $15.34 | **1.71%** | 7.67% | $5.50 |
| 15m intraday | **$5.64** | $4.99 | $2.58 | $10.29 | **2.82%** | 5.14% | $9.20 |

This is **not** a 2%-risk-per-trade system; in the worst August trade 1 oz risked **7.67%** of the starting $200. Spread/slippage is already included in net P&L; no additional commission is in the primary result. Extra-cost stress is added separately below.

---

## 4. August 2026 results — warm-start (same strategy)

All P&L is **net of actual historical bid/ask spread** for 1 oz. PF = profit factor; DD = max drawdown % from running equity peak starting at $200.

### 5m scalping

| Target map | Context | N | WR | Net | PF | Max DD | Avg/trade | Mean planned RR | Mean risk |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| all_swings | all | 82 | 34.15% | **−$15.49** | 0.912 | 26.75% | −$0.19 | 1.643 | $3.42 |
| all_swings | sweep | 11 | 36.36% | −$2.60 | 0.918 | 12.40% | −$0.24 | 1.594 | $4.55 |
| all_swings | fakeout | 13 | 30.77% | −$6.06 | 0.851 | 10.67% | −$0.47 | 1.634 | $4.88 |
| all_swings | none | 60 | 35.00% | −$3.40 | 0.967 | 17.60% | −$0.06 | 1.650 | $2.86 |
| untapped | all | 81 | 12.35% | −$94.00 | 0.568 | 53.96% | −$1.16 | 7.225 | $3.41 |
| untapped | sweep | 11 | 18.18% | −$13.26 | 0.633 | 15.48% | −$1.21 | 7.652 | $4.55 |
| untapped | fakeout | 13 | 23.08% | −$7.79 | 0.828 | 16.23% | −$0.60 | 5.644 | $4.88 |
| untapped | none | 59 | 10.17% | −$61.04 | 0.556 | 41.61% | −$1.04 | 7.722 | $2.83 |

**Every 5m variant lost money in August.** The `untapped/all` variant also had **29 consecutive losing trades**.

### 15m intraday

| Target map | Context | N | WR | Net | PF | Max DD | Avg/trade | Mean planned RR | Mean risk |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| all_swings | all | 28 | 35.71% | **−$23.26** | 0.786 | 22.55% | −$0.83 | 1.656 | $5.64 |
| all_swings | sweep | 4 | 25.00% | −$19.96 | 0.251 | 12.89% | −$4.99 | 1.527 | $7.73 |
| all_swings | fakeout | 4 | 25.00% | −$14.05 | 0.349 | 7.02% | −$3.51 | 1.555 | $6.65 |
| all_swings | none | 20 | 40.00% | +$10.75 | 1.178 | 10.91% | +$0.54 | 1.702 | $5.01 |
| untapped | all | 26 | 11.54% | −$46.59 | 0.641 | 41.69% | −$1.79 | 5.844 | $5.57 |
| untapped | sweep | 4 | 25.00% | −$13.92 | 0.477 | 12.53% | −$3.48 | 4.236 | $7.73 |
| untapped | fakeout | 4 | 0.00% | −$26.61 | 0.000 | 13.30% | −$6.65 | 5.728 | $6.65 |
| untapped | none | 20 | 15.00% | +$6.25 | 1.072 | 27.44% | +$0.31 | 6.200 | $5.01 |

Only `all_swings/none` (+$10.75) and `untapped/none` (+$6.25) were positive, on just 20 trades each, and both are outlier-dependent:

- `all_swings/none`: best trade **+$13.55**; excluding it = **−$2.81**; bootstrap 95% CI for mean/trade **[−$2.45, +$3.63]**; extra $0.50/oz cost stress leaves only **+$0.75**.
- `untapped/none`: best trade **+$40.17**; excluding it = **−$33.92**; max losing streak 12; extra $0.50/oz cost stress = **−$3.75**.

This is not a cherry-pickable edge.

---

## 5. Fresh August-only standalone file results (cold start)

Same exact rules, but starting from zero state on only the new August files. No prior swing map means fewer and sometimes farther TP targets, so the numbers differ from warm-start; both are negative.

### 5m scalping — fresh August-only file

| Target map | Context | N | WR | Net | PF | Max DD | Mean planned RR | Mean risk |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| all_swings | all | 75 | 26.67% | **−$49.80** | 0.720 | 36.66% | 2.088 | $3.29 |
| all_swings | sweep | 10 | 20.00% | −$21.54 | 0.359 | 13.54% | 1.832 | $4.00 |
| all_swings | fakeout | 13 | 23.08% | −$13.82 | 0.694 | 16.23% | 1.962 | $4.88 |
| all_swings | none | 54 | 29.63% | −$9.14 | 0.909 | 17.92% | 2.157 | $2.74 |
| untapped | all | 74 | 10.81% | −$102.19 | 0.500 | 54.56% | 7.310 | $3.28 |
| untapped | sweep | 10 | 10.00% | −$28.26 | 0.218 | 16.61% | 8.110 | $4.00 |
| untapped | fakeout | 13 | 23.08% | −$7.79 | 0.828 | 16.23% | 5.644 | $4.88 |
| untapped | none | 53 | 9.43% | −$54.23 | 0.565 | 38.44% | 7.818 | $2.71 |

### 15m intraday — fresh August-only file

| Target map | Context | N | WR | Net | PF | Max DD | Mean planned RR | Mean risk |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| all_swings | all | 25 | 28.00% | **−$37.76** | 0.656 | 28.63% | 1.993 | $5.79 |
| all_swings | sweep | 3 | 0.00% | −$26.64 | 0.000 | 13.32% | 1.764 | $8.88 |
| all_swings | fakeout | 4 | 25.00% | −$14.00 | 0.352 | 7.00% | 1.702 | $6.65 |
| all_swings | none | 18 | 33.33% | +$2.89 | 1.047 | 11.29% | 2.096 | $5.09 |
| untapped | all | 22 | 4.55% | −$102.95 | 0.180 | 56.40% | 5.662 | $5.83 |
| untapped | sweep | 3 | 0.00% | −$26.64 | 0.000 | 13.32% | 3.236 | $8.88 |
| untapped | fakeout | 4 | 0.00% | −$26.61 | 0.000 | 13.30% | 5.728 | $6.65 |
| untapped | none | 15 | 6.67% | −$49.70 | 0.312 | 32.48% | 6.130 | $4.99 |

The only positive cell is 15m `all_swings/none` at **+$2.89** (18 trades), which turns **−$1.61** after only $0.25/oz extra round-turn cost. Cold start made 5m baseline worse (mean RR rose from 1.64 to 2.09 because old swing targets were missing, win rate fell to 26.67%). The negative conclusion is robust to warm-up method.

---

## 6. Detailed diagnostics — warm-start baselines

| Metric | 5m scalping baseline | 15m intraday baseline |
|---|---:|---:|
| Trades / wins / losses | 82 / 28 / 54 | 28 / 10 / 18 |
| Win rate | 34.15% | 35.71% |
| Gross profit / gross loss | +$159.81 / −$175.30 | +$85.37 / −$108.63 |
| Net P&L / final equity | **−$15.49 / $184.51** | **−$23.26 / $176.74** |
| Profit factor | 0.912 | 0.786 |
| Average trade | −$0.189 | −$0.831 |
| Max drawdown | $66.12 / **26.75%** | $51.47 / **22.55%** |
| Largest win / largest loss | +$15.12 / −$15.34 | +$13.55 / −$10.29 |
| Max consecutive losses | **9** | **8** |
| Planned reward mean | $5.50 | $9.20 |
| Realized net R per trade mean | −0.105R | −0.011R |
| Embedded spread cost proxy | $58.92 total / $0.719 per trade | $18.40 total / $0.657 per trade |
| Approx. net before spread (mid-price) | **+$43.43** | **−$4.86** |
| Net excluding top 1 / top 3 / top 5 trades | −$30.61 / −$52.30 / −$69.31 | −$36.81 / −$58.29 / −$75.74 |
| Bootstrap 95% CI mean P&L/trade | **[−$1.249, +$0.885]** | **[−$3.496, +$2.012]** |
| Bootstrap P(mean ≤ 0) | 64.1% | 72.1% |

### Exit profile

| Exit reason | 5m baseline | 15m baseline |
|---|---:|---:|
| Stop-loss | 53 trades, −$172.89 | 18 trades, −$108.63 |
| Take-profit | 28 trades, +$159.81 | 10 trades, +$85.37 |
| EOD close | 1 trade, −$2.41 | 0 |
| Max-hold | 0 | 0 |

### Side / session split (do not cherry-pick)

- **5m baseline:** Long 37 trades **−$0.05**; Short 45 trades **−$15.44**. Asia 00–07 +$23.04 (33); London 07–12 +$1.37 (14); LDN/NY 12–16 −$31.38 (21); NY 16–20 −$8.51 (14).
- **15m baseline:** Long 12 trades +$37.08; Short 16 trades −$60.34. Asia −$11.30 (14); London −$0.94 (3); LDN/NY −$13.49 (9); NY +$2.47 (2).
- Subgroups are tiny and inconsistent across timeframes; none should be promoted from this month.

### Cost stress (extra cost on top of historical bid/ask spread)

| Variant | Spread only | +$0.10/oz RT | +$0.25/oz RT | +$0.50/oz RT |
|---|---:|---:|---:|---:|
| 5m all_swings/all | **−$15.49** | −$23.69 | −$35.99 | −$56.49 |
| 5m all_swings/sweep | −$2.60 | −$3.70 | −$5.35 | −$8.10 |
| 15m all_swings/all | **−$23.26** | −$26.06 | −$30.26 | −$37.26 |
| 15m all_swings/none | +$10.75 | +$8.75 | +$5.75 | +$0.75 |

**Spread already ate the 5m baseline’s entire August pre-spread gain** (+$43.43 before spread → −$15.49 after spread). The 15m baseline was already negative even before spread. Adding retail commission/slippage makes every case worse.

---

## 7. Why August failed / honesty notes

1. **Minimum 1.5R is not enough with ~34–36% win rate.** At ~1.65R average planned target, break-even before costs is ~37.7%, and costs raise that. August won less often than required, and spread shaved winners further.
2. **No consistent sweep/fakeout edge.** 5m sweep lost −$2.60 on 11 trades; 15m sweep lost −$19.96 on 4 trades. On both styles the `none` context was less bad / slightly positive, which contradicts the idea that sweep/fakeout filtering is the edge.
3. **Untapped liquidity targets remain too far.** The strict `untapped` map gave huge planned RR (6–8R) but only ~10–12% wins and severe drawdowns; it lost heavily on both styles.
4. **Outlier dependence and tiny sample.** 15m positive cells are 20 trades and one big win; excluding top trade turns them negative. No result is statistically significant; all baseline bootstrap CIs include zero.
5. **Risk is too large for $200.** Fixed 1 oz risked 1.3–7.7% of starting equity per trade; drawdowns reached 22–54% in August. A $200 account cannot tolerate this path.
6. **Execution assumptions remain optimistic in places.** Limit fills use bar high/low, intrabar path uses SL-first when both SL/TP touch the same bar, and no news/slippage/swap/margin-call model is included. Real fills could be worse.
7. **A single month is not proof of absence of edge in either direction** — but it is consistent with the larger Jan–Oct test: no configuration was robustly profitable. The burden of proof is on a fresh, pre-registered forward sample, not on tuning this month.

---

## 8. Files / reproduce

| File | Purpose |
|---|---|
| `download_dukascopy_august.py` | Downloads August 2026 Dukascopy 1m bid/ask and builds 5m/15m files |
| `download/xauusd-m5-{bid,ask}-2026-08-01-2026-09-01.csv` | Fresh August 5m bid/ask CSVs |
| `download/xauusd-m15-{bid,ask}-2026-08-01-2026-09-01.csv` | Fresh August 15m bid/ask CSVs |
| `download/august_2026_download_manifest.json` | URLs, row counts, timestamps, hashes |
| `strategy2_august.py` | August warm-start + standalone test runner |
| `strategy2_august_results/august_summaries_m5.json` | Full 5m August summaries and diagnostics |
| `strategy2_august_results/august_summaries_m15.json` | Full 15m August summaries and diagnostics |
| `strategy2_august_results/trades_*.csv` | Individual August trade lists (warm-start and standalone) |
| `strategy2_august_report.md` | This report |

Reproduce:

```bash
python3 download_dukascopy_august.py
python3 strategy2_august.py
```

This August test used only the **5m scalping** and **15m intraday** styles. No other style or timeframe was tested or promoted.
