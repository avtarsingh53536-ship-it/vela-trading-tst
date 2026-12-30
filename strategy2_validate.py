#!/usr/bin/env python3
"""Lookahead validation: truncating future bars must not change earlier trades."""
import pandas as pd
from strategy2_ob_backtest import prepare, run_variant


def check(tf, cut, context="all"):
    full_df = prepare(tf)
    full, _ = run_variant(full_df, tf, context_filter=context, target_mode="all_swings")
    trunc_df = prepare(tf, end_bar=cut)
    trunc, _ = run_variant(trunc_df, tf, context_filter=context, target_mode="all_swings")
    full_early = full[full["exit_bar"] < cut - 5].reset_index(drop=True)
    trunc_early = trunc[trunc["exit_bar"] < cut - 5].reset_index(drop=True)
    cols = ["entry_time", "exit_time", "side", "context", "entry_price", "exit_price", "net", "exit_reason"]
    same_n = len(full_early) == len(trunc_early)
    same = same_n and full_early[cols].equals(trunc_early[cols])
    print(f"{tf} context={context} cut={cut}: full_early={len(full_early)} trunc_early={len(trunc_early)} identical={same}")
    if not same:
        print(full_early[cols].head())
        print(trunc_early[cols].head())
    return same


if __name__ == "__main__":
    ok = True
    ok &= check("m5", 30000, "all")
    ok &= check("m5", 30000, "sweep")
    ok &= check("m15", 10000, "all")
    print("ALL_LOOKAHEAD_CHECKS_PASSED=", ok)
