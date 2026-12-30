#!/usr/bin/env python3
"""Lookahead validation for strategy_plan_backtest.

Recompute all indicators from scratch on a truncated history and confirm that
trades completed well before the cutoff are identical to the full-history run.
"""
import pandas as pd

from strategy_plan_backtest import add_indicators, load_tf, simulate

STRATEGIES = ("trend_pullback", "sweep_reversal", "london_orb", "range_meanrev")
COLS = [
    "strategy",
    "tf",
    "side",
    "context",
    "signal_time",
    "entry_time",
    "exit_time",
    "entry_price",
    "exit_price",
    "sl",
    "tp",
    "risk",
    "rr_target",
    "net",
    "exit_reason",
]


def check(tf, cut, strategy):
    full_df = add_indicators(load_tf(tf), tf)
    full = simulate(full_df, tf, strategy)
    trunc_df = add_indicators(load_tf(tf).iloc[:cut].reset_index(drop=True), tf)
    trunc = simulate(trunc_df, tf, strategy)
    cutoff_ts = trunc_df["timestamp"].iloc[-5]
    full_early = full[full["exit_time"] <= cutoff_ts].reset_index(drop=True)
    trunc_early = trunc[trunc["exit_time"] <= cutoff_ts].reset_index(drop=True)
    same_n = len(full_early) == len(trunc_early)
    same = same_n and full_early[COLS].equals(trunc_early[COLS])
    print(
        f"{tf} {strategy:15s} cut={cut}: full_early={len(full_early)} "
        f"trunc_early={len(trunc_early)} identical={same}"
    )
    if not same:
        print("FULL\n", full_early[COLS].tail())
        print("TRUNC\n", trunc_early[COLS].tail())
    return same


if __name__ == "__main__":
    ok = True
    for strategy in STRATEGIES:
        ok &= check("m15", 30000, strategy)
    for strategy in STRATEGIES:
        ok &= check("m5", 100000, strategy)
    print("ALL_PLAN_LOOKAHEAD_CHECKS_PASSED=", ok)
    if not ok:
        raise SystemExit(1)
