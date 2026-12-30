#!/usr/bin/env python3
"""Deep diagnostics on saved Strategy 2 trade lists."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from strategy2_ob_backtest import stats

OUT = Path("strategy2_results")
SPLIT = pd.Timestamp("2026-08-01", tz="UTC")


def load_spread(tf):
    b = pd.read_csv(f"download/xauusd-{tf}-bid-2026-01-01-2026-11-01.csv")
    a = pd.read_csv(f"download/xauusd-{tf}-ask-2026-01-01-2026-11-01.csv")
    s = (a["close"] - b["close"]).to_numpy(float)
    ts = pd.to_datetime(b["timestamp"], unit="ms", utc=True)
    return dict(zip(ts, s))


def bootstrap(x, rng, n=5000):
    if len(x) == 0:
        return None
    idx = rng.integers(0, len(x), size=(n, len(x)))
    means = x[idx].mean(axis=1)
    totals = x[idx].sum(axis=1)
    return {
        "mean_ci95": [round(float(np.percentile(means, 2.5)), 3), round(float(np.percentile(means, 97.5)), 3)],
        "total_ci95": [round(float(np.percentile(totals, 2.5)), 2), round(float(np.percentile(totals, 97.5)), 2)],
        "bootstrap_prob_mean_le_0": round(float((means <= 0).mean()), 4),
    }


def max_loss_streak(net):
    streak = best = 0
    for x in net:
        if x <= 0:
            streak += 1
            best = max(best, streak)
        else:
            streak = 0
    return best


def slim(s):
    return {k: s.get(k) for k in ("trades", "win_rate_pct", "net", "profit_factor", "max_drawdown_pct", "avg_trade")}


def main():
    rng = np.random.default_rng(42)
    spread_cache = {tf: load_spread(tf) for tf in ("m5", "m15")}
    out = {}
    for tf in ("m5", "m15"):
        for target in ("all_swings", "untapped"):
            for ctx in ("all", "sweep", "fakeout", "none"):
                key = f"{tf}_{target}_{ctx}"
                f = OUT / f"trades_{key}.csv"
                if not f.exists():
                    continue
                t = pd.read_csv(f)
                t["entry_time"] = pd.to_datetime(t["entry_time"], utc=True)
                t["exit_time"] = pd.to_datetime(t["exit_time"], utc=True)
                t = t.sort_values("entry_time").reset_index(drop=True)
                et = t["entry_time"]
                is_t, oos_t = t[et < SPLIT], t[et >= SPLIT]
                net = t["net"].to_numpy(float)
                # embedded spread cost proxy: half spread at entry bar + half at exit bar
                smap = spread_cache[tf]
                se = t["entry_time"].map(smap).fillna(tf == "m5" and 0.724 or 0.737).to_numpy(float)
                sx = t["exit_time"].map(smap).fillna(tf == "m5" and 0.724 or 0.737).to_numpy(float)
                spread_cost = 0.5 * (se + sx)
                result = {
                    "overall": stats(t),
                    "is": stats(is_t),
                    "oos": stats(oos_t),
                    "bootstrap_overall": bootstrap(net, rng),
                    "bootstrap_oos": bootstrap(oos_t["net"].to_numpy(float), rng),
                    "max_consecutive_losses": max_loss_streak(net),
                    "profit_concentration": {
                        "largest_trade": round(float(net.max()), 2) if len(net) else None,
                        "net_excluding_top1": round(float(np.sort(net)[:-1].sum()), 2) if len(net) else None,
                        "net_excluding_top3": round(float(np.sort(net)[:-3].sum()), 2) if len(net) > 3 else None,
                        "net_excluding_top5": round(float(np.sort(net)[:-5].sum()), 2) if len(net) > 5 else None,
                    },
                    "embedded_spread_cost_proxy": {
                        "mean_per_trade": round(float(spread_cost.mean()), 3) if len(t) else None,
                        "total": round(float(spread_cost.sum()), 2) if len(t) else None,
                        "approx_mid_price_net_before_spread": round(float(net.sum() + spread_cost.sum()), 2) if len(t) else None,
                    },
                    "extra_cost_stress_overall": {},
                    "extra_cost_stress_oos": {},
                }
                for extra in (0.10, 0.25, 0.50):
                    tmp = t.copy(); tmp["net"] = tmp["net"] - extra
                    result["extra_cost_stress_overall"][str(extra)] = slim(stats(tmp))
                    to = oos_t.copy(); to["net"] = to["net"] - extra
                    result["extra_cost_stress_oos"][str(extra)] = slim(stats(to))
                out[key] = result
    (OUT / "deep_stats.json").write_text(json.dumps(out, indent=2, default=str))
    print(f"{'variant':30s} {'N':>4s} {'WR':>5s} {'Net':>8s} {'PF':>5s} {'DD%':>6s} | {'ISnet':>7s} {'OOSn':>4s} {'OOSnet':>7s} {'OOSPF':>5s} {'OOSDD%':>6s} | mean95%CI OOS")
    for k, v in out.items():
        o, ii, oo = v["overall"], v["is"], v["oos"]
        ci = v["bootstrap_oos"]["mean_ci95"] if v["bootstrap_oos"] else None
        print(f"{k:30s} {o['trades']:4d} {str(o['win_rate_pct']):>5s} {o['net']:8.2f} {str(o['profit_factor']):>5s} {str(o['max_drawdown_pct']):>6s} | {ii.get('net',0):7.2f} {oo.get('trades',0):4d} {oo.get('net',0):7.2f} {str(oo.get('profit_factor')):>5s} {str(oo.get('max_drawdown_pct')):>6s} | {ci}")


if __name__ == "__main__":
    main()
