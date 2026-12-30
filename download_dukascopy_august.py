#!/usr/bin/env python3
"""Download full August 2026 XAUUSD bid/ask 1-minute candles from Dukascopy
and aggregate them into 5-minute and 15-minute OHLCV files.

The canonical datafeed host returned HTTP 503 in this environment; the HTTP
alias that resolves to the same Dukascopy datafeed IP did return the bi5 files.
Files are still Dukascopy's own datafeed payloads (month is 0-indexed: 07=Aug).
"""
import datetime as dt
import hashlib
import json
import lzma
import struct
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

YEAR = 2026
MONTH = 8
MONTH_INDEX = 7  # Dukascopy URL month is zero-indexed
DAYS = 31
BASE_HOSTS = [
    "http://datafeed.66proxymity88.net",
    "https://datafeed.dukascopy.com",
]
RECORD = struct.Struct(">IIIIIf")  # sec, open, close, low, high, volume
PRICE_SCALE = 1000.0
OUT = Path("download")
OUT.mkdir(exist_ok=True)


def fetch(day: int, side: str) -> bytes:
    path = f"/datafeed/XAUUSD/{YEAR}/{MONTH_INDEX:02d}/{day:02d}/{side}_candles_min_1.bi5"
    last_err = None
    for host in BASE_HOSTS:
        url = host + path
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=45) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                last_err = f"{url} HTTP {e.code}"
                if e.code == 404:
                    return b""
                time.sleep(1.5 * (attempt + 1))
            except Exception as e:
                last_err = f"{url} {e!r}"
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed {side} day {day}: {last_err}")


def parse_day(day: int, side: str) -> pd.DataFrame:
    payload = fetch(day, side)
    if not payload:
        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])
    raw = lzma.decompress(payload)
    if len(raw) % 24 != 0:
        raise ValueError(f"bad record length {len(raw)} for {side} day {day}")
    base = dt.datetime(YEAR, MONTH, day, tzinfo=dt.timezone.utc)
    rows = []
    for i in range(0, len(raw), 24):
        sec, o, c, l, h, v = RECORD.unpack_from(raw, i)
        if v <= 0 or o <= 0 or h <= 0 or l <= 0 or c <= 0:
            continue
        ts = int((base + dt.timedelta(seconds=sec)).timestamp() * 1000)
        rows.append((ts, o / PRICE_SCALE, h / PRICE_SCALE, l / PRICE_SCALE, c / PRICE_SCALE, float(v)))
    return pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])


def resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    if df.empty:
        return df
    d = df.sort_values("timestamp").drop_duplicates("timestamp").copy()
    d["ts"] = pd.to_datetime(d["timestamp"], unit="ms", utc=True)
    d = d.set_index("ts")
    agg = (
        d.resample(rule, origin="start_day")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        .dropna(subset=["open"])
        .reset_index()
    )
    agg["timestamp"] = (agg["ts"] - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1ms")
    agg["timestamp"] = agg["timestamp"].astype("int64")
    agg = agg[["timestamp", "open", "high", "low", "close", "volume"]]
    for c in ("open", "high", "low", "close"):
        agg[c] = agg[c].round(3)
    agg["volume"] = agg["volume"].round(4)
    return agg


def main():
    manifest = {
        "instrument": "XAUUSD",
        "period": "2026-08-01 to 2026-09-01 UTC",
        "source": "Dukascopy datafeed 1-minute candles (BID and ASK)",
        "urls": [],
        "days": {},
    }
    raw = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        futures = {}
        for day in range(1, DAYS + 1):
            for side in ("BID", "ASK"):
                futures[(day, side)] = ex.submit(parse_day, day, side)
        for (day, side), fut in futures.items():
            try:
                raw[(day, side)] = fut.result()
            except Exception as e:
                raise RuntimeError(f"day {day} {side}: {e}") from e
        manifest["urls"] = [
            f"http://datafeed.66proxymity88.net/datafeed/XAUUSD/{YEAR}/{MONTH_INDEX:02d}/{d:02d}/{{BID,ASK}}_candles_min_1.bi5"
            for d in range(1, DAYS + 1)
        ]

    for side in ("bid", "ask"):
        combined = pd.concat([raw[(d, side.upper())] for d in range(1, DAYS + 1)], ignore_index=True)
        combined = combined.sort_values("timestamp").drop_duplicates("timestamp")
        manifest["days"][side] = {
            "m1_rows": int(len(combined)),
            "first_ts": int(combined.timestamp.min()) if len(combined) else None,
            "last_ts": int(combined.timestamp.max()) if len(combined) else None,
        }
        for tf, rule in (("m5", "5min"), ("m15", "15min")):
            agg = resample(combined, rule)
            path = OUT / f"xauusd-{tf}-{side}-2026-08-01-2026-09-01.csv"
            agg.to_csv(path, index=False)
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            manifest["days"][side][tf] = {
                "file": str(path),
                "rows": int(len(agg)),
                "first_utc": str(pd.to_datetime(agg.timestamp.min(), unit="ms", utc=True)),
                "last_utc": str(pd.to_datetime(agg.timestamp.max(), unit="ms", utc=True)),
                "sha256": sha,
            }
            print(side, tf, len(agg), manifest["days"][side][tf]["first_utc"], manifest["days"][side][tf]["last_utc"])

    (OUT / "august_2026_download_manifest.json").write_text(json.dumps(manifest, indent=2))
    print("Wrote", OUT / "august_2026_download_manifest.json")


if __name__ == "__main__":
    main()
