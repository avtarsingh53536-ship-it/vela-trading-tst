# Strategy 1 Backtest Report — XAUUSD EMA 9/20 Cross + CHOP

## Brutal truth first
- Pine default test window is 2026-11-30 to 2026-12-31. Downloaded data ends 2026-10-30. Literal Pine defaults = **0 trades**.
- Tested full available data instead: **2026-01-02 06:55 UTC → 2026-10-30 20:55 UTC** (signals start after EMA/CHOP warmup).
- 5m with $200: equity hits **<= $0 on 2026-01-14** (~100 trades in). Real broker = blown account/margin call. Pine margin settings (`margin_long=0`, `margin_short=0`) let the simulation continue into negative equity, so the end result is fictional survival.
- 15m with $200: equity hits **<= $0 on 2026-01-29**. Also blown early.
- 5m net result **-$437.62**, PF **0.96**, win rate **39.95%** over 2,308 trades. Gross before commission +$831.78, commissions -$1,269.40. Break-even round-trip cost ≈ $0.36/trade; modeled cost is $0.55/trade.
- 5m out-of-sample 30% is negative **before costs** (-$84.56 gross) and -$465.71 net, PF 0.82. The apparent in-sample breakeven (+$28.09 net, PF 1.003) did not hold.
- 15m: 790 trades, win rate 39.49%, net **-$481.24**, PF **0.924**. Gross before commission -$46.74 — no edge even before costs.
- Pass/fail against balanced criteria (PF≥1.2, net>0, max DD≤10%, ≥20 trades): **FAIL on every count** for both 5m and 15m.

## Method / assumptions
- Source: Dukascopy XAUUSD bid OHLCV, UTC. m5 59,123 bars; m15 19,708 bars.
- Initial capital $200; fixed qty 1 unit = 1 oz => $1 P&L per $1 XAU move.
- Commission $0.275 per order ($0.55 round trip). Slippage 0. Pine `process_orders_on_close=false`: signal on close, fill next open.
- EMA seeded with SMA(length) matching Pine `ta.ema`; CHOP = 100*log10(sum(TR,14)/(highest(high,14)-lowest(low,14)))/log10(14).
- Entry only 38.2 < CHOP < 61.8 at signal-bar close; exit on opposite cross or CHOP <=38.2 / >=61.8; opposite signal with CHOP allowed reverses directly.
- CHOP bucket tables use fill-bar CHOP to match Pine dashboard `chop[barsFromEntry]`; signal-bar CHOP sensitivity is included separately for 5m.
- Independent Python replication, not TradingView broker emulator. Data feed and reversal commission handling could differ slightly.

## M5 results
- Bars: 59,123; range 2026-01-01 23:00:00+00:00 to 2026-10-30 20:55:00+00:00
- Overall: **2308 trades**, **39.95% win rate**, **net $-437.62**, **PF 0.96**, final equity $-237.62, avg trade $-0.190, avg win $11.467, avg loss $-7.944, avg bars held 8.39
- First equity <= $0: **2026-01-14 12:10:00+00:00**

### In-sample / out-of-sample (70/30 chronological by entry time)
| Segment | Trades | Win % | Net $ | PF | Final eq | Avg $ | Avg win | Avg loss |
|---|---|---|---|---|---|---|---|---|
| IS 70% | 1615 | 40.68% | 28.09 | 1.00 | 228.09 | 0.02 | 12.81 | -8.76 |
| OOS 30% | 693 | 38.24% | -465.71 | 0.82 | -265.71 | -0.67 | 8.13 | -6.12 |
- IS 70% gross **$916.34**, commission **$888.25**, net **$28.09**
- OOS 30% gross **$-84.56**, commission **$381.15**, net **$-465.71**
- IS dates: 2026-01-02 06:55:00+00:00 → 2026-08-06 13:10:00+00:00; OOS dates: 2026-08-06 13:50:00+00:00 → 2026-10-30 20:55:00+00:00

### By direction
| Group | Trades | Win % | Net $ | PF | Avg $ |
|---|---|---|---|---|---|
| Long | 1155 | 39.74% | -810.03 | 0.86 | -0.70 |
| Short | 1153 | 40.16% | 372.41 | 1.07 | 0.32 |

### By entry weekday (UTC)
| Group | Trades | Win % | Net $ | PF | Avg $ |
|---|---|---|---|---|---|
| Fri | 426 | 40.38% | 195.27 | 1.09 | 0.46 |
| Mon | 480 | 39.58% | -273.09 | 0.89 | -0.57 |
| Sun | 26 | 46.15% | 168.33 | 2.96 | 6.47 |
| Thu | 479 | 37.58% | -169.73 | 0.92 | -0.35 |
| Tue | 463 | 38.44% | -236.92 | 0.89 | -0.51 |
| Wed | 434 | 43.78% | -121.48 | 0.94 | -0.28 |

### By CHOP at entry (fill-bar CHOP, Pine dashboard method)
| Group | Trades | Win % | Net $ | PF | Avg $ |
|---|---|---|---|---|---|
| 38.2-45 | 417 | 49.88% | 133.64 | 1.07 | 0.32 |
| 45-52 | 865 | 41.39% | -133.34 | 0.97 | -0.15 |
| 52-61.8 | 873 | 31.84% | -801.53 | 0.81 | -0.92 |

### By entry month
| Group | Trades | Win % | Net $ | PF | Avg $ |
|---|---|---|---|---|---|
| 2026-01 | 238 | 36.55% | 155.42 | 1.13 | 0.65 |
| 2026-02 | 220 | 41.82% | -45.03 | 0.97 | -0.20 |
| 2026-03 | 237 | 41.35% | 35.60 | 1.02 | 0.15 |
| 2026-04 | 233 | 37.77% | -361.22 | 0.70 | -1.55 |
| 2026-05 | 225 | 45.78% | 97.02 | 1.11 | 0.43 |
| 2026-06 | 204 | 44.12% | 288.17 | 1.34 | 1.41 |
| 2026-07 | 224 | 35.27% | -160.37 | 0.81 | -0.72 |
| 2026-08 | 224 | 43.30% | 88.17 | 1.10 | 0.39 |
| 2026-09 | 242 | 35.12% | -313.30 | 0.69 | -1.29 |
| 2026-10 | 261 | 39.46% | -222.06 | 0.75 | -0.85 |

### By exit reason
| Group | Trades | Win % | Net $ | PF | Avg $ |
|---|---|---|---|---|---|
| chop_exit | 1318 | 67.83% | 8,262.70 | 5.05 | 6.27 |
| forced_end_of_data | 1 | 100.00% | 2.09 | inf | 2.10 |
| reverse_to_long | 498 | 3.41% | -4,142.07 | 0.05 | -8.32 |
| reverse_to_short | 491 | 2.04% | -4,560.34 | 0.01 | -9.29 |

- Gross P&L $831.78; commissions $1269.40; net $-437.62.
- Largest win $218.70; largest loss $-76.39; avg bars held 8.39 (~42 trading minutes).

### Signal-bar CHOP bucket sensitivity (5m)
| Signal CHOP bucket | Trades | Win % | Net $ | Avg $ |
|---|---|---|---|---|
| 38.2-45 | 364 | 44.51% | -186.05 | -0.51 |
| 45-52 | 841 | 43.28% | -108.55 | -0.13 |
| 52-61.8 | 1103 | 35.90% | -143.02 | -0.13 |
- Signal-bar CHOP buckets are all negative on 5m; fill-bar bucket 38.2–45 turns slightly positive only because CHOP has moved by the fill bar. Do not treat that as a robust edge.

## M15 results
- Bars: 19,708; range 2026-01-01 23:00:00+00:00 to 2026-10-30 20:45:00+00:00
- Overall: **790 trades**, **39.49% win rate**, **net $-481.24**, **PF 0.924**, final equity $-281.24, avg trade $-0.609, avg win $18.708, avg loss $-13.218, avg bars held 7.98
- First equity <= $0: **2026-01-29 14:00:00+00:00**

### In-sample / out-of-sample (70/30 chronological by entry time)
| Segment | Trades | Win % | Net $ | PF | Final eq | Avg $ | Avg win | Avg loss |
|---|---|---|---|---|---|---|---|---|
| IS 70% | 553 | 37.07% | -561.15 | 0.89 | -361.15 | -1.01 | 21.30 | -14.16 |
| OOS 30% | 237 | 45.15% | 79.91 | 1.06 | 279.91 | 0.34 | 13.74 | -10.69 |
- IS 70% gross **$-257.00**, commission **$304.15**, net **$-561.15**
- OOS 30% gross **$210.26**, commission **$130.35**, net **$79.91**
- IS dates: 2026-01-02 13:45:00+00:00 → 2026-07-31 18:00:00+00:00; OOS dates: 2026-08-03 01:45:00+00:00 → 2026-10-30 02:45:00+00:00

### By direction
| Group | Trades | Win % | Net $ | PF | Avg $ |
|---|---|---|---|---|---|
| Long | 383 | 40.73% | -373.31 | 0.88 | -0.97 |
| Short | 407 | 38.33% | -107.94 | 0.97 | -0.27 |

### By entry weekday (UTC)
| Group | Trades | Win % | Net $ | PF | Avg $ |
|---|---|---|---|---|---|
| Fri | 165 | 37.58% | 9.89 | 1.01 | 0.06 |
| Mon | 140 | 36.43% | -524.81 | 0.55 | -3.75 |
| Sun | 20 | 25.00% | -45.64 | 0.72 | -2.28 |
| Thu | 164 | 42.07% | 88.60 | 1.07 | 0.54 |
| Tue | 144 | 40.28% | 31.99 | 1.03 | 0.22 |
| Wed | 157 | 42.68% | -41.28 | 0.96 | -0.26 |

### By CHOP at entry (fill-bar CHOP, Pine dashboard method)
| Group | Trades | Win % | Net $ | PF | Avg $ |
|---|---|---|---|---|---|
| 38.2-45 | 151 | 52.32% | 162.91 | 1.15 | 1.08 |
| 45-52 | 293 | 39.59% | -100.20 | 0.96 | -0.34 |
| 52-61.8 | 296 | 29.05% | -981.62 | 0.63 | -3.32 |

### By entry month
| Group | Trades | Win % | Net $ | PF | Avg $ |
|---|---|---|---|---|---|
| 2026-01 | 65 | 29.23% | -188.79 | 0.71 | -2.90 |
| 2026-02 | 81 | 39.51% | 115.74 | 1.16 | 1.43 |
| 2026-03 | 91 | 30.77% | -301.83 | 0.76 | -3.32 |
| 2026-04 | 85 | 38.82% | 62.74 | 1.09 | 0.74 |
| 2026-05 | 71 | 38.03% | -4.63 | 0.99 | -0.07 |
| 2026-06 | 80 | 40.00% | -151.47 | 0.76 | -1.89 |
| 2026-07 | 80 | 42.50% | -92.92 | 0.79 | -1.16 |
| 2026-08 | 70 | 55.71% | 194.72 | 1.51 | 2.78 |
| 2026-09 | 87 | 39.08% | -78.28 | 0.86 | -0.90 |
| 2026-10 | 80 | 42.50% | -36.53 | 0.92 | -0.46 |

### By exit reason
| Group | Trades | Win % | Net $ | PF | Avg $ |
|---|---|---|---|---|---|
| chop_exit | 435 | 69.20% | 4,768.32 | 5.73 | 10.96 |
| reverse_to_long | 179 | 3.35% | -2,632.46 | 0.02 | -14.71 |
| reverse_to_short | 176 | 2.84% | -2,617.10 | 0.01 | -14.87 |

- Gross P&L $-46.74; commissions $434.50; net $-481.24.
- Largest win $137.00; largest loss $-81.16; avg bars held 7.98 (~120 trading minutes).
