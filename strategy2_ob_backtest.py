#!/usr/bin/env python3
"""
Strategy 2: Order Block only — XAUUSD 5m scalping / 15m intraday.

Rules are explicit and fixed before looking at results:

Structure / liquidity (computed on mid-price = (bid+ask)/2):
- Confirmed swing pivots: 3 bars left / 3 bars right, strict high/low.
- Active liquidity = confirmed, untaken swing highs/lows.
- Sweep (high): bar high > level and close < level. Sweep (low): bar low < level and close > level.
- Fakeout (high): bar closes above level, then within 3 bars closes back below it.
  Fakeout (low): bar closes below level, then within 3 bars closes back above it.
- Break of structure (BOS): bar close beyond an active swing level (close above high / below low).

Valid Order Block:
- Bullish OB: last down-close candle 2..6 bars before a bullish BOS bar, with
  * displacement: close[BOS] - close[OB] >= 1.5 * ATR14 at OB, and
  * at least one bullish FVG (low[k] > high[k-2]) between OB and BOS.
- Bearish OB: symmetric with last up-close candle and bearish FVG (high[k] < low[k-2]).
- Context: within 6 bars of BOS, the most recent liquidity event on the relevant side
  is sweep -> "sweep", fakeout -> "fakeout", otherwise "none". Sweep/fakeout context
  is measured relative to the OB side (low-side events for bullish OB, high-side for bearish).
- OB zone = full OB candle range; entry limit = 50% (mean threshold).
- SL = beyond OB extreme (or liquidity-event extreme if context exists) +/- 0.15*ATR buffer.
- TP = nearest opposing confirmed swing liquidity level clearing >= min_rr R.
  Primary target map: all confirmed swing highs/lows known before entry ("all_swings").
  Stress target map: only still-untapped swing levels ("untapped").
  If no qualifying level exists, skip setup.
- Freshness: one fill per OB; a close beyond the far side invalidates before fill;
  expiry after N bars (48 x 5m = 4h; 32 x 15m = 8h). Only one position at a time;
  if several OBs are live, the oldest unfilled OB gets priority for the fill check.
- Displacement is close-to-close vs the OB close; FVG is a strict 3-candle gap between
  the OB and the BOS bar. ATR14 uses Wilder smoothing on mid-price.

Execution:
- Signals/OBs created at bar close, active next bar. Limit fill checked with ask/bid high/low.
- Long fills at ask, exits at bid; short fills at bid, exits at ask -> real Dukascopy spread included.
- No extra commission or slippage in primary result (spread already included).
- Conservative intrabar convention: if SL and TP both inside one bar, SL is assumed first.
- Position size fixed 1 oz (0.01 lot convention), $200 initial capital.
- Daily maintenance break: no new entries at/after 20:00 UTC; open trades closed at last bar
  before 21:00 UTC (20:55 for 5m, 20:45 for 15m) at close.
- 5m scalp: max hold 24 bars (2 hours). 15m intraday: max hold 32 bars (8 hours) + EOD close.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

INITIAL_CAPITAL = 200.0
QTY = 1.0
SWING_L = 3
SWING_R = 3
ATR_LEN = 14
DISP_MULT = 1.5
CONTEXT_LOOKBACK = 6
OB_SEARCH_BACK = 6  # bars before BOS to search for OB candle (2..6)
FAKEOUT_WINDOW = 3
MIN_RR = 1.5


def pine_atr(h, l, c, length=14):
    n = len(c)
    prev_c = np.roll(c, 1)
    prev_c[0] = np.nan
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    tr[0] = h[0] - l[0]
    atr = np.full(n, np.nan)
    if n < length:
        return atr
    atr[length - 1] = np.mean(tr[:length])
    for i in range(length, n):
        atr[i] = (atr[i - 1] * (length - 1) + tr[i]) / length
    return atr


def find_pivots(h, l, left=3, right=3):
    n = len(h)
    ph = np.zeros(n, dtype=bool)
    pl = np.zeros(n, dtype=bool)
    for j in range(left, n - right):
        left_h = h[j - left : j]
        right_h = h[j + 1 : j + right + 1]
        if h[j] > left_h.max() and h[j] > right_h.max():
            ph[j] = True
        left_l = l[j - left : j]
        right_l = l[j + 1 : j + right + 1]
        if l[j] < left_l.min() and l[j] < right_l.min():
            pl[j] = True
    return ph, pl


def prepare(tf: str, end_bar=None, bid_path=None, ask_path=None, start=None, end=None):
    if bid_path is None:
        bid_path = f"download/xauusd-{tf}-bid-2026-01-01-2026-11-01.csv"
    if ask_path is None:
        ask_path = f"download/xauusd-{tf}-ask-2026-01-01-2026-11-01.csv"
    bid = pd.read_csv(bid_path)
    ask = pd.read_csv(ask_path)
    if end_bar is not None:
        bid = bid.iloc[:end_bar].copy()
        ask = ask.iloc[:end_bar].copy()
    for d in (bid, ask):
        d["timestamp"] = pd.to_datetime(d["timestamp"], unit="ms", utc=True)
    if start is not None:
        start_ts = pd.Timestamp(start, tz="UTC") if pd.Timestamp(start).tz is None else pd.Timestamp(start)
        bid = bid[bid["timestamp"] >= start_ts].copy()
        ask = ask[ask["timestamp"] >= start_ts].copy()
    if end is not None:
        end_ts = pd.Timestamp(end, tz="UTC") if pd.Timestamp(end).tz is None else pd.Timestamp(end)
        bid = bid[bid["timestamp"] < end_ts].copy()
        ask = ask[ask["timestamp"] < end_ts].copy()
    m = bid.merge(ask, on="timestamp", suffixes=("_b", "_a"))
    df = pd.DataFrame({"timestamp": m["timestamp"]})
    for col in ["open", "high", "low", "close"]:
        df[f"b_{col}"] = m[f"{col}_b"].astype(float)
        df[f"a_{col}"] = m[f"{col}_a"].astype(float)
        df[col] = (df[f"b_{col}"] + df[f"a_{col}"]) / 2.0
    df["volume"] = m["volume_b"].astype(float)
    df = df.reset_index(drop=True)
    df["atr"] = pine_atr(df["high"].to_numpy(), df["low"].to_numpy(), df["close"].to_numpy(), ATR_LEN)
    ph, pl = find_pivots(df["high"].to_numpy(), df["low"].to_numpy(), SWING_L, SWING_R)
    df["piv_high"] = ph
    df["piv_low"] = pl
    return df


def run_variant(
    df,
    tf,
    context_filter="all",
    target_mode="all_swings",
    min_rr=MIN_RR,
    disp_mult=DISP_MULT,
    expiry_bars=None,
    max_hold_bars=None,
    ob_search_back=OB_SEARCH_BACK,
    ob_min_offset=2,
    require_fvg=True,
    require_disp=True,
):
    if max_hold_bars is None:
        max_hold_bars = 24 if tf == "m5" else 32
    if expiry_bars is None:
        expiry_bars = 48 if tf == "m5" else 32
    if target_mode not in ("all_swings", "untapped"):
        raise ValueError(f"unknown target_mode: {target_mode}")
    n = len(df)
    bo, bh, bl, bc = df["b_open"].to_numpy(), df["b_high"].to_numpy(), df["b_low"].to_numpy(), df["b_close"].to_numpy()
    ao, ah, al, ac = df["a_open"].to_numpy(), df["a_high"].to_numpy(), df["a_low"].to_numpy(), df["a_close"].to_numpy()
    o, h, l, c = df["open"].to_numpy(), df["high"].to_numpy(), df["low"].to_numpy(), df["close"].to_numpy()
    atr = df["atr"].to_numpy()
    piv_h = df["piv_high"].to_numpy()
    piv_l = df["piv_low"].to_numpy()
    dt = pd.DatetimeIndex(df["timestamp"])

    active_levels = []  # untapped liquidity: side high/low, price, pivot_idx, confirm_bar
    all_levels = []     # full marked liquidity map (confirmed swings; used for TP targets)
    pending_fakeouts = []  # dicts: side high/low, price, break_bar, extreme
    active_obs = []
    position = None
    trades = []

    last_sweep_low_idx, last_sweep_low_extreme = -10**9, np.nan
    last_sweep_high_idx, last_sweep_high_extreme = -10**9, np.nan
    last_fakeout_low_idx, last_fakeout_low_extreme = -10**9, np.nan
    last_fakeout_high_idx, last_fakeout_high_extreme = -10**9, np.nan
    counts = {
        "pivots_high": 0,
        "pivots_low": 0,
        "sweeps_high": 0,
        "sweeps_low": 0,
        "breaks_high": 0,
        "breaks_low": 0,
        "fakeouts_high": 0,
        "fakeouts_low": 0,
        "obs_bull": 0,
        "obs_bear": 0,
        "obs_sweep": 0,
        "obs_fakeout": 0,
        "obs_none": 0,
        "skipped_no_target": 0,
        "skipped_no_rr": 0,
    }

    def record_trade(pos, exit_i, exit_price, reason):
        gross = (exit_price - pos["entry_price"]) * QTY * pos["side_sign"]
        tr = {
            "side": "Long" if pos["side_sign"] > 0 else "Short",
            "context": pos["context"],
            "entry_time": pos["entry_time"],
            "exit_time": dt[exit_i],
            "entry_price": pos["entry_price"],
            "exit_price": exit_price,
            "sl": pos["sl"],
            "tp": pos["tp"],
            "risk": pos["risk"],
            "rr_target": pos["rr_target"],
            "gross": gross,
            "net": gross,
            "bars_held": exit_i - pos["entry_bar"],
            "exit_reason": reason,
            "ob_low": pos["ob_low"],
            "ob_high": pos["ob_high"],
            "ob_mid": pos["ob_mid"],
            "bos_bar": pos["bos_bar"],
            "entry_bar": pos["entry_bar"],
            "exit_bar": exit_i,
        }
        trades.append(tr)

    for i in range(n):
        hour = dt[i].hour
        minute = dt[i].minute
        is_eod_bar = (hour == 20 and ((tf == "m5" and minute == 55) or (tf == "m15" and minute == 45)))
        exited_this_bar = False

        # ------------------------------------------------------------
        # 1) Manage open position at bar i
        # ------------------------------------------------------------
        if position is not None:
            side_sign = position["side_sign"]
            exit_price = None
            reason = None

            # time-based exit at bar open
            if (i - position["entry_bar"]) >= max_hold_bars:
                exit_price = bo[i] if side_sign > 0 else ao[i]
                reason = "max_hold"
            else:
                if side_sign > 0:
                    if bo[i] <= position["sl"]:
                        exit_price, reason = bo[i], "sl_gap"
                    elif bo[i] >= position["tp"]:
                        exit_price, reason = bo[i], "tp_gap"
                    elif bl[i] <= position["sl"]:
                        exit_price, reason = position["sl"], "sl"
                    elif bh[i] >= position["tp"]:
                        exit_price, reason = position["tp"], "tp"
                else:
                    if ao[i] >= position["sl"]:
                        exit_price, reason = ao[i], "sl_gap"
                    elif ao[i] <= position["tp"]:
                        exit_price, reason = ao[i], "tp_gap"
                    elif ah[i] >= position["sl"]:
                        exit_price, reason = position["sl"], "sl"
                    elif al[i] <= position["tp"]:
                        exit_price, reason = position["tp"], "tp"
            if exit_price is None and is_eod_bar:
                exit_price = bc[i] if side_sign > 0 else ac[i]
                reason = "eod_close"

            if exit_price is not None:
                record_trade(position, i, exit_price, reason)
                position = None
                exited_this_bar = True

        # ------------------------------------------------------------
        # 2) Active OB bookkeeping: fill checks for existing OBs
        # ------------------------------------------------------------
        if position is None and not exited_this_bar and hour < 20:
            # choose oldest active OB first
            for ob in sorted(active_obs, key=lambda x: x["created_bar"]):
                if ob["created_bar"] >= i:
                    continue
                if ob["side"] == "bull":
                    entry_limit = ob["ob_mid"]
                    if ao[i] <= entry_limit:
                        fill_price = ao[i] if ao[i] <= entry_limit else entry_limit
                        touched = True
                    elif al[i] <= entry_limit:
                        fill_price = entry_limit
                        touched = True
                    else:
                        touched = False
                else:
                    entry_limit = ob["ob_mid"]
                    if bo[i] >= entry_limit:
                        fill_price = bo[i] if bo[i] >= entry_limit else entry_limit
                        touched = True
                    elif bh[i] >= entry_limit:
                        fill_price = entry_limit
                        touched = True
                    else:
                        touched = False
                if not touched:
                    continue
                risk = abs(fill_price - ob["sl"])
                if risk <= 0:
                    continue
                # target levels known BEFORE bar i: all confirmed swings, or untapped only
                target_levels = all_levels if target_mode == "all_swings" else active_levels
                if ob["side"] == "bull":
                    if ob["sl"] >= fill_price:
                        continue
                    cands = [lv["price"] for lv in target_levels if lv["side"] == "high" and lv["price"] >= fill_price + min_rr * risk]
                    if not cands:
                        counts["skipped_no_target"] += 1
                        ob["dead"] = True
                        continue
                    tp = min(cands)  # nearest opposing liquidity zone clearing min RR
                else:
                    if ob["sl"] <= fill_price:
                        continue
                    cands = [lv["price"] for lv in target_levels if lv["side"] == "low" and lv["price"] <= fill_price - min_rr * risk]
                    if not cands:
                        counts["skipped_no_target"] += 1
                        ob["dead"] = True
                        continue
                    tp = max(cands)  # nearest opposing liquidity zone clearing min RR
                rr = abs(tp - fill_price) / risk
                if rr < min_rr - 1e-9:
                    counts["skipped_no_rr"] += 1
                    ob["dead"] = True
                    continue
                pos = {
                    "side_sign": 1 if ob["side"] == "bull" else -1,
                    "context": ob["context"],
                    "entry_time": dt[i],
                    "entry_price": fill_price,
                    "sl": ob["sl"],
                    "tp": tp,
                    "risk": risk,
                    "rr_target": rr,
                    "entry_bar": i,
                    "ob_low": ob["ob_low"],
                    "ob_high": ob["ob_high"],
                    "ob_mid": ob["ob_mid"],
                    "bos_bar": ob["bos_bar"],
                    "created_bar": ob["created_bar"],
                }
                ob["dead"] = True

                # Same-bar SL/TP check after fill (conservative: SL first)
                exit_price = None
                reason = None
                if pos["side_sign"] > 0:
                    if bl[i] <= pos["sl"]:
                        exit_price, reason = pos["sl"], "sl"
                    elif bh[i] >= pos["tp"]:
                        exit_price, reason = pos["tp"], "tp"
                else:
                    if ah[i] >= pos["sl"]:
                        exit_price, reason = pos["sl"], "sl"
                    elif al[i] <= pos["tp"]:
                        exit_price, reason = pos["tp"], "tp"
                if exit_price is not None:
                    record_trade(pos, i, exit_price, reason)
                    exited_this_bar = True
                else:
                    position = pos
                break

        # ------------------------------------------------------------
        # 3) Update existing OBs: remove dead/mitigated/invalidated/expired
        # ------------------------------------------------------------
        new_obs = []
        for ob in active_obs:
            if ob.get("dead"):
                continue
            if ob["created_bar"] >= i:
                new_obs.append(ob)
                continue
            side = ob["side"]
            # if price touched the OB entry limit while we could not enter, OB is mitigated/spent
            if side == "bull":
                touched_now = al[i] <= ob["ob_mid"] or ao[i] <= ob["ob_mid"]
                invalid = c[i] < ob["ob_low"]
            else:
                touched_now = bh[i] >= ob["ob_mid"] or bo[i] >= ob["ob_mid"]
                invalid = c[i] > ob["ob_high"]
            if touched_now or invalid or i > ob["expiry_bar"]:
                continue
            new_obs.append(ob)
        active_obs = new_obs

        # ------------------------------------------------------------
        # 4) At close: process liquidity levels, sweeps/breaks/fakeouts
        # ------------------------------------------------------------
        bos_high_events = []
        bos_low_events = []
        remaining_levels = []
        for lv in active_levels:
            price = lv["price"]
            if lv["side"] == "high":
                if h[i] > price:
                    if c[i] > price:
                        counts["breaks_high"] += 1
                        bos_high_events.append(lv)
                        pending_fakeouts.append({"side": "high", "price": price, "break_bar": i, "extreme": h[i]})
                    else:
                        counts["sweeps_high"] += 1
                        last_sweep_high_idx = i
                        last_sweep_high_extreme = h[i]
                    # consumed either way
                else:
                    remaining_levels.append(lv)
            else:
                if l[i] < price:
                    if c[i] < price:
                        counts["breaks_low"] += 1
                        bos_low_events.append(lv)
                        pending_fakeouts.append({"side": "low", "price": price, "break_bar": i, "extreme": l[i]})
                    else:
                        counts["sweeps_low"] += 1
                        last_sweep_low_idx = i
                        last_sweep_low_extreme = l[i]
                    # consumed either way
                else:
                    remaining_levels.append(lv)
        active_levels = remaining_levels

        # fakeout candidates: close back inside within FAKEOUT_WINDOW bars
        rem_pf = []
        for pf in pending_fakeouts:
            if pf["break_bar"] >= i:
                rem_pf.append(pf)
                continue
            pf["extreme"] = min(pf["extreme"], l[i]) if pf["side"] == "low" else max(pf["extreme"], h[i])
            if pf["side"] == "high" and c[i] < pf["price"]:
                counts["fakeouts_high"] += 1
                last_fakeout_high_idx = i
                last_fakeout_high_extreme = pf["extreme"]
                continue
            if pf["side"] == "low" and c[i] > pf["price"]:
                counts["fakeouts_low"] += 1
                last_fakeout_low_idx = i
                last_fakeout_low_extreme = pf["extreme"]
                continue
            if i - pf["break_bar"] < FAKEOUT_WINDOW:
                rem_pf.append(pf)
            # else expires (real breakout)
        pending_fakeouts = rem_pf

        # add newly confirmed pivots (pivot at j=i-SWING_L confirmed by right bars through i)
        j = i - SWING_L
        if j >= SWING_L and j + SWING_R < n:
            if piv_h[j]:
                all_levels.append({"side": "high", "price": h[j], "pivot_idx": j, "confirm_bar": i})
                counts["pivots_high"] += 1
                if c[i] < h[j]:
                    active_levels.append({"side": "high", "price": h[j], "pivot_idx": j, "confirm_bar": i})
            if piv_l[j]:
                all_levels.append({"side": "low", "price": l[j], "pivot_idx": j, "confirm_bar": i})
                counts["pivots_low"] += 1
                if c[i] > l[j]:
                    active_levels.append({"side": "low", "price": l[j], "pivot_idx": j, "confirm_bar": i})

        # ------------------------------------------------------------------
        # 5) Create new OBs from BOS events at bar i
        # ------------------------------------------------------------------
        # Bullish OB
        if bos_high_events and not np.isnan(atr[i]):
            bos = max(bos_high_events, key=lambda x: x["pivot_idx"])
            ob_idx = None
            for k in range(i - ob_min_offset, max(-1, i - 1 - ob_search_back), -1):
                if k < 0:
                    break
                if c[k] < o[k]:  # down-close candle
                    ob_idx = k
                    break
            if ob_idx is not None and not np.isnan(atr[ob_idx]):
                disp = c[i] - c[ob_idx]
                fvg = any(l[k] > h[k - 2] for k in range(ob_idx + 2, i + 1))
                if (not require_disp or disp >= disp_mult * atr[ob_idx]) and (not require_fvg or fvg):
                    # context: most recent sweep/fakeout within lookback
                    ctx = "none"
                    ctx_idx = -10**9
                    if i - last_sweep_low_idx <= CONTEXT_LOOKBACK and last_sweep_low_idx > ctx_idx:
                        ctx, ctx_idx = "sweep", last_sweep_low_idx
                    if i - last_fakeout_low_idx <= CONTEXT_LOOKBACK and last_fakeout_low_idx > ctx_idx:
                        ctx, ctx_idx = "fakeout", last_fakeout_low_idx
                    ob_low, ob_high = l[ob_idx], h[ob_idx]
                    base_low = ob_low
                    if ctx == "sweep":
                        base_low = min(base_low, last_sweep_low_extreme)
                    elif ctx == "fakeout":
                        base_low = min(base_low, last_fakeout_low_extreme)
                    sl = base_low - 0.15 * atr[ob_idx]
                    mid = (ob_low + ob_high) / 2.0
                    if sl < mid:
                        counts["obs_bull"] += 1
                        counts[f"obs_{ctx}"] += 1
                        if context_filter == "all" or context_filter == ctx:
                            active_obs.append(
                                {
                                    "side": "bull",
                                    "context": ctx,
                                    "ob_idx": ob_idx,
                                    "ob_low": ob_low,
                                    "ob_high": ob_high,
                                    "ob_mid": mid,
                                    "sl": sl,
                                    "bos_bar": i,
                                    "created_bar": i,
                                    "expiry_bar": i + expiry_bars,
                                    "dead": False,
                                }
                            )
        # Bearish OB
        if bos_low_events and not np.isnan(atr[i]):
            bos = max(bos_low_events, key=lambda x: x["pivot_idx"])
            ob_idx = None
            for k in range(i - ob_min_offset, max(-1, i - 1 - ob_search_back), -1):
                if k < 0:
                    break
                if c[k] > o[k]:  # up-close candle
                    ob_idx = k
                    break
            if ob_idx is not None and not np.isnan(atr[ob_idx]):
                disp = c[ob_idx] - c[i]
                fvg = any(h[k] < l[k - 2] for k in range(ob_idx + 2, i + 1))
                if (not require_disp or disp >= disp_mult * atr[ob_idx]) and (not require_fvg or fvg):
                    ctx = "none"
                    ctx_idx = -10**9
                    if i - last_sweep_high_idx <= CONTEXT_LOOKBACK and last_sweep_high_idx > ctx_idx:
                        ctx, ctx_idx = "sweep", last_sweep_high_idx
                    if i - last_fakeout_high_idx <= CONTEXT_LOOKBACK and last_fakeout_high_idx > ctx_idx:
                        ctx, ctx_idx = "fakeout", last_fakeout_high_idx
                    ob_low, ob_high = l[ob_idx], h[ob_idx]
                    base_high = ob_high
                    if ctx == "sweep":
                        base_high = max(base_high, last_sweep_high_extreme)
                    elif ctx == "fakeout":
                        base_high = max(base_high, last_fakeout_high_extreme)
                    sl = base_high + 0.15 * atr[ob_idx]
                    mid = (ob_low + ob_high) / 2.0
                    if sl > mid:
                        counts["obs_bear"] += 1
                        counts[f"obs_{ctx}"] += 1
                        if context_filter == "all" or context_filter == ctx:
                            active_obs.append(
                                {
                                    "side": "bear",
                                    "context": ctx,
                                    "ob_idx": ob_idx,
                                    "ob_low": ob_low,
                                    "ob_high": ob_high,
                                    "ob_mid": mid,
                                    "sl": sl,
                                    "bos_bar": i,
                                    "created_bar": i,
                                    "expiry_bar": i + expiry_bars,
                                    "dead": False,
                                }
                            )

    if position is not None:
        # mark final open trade at last close if any (should mostly be closed by EOD)
        # force close for reporting
        i = n - 1
        exit_price = bc[i] if position["side_sign"] > 0 else ac[i]
        record_trade(position, i, exit_price, "forced_end")
        position = None

    trades_df = pd.DataFrame(trades)
    return trades_df, counts


def stats(trades: pd.DataFrame, initial=INITIAL_CAPITAL, label=""):
    if len(trades) == 0:
        return {"label": label, "trades": 0, "net": 0.0, "win_rate_pct": None}
    net = trades["net"].to_numpy(float)
    wins = net > 0
    losses = net < 0
    gp = net[net > 0].sum()
    gl = -net[net < 0].sum()
    pf = gp / gl if gl > 0 else (float("inf") if gp > 0 else 0.0)
    equity = initial + np.cumsum(net)
    peak = np.maximum.accumulate(np.concatenate([[initial], equity]))
    eq_aug = np.concatenate([[initial], equity])
    dd = peak - eq_aug
    max_dd = float(dd.max())
    max_dd_pct = float((dd / peak).max() * 100)
    first_blow = None
    below = np.where(equity <= 0)[0]
    if len(below):
        first_blow = str(trades.iloc[below[0]]["exit_time"])
    return {
        "label": label,
        "trades": int(len(trades)),
        "wins": int(wins.sum()),
        "losses": int(losses.sum()),
        "win_rate_pct": round(float(wins.mean() * 100), 2),
        "net": round(float(net.sum()), 2),
        "gross_profit": round(float(gp), 2),
        "gross_loss": round(float(gl), 2),
        "profit_factor": round(float(pf), 3) if np.isfinite(pf) else "inf",
        "final_equity": round(float(initial + net.sum()), 2),
        "return_pct": round(float(net.sum() / initial * 100), 2),
        "avg_trade": round(float(net.mean()), 3),
        "avg_win": round(float(net[wins].mean()), 3) if wins.any() else None,
        "avg_loss": round(float(net[losses].mean()), 3) if losses.any() else None,
        "max_drawdown": round(max_dd, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "largest_win": round(float(net.max()), 2),
        "largest_loss": round(float(net.min()), 2),
        "avg_bars_held": round(float(trades["bars_held"].mean()), 2),
        "first_equity_le_0": first_blow,
    }


def breakdown(trades: pd.DataFrame, col: str):
    if len(trades) == 0:
        return []
    t = trades.copy()
    if col == "weekday":
        t["key"] = pd.to_datetime(t["entry_time"]).dt.day_of_week.map({0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"})
    elif col == "month":
        t["key"] = pd.to_datetime(t["entry_time"]).dt.strftime("%Y-%m")
    elif col == "hour":
        t["key"] = pd.to_datetime(t["entry_time"]).dt.hour
    elif col == "session":
        h = pd.to_datetime(t["entry_time"]).dt.hour
        t["key"] = pd.cut(
            h,
            bins=[-1, 6, 11, 15, 19, 23],
            labels=["Asia 00-07", "London 07-12", "LDN/NY 12-16", "NY 16-20", "Late 20-24"],
        ).astype(str)
    elif col == "side":
        t["key"] = t["side"]
    elif col == "context":
        t["key"] = t["context"]
    elif col == "exit_reason":
        t["key"] = t["exit_reason"]
    else:
        t["key"] = t[col]
    rows = []
    for key, g in t.groupby("key", observed=False):
        rows.append(stats(g, label=str(key)))
    return rows


def summarize(trades, counts, tf, variant, label):
    out = {
        "tf": tf,
        "variant": variant,
        "label": label,
        "counts": counts,
        "overall": stats(trades, label="ALL"),
        "by_side": breakdown(trades, "side"),
        "by_context": breakdown(trades, "context"),
        "by_weekday": breakdown(trades, "weekday"),
        "by_month": breakdown(trades, "month"),
        "by_session": breakdown(trades, "session"),
        "by_hour": breakdown(trades, "hour"),
        "by_exit_reason": breakdown(trades, "exit_reason"),
    }
    if len(trades):
        t = trades.sort_values("entry_time").reset_index(drop=True)
        et = pd.to_datetime(t["entry_time"])
        split = pd.Timestamp("2026-08-01", tz="UTC")
        is_t = t[et < split]
        oos_t = t[et >= split]
        out["is_70"] = stats(is_t, label="IS Jan-Jul (70% of period)")
        out["oos_30"] = stats(oos_t, label="OOS Aug-Oct (30% of period)")
        out["is_70_dates"] = [str(is_t.iloc[0]["entry_time"]), str(is_t.iloc[-1]["exit_time"])] if len(is_t) else None
        out["oos_30_dates"] = [str(oos_t.iloc[0]["entry_time"]), str(oos_t.iloc[-1]["exit_time"])] if len(oos_t) else None
        out["split_date"] = "2026-08-01T00:00:00Z"
        # stress costs are ADDITIONAL $/oz round-turn on top of historical bid/ask spread
        stress = {}
        for extra in (0.0, 0.10, 0.25, 0.50):
            tmp = t.copy()
            tmp["net"] = tmp["net"] - extra * QTY
            stress[f"extra_{extra:.2f}_per_oz_round_turn"] = stats(tmp, label=f"extra cost ${extra:.2f}/oz RT")
        out["cost_stress"] = stress
        out["trades_head"] = t.head(3).astype(str).to_dict(orient="records")
        out["rr_target_stats"] = {
            "mean": round(float(t["rr_target"].mean()), 2),
            "median": round(float(t["rr_target"].median()), 2),
        }
        out["risk_stats"] = {
            "mean": round(float(t["risk"].mean()), 2),
            "median": round(float(t["risk"].median()), 2),
        }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", choices=["m5", "m15"], required=True)
    ap.add_argument("--variants", default="all,sweep,fakeout,none")
    ap.add_argument("--target-modes", default="all_swings,untapped")
    ap.add_argument("--out-dir", default="strategy2_results")
    args = ap.parse_args()
    Path(args.out_dir).mkdir(exist_ok=True)
    df = prepare(args.tf)
    summaries = {}
    for target_mode in args.target_modes.split(","):
        for variant in args.variants.split(","):
            trades, counts = run_variant(df, args.tf, context_filter=variant, target_mode=target_mode)
            label = f"{args.tf}_{target_mode}_{variant}"
            out = summarize(trades, counts, args.tf, variant, label)
            out["target_mode"] = target_mode
            summaries[label] = out
            trades.to_csv(Path(args.out_dir) / f"trades_{label}.csv", index=False)
            Path(args.out_dir, f"summary_{label}.json").write_text(json.dumps(out, indent=2, default=str))
            o = out["overall"]
            print(f"{label}: trades={o['trades']} wr={o.get('win_rate_pct')} net={o['net']} pf={o.get('profit_factor')} maxdd={o.get('max_drawdown_pct')}%")
    Path(args.out_dir, f"all_summaries_{args.tf}.json").write_text(json.dumps(summaries, indent=2, default=str))


if __name__ == "__main__":
    main()
