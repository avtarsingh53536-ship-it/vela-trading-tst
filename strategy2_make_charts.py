#!/usr/bin/env python3
"""Render standalone SVG charts marking liquidity zones, OBs and trades."""
from pathlib import Path
from html import escape

import numpy as np
import pandas as pd

from strategy2_ob_backtest import prepare

OUT = Path("strategy2_charts")
OUT.mkdir(exist_ok=True)


def build_chart(tf, start_s, end_s, trade_file, out_name):
    df = prepare(tf)
    ts = pd.to_datetime(df["timestamp"], utc=True)
    start = pd.Timestamp(start_s, tz="UTC")
    end = pd.Timestamp(end_s, tz="UTC")
    si = int(ts.searchsorted(start, "left"))
    ei = int(ts.searchsorted(end, "right"))
    n = ei - si
    t = pd.read_csv(trade_file)
    t["entry_time"] = pd.to_datetime(t["entry_time"], utc=True)
    t["exit_time"] = pd.to_datetime(t["exit_time"], utc=True)
    tw = t[(t["entry_time"] >= start) & (t["entry_time"] <= end)].reset_index(drop=True)
    o = df["open"].to_numpy(); h = df["high"].to_numpy(); l = df["low"].to_numpy(); c = df["close"].to_numpy()
    ph = df["piv_high"].to_numpy(); pl = df["piv_low"].to_numpy()

    W, H = 1600, 760
    ml, mr, mt, mb = 72, 130, 64, 54
    pw, phgt = W - ml - mr, H - mt - mb
    lo = float(np.min(l[si:ei])); hi = float(np.max(h[si:ei]))
    pad = (hi - lo) * 0.06 + 0.5
    lo -= pad; hi += pad

    def x(i):
        return ml + (i - si) / max(1, n - 1) * pw

    def y(p):
        return mt + (hi - p) / (hi - lo) * phgt

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Arial, Helvetica, sans-serif">']
    svg.append(f'<rect width="{W}" height="{H}" fill="#0f141b"/>')
    svg.append(f'<text x="{ml}" y="30" fill="#e6edf3" font-size="20" font-weight="bold">XAUUSD {tf.upper()} — liquidity zones, valid OBs and executed trades</text>')
    svg.append(f'<text x="{ml}" y="50" fill="#9aa7b4" font-size="12">{start:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M} UTC | mid-price candles | {len(tw)} trades shown | net {tw.net.sum():+.2f} USD (1 oz, historical bid/ask spread included)</text>')

    # grid
    for k in range(7):
        p = lo + (hi - lo) * k / 6
        yy = y(p)
        svg.append(f'<line x1="{ml}" y1="{yy:.1f}" x2="{ml+pw}" y2="{yy:.1f}" stroke="#263241" stroke-width="1"/>')
        svg.append(f'<text x="{ml-8}" y="{yy+4:.1f}" text-anchor="end" fill="#9aa7b4" font-size="11">{p:.2f}</text>')
    # time ticks (hourly)
    step = 60 if tf == "m5" else 120
    first_min = (ts.iloc[si].minute // step) * step if False else 0
    for idx in range(si, ei):
        tt = ts.iloc[idx]
        if tt.minute == 0 and (tt.hour % (2 if tf == "m5" else 4) == 0):
            xx = x(idx)
            svg.append(f'<line x1="{xx:.1f}" y1="{mt}" x2="{xx:.1f}" y2="{mt+phgt}" stroke="#1b2530" stroke-width="1"/>')
            svg.append(f'<text x="{xx:.1f}" y="{mt+phgt+18}" text-anchor="middle" fill="#9aa7b4" font-size="10">{tt:%H:%M}</text>')

    # liquidity zones: confirmed swing highs/lows active at some point in the window
    levels = []
    lookback_start = max(0, si - (200 if tf == "m5" else 160))
    confirm_offset = 3
    for j in range(lookback_start, ei):
        if j + confirm_offset >= len(df):
            continue
        conf = j + confirm_offset
        if conf > ei - 1:
            continue
        for side, is_piv, price in (("high", ph[j], h[j]), ("low", pl[j], l[j])):
            if not is_piv or not (lo < price < hi):
                continue
            if conf < si:
                prior = h[conf:si] if side == "high" else l[conf:si]
                if len(prior) and ((side == "high" and (prior > price).any()) or (side == "low" and (prior < price).any())):
                    continue
            start_i = max(conf, si)
            seg = h[start_i:ei] if side == "high" else l[start_i:ei]
            hit = (seg > price) if side == "high" else (seg < price)
            hit_idx = np.where(hit)[0]
            end_i = (start_i + int(hit_idx[0])) if len(hit_idx) else (ei - 1)
            if end_i < si:
                continue
            levels.append((side, price, max(start_i, si), min(end_i, ei - 1)))
    # keep the most relevant (nearest to window opening price) to avoid clutter
    mid0 = (h[si] + l[si]) / 2.0
    levels = sorted(levels, key=lambda z: abs(z[1] - mid0))[:18]
    # draw thin dashed levels
    for side, price, a, b in levels:
        col = "#ef5350" if side == "high" else "#26a69a"
        xx1, xx2, yy = x(a), x(b), y(price)
        svg.append(f'<line x1="{xx1:.1f}" y1="{yy:.1f}" x2="{xx2:.1f}" y2="{yy:.1f}" stroke="{col}" stroke-width="1.1" stroke-dasharray="5,4" opacity="0.55"/>')
        if b - a > 6:
            svg.append(f'<circle cx="{xx1:.1f}" cy="{yy:.1f}" r="2.2" fill="{col}" opacity="0.8"/>')

    # candles
    cw = max(1.6, min(5.0, pw / max(1, n) * 0.62))
    for i in range(si, ei):
        col = "#26a69a" if c[i] >= o[i] else "#ef5350"
        xx = x(i)
        svg.append(f'<line x1="{xx:.1f}" y1="{y(h[i]):.1f}" x2="{xx:.1f}" y2="{y(l[i]):.1f}" stroke="{col}" stroke-width="1"/>')
        y1, y2 = y(max(o[i], c[i])), y(min(o[i], c[i]))
        hh = max(1.0, y2 - y1)
        svg.append(f'<rect x="{xx-cw/2:.2f}" y="{y1:.2f}" width="{cw:.2f}" height="{hh:.2f}" fill="{col}" opacity="0.9"/>')

    # OB zones and trade markers
    ctx_col = {"sweep": "#f5c542", "fakeout": "#c678dd", "none": "#8ab4f8"}
    for k, tr in tw.iterrows():
        bi = int(tr["bos_bar"]); xi = int(tr["entry_bar"]); xi2 = int(tr["exit_bar"])
        a = max(bi, si); b = min(xi2 + 2, ei - 1)
        if b <= a:
            a = max(xi - 2, si); b = min(xi + 3, ei - 1)
        col = ctx_col.get(tr["context"], "#8ab4f8")
        ytop, ybot = y(tr["ob_high"]), y(tr["ob_low"])
        svg.append(f'<rect x="{x(a):.1f}" y="{ytop:.1f}" width="{max(2.0, x(b)-x(a)):.1f}" height="{max(1.0, ybot-ytop):.1f}" fill="{col}" opacity="0.16" stroke="{col}" stroke-width="0.8" stroke-dasharray="3,2"/>')
        # entry/exit connection
        ex, ey = x(xi), y(tr["entry_price"])
        xx2, xy2 = x(xi2), y(tr["exit_price"])
        svg.append(f'<line x1="{ex:.1f}" y1="{ey:.1f}" x2="{xx2:.1f}" y2="{xy2:.1f}" stroke="#d0d7de" stroke-width="1" stroke-dasharray="2,2" opacity="0.8"/>')
        # entry triangle
        if tr["side"] == "Long":
            pts = f"{ex:.1f},{ey-7:.1f} {ex-5:.1f},{ey+2:.1f} {ex+5:.1f},{ey+2:.1f}"
        else:
            pts = f"{ex:.1f},{ey+7:.1f} {ex-5:.1f},{ey-2:.1f} {ex+5:.1f},{ey-2:.1f}"
        svg.append(f'<polygon points="{pts}" fill="{col}" stroke="#0f141b" stroke-width="0.8"/>')
        # exit marker
        xcol = "#26a69a" if tr["net"] >= 0 else "#ef5350"
        svg.append(f'<circle cx="{xx2:.1f}" cy="{xy2:.1f}" r="3.2" fill="{xcol}" stroke="#0f141b" stroke-width="0.7"/>')
        # label near OB top
        label = f'#{k+1} {tr["side"][0]} {tr["context"]} {tr["net"]:+.2f}'
        if k % 2 == 0:
            ly = max(mt + 12, ytop - 4)
        else:
            ly = min(mt + phgt - 4, ybot + 12)
        anchor = "start" if x(xi) < ml + pw - 150 else "end"
        tx = x(xi) + 6 if anchor == "start" else x(xi) - 6
        svg.append(f'<text x="{tx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" fill="{col}" font-size="10" font-weight="bold">{escape(label)}</text>')
        # SL / TP short markers at entry bar
        svg.append(f'<line x1="{ex-3:.1f}" y1="{y(tr["sl"]):.1f}" x2="{ex+3:.1f}" y2="{y(tr["sl"]):.1f}" stroke="#ef5350" stroke-width="1.4"/>')
        svg.append(f'<line x1="{ex-3:.1f}" y1="{y(tr["tp"]):.1f}" x2="{ex+3:.1f}" y2="{y(tr["tp"]):.1f}" stroke="#26a69a" stroke-width="1.4"/>')

    # legend
    lx, ly = ml + pw - 210, mt + 12
    items = [("Liquidity high (swing)", "#ef5350"), ("Liquidity low (swing)", "#26a69a"), ("Sweep-context OB", "#f5c542"), ("Fakeout-context OB", "#c678dd"), ("No-context OB", "#8ab4f8")]
    for q, (txt, col) in enumerate(items):
        yy = ly + q * 17
        svg.append(f'<rect x="{lx}" y="{yy-8}" width="10" height="10" fill="{col}" opacity="0.8"/>')
        svg.append(f'<text x="{lx+16}" y="{yy}" fill="#c9d1d9" font-size="11">{txt}</text>')
    svg.append(f'<text x="{ml}" y="{H-16}" fill="#8b949e" font-size="11">Green triangle = long entry, red triangle = short entry; circle = exit (green win / red loss); horizontal dashes at entry = SL (red) / TP (green). OB box spans the OB candle range.</text>')
    svg.append('</svg>')
    path = OUT / out_name
    path.write_text("\n".join(svg))
    print("wrote", path, "trades", len(tw), "levels", len(levels))


if __name__ == "__main__":
    build_chart("m5", "2026-01-13 00:00", "2026-01-13 21:00", "strategy2_results/trades_m5_all_swings_all.csv", "m5_liquidity_ob.svg")
    build_chart("m15", "2026-05-22 00:00", "2026-05-22 21:00", "strategy2_results/trades_m15_all_swings_all.csv", "m15_liquidity_ob.svg")
    html = """<!doctype html><html><head><meta charset='utf-8'><title>Strategy 2 charts</title>
<style>body{background:#0f141b;color:#c9d1d9;font-family:Arial;margin:24px}h1{color:#e6edf3}
img{max-width:100%;border:1px solid #263241;margin:12px 0 28px}p{max-width:1100px;line-height:1.45}</style></head><body>
<h1>Strategy 2 — marked 5m and 15m charts</h1>
<p>Illustrative trading days from the backtest, not cherry-picked wins: 5m charts all three context labels (sweep, fakeout, none) on 2026-01-13; 15m charts all three on 2026-05-22. Dashed horizontal lines are confirmed swing liquidity levels still active during the window. Shaded rectangles are the valid OB ranges; markers show actual entries/exits after bid/ask spread. Full sample stats are in strategy2_report.md.</p>
<img src='m5_liquidity_ob.svg'><br><img src='m15_liquidity_ob.svg'></body></html>"""
    (OUT / "strategy2_charts.html").write_text(html)
    print("wrote", OUT / "strategy2_charts.html")
