#!/usr/bin/env python3
"""Download the public Dukascopy-sourced XAUUSD M1 bid/ask mirror for 2024-2025.

Source: https://github.com/kevingtlin/Market-Data-Lab
The repository stores per-month M1 CSVs generated from Dukascopy by
dukascopy-node. It has no volume column, so volume is not used in this study
(the backtest sets volume=1 for equal-weight session VWAP).

The script caches raw monthly files, aggregates to 5m/15m bid/ask CSVs matching
the existing Dukascopy file schema, verifies overlap against any directly
downloaded raw .bi5 cache, and writes a manifest.
"""
import datetime as dt
import hashlib
import io
import json
import lzma
import struct
from pathlib import Path

import pandas as pd
import requests

OUT = Path("download")
CACHE = OUT / "github_m1_cache"
CACHE.mkdir(parents=True, exist_ok=True)
RAW_BASE = "https://raw.githubusercontent.com/kevingtlin/Market-Data-Lab/main/xauusd"
MANIFEST_OUT = OUT / "history_2024-2025_manifest.json"
RECORD = struct.Struct(">IIIIIf")


def fetch_month(year: int, month: int, side: str) -> pd.DataFrame:
    fname = f"xauusd_{side}_m1_{year}_{month:02d}.csv"
    cache_file = CACHE / fname
    url = f"{RAW_BASE}/{side}/m1/{fname}"
    if cache_file.exists() and cache_file.stat().st_size > 1000:
        raw = cache_file.read_bytes()
    else:
        r = requests.get(url, timeout=90)
        r.raise_for_status()
        raw = r.content
        cache_file.write_bytes(raw)
    df = pd.read_csv(io.BytesIO(raw))
    needed = ["timestamp", "open", "high", "low", "close"]
    if list(df.columns[:5]) != needed:
        raise ValueError(f"Unexpected columns in {fname}: {df.columns.tolist()}")
    df = df[needed].copy()
    df["timestamp"] = pd.to_numeric(df["timestamp"], errors="coerce").astype("int64")
    for c in ("open", "high", "low", "close"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    df = df.dropna().sort_values("timestamp").drop_duplicates("timestamp")
    df["source_file"] = fname
    return df


def resample_side(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    d = df.sort_values("timestamp").drop_duplicates("timestamp").copy()
    d["ts"] = pd.to_datetime(d["timestamp"], unit="ms", utc=True)
    d = d.set_index("ts")
    agg = (
        d.resample(rule, origin="start_day")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last"})
        .dropna(subset=["open"])
        .reset_index()
    )
    agg["timestamp"] = ((agg["ts"] - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1ms")).astype("int64")
    agg = agg[["timestamp", "open", "high", "low", "close"]]
    for c in ("open", "high", "low", "close"):
        agg[c] = agg[c].round(3)
    agg["volume"] = 0.0
    return agg


def decode_bi5(day: dt.date, payload: bytes) -> pd.DataFrame:
    if not payload:
        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close"])
    try:
        raw = lzma.decompress(payload)
    except Exception:
        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close"])
    base = dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc)
    rows = []
    for i in range(0, len(raw) - RECORD.size + 1, RECORD.size):
        sec, o, c, l, h, v = RECORD.unpack_from(raw, i)
        if v <= 0 or o <= 0 or h <= 0 or l <= 0 or c <= 0:
            continue
        ts = int((base + dt.timedelta(seconds=sec)).timestamp() * 1000)
        rows.append((ts, round(o / 1000.0, 3), round(h / 1000.0, 3), round(l / 1000.0, 3), round(c / 1000.0, 3)))
    return pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close"])


def verify_direct_cache(bid: pd.DataFrame, ask: pd.DataFrame):
    """Cross-check any direct Dukascopy .bi5 days already cached on disk."""
    cache = OUT / "bi5_cache"
    if not cache.exists():
        return {"days_checked": 0, "matching_days": 0, "mismatched_days": []}
    checked = 0
    matched_overlap = 0
    mismatches = []
    total_direct_rows = 0
    total_overlap_rows = 0
    worst_diff = 0.0
    by_side = {"BID": bid, "ASK": ask}
    for day_dir in sorted(cache.iterdir()):
        if not day_dir.is_dir():
            continue
        try:
            day = dt.date.fromisoformat(day_dir.name)
        except ValueError:
            continue
        if day.year not in (2024, 2025):
            continue
        for side in ("BID", "ASK"):
            f = day_dir / f"{side}.bi5"
            if not f.exists() or f.stat().st_size == 0:
                continue
            direct = decode_bi5(day, f.read_bytes())
            if direct.empty:
                continue
            mirror = by_side[side]
            # Direct files may retain a few flat O=H=L=C active minutes that the
            # mirror filter removes. All overlapping rows must match exactly.
            m = direct.merge(mirror, on="timestamp", suffixes=("_d", "_m"))
            if len(m) == 0:
                continue
            checked += 1
            total_direct_rows += len(direct)
            total_overlap_rows += len(m)
            cols = ("open", "high", "low", "close")
            max_diff = float(max((m[f"{c}_d"] - m[f"{c}_m"]).abs().max() for c in cols))
            worst_diff = max(worst_diff, max_diff)
            if max_diff <= 1e-6:
                matched_overlap += 1
            else:
                mismatches.append(
                    {"day": day.isoformat(), "side": side, "overlap": int(len(m)), "direct_rows": int(len(direct)), "max_diff": max_diff}
                )
    return {
        "days_checked": checked,
        "days_all_overlapping_rows_exact": matched_overlap,
        "days_with_price_mismatch": len(mismatches),
        "mismatches": mismatches[:20],
        "direct_rows_checked": total_direct_rows,
        "overlap_rows_exact": total_overlap_rows,
        "rows_only_in_direct": total_direct_rows - total_overlap_rows,
        "max_abs_price_diff": worst_diff,
    }


def main():
    all_sides = {"bid": [], "ask": []}
    month_meta = {}
    for year in (2024, 2025):
        for month in range(1, 13):
            for side in ("bid", "ask"):
                df = fetch_month(year, month, side)
                all_sides[side].append(df)
                month_meta[f"{side}_{year}_{month:02d}"] = {
                    "rows": int(len(df)),
                    "first_ms": int(df.timestamp.min()),
                    "last_ms": int(df.timestamp.max()),
                }
                print(f"{side} {year}-{month:02d}: {len(df)} rows", flush=True)
    bid_raw = pd.concat(all_sides["bid"], ignore_index=True).sort_values("timestamp").drop_duplicates("timestamp")
    ask_raw = pd.concat(all_sides["ask"], ignore_index=True).sort_values("timestamp").drop_duplicates("timestamp")
    # dukascopy-node fills closed periods with flat O=H=L=C bars. Direct
    # Dukascopy files exclude zero-volume/flat candles, so remove them here.
    def is_flat(d):
        return (d["open"] == d["high"]) & (d["high"] == d["low"]) & (d["low"] == d["close"])
    bid = bid_raw.loc[~is_flat(bid_raw)].reset_index(drop=True)
    ask = ask_raw.loc[~is_flat(ask_raw)].reset_index(drop=True)
    print(
        "merged raw bid/ask", len(bid_raw), len(ask_raw),
        "filtered flat", len(bid_raw) - len(bid), len(ask_raw) - len(ask),
        "kept", len(bid), len(ask),
        "common", len(set(bid.timestamp) & set(ask.timestamp)), flush=True,
    )
    manifest = {
        "instrument": "XAUUSD",
        "period": "2024-01-01 to 2026-01-01 UTC",
        "source": "Dukascopy-sourced M1 bid/ask mirror: github.com/kevingtlin/Market-Data-Lab via dukascopy-node",
        "source_url": "https://github.com/kevingtlin/Market-Data-Lab",
        "note": "Monthly M1 files have no volume column; flat closed-market bars (O=H=L=C) removed; equal-weight VWAP used.",
        "months": month_meta,
        "raw_rows": {"bid": int(len(bid_raw)), "ask": int(len(ask_raw))},
        "flat_rows_removed": {"bid": int(len(bid_raw) - len(bid)), "ask": int(len(ask_raw) - len(ask))},
        "side_rows": {"bid": int(len(bid)), "ask": int(len(ask))},
        "files": {},
    }
    for side, df in (("bid", bid), ("ask", ask)):
        for tf, rule in (("m5", "5min"), ("m15", "15min")):
            agg = resample_side(df, rule)
            path = OUT / f"xauusd-{tf}-{side}-2024-01-01-2026-01-01.csv"
            agg.to_csv(path, index=False)
            manifest["files"][str(path)] = {
                "rows": int(len(agg)),
                "first_utc": str(pd.to_datetime(agg.timestamp.min(), unit="ms", utc=True)),
                "last_utc": str(pd.to_datetime(agg.timestamp.max(), unit="ms", utc=True)),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            print("wrote", path, len(agg), flush=True)
    manifest["direct_cache_verification"] = verify_direct_cache(bid, ask)
    MANIFEST_OUT.write_text(json.dumps(manifest, indent=2))
    print("direct cache verification:", manifest["direct_cache_verification"], flush=True)


if __name__ == "__main__":
    main()
