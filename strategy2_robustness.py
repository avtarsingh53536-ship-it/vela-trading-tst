#!/usr/bin/env python3
"""One-at-a-time robustness and definition ablation for Strategy 2.

These runs are not used to pick a 'best' parameter set. They measure whether
the pre-specified baseline result survives rule changes and whether the OB
validation conditions (displacement + FVG) actually add value.
"""
import argparse
import json
from pathlib import Path

import pandas as pd

from strategy2_ob_backtest import prepare, run_variant, stats

OUT = Path("strategy2_results")
OUT.mkdir(exist_ok=True)
SPLIT = pd.Timestamp("2026-08-01", tz="UTC")


def quick(trades):
    if len(trades) == 0:
        return {"trades": 0}
    t = trades.sort_values("entry_time")
    et = pd.to_datetime(t["entry_time"])
    is_t, oos_t = t[et < SPLIT], t[et >= SPLIT]
    def slim(s):
        return {k: s.get(k) for k in ("trades", "win_rate_pct", "net", "profit_factor", "max_drawdown_pct")}
    return {"overall": slim(stats(t)), "is": slim(stats(is_t)), "oos": slim(stats(oos_t))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", choices=["m5", "m15"], required=True)
    args = ap.parse_args()
    tf = args.tf
    df = prepare(tf)
    rows = []
    ablation = [
        ("baseline_disp1.5_fvg", dict()),
        ("no_fvg", dict(require_fvg=False)),
        ("no_displacement", dict(require_disp=False)),
        ("raw_ob_no_filters", dict(require_fvg=False, require_disp=False)),
        ("include_offset1_ob", dict(ob_min_offset=1)),
    ]
    for name, kw in ablation:
        tr, c = run_variant(df, tf, context_filter="all", target_mode="all_swings", **kw)
        q = quick(tr)
        rows.append({"group": "ablation", "name": name, "config": {"context": "all", "target": "all_swings", "tf": tf, **{k: str(v) for k, v in kw.items()}}, **q})
        print(tf, "ablation", name, q["overall"], flush=True)
    sensitivity = [
        ("disp_mult_1.0", dict(disp_mult=1.0)),
        ("disp_mult_2.5", dict(disp_mult=2.5)),
        ("min_rr_1.0", dict(min_rr=1.0)),
        ("min_rr_2.5", dict(min_rr=2.5)),
        ("ob_back_4", dict(ob_search_back=4)),
        ("ob_back_8", dict(ob_search_back=8)),
    ]
    combos = [("all_swings", "all"), ("all_swings", "sweep"), ("all_swings", "none"), ("untapped", "all")]
    for target, ctx in combos:
        for name, kw in sensitivity:
            tr, c = run_variant(df, tf, context_filter=ctx, target_mode=target, **kw)
            q = quick(tr)
            rows.append({"group": "sensitivity", "name": name, "config": {"context": ctx, "target": target, "tf": tf, **{k: str(v) for k, v in kw.items()}}, **q})
            print(tf, target, ctx, name, q["overall"], flush=True)
    Path(OUT / f"robustness_{tf}.json").write_text(json.dumps(rows, indent=2, default=str))
    print("DONE", tf, len(rows), flush=True)


if __name__ == "__main__":
    main()
