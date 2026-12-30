#!/usr/bin/env python3
"""
Replication of Pine Script strategy:
"XAUUSD EMA 9/20 Cross + CHOP Regime Study"

Pine assumptions replicated:
- initial_capital = 200
- fixed quantity = 1 unit (1 oz XAUUSD => $1 P&L per $1 price move)
- commission = $0.275 cash per order (entry and exit each charged)
- slippage = 0
- process_orders_on_close = false => signals on bar close, fills at next bar open
- margin_long/margin_short = 0 => no margin constraint
- pyramiding = 0
- EMA seeded with SMA(length) matching Pine ta.ema
- CHOP = 100 * log10(sum(TR,14) / (highest(high,14)-lowest(low,14))) / log10(14)
- entry only when 38.2 < CHOP < 61.8
- exit on opposite cross / CHOP outside band; direct reversal on opposite signal if CHOP allows
- test window in the Pine script defaults to 2026-11-30..2026-12-31; data covers
  2026-01-01..2026-10-31, so the CLI lets us override the window (default: full data).
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

COMMISSION_PER_ORDER = 0.275
INITIAL_CAPITAL = 200.0
QTY = 1.0
CHOP_MIN = 38.2
CHOP_MAX = 61.8
CHOP_LEN = 14


def pine_ema(s: np.ndarray, length: int) -> np.ndarray:
    out = np.full(len(s), np.nan, dtype=float)
    if len(s) < length:
        return out
    alpha = 2.0 / (length + 1.0)
    out[length - 1] = np.mean(s[:length])
    for i in range(length, len(s)):
        out[i] = alpha * s[i] + (1.0 - alpha) * out[i - 1]
    return out


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy().reset_index(drop=True)
    h = df["high"].to_numpy(float)
    l = df["low"].to_numpy(float)
    c = df["close"].to_numpy(float)
    prev_c = np.roll(c, 1)
    prev_c[0] = np.nan
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    tr[0] = h[0] - l[0]  # ta.tr(true) on first bar = high-low

    df["ema9"] = pine_ema(c, 9)
    df["ema20"] = pine_ema(c, 20)

    tr_sum = pd.Series(tr).rolling(CHOP_LEN, min_periods=CHOP_LEN).sum().to_numpy()
    hi = pd.Series(h).rolling(CHOP_LEN, min_periods=CHOP_LEN).max().to_numpy()
    lo = pd.Series(l).rolling(CHOP_LEN, min_periods=CHOP_LEN).min().to_numpy()
    rng = hi - lo
    with np.errstate(divide="ignore", invalid="ignore"):
        chop = 100.0 * np.log10(tr_sum / rng) / np.log10(CHOP_LEN)
    chop[~np.isfinite(chop)] = np.nan
    df["chop"] = chop

    e9 = df["ema9"].to_numpy()
    e20 = df["ema20"].to_numpy()
    prev_e9 = np.roll(e9, 1)
    prev_e20 = np.roll(e20, 1)
    prev_e9[0] = np.nan
    prev_e20[0] = np.nan
    long_cross = (prev_e9 <= prev_e20) & (e9 > e20)
    short_cross = (prev_e9 >= prev_e20) & (e9 < e20)
    # Pine na comparisons are false
    long_cross &= ~(np.isnan(prev_e9) | np.isnan(prev_e20) | np.isnan(e9) | np.isnan(e20))
    short_cross &= ~(np.isnan(prev_e9) | np.isnan(prev_e20) | np.isnan(e9) | np.isnan(e20))
    df["long_cross"] = long_cross
    df["short_cross"] = short_cross
    df["chop_ok"] = (df["chop"] > CHOP_MIN) & (df["chop"] < CHOP_MAX)
    return df


def simulate(df: pd.DataFrame, start: pd.Timestamp | None, end: pd.Timestamp | None):
    df = df.copy().reset_index(drop=True)
    n = len(df)
    ts = df["timestamp"].to_numpy()
    op = df["open"].to_numpy(float)
    cl = df["close"].to_numpy(float)
    chop = df["chop"].to_numpy(float)
    long_cross = df["long_cross"].to_numpy(bool)
    short_cross = df["short_cross"].to_numpy(bool)
    chop_ok = df["chop_ok"].to_numpy(bool)

    if start is None:
        start_ns = -10**30
    else:
        start_ns = int(start.value)
    if end is None:
        end_ns = 10**30
    else:
        end_ns = int(end.value)

    # Use pandas timestamps compared as epoch ns for inTestWindow (time >= start and time < end)
    epoch_ns = pd.DatetimeIndex(df["timestamp"]).asi8
    in_window = (epoch_ns >= start_ns) & (epoch_ns < end_ns)

    position = 0  # -1, 0, +1
    entry = None
    pending = None  # (action, reason)
    trades = []

    def close_position(exit_i, exit_price, reason):
        nonlocal position, entry
        gross = (exit_price - entry["price"]) * QTY * entry["side_sign"]
        comm = entry["commission"] + COMMISSION_PER_ORDER
        net = gross - comm
        trades.append(
            {
                "side": "Long" if entry["side_sign"] > 0 else "Short",
                "entry_time": entry["time"],
                "exit_time": df.at[exit_i, "timestamp"],
                "entry_price": entry["price"],
                "exit_price": exit_price,
                "chop_entry": entry["chop_fill"],
                "chop_signal": entry["chop_signal"],
                "gross": gross,
                "commission": comm,
                "net": net,
                "bars_held": exit_i - entry["index"],
                "minutes_held": (df.at[exit_i, "timestamp"] - entry["time"]).total_seconds() / 60.0,
                "exit_reason": reason,
                "entry_index": entry["index"],
                "exit_index": exit_i,
            }
        )
        position = 0
        entry = None

    def open_position(side_sign, i, price, reason_signal):
        nonlocal position, entry
        position = side_sign
        entry = {
            "side_sign": side_sign,
            "price": price,
            "time": df.at[i, "timestamp"],
            "index": i,
            "chop_signal": chop[i - 1] if i > 0 else np.nan,  # signal bar CHOP
            "chop_fill": chop[i],  # fill-bar CHOP, matching Pine dashboard chop[barsFromEntry]
            "commission": COMMISSION_PER_ORDER,
            "entry_signal": reason_signal,
        }

    for i in range(n):
        # 1) Execute pending order from prior bar's close at this bar's open
        if pending is not None:
            action, reason, signal_chop = pending
            price = op[i]
            if action == "long":
                if position == -1:
                    close_position(i, price, "reverse_to_long")
                if position == 0:
                    open_position(+1, i, price, reason)
                # if already long, ignore (pyramiding=0)
            elif action == "short":
                if position == +1:
                    close_position(i, price, "reverse_to_short")
                if position == 0:
                    open_position(-1, i, price, reason)
            elif action == "close":
                if position != 0:
                    close_position(i, price, reason)
            pending = None

        # 2) At bar i close, evaluate Pine if/else-if logic using current position
        if not in_window[i]:
            # inTestWindow false => no entries; script's exit conditions still evaluated
            pass

        long_sig = long_cross[i] and chop_ok[i] and in_window[i]
        short_sig = short_cross[i] and chop_ok[i] and in_window[i]
        chop_exit = (not np.isnan(chop[i])) and (chop[i] <= CHOP_MIN or chop[i] >= CHOP_MAX)

        if long_sig:
            pending = ("long", "long_signal", chop[i])
        elif short_sig:
            pending = ("short", "short_signal", chop[i])
        elif position > 0 and (short_cross[i] or chop_exit):
            reason = "chop_exit" if chop_exit else "opposite_cross_exit"
            pending = ("close", reason, np.nan)
        elif position < 0 and (long_cross[i] or chop_exit):
            reason = "chop_exit" if chop_exit else "opposite_cross_exit"
            pending = ("close", reason, np.nan)
        if epoch_ns[i] >= end_ns and position != 0:
            pending = ("close", "end_of_test_window", np.nan)

    open_trade = None
    if position != 0:
        # Mark-to-market at last close; reported separately, not counted as closed trade
        last = n - 1
        gross = (cl[last] - entry["price"]) * QTY * entry["side_sign"]
        comm = entry["commission"]
        open_trade = {
            "side": "Long" if entry["side_sign"] > 0 else "Short",
            "entry_time": entry["time"],
            "entry_price": entry["price"],
            "last_price": cl[last],
            "chop_entry": entry["chop_fill"],
            "unrealized_gross_before_exit_commission": gross,
            "unrealized_net_if_closed_at_last_close": gross - comm - COMMISSION_PER_ORDER,
            "bars_held": last - entry["index"],
            "entry_signal": entry["entry_signal"],
        }
        # Force close for total-return reporting
        close_position(last, cl[last], "forced_end_of_data")
        trades[-1]["forced_end_of_data"] = True

    return pd.DataFrame(trades), open_trade


def stats(trades: pd.DataFrame, initial=INITIAL_CAPITAL, label=""):
    if len(trades) == 0:
        return {"label": label, "trades": 0, "net": 0.0, "win_rate": None}
    net = trades["net"].to_numpy(float)
    wins = net > 0
    losses = net < 0
    gp = net[net > 0].sum()
    gl = -net[net < 0].sum()
    pf = gp / gl if gl > 0 else float("inf") if gp > 0 else 0.0
    equity = initial + np.cumsum(net)
    peak = np.maximum.accumulate(np.concatenate([[initial], equity]))
    dd = peak - np.concatenate([[initial], equity])
    max_dd = dd.max()
    max_dd_pct = (dd / peak).max() * 100
    return {
        "label": label,
        "trades": int(len(trades)),
        "wins": int(wins.sum()),
        "losses": int(losses.sum()),
        "breakeven": int((net == 0).sum()),
        "win_rate_pct": round(100.0 * wins.mean(), 2),
        "net": round(float(net.sum()), 2),
        "gross_profit": round(float(gp), 2),
        "gross_loss": round(float(gl), 2),
        "profit_factor": round(float(pf), 3) if np.isfinite(pf) else "inf",
        "final_equity": round(float(initial + net.sum()), 2),
        "return_pct": round(100.0 * net.sum() / initial, 2),
        "avg_trade": round(float(net.mean()), 3),
        "avg_win": round(float(net[wins].mean()), 3) if wins.any() else None,
        "avg_loss": round(float(net[losses].mean()), 3) if losses.any() else None,
        "expectancy": round(float(net.mean()), 3),
        "max_drawdown": round(float(max_dd), 2),
        "max_drawdown_pct": round(float(max_dd_pct), 2),
        "largest_win": round(float(net.max()), 2),
        "largest_loss": round(float(net.min()), 2),
        "avg_bars_held": round(float(trades["bars_held"].mean()), 2),
        "avg_minutes_held": round(float(trades["minutes_held"].mean()), 2),
    }


def breakdown(trades: pd.DataFrame, by: str):
    if len(trades) == 0:
        return []
    t = trades.copy()
    if by == "weekday":
        t["key"] = pd.to_datetime(t["entry_time"]).dt.day_of_week.map(
            {0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"}
        )
    elif by == "chop":
        bins = [CHOP_MIN, 45.0, 52.0, CHOP_MAX]
        labels = ["38.2-45", "45-52", "52-61.8"]
        t = t[(t["chop_entry"] > CHOP_MIN) & (t["chop_entry"] < CHOP_MAX)].copy()
        t["key"] = pd.cut(t["chop_entry"], bins=bins, labels=labels, include_lowest=False)
    elif by == "side":
        t["key"] = t["side"]
    elif by == "month":
        t["key"] = pd.to_datetime(t["entry_time"]).dt.strftime("%Y-%m")
    elif by == "hour":
        t["key"] = pd.to_datetime(t["entry_time"]).dt.hour
    elif by == "exit_reason":
        t["key"] = t["exit_reason"]
    rows = []
    for key, g in t.groupby("key", observed=False):
        if len(g) == 0:
            continue
        s = stats(g, label=str(key))
        rows.append(s)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="download/xauusd-m5-bid-2026-01-01-2026-11-01.csv")
    ap.add_argument("--start", default=None, help="ISO UTC start inclusive; default full data")
    ap.add_argument("--end", default=None, help="ISO UTC end exclusive; default full data")
    ap.add_argument("--label", default=None)
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args()

    df = pd.read_csv(args.file)
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df = compute_indicators(df)
    start = pd.Timestamp(args.start) if args.start else None
    end = pd.Timestamp(args.end) if args.end else None
    if start is not None and start.tzinfo is None:
        start = start.tz_localize("UTC")
    if end is not None and end.tzinfo is None:
        end = end.tz_localize("UTC")

    label = args.label or Path(args.file).stem
    trades, open_trade = simulate(df, start, end)
    out = {
        "label": label,
        "file": args.file,
        "data_start": str(df["timestamp"].min()),
        "data_end": str(df["timestamp"].max()),
        "bars": int(len(df)),
        "window_start": str(start) if start is not None else str(df["timestamp"].min()),
        "window_end": str(end) if end is not None else str(df["timestamp"].max()),
        "assumptions": {
            "initial_capital": INITIAL_CAPITAL,
            "qty_oz": QTY,
            "commission_per_order": COMMISSION_PER_ORDER,
            "round_trip_commission": 2 * COMMISSION_PER_ORDER,
            "slippage": 0,
            "fill": "next bar open (process_orders_on_close=false)",
        },
        "overall": stats(trades, label="ALL"),
        "open_trade_at_end": open_trade,
        "by_side": breakdown(trades, "side"),
        "by_weekday": breakdown(trades, "weekday"),
        "by_chop": breakdown(trades, "chop"),
        "by_month": breakdown(trades, "month"),
        "by_hour_utc": breakdown(trades, "hour"),
        "by_exit_reason": breakdown(trades, "exit_reason"),
    }
    if len(trades) > 0:
        trades_out = trades.copy()
        trades_out["entry_time"] = trades_out["entry_time"].astype(str)
        trades_out["exit_time"] = trades_out["exit_time"].astype(str)
        out["trades_sample_first"] = trades_out.head(5).to_dict(orient="records")
        out["trades_sample_last"] = trades_out.tail(5).to_dict(orient="records")
        out["total_minutes_held_distribution"] = {
            "min": float(trades["minutes_held"].min()),
            "median": float(trades["minutes_held"].median()),
            "p90": float(trades["minutes_held"].quantile(0.9)),
            "max": float(trades["minutes_held"].max()),
        }
        # IS/OOS 70/30 chronological split by entry time
        t_sorted = trades.sort_values("entry_time").reset_index(drop=True)
        cut = int(len(t_sorted) * 0.70)
        out["is_70"] = stats(t_sorted.iloc[:cut], label="IS 70%")
        out["oos_30"] = stats(t_sorted.iloc[cut:], label="OOS 30%")
        out["is_70_start"] = str(t_sorted.iloc[0]["entry_time"]) if cut > 0 else None
        out["is_70_end"] = str(t_sorted.iloc[cut - 1]["exit_time"]) if cut > 0 else None
        out["oos_30_start"] = str(t_sorted.iloc[cut]["entry_time"]) if cut < len(t_sorted) else None
        out["oos_30_end"] = str(t_sorted.iloc[-1]["exit_time"]) if len(t_sorted) else None

    print(json.dumps(out, indent=2, default=str))
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(out, indent=2, default=str))
    # Also save all trades
    if len(trades) > 0:
        trades_out = trades.copy()
        trades_out["entry_time"] = trades_out["entry_time"].astype(str)
        trades_out["exit_time"] = trades_out["exit_time"].astype(str)
        trades_out.to_csv(Path(args.json_out or "backtest").with_suffix(".trades.csv"), index=False)


if __name__ == "__main__":
    main()
