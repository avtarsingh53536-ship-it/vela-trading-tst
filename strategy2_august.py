#!/usr/bin/env python3
"""Strategy 2 August 2026 test — 5m scalping and 15m intraday only.

Two ways of looking at the same August month:
1) continuation: same full-history engine (ATR, confirmed pivots, liquidity and
   OB state built causally from Jan-Jul data), trades counted only if entered in
   August 2026. This matches how the strategy would actually trade that month.
2) standalone: cold-start the engine on the freshly downloaded August-only
   Dukascopy bid/ask file. First bars are indicator warm-up and there is no
   pre-August swing map. Diagnostic check for data-file dependence.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from strategy2_ob_backtest import INITIAL_CAPITAL, QTY, prepare, run_variant, stats, breakdown

OUT = Path("strategy2_august_results")
OUT.mkdir(exist_ok=True)
AUG_START = pd.Timestamp("2026-08-01", tz="UTC")
SEP_START = pd.Timestamp("2026-09-01", tz="UTC")
FRESH = {
    tf: (
        f"download/xauusd-{tf}-bid-2026-08-01-2026-09-01.csv",
        f"download/xauusd-{tf}-ask-2026-08-01-2026-09-01.csv",
    )
    for tf in ("m5", "m15")
}


def load_spread_aug(tf):
    b = pd.read_csv(FRESH[tf][0])
    a = pd.read_csv(FRESH[tf][1])
    ts = pd.to_datetime(b["timestamp"], unit="ms", utc=True)
    s = (a["close"] - b["close"]).to_numpy(float)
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


def risk_rr_stats(t):
    if len(t) == 0:
        return {}
    def q(s, p):
        return round(float(np.percentile(s, p)), 3)
    def describe(s):
        s = np.asarray(s, float)
        return {
            "mean": round(float(s.mean()), 3),
            "median": round(float(np.median(s)), 3),
            "min": round(float(s.min()), 3),
            "p10": q(s, 10),
            "p90": q(s, 90),
            "max": round(float(s.max()), 3),
        }
    risk = t["risk"].to_numpy(float)
    rr = t["rr_target"].to_numpy(float)
    reward = np.abs(t["tp"] - t["entry_price"]).to_numpy(float)
    net_r = (t["net"] / t["risk"]).to_numpy(float)
    return {
        "risk_usd_per_oz": describe(risk),
        "risk_pct_of_200_start": {
            "mean": round(float(risk.mean() / INITIAL_CAPITAL * 100), 2),
            "median": round(float(np.median(risk) / INITIAL_CAPITAL * 100), 2),
            "min": round(float(risk.min() / INITIAL_CAPITAL * 100), 2),
            "max": round(float(risk.max() / INITIAL_CAPITAL * 100), 2),
        },
        "planned_reward_usd_per_oz": describe(reward),
        "planned_rr_target": describe(rr),
        "realized_net_r_per_trade": describe(net_r),
        "share_trades_rr_ge_1_5": round(float((rr >= 1.5 - 1e-9).mean() * 100), 2),
        "share_trades_rr_ge_2": round(float((rr >= 2.0 - 1e-9).mean() * 100), 2),
    }


def analyze(trades, counts, tf, mode, target, ctx, spread_map, rng):
    t = trades.sort_values("entry_time").reset_index(drop=True) if len(trades) else trades.copy()
    if len(t):
        t["entry_time"] = pd.to_datetime(t["entry_time"], utc=True)
        t["exit_time"] = pd.to_datetime(t["exit_time"], utc=True)
    label = f"{mode}_{tf}_{target}_{ctx}"
    if len(t):
        t.to_csv(OUT / f"trades_{label}.csv", index=False)
    full = stats(t, label=label)
    result = {
        "label": label,
        "mode": mode,
        "tf": tf,
        "target_mode": target,
        "context_filter": ctx,
        "counts": counts,
        "first_entry": str(t["entry_time"].min()) if len(t) else None,
        "last_exit": str(t["exit_time"].max()) if len(t) else None,
        "overall": full,
        "by_context": breakdown(t, "context"),
        "by_side": breakdown(t, "side"),
        "by_session": breakdown(t, "session"),
        "by_weekday": breakdown(t, "weekday"),
        "by_hour": breakdown(t, "hour"),
        "by_exit_reason": breakdown(t, "exit_reason"),
        "cost_stress": {},
        "rr_risk": risk_rr_stats(t),
    }
    for extra in (0.0, 0.10, 0.25, 0.50):
        if len(t):
            tmp = t.copy()
            tmp["net"] = tmp["net"] - extra * QTY
            result["cost_stress"][f"extra_{extra:.2f}_per_oz_round_turn"] = stats(tmp)
    if len(t):
        net = t["net"].to_numpy(float)
        result["bootstrap"] = bootstrap(net, rng)
        result["max_consecutive_losses"] = max_loss_streak(net)
        result["profit_concentration"] = {
            "largest_trade": round(float(net.max()), 2),
            "net_excluding_top1": round(float(np.sort(net)[:-1].sum()), 2) if len(net) > 1 else None,
            "net_excluding_top3": round(float(np.sort(net)[:-3].sum()), 2) if len(net) > 3 else None,
            "net_excluding_top5": round(float(np.sort(net)[:-5].sum()), 2) if len(net) > 5 else None,
            "gross_profit": round(float(net[net > 0].sum()), 2),
            "gross_loss": round(float(-net[net < 0].sum()), 2),
        }
        se = t["entry_time"].map(spread_map).fillna(0.0).to_numpy(float)
        sx = t["exit_time"].map(spread_map).fillna(0.0).to_numpy(float)
        spread = 0.5 * (se + sx)
        result["embedded_spread_cost_proxy"] = {
            "mean_per_trade": round(float(spread.mean()), 3) if len(spread) else None,
            "total": round(float(spread.sum()), 2) if len(spread) else None,
            "approx_mid_price_net_before_spread": round(float(net.sum() + spread.sum()), 2) if len(t) else None,
        }
        result["avg_win_loss"] = {
            "avg_win": full.get("avg_win"),
            "avg_loss": full.get("avg_loss"),
            "payoff_ratio_avg_win_over_avg_loss": round(float(full["avg_win"] / abs(full["avg_loss"])), 3)
            if full.get("avg_win") and full.get("avg_loss") else None,
        }
    return result, t


def main():
    rng = np.random.default_rng(42)
    for tf in ("m5", "m15"):
        spread_map = load_spread_aug(tf)
        df_cont = prepare(tf, end=SEP_START)
        df_stand = prepare(tf, bid_path=FRESH[tf][0], ask_path=FRESH[tf][1])
        print(f"\n=== {tf} === continuation bars={len(df_cont)} standalone bars={len(df_stand)}")
        all_out = {"m5": {}, "m15": {}}
        for mode, df in (("continuation", df_cont), ("standalone", df_stand)):
            for target in ("all_swings", "untapped"):
                for ctx in ("all", "sweep", "fakeout", "none"):
                    trades, counts = run_variant(df, tf, context_filter=ctx, target_mode=target)
                    if len(trades) and mode == "continuation":
                        et = pd.to_datetime(trades["entry_time"], utc=True)
                        trades = trades[(et >= AUG_START) & (et < SEP_START)].copy().reset_index(drop=True)
                    res, t = analyze(trades, counts, tf, mode, target, ctx, spread_map, rng)
                    all_out[tf][f"{mode}_{tf}_{target}_{ctx}"] = res
                    o = res["overall"]
                    print(
                        f"{mode:12s} {target:10s} {ctx:7s} N={o['trades']:3d} WR={str(o.get('win_rate_pct')):>5s} "
                        f"Net={o['net']:8.2f} PF={str(o.get('profit_factor')):>5s} DD%={str(o.get('max_drawdown_pct')):>6s} "
                        f"RRmean={res['rr_risk'].get('planned_rr_target',{}).get('mean')} "
                        f"RiskMean=${res['rr_risk'].get('risk_usd_per_oz',{}).get('mean')}"
                    )
        (OUT / f"august_summaries_{tf}.json").write_text(json.dumps(all_out[tf], indent=2, default=str))
    print("\nDone. Wrote", OUT)


if __name__ == "__main__":
    main()
