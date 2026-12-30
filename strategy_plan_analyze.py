#!/usr/bin/env python3
"""Print a compact, audit-friendly summary of plan_results for the report."""
import json
from pathlib import Path

import pandas as pd

RESULTS = Path("plan_results")
STRATS = ("trend_pullback", "sweep_reversal", "london_orb", "range_meanrev")
PERIODS = ("train_2024_2025", "oos_2026JanOct", "holdout_2026NovDec")


def fmt(x, nd=2):
    if x is None:
        return "-"
    if isinstance(x, str):
        return x
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def risk_sizing_stats(trades, risk_frac=0.005, start_equity=10000.0, extra_cost=0.0):
    """Fixed-fractional risk sizing on chronological trades, fractional oz allowed."""
    if len(trades) == 0:
        return None
    t = trades.sort_values("entry_time").reset_index(drop=True)
    eq = start_equity
    peak = eq
    max_dd = 0.0
    for _, row in t.iterrows():
        risk_per_oz = float(row["risk"])
        if risk_per_oz <= 0:
            continue
        units = (risk_frac * eq) / risk_per_oz
        pnl_oz = float(row["net"]) - extra_cost
        eq += units * pnl_oz
        peak = max(peak, eq)
        max_dd = max(max_dd, (peak - eq) / peak if peak > 0 else 0.0)
    return {
        "start_equity": start_equity,
        "final_equity": round(eq, 2),
        "return_pct": round((eq / start_equity - 1) * 100, 2),
        "max_drawdown_pct": round(max_dd * 100, 2),
        "extra_cost": extra_cost,
    }


def main():
    for tf in ("m5", "m15"):
        data = json.loads((RESULTS / f"all_summaries_{tf}.json").read_text())
        print(f"\n{'='*110}\n{tf.upper()}\n{'='*110}")
        for s in STRATS:
            d = data.get(f"{tf}_{s}")
            if d is None:
                print("MISSING", tf, s)
                continue
            o = d["overall"]
            print(
                f"\n--- {tf} {s} ---\n"
                f"ALL: N={o.get('trades')} WR={o.get('win_rate_pct')}% Net={o.get('net')} "
                f"PF={o.get('profit_factor')} AvgR={o.get('avg_r')} DD%={o.get('max_drawdown_pct')} "
                f"MinEq={o.get('min_equity')} RiskMean%={o.get('risk_pct_200_mean')} "
                f"RiskMax%={o.get('risk_pct_200_max')} RRmean={o.get('rr_target_mean')}"
            )
            diag = d.get("overall_diagnostics", {})
            print(
                "  bootstrap",
                diag.get("bootstrap"),
                "maxLossStreak",
                diag.get("max_consecutive_losses"),
                "concentration",
                diag.get("profit_concentration"),
            )
            cs = diag.get("cost_stress", {})
            print(
                "  cost stress net:",
                {k: v.get("net") for k, v in cs.items()},
            )
            for p in PERIODS:
                ps = d.get("periods", {}).get(p, {})
                st = ps.get("stats", {})
                if not st:
                    print(f"  {p}: no data")
                    continue
                print(
                    f"  {p:20s} N={st.get('trades')} WR={st.get('win_rate_pct')}% "
                    f"Net={st.get('net')} PF={st.get('profit_factor')} AvgR={st.get('avg_r')} "
                    f"DD%={st.get('max_drawdown_pct')} MinEq={st.get('min_equity')} "
                    f"Streak={ps.get('max_consecutive_losses')} Boot={ps.get('bootstrap')}"
                )
                pcs = ps.get("cost_stress", {})
                print(
                    "    cost stress net:",
                    {k: v.get("net") for k, v in pcs.items()},
                    "conc",
                    ps.get("profit_concentration"),
                )
            trades_path = RESULTS / f"trades_{tf}_{s}.csv"
            if trades_path.exists():
                tr = pd.read_csv(trades_path)
                if len(tr):
                    tr["entry_time"] = pd.to_datetime(tr["entry_time"], utc=True)
                    print(
                        "  risk 0.5% overall:",
                        risk_sizing_stats(tr),
                        "+0.25/oz:",
                        risk_sizing_stats(tr, extra_cost=0.25),
                    )
                    hold = tr[tr["entry_time"] >= pd.Timestamp("2026-11-01", tz="UTC")]
                    if len(hold):
                        print(
                            "  risk 0.5% holdout:",
                            risk_sizing_stats(hold),
                            "+0.25/oz:",
                            risk_sizing_stats(hold, extra_cost=0.25),
                        )
            print("  by_side:", [(x["label"], x.get("trades"), x.get("win_rate_pct"), x.get("net")) for x in d.get("by_side", [])])
            print("  by_session:", [(x["label"], x.get("trades"), x.get("win_rate_pct"), x.get("net")) for x in d.get("by_session", [])])
            print("  by_exit:", [(x["label"], x.get("trades"), x.get("net")) for x in d.get("by_exit_reason", [])])
            print(
                "  by_month:",
                [(x["label"], x.get("trades"), x.get("win_rate_pct"), x.get("net")) for x in d.get("by_month", [])],
            )


if __name__ == "__main__":
    main()
