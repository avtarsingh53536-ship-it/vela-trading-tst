#!/usr/bin/env python3
"""Four pre-registered XAUUSD strategy hypotheses, 5m scalping + 15m intraday.

Strategies (fixed before seeing results):
1. trend_pullback: HTF EMA20/50 trend + pullback to 20 EMA + rejection close.
   Entry next bar open, structural 5-bar stop, TP = 1.5R.
2. sweep_reversal: prior-day / Asian-range high-low liquidity sweep with
   same-bar rejection close. Entry next bar open, stop beyond sweep extreme
   + 0.15 ATR, TP = 1.2R.
3. london_orb: 07:00-08:59 UTC London range, 0.5-2.5 ATR wide; first close
   outside range -> wait up to 8 bars for retest + rejection; entry next bar
   open; stop opposite side of range + 0.15 ATR, TP = 2.0R.
4. range_meanrev: ADX14 < 20, stretch >=1.2 ATR from daily VWAP, rejection
   close; entry next bar open; stop beyond bar extreme + 0.15 ATR, TP = 1.0R.

Execution:
- All prices are Dukascopy bid/ask; long entry ask / exit bid; short entry
  bid / exit ask. Spread is therefore embedded. No extra commission in
  primary results; stress adds $0.10/$0.25/$0.50 per oz round-turn.
- Signals at bar close, entry at next bar open only if next bar is the exact
  next timestamp (no stale fills across gaps).
- Conservative intrabar rule: if SL and TP both touched in one bar, SL first.
- One position at a time. EOD forced close 20:55 (5m) / 20:45 (15m) UTC.
- Position size fixed 1 oz (= 0.01 standard lot proxy), starting capital $200.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

INITIAL_CAPITAL = 200.0
QTY = 1.0
SPREAD_FILTER = 1.50
PERIODS = [
    ("train_2024_2025", pd.Timestamp("2024-01-01", tz="UTC"), pd.Timestamp("2026-01-01", tz="UTC")),
    ("oos_2026JanOct", pd.Timestamp("2026-01-01", tz="UTC"), pd.Timestamp("2026-11-01", tz="UTC")),
    ("holdout_2026NovDec", pd.Timestamp("2026-11-01", tz="UTC"), pd.Timestamp("2026-12-30", tz="UTC")),
]

FILES = {
    "train": {
        tf: (
            f"download/xauusd-{tf}-bid-2024-01-01-2026-01-01.csv",
            f"download/xauusd-{tf}-ask-2024-01-01-2026-01-01.csv",
        )
        for tf in ("m5", "m15")
    },
    "oos": {
        tf: (
            f"download/xauusd-{tf}-bid-2026-01-01-2026-11-01.csv",
            f"download/xauusd-{tf}-ask-2026-01-01-2026-11-01.csv",
        )
        for tf in ("m5", "m15")
    },
    "holdout": {
        tf: (
            f"download/xauusd-{tf}-bid-2026-11-01-2026-12-30.csv",
            f"download/xauusd-{tf}-ask-2026-11-01-2026-12-30.csv",
        )
        for tf in ("m5", "m15")
    },
}


def wilder_smooth(x, n):
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    out[n - 1] = np.mean(x[:n])
    for i in range(n, len(x)):
        out[i] = (out[i - 1] * (n - 1) + x[i]) / n
    return out


def atr14(h, l, c, n=14):
    prev = np.roll(c, 1)
    prev[0] = np.nan
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev), np.abs(l - prev)))
    tr[0] = h[0] - l[0]
    return wilder_smooth(tr, n)


def adx14(h, l, c, n=14):
    m = len(c)
    tr = np.zeros(m)
    plus_dm = np.zeros(m)
    minus_dm = np.zeros(m)
    tr[0] = h[0] - l[0]
    for i in range(1, m):
        up = h[i] - h[i - 1]
        down = l[i - 1] - l[i]
        plus_dm[i] = up if (up > down and up > 0) else 0.0
        minus_dm[i] = down if (down > up and down > 0) else 0.0
        tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
    atr = wilder_smooth(tr, n)
    ps = wilder_smooth(plus_dm, n)
    ms = wilder_smooth(minus_dm, n)
    denom = np.where(atr == 0, np.nan, atr)
    pdi = 100 * ps / denom
    mdi = 100 * ms / denom
    dx = 100 * np.abs(pdi - mdi) / np.where((pdi + mdi) == 0, np.nan, (pdi + mdi))
    adx = np.full(m, np.nan)
    start = 2 * n - 2
    if m > start:
        adx[start] = np.mean(dx[n - 1 : start + 1])
        for i in range(start + 1, m):
            adx[i] = (adx[i - 1] * (n - 1) + dx[i]) / n
    return adx


def load_tf(tf):
    bids, asks = [], []
    for key in ("train", "oos", "holdout"):
        bp, ap = FILES[key][tf]
        bids.append(pd.read_csv(bp))
        asks.append(pd.read_csv(ap))
    bid = pd.concat(bids, ignore_index=True)
    ask = pd.concat(asks, ignore_index=True)
    for d in (bid, ask):
        d["timestamp"] = pd.to_datetime(d["timestamp"], unit="ms", utc=True)
    bid = bid.sort_values("timestamp").drop_duplicates("timestamp")
    ask = ask.sort_values("timestamp").drop_duplicates("timestamp")
    m = bid.merge(ask, on="timestamp", suffixes=("_b", "_a"))
    df = pd.DataFrame({"timestamp": m["timestamp"]})
    for col in ("open", "high", "low", "close"):
        df[f"b_{col}"] = m[f"{col}_b"].astype(float)
        df[f"a_{col}"] = m[f"{col}_a"].astype(float)
        df[col] = (df[f"b_{col}"] + df[f"a_{col}"]) / 2.0
    # Equal-weight session VWAP: the 2024-2025 Dukascopy mirror has no volume
    # column, so volume is fixed at 1.0 across every period for consistency.
    df["volume"] = 1.0
    df = df.reset_index(drop=True)
    return df


def add_indicators(df, tf):
    ts = df["timestamp"]
    o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    n = len(df)
    df["atr"] = atr14(h, l, c, 14)
    df["adx"] = adx14(h, l, c, 14)
    df["ema20"] = pd.Series(c).ewm(span=20, adjust=False).mean().to_numpy()
    df["ema50"] = pd.Series(c).ewm(span=50, adjust=False).mean().to_numpy()
    df["spread"] = (df["a_close"] - df["b_close"]).to_numpy(float)

    # Trading day starts at 22:00 UTC (shift +2h groups Sunday 22:00 with Monday).
    shifted = ts + pd.Timedelta(hours=2)
    df["td"] = shifted.dt.normalize()
    df["td_date"] = shifted.dt.date.to_numpy()
    df["hour"] = ts.dt.hour.to_numpy()
    df["minute"] = ts.dt.minute.to_numpy()

    daily = df.groupby("td").agg(day_high=("high", "max"), day_low=("low", "min")).sort_index()
    prev = daily.shift(1)
    df["prev_high"] = df["td"].map(prev["day_high"]).astype(float)
    df["prev_low"] = df["td"].map(prev["day_low"]).astype(float)

    asian_mask = df["hour"] < 7
    asian = df.loc[asian_mask].groupby("td").agg(ah=("high", "max"), al=("low", "min"))
    df["asian_high"] = df["td"].map(asian["ah"]).astype(float)
    df["asian_low"] = df["td"].map(asian["al"]).astype(float)

    london_mask = (df["hour"] >= 7) & (df["hour"] < 9)
    london = df.loc[london_mask].groupby("td").agg(lh=("high", "max"), ll=("low", "min"))
    df["london_high"] = df["td"].map(london["lh"]).astype(float)
    df["london_low"] = df["td"].map(london["ll"]).astype(float)

    tp = (df["high"] + df["low"] + df["close"]) / 3.0
    vol = df["volume"].clip(lower=0)
    cum_pv = (tp * vol).groupby(df["td"]).cumsum()
    cum_v = vol.groupby(df["td"]).cumsum()
    df["vwap"] = (cum_pv / cum_v.replace(0, np.nan)).astype(float)

    # Higher-timeframe EMA trend bias (15m for 5m entries; 60m for 15m entries)
    rule = "15min" if tf == "m5" else "60min"
    s = pd.Series(c, index=pd.DatetimeIndex(ts))
    htf = s.resample(rule, origin="start_day", label="left", closed="left").last().dropna()
    htf_ema20 = htf.ewm(span=20, adjust=False).mean()
    htf_ema50 = htf.ewm(span=50, adjust=False).mean()
    htf_df = pd.DataFrame(
        {
            "avail": htf.index + pd.Timedelta(rule),
            "htf_close": htf.to_numpy(float),
            "htf_ema20": htf_ema20.to_numpy(float),
            "htf_ema50": htf_ema50.to_numpy(float),
        }
    ).sort_values("avail")
    left = pd.DataFrame({"ts": ts.to_numpy(), "row": np.arange(n)}).sort_values("ts")
    merged = pd.merge_asof(left, htf_df, left_on="ts", right_on="avail", direction="backward").sort_values("row")
    hc = merged["htf_close"].to_numpy(float)
    he20 = merged["htf_ema20"].to_numpy(float)
    he50 = merged["htf_ema50"].to_numpy(float)
    df["bias_bull"] = (hc > he50) & (he20 > he50)
    df["bias_bear"] = (hc < he50) & (he20 < he50)
    # Prior 20-bar range for causal break-of-structure confirmation.
    df["prev20_high"] = df["high"].shift(1).rolling(20).max()
    df["prev20_low"] = df["low"].shift(1).rolling(20).min()
    return df


def stats(t, label=""):
    if len(t) == 0:
        return {"label": label, "trades": 0, "net": 0.0}
    net = t["net"].to_numpy(float)
    wins = net > 0
    losses = net < 0
    gp = float(net[wins].sum())
    gl = float(-net[losses].sum())
    pf = gp / gl if gl > 0 else (float("inf") if gp > 0 else 0.0)
    eq = INITIAL_CAPITAL + np.cumsum(net)
    eq_aug = np.concatenate([[INITIAL_CAPITAL], eq])
    peak = np.maximum.accumulate(eq_aug)
    dd = peak - eq_aug
    r = t["r_multiple"].to_numpy(float)
    risk = t["risk"].to_numpy(float)
    rr = t["rr_target"].to_numpy(float)
    return {
        "label": label,
        "trades": int(len(t)),
        "wins": int(wins.sum()),
        "losses": int(losses.sum()),
        "win_rate_pct": round(float(wins.mean() * 100), 2),
        "net": round(float(net.sum()), 2),
        "gross_profit": round(gp, 2),
        "gross_loss": round(gl, 2),
        "profit_factor": round(float(pf), 3) if np.isfinite(pf) else "inf",
        "final_equity": round(float(INITIAL_CAPITAL + net.sum()), 2),
        "return_pct": round(float(net.sum() / INITIAL_CAPITAL * 100), 2),
        "avg_trade": round(float(net.mean()), 3),
        "avg_r": round(float(np.nanmean(r)), 3) if len(r) else None,
        "median_r": round(float(np.nanmedian(r)), 3) if len(r) else None,
        "avg_win": round(float(net[wins].mean()), 3) if wins.any() else None,
        "avg_loss": round(float(net[losses].mean()), 3) if losses.any() else None,
        "max_drawdown": round(float(dd.max()), 2),
        "max_drawdown_pct": round(float((dd / peak).max() * 100), 2),
        "largest_win": round(float(net.max()), 2),
        "largest_loss": round(float(net.min()), 2),
        "avg_bars_held": round(float(t["bars_held"].mean()), 2),
        "min_equity": round(float(np.min(eq_aug)), 2),
        "first_equity_le_0_trade_no": int(np.argmax(eq_aug <= 0)) if (eq_aug <= 0).any() else None,
        "risk_mean": round(float(np.nanmean(risk)), 3) if len(risk) else None,
        "risk_max": round(float(np.nanmax(risk)), 3) if len(risk) else None,
        "risk_pct_200_mean": round(float(np.nanmean(risk) / INITIAL_CAPITAL * 100), 2) if len(risk) else None,
        "risk_pct_200_max": round(float(np.nanmax(risk) / INITIAL_CAPITAL * 100), 2) if len(risk) else None,
        "rr_target_mean": round(float(np.nanmean(rr)), 3) if len(rr) else None,
        "rr_target_min": round(float(np.nanmin(rr)), 3) if len(rr) else None,
        "rr_target_max": round(float(np.nanmax(rr)), 3) if len(rr) else None,
    }


def breakdown(t, col):
    if len(t) == 0:
        return []
    x = t.copy()
    if col == "side":
        key = x["side"]
    elif col == "exit_reason":
        key = x["exit_reason"]
    elif col == "context":
        key = x["context"]
    elif col == "session":
        def sess(h):
            if h < 7:
                return "Asia 00-07"
            if h < 12:
                return "London 07-12"
            if h < 16:
                return "LDN/NY 12-16"
            return "NY 16-20"
        key = pd.to_datetime(x["entry_time"], utc=True).dt.hour.map(sess)
    else:
        key = x[col]
    rows = []
    for k, g in x.groupby(key, observed=False):
        rows.append(stats(g, label=str(k)))
    return rows


def max_loss_streak(net):
    s = b = 0
    for x in net:
        if x <= 0:
            s += 1
            b = max(b, s)
        else:
            s = 0
    return b


def bootstrap(x, rng, n=5000):
    if len(x) == 0:
        return None
    idx = rng.integers(0, len(x), size=(n, len(x)))
    means = x[idx].mean(axis=1)
    totals = x[idx].sum(axis=1)
    return {
        "mean_ci95": [round(float(np.percentile(means, 2.5)), 3), round(float(np.percentile(means, 97.5)), 3)],
        "total_ci95": [round(float(np.percentile(totals, 2.5)), 2), round(float(np.percentile(totals, 97.5)), 2)],
        "prob_mean_le_0": round(float((means <= 0).mean()), 4),
    }


def entry_time_ok(strategy, hour):
    if strategy in ("trend_pullback", "sweep_reversal"):
        return 7 <= hour < 20
    if strategy == "london_orb":
        return 9 <= hour < 16
    if strategy == "range_meanrev":
        return hour < 20
    return False


def max_hold_for(strategy, tf):
    if strategy == "trend_pullback":
        return 24 if tf == "m5" else 32
    if strategy == "sweep_reversal":
        return 24 if tf == "m5" else 16
    if strategy == "london_orb":
        return 24 if tf == "m5" else 32
    if strategy == "range_meanrev":
        return 12 if tf == "m5" else 8
    return 24


def simulate(df, tf, strategy):
    n = len(df)
    o = df["open"].to_numpy(float)
    h = df["high"].to_numpy(float)
    l = df["low"].to_numpy(float)
    c = df["close"].to_numpy(float)
    bo = df["b_open"].to_numpy(float)
    bh = df["b_high"].to_numpy(float)
    bl = df["b_low"].to_numpy(float)
    bc = df["b_close"].to_numpy(float)
    ao = df["a_open"].to_numpy(float)
    ah = df["a_high"].to_numpy(float)
    al = df["a_low"].to_numpy(float)
    ac = df["a_close"].to_numpy(float)
    atr = df["atr"].to_numpy(float)
    adx = df["adx"].to_numpy(float)
    ema20 = df["ema20"].to_numpy(float)
    ema50 = df["ema50"].to_numpy(float)
    vwap = df["vwap"].to_numpy(float)
    spread = df["spread"].to_numpy(float)
    bias_bull = df["bias_bull"].to_numpy(bool)
    bias_bear = df["bias_bear"].to_numpy(bool)
    prev_high = df["prev_high"].to_numpy(float)
    prev_low = df["prev_low"].to_numpy(float)
    asian_high = df["asian_high"].to_numpy(float)
    asian_low = df["asian_low"].to_numpy(float)
    london_high = df["london_high"].to_numpy(float)
    london_low = df["london_low"].to_numpy(float)
    prev20_high = df["prev20_high"].to_numpy(float)
    prev20_low = df["prev20_low"].to_numpy(float)
    hours = df["hour"].to_numpy(int)
    minutes = df["minute"].to_numpy(int)
    ts = df["timestamp"]
    td_dates = df["td_date"].to_numpy()
    eod = np.zeros(n, dtype=bool)
    if tf == "m5":
        eod = (hours == 20) & (minutes == 55)
        bar_delta = pd.Timedelta(minutes=5)
    else:
        eod = (hours == 20) & (minutes == 45)
        bar_delta = pd.Timedelta(minutes=15)

    max_hold = max_hold_for(strategy, tf)
    trades = []
    position = None
    pending = None
    used_sweeps = set()
    sweep_setups = []
    sweep_candidate = None
    last_bos_bull = -10**9
    last_bos_bear = -10**9
    orb_state = {"date": None}

    def record_trade(pos, exit_i, exit_price, reason):
        sign = pos["side"]
        gross = (exit_price - pos["entry_price"]) * QTY * sign
        risk = pos["risk"]
        trades.append(
            {
                "strategy": strategy,
                "tf": tf,
                "side": "Long" if sign > 0 else "Short",
                "context": pos["context"],
                "signal_time": pos["signal_time"],
                "entry_time": pos["entry_time"],
                "exit_time": ts.iloc[exit_i],
                "entry_price": round(float(pos["entry_price"]), 3),
                "exit_price": round(float(exit_price), 3),
                "sl": round(float(pos["sl"]), 3),
                "tp": round(float(pos["tp"]), 3),
                "risk": round(float(risk), 3),
                "rr_target": pos["rr_target"],
                "net": round(float(gross), 3),
                "r_multiple": round(float(gross / risk), 3) if risk > 0 else None,
                "bars_held": int(exit_i - pos["entry_bar"]),
                "exit_reason": reason,
            }
        )

    def check_exit(pos, i, allow_time=True):
        sign = pos["side"]
        sl = pos["sl"]
        tp = pos["tp"]
        exit_price = None
        reason = None
        if sign > 0:
            if bo[i] <= sl:
                exit_price, reason = bo[i], "sl_gap"
            elif bo[i] >= tp:
                exit_price, reason = bo[i], "tp_gap"
            elif bl[i] <= sl:
                exit_price, reason = sl, "sl"
            elif bh[i] >= tp:
                exit_price, reason = tp, "tp"
        else:
            if ao[i] >= sl:
                exit_price, reason = ao[i], "sl_gap"
            elif ao[i] <= tp:
                exit_price, reason = ao[i], "tp_gap"
            elif ah[i] >= sl:
                exit_price, reason = sl, "sl"
            elif al[i] <= tp:
                exit_price, reason = tp, "tp"
        if exit_price is None and allow_time:
            if (i - pos["entry_bar"]) >= max_hold:
                exit_price = bc[i] if sign > 0 else ac[i]
                reason = "max_hold"
            elif eod[i]:
                exit_price = bc[i] if sign > 0 else ac[i]
                reason = "eod_close"
            elif i == n - 1:
                exit_price = bc[i] if sign > 0 else ac[i]
                reason = "forced_end"
        return exit_price, reason

    def update_state(i):
        """Update causal structural/sweep state using information closed at bar i."""
        nonlocal last_bos_bull, last_bos_bear
        if strategy == "trend_pullback":
            if not np.isnan(prev20_high[i]) and c[i] > prev20_high[i]:
                last_bos_bull = i
            if not np.isnan(prev20_low[i]) and c[i] < prev20_low[i]:
                last_bos_bear = i
            return None
        if strategy != "sweep_reversal" or np.isnan(atr[i]):
            return None

        hour = hours[i]
        valid_hours = 7 <= hour < 20
        best = None
        keep = []
        for st in sweep_setups:
            # 1) Wait up to 5 bars for MSS with displacement in sweep direction.
            if not st["confirmed"]:
                if i > st["expire_confirm"]:
                    continue
                if i > st["sweep_bar"]:
                    if st["dir"] == 1:
                        mss = (
                            c[i] > st["struct_level"]
                            and (c[i] - c[i - 1]) >= 0.5 * atr[i]
                            and c[i] > o[i]
                        )
                    else:
                        mss = (
                            c[i] < st["struct_level"]
                            and (c[i - 1] - c[i]) >= 0.5 * atr[i]
                            and c[i] < o[i]
                        )
                    if mss:
                        st["confirmed"] = True
                        st["confirm_bar"] = i
                        st["expire_retest"] = i + 8
            # 2) After MSS, wait up to 8 bars for a retest/rejection of swept level.
            if st["confirmed"]:
                if i > st["expire_retest"]:
                    continue
                if i >= st["confirm_bar"]:
                    if st["dir"] == 1:
                        st["extreme"] = min(st["extreme"], l[i])
                        retest = l[i] <= st["level"] and c[i] >= st["level"] and c[i] > o[i]
                        sl = st["extreme"] - 0.15 * atr[i]
                    else:
                        st["extreme"] = max(st["extreme"], h[i])
                        retest = h[i] >= st["level"] and c[i] <= st["level"] and c[i] < o[i]
                        sl = st["extreme"] + 0.15 * atr[i]
                    if retest and valid_hours and spread[i] <= SPREAD_FILTER:
                        cand = {
                            "side": st["dir"],
                            "sl": sl,
                            "rr": 1.2,
                            "context": f"sweep_{st['label']}",
                            "atr": atr[i],
                        }
                        if best is None or st["sweep_bar"] < best[0]:
                            best = (st["sweep_bar"], cand)
                        continue
            keep.append(st)
        sweep_setups[:] = keep

        if not valid_hours or spread[i] > SPREAD_FILTER or i < 3:
            return best[1] if best is not None else None

        high_levels = []
        low_levels = []
        if not np.isnan(prev_high[i]):
            high_levels.append(("PDH", prev_high[i]))
        if not np.isnan(prev_low[i]):
            low_levels.append(("PDL", prev_low[i]))
        if not np.isnan(asian_high[i]):
            high_levels.append(("AsianHigh", asian_high[i]))
        if not np.isnan(asian_low[i]):
            low_levels.append(("AsianLow", asian_low[i]))
        short_cands = []
        long_cands = []
        for label, level in high_levels:
            if h[i] > level and c[i] < level and c[i] < o[i]:
                ext = h[i] - level
                if 0 < ext <= 1.5 * atr[i]:
                    key = (td_dates[i], label, "high")
                    if key not in used_sweeps:
                        short_cands.append((ext, label, key, level))
        for label, level in low_levels:
            if l[i] < level and c[i] > level and c[i] > o[i]:
                ext = level - l[i]
                if 0 < ext <= 1.5 * atr[i]:
                    key = (td_dates[i], label, "low")
                    if key not in used_sweeps:
                        long_cands.append((ext, label, key, level))
        if bool(short_cands) == bool(long_cands):
            return best[1] if best is not None else None
        if short_cands:
            _, label, key, level = min(short_cands, key=lambda x: x[0])
            used_sweeps.add(key)
            sweep_setups.append(
                {
                    "dir": -1,
                    "label": label,
                    "level": level,
                    "extreme": h[i],
                    "sweep_bar": i,
                    "struct_level": float(np.min(l[i - 3 : i])),
                    "confirmed": False,
                    "expire_confirm": i + 5,
                }
            )
        else:
            _, label, key, level = min(long_cands, key=lambda x: x[0])
            used_sweeps.add(key)
            sweep_setups.append(
                {
                    "dir": 1,
                    "label": label,
                    "level": level,
                    "extreme": l[i],
                    "sweep_bar": i,
                    "struct_level": float(np.max(h[i - 3 : i])),
                    "confirmed": False,
                    "expire_confirm": i + 5,
                }
            )
        return best[1] if best is not None else None

    def signal_at(i):
        if strategy == "trend_pullback":
            if (
                i < 21
                or np.isnan(atr[i])
                or np.isnan(ema20[i])
                or np.isnan(ema50[i])
                or np.isnan(vwap[i])
            ):
                return None
            if spread[i] > SPREAD_FILTER:
                return None
            low5 = np.min(l[i - 4 : i + 1])
            high5 = np.max(h[i - 4 : i + 1])
            recent_bull_bos = (i - last_bos_bull) <= 20
            recent_bear_bos = (i - last_bos_bear) <= 20
            if (
                bias_bull[i]
                and recent_bull_bos
                and c[i] > ema50[i]
                and l[i] <= ema20[i]
                and c[i] > ema20[i]
                and c[i] > o[i]
                and abs(c[i] - vwap[i]) <= 1.5 * atr[i]
            ):
                sl = low5 - 0.15 * atr[i]
                if sl < c[i]:
                    return {"side": 1, "sl": sl, "rr": 1.5, "context": "trend_pullback", "atr": atr[i]}
            if (
                bias_bear[i]
                and recent_bear_bos
                and c[i] < ema50[i]
                and h[i] >= ema20[i]
                and c[i] < ema20[i]
                and c[i] < o[i]
                and abs(c[i] - vwap[i]) <= 1.5 * atr[i]
            ):
                sl = high5 + 0.15 * atr[i]
                if sl > c[i]:
                    return {"side": -1, "sl": sl, "rr": 1.5, "context": "trend_pullback", "atr": atr[i]}
            return None

        if strategy == "sweep_reversal":
            return sweep_candidate

        if strategy == "london_orb":
            hour = hours[i]
            if hour < 9 or hour >= 16 or np.isnan(atr[i]) or spread[i] > SPREAD_FILTER:
                return None
            if np.isnan(london_high[i]) or np.isnan(london_low[i]):
                return None
            day = td_dates[i]
            if orb_state.get("date") != day:
                width = london_high[i] - london_low[i]
                # 2-hour London range: scale 1-bar ATR by sqrt(number of bars).
                bars_in_range = 24 if tf == "m5" else 8
                expected_range = atr[i] * np.sqrt(bars_in_range)
                valid = 0.5 * expected_range <= width <= 2.5 * expected_range
                orb_state.clear()
                orb_state.update({"date": day, "valid": valid, "done": False, "setup": None})
            if not orb_state["valid"] or orb_state["done"]:
                return None
            rh, rl = london_high[i], london_low[i]
            setup = orb_state["setup"]
            if setup is None:
                if c[i] > rh:
                    orb_state["setup"] = {"dir": 1, "level": rh, "expire": i + 8, "high": rh, "low": rl}
                elif c[i] < rl:
                    orb_state["setup"] = {"dir": -1, "level": rl, "expire": i + 8, "high": rh, "low": rl}
                return None
            if i > setup["expire"]:
                orb_state["setup"] = None
                orb_state["done"] = True
                return None
            if setup["dir"] == 1:
                if c[i] < setup["low"]:
                    orb_state["setup"] = None
                    orb_state["done"] = True
                    return None
                if l[i] <= setup["level"] and c[i] > setup["level"] and c[i] > o[i]:
                    sl = setup["low"] - 0.15 * atr[i]
                    orb_state["setup"] = None
                    orb_state["done"] = True
                    return {"side": 1, "sl": sl, "rr": 2.0, "context": "london_orb", "atr": atr[i]}
            else:
                if c[i] > setup["high"]:
                    orb_state["setup"] = None
                    orb_state["done"] = True
                    return None
                if h[i] >= setup["level"] and c[i] < setup["level"] and c[i] < o[i]:
                    sl = setup["high"] + 0.15 * atr[i]
                    orb_state["setup"] = None
                    orb_state["done"] = True
                    return {"side": -1, "sl": sl, "rr": 2.0, "context": "london_orb", "atr": atr[i]}
            return None

        if strategy == "range_meanrev":
            if np.isnan(atr[i]) or np.isnan(adx[i]) or np.isnan(vwap[i]) or spread[i] > SPREAD_FILTER:
                return None
            if not (adx[i] < 20.0):
                return None
            lower = vwap[i] - 1.2 * atr[i]
            upper = vwap[i] + 1.2 * atr[i]
            long_ok = l[i] <= lower and c[i] > lower and c[i] > o[i]
            short_ok = h[i] >= upper and c[i] < upper and c[i] < o[i]
            if long_ok and not short_ok:
                sl = l[i] - 0.15 * atr[i]
                return {"side": 1, "sl": sl, "rr": 1.0, "context": "range_meanrev", "atr": atr[i]}
            if short_ok and not long_ok:
                sl = h[i] + 0.15 * atr[i]
                return {"side": -1, "sl": sl, "rr": 1.0, "context": "range_meanrev", "atr": atr[i]}
            return None
        return None

    for i in range(n):
        # 1) Existing position management
        if position is not None:
            exit_price, reason = check_exit(position, i, allow_time=True)
            if exit_price is not None:
                record_trade(position, i, exit_price, reason)
                position = None

        # 2) Entry from previous-bar signal at current open
        if position is None and pending is not None:
            sig = pending
            pending = None
            expected_next = sig["signal_time"] + bar_delta
            if (
                ts.iloc[i] == expected_next
                and entry_time_ok(strategy, hours[i])
                and not eod[i]
                and spread[i - 1] <= SPREAD_FILTER
            ):
                sign = sig["side"]
                entry_price = ao[i] if sign > 0 else bo[i]
                sl = sig["sl"]
                risk = (entry_price - sl) if sign > 0 else (sl - entry_price)
                atr_sig = sig["atr"]
                max_risk = 4.0 * atr_sig
                if strategy == "london_orb":
                    # Stops are the opposite side of a 2-hour range, so scale cap.
                    bars_in_range = 24 if tf == "m5" else 8
                    max_risk = 3.0 * atr_sig * np.sqrt(bars_in_range)
                if np.isfinite(risk) and 0.25 * atr_sig <= risk <= max_risk:
                    tp = entry_price + sig["rr"] * risk if sign > 0 else entry_price - sig["rr"] * risk
                    pos = {
                        "side": sign,
                        "context": sig["context"],
                        "signal_time": sig["signal_time"],
                        "entry_time": ts.iloc[i],
                        "entry_bar": i,
                        "entry_price": entry_price,
                        "sl": sl,
                        "tp": tp,
                        "risk": risk,
                        "rr_target": sig["rr"],
                    }
                    # Same-bar SL/TP check; conservative SL first
                    exit_price, reason = check_exit(pos, i, allow_time=False)
                    if exit_price is not None:
                        record_trade(pos, i, exit_price, reason)
                        position = None
                    else:
                        position = pos

        # 3) Update causal state and generate a new signal at this bar close
        sweep_candidate = update_state(i)
        if position is None and pending is None:
            sig = signal_at(i)
            if sig is not None:
                sig["signal_time"] = ts.iloc[i]
                pending = sig

    if position is not None:
        i = n - 1
        exit_price = bc[i] if position["side"] > 0 else ac[i]
        record_trade(position, i, exit_price, "forced_end")
        position = None

    return pd.DataFrame(trades)


def period_diagnostics(sub, rng):
    net = sub["net"].to_numpy(float)
    out = {
        "stats": stats(sub),
        "bootstrap": bootstrap(net, rng),
        "max_consecutive_losses": max_loss_streak(net) if len(net) else None,
        "profit_concentration": {
            "largest_trade": round(float(net.max()), 2) if len(net) else None,
            "net_excluding_top1": round(float(np.sort(net)[:-1].sum()), 2) if len(net) > 1 else None,
            "net_excluding_top3": round(float(np.sort(net)[:-3].sum()), 2) if len(net) > 3 else None,
            "net_excluding_top5": round(float(np.sort(net)[:-5].sum()), 2) if len(net) > 5 else None,
        },
        "cost_stress": {},
    }
    for extra in (0.10, 0.25, 0.50):
        tmp = sub.copy()
        tmp["net"] = tmp["net"] - extra * QTY
        out["cost_stress"][f"extra_{extra:.2f}"] = stats(tmp)
    return out


def summarize_variant(trades, strategy, tf, rng):
    out = {
        "strategy": strategy,
        "tf": tf,
        "overall": stats(trades, "overall"),
        "overall_diagnostics": period_diagnostics(trades, rng),
        "periods": {},
        "by_side": breakdown(trades, "side"),
        "by_context": breakdown(trades, "context"),
        "by_exit_reason": breakdown(trades, "exit_reason"),
        "by_session": breakdown(trades, "session"),
    }
    if len(trades):
        et = pd.to_datetime(trades["entry_time"], utc=True)
        for name, start, end in PERIODS:
            sub = trades[(et >= start) & (et < end)].copy()
            out["periods"][name] = period_diagnostics(sub, rng)
        monthly = trades.copy()
        monthly["month"] = et.dt.strftime("%Y-%m")
        out["by_month"] = []
        for m, g in monthly.groupby("month"):
            out["by_month"].append(stats(g, label=str(m)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="plan_results")
    ap.add_argument("--tf", default="both")
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(exist_ok=True)
    strategies = ("trend_pullback", "sweep_reversal", "london_orb", "range_meanrev")
    rng = np.random.default_rng(42)
    tfs = ("m5", "m15") if args.tf == "both" else (args.tf,)
    for tf in tfs:
        print(f"\n=== Loading {tf} ===", flush=True)
        df = add_indicators(load_tf(tf), tf)
        print(f"{tf} bars={len(df)} {df.timestamp.min()} -> {df.timestamp.max()}", flush=True)
        all_out = {}
        for strategy in strategies:
            print(f"Running {tf} {strategy}...", flush=True)
            trades = simulate(df, tf, strategy)
            trades.to_csv(out / f"trades_{tf}_{strategy}.csv", index=False)
            summary = summarize_variant(trades, strategy, tf, rng)
            all_out[f"{tf}_{strategy}"] = summary
            o = summary["overall"]
            print(
                f"  {strategy:15s} ALL N={o['trades']:4d} WR={o.get('win_rate_pct')} Net={o.get('net')} "
                f"PF={o.get('profit_factor')} DD%={o.get('max_drawdown_pct')} avgR={o.get('avg_r')}",
                flush=True,
            )
            for pname in ("train_2024_2025", "oos_2026JanOct", "holdout_2026NovDec"):
                p = summary["periods"].get(pname, {}).get("stats", {})
                print(
                    f"    {pname:20s} N={p.get('trades', 0):4d} WR={p.get('win_rate_pct')} "
                    f"Net={p.get('net', 0):8.2f} PF={p.get('profit_factor')} "
                    f"DD%={p.get('max_drawdown_pct')} avgR={p.get('avg_r')}",
                    flush=True,
                )
        (out / f"all_summaries_{tf}.json").write_text(json.dumps(all_out, indent=2, default=str))
    print("\nDONE", flush=True)


if __name__ == "__main__":
    main()
