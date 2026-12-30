#!/usr/bin/env python3
"""Download multi-year XAUUSD 1-minute bid/ask Dukascopy candles and
aggregate them to 5m/15m OHLCV files.

Robust features:
- Raw .bi5 responses are cached on disk, so a rerun resumes after any error.
- Global pacing plus exponential backoff on HTTP 429 / 503 (Dukascopy throttles
  aggressive clients). Threads share one polite request schedule.
- Saturday files are skipped (market closed). URL month is zero-indexed.
"""
import datetime as dt
import hashlib
import json
import lzma
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import requests

OUT = Path("download")
OUT.mkdir(exist_ok=True)
CACHE = OUT / "bi5_cache"
CACHE.mkdir(exist_ok=True)
RECORD = struct.Struct(">IIIIIf")
PRICE_SCALE = 1000.0
HOSTS = [
    "https://datafeed.dukascopy.com",
    "https://datafeed.66proxymity88.net",
]
MIN_INTERVAL = 0.65  # seconds between global request starts (~92/min)
MAX_ATTEMPTS = 8

_lock = threading.Lock()
_next_request_at = 0.0
_blocked_until = 0.0
_backoff_seconds = 20.0
_thread_local = threading.local()

_print_lock = threading.Lock()


def log(msg, flush=True):
    with _print_lock:
        print(msg, flush=flush)


def _session():
    s = getattr(_thread_local, "session", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": "Mozilla/5.0", "Accept": "*/*"})
        _thread_local.session = s
    return s


def _wait_turn():
    global _next_request_at
    while True:
        with _lock:
            now = time.monotonic()
            start = max(now, _next_request_at, _blocked_until)
            if start <= now:
                _next_request_at = now + MIN_INTERVAL
                return
        time.sleep(min(1.0, start - time.monotonic() if start > time.monotonic() else 0.05))


def fetch_payload(day: dt.date, side: str) -> bytes:
    """Return raw .bi5 bytes for one day/side, using disk cache."""
    global _blocked_until, _backoff_seconds, MIN_INTERVAL
    cache_dir = CACHE / day.isoformat()
    cache_file = cache_dir / f"{side}.bi5"
    if cache_file.exists():
        return cache_file.read_bytes()
    path = f"/datafeed/XAUUSD/{day.year}/{day.month - 1:02d}/{day.day:02d}/{side}_candles_min_1.bi5"
    last_err = None
    for attempt in range(MAX_ATTEMPTS):
        host = HOSTS[attempt % len(HOSTS)]
        url = host + path
        _wait_turn()
        try:
            r = _session().get(url, timeout=(15, 60), allow_redirects=True)
        except Exception as e:
            last_err = f"{url} {e!r}"
            time.sleep(min(30.0, 2.0 * (attempt + 1)))
            continue
        if r.status_code == 200:
            payload = r.content
            cache_dir.mkdir(parents=True, exist_ok=True)
            cache_file.write_bytes(payload)
            # A 200 response should contain non-empty compressed data.
            if payload:
                with _lock:
                    _backoff_seconds = max(10.0, _backoff_seconds * 0.9)
            return payload
        if r.status_code == 404:
            cache_dir.mkdir(parents=True, exist_ok=True)
            cache_file.write_bytes(b"")
            return b""
        if r.status_code in (429, 503):
            last_err = f"{url} HTTP {r.status_code}"
            with _lock:
                wait = _backoff_seconds
                _blocked_until = max(_blocked_until, time.monotonic() + wait)
                _backoff_seconds = min(180.0, _backoff_seconds * 1.8)
                # Slow down permanently after throttling.
                MIN_INTERVAL = min(2.0, MIN_INTERVAL * 1.35)
            log(f"RATE LIMIT {day} {side} HTTP {r.status_code}; pausing {wait:.0f}s, interval now {MIN_INTERVAL:.2f}s", flush=True)
            continue
        last_err = f"{url} HTTP {r.status_code}"
        time.sleep(min(20.0, 1.5 * (attempt + 1)))
    raise RuntimeError(f"Failed {day} {side} after {MAX_ATTEMPTS} attempts: {last_err}")


def decode_payload(day: dt.date, payload: bytes) -> pd.DataFrame:
    if not payload:
        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])
    try:
        raw = lzma.decompress(payload)
    except Exception:
        # Not valid lzma: probably a JSON error payload returned as HTTP 200.
        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])
    base = dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc)
    rows = []
    for i in range(0, len(raw) - RECORD.size + 1, RECORD.size):
        sec, o, c, l, h, v = RECORD.unpack_from(raw, i)
        if v <= 0 or o <= 0 or h <= 0 or l <= 0 or c <= 0:
            continue
        ts = int((base + dt.timedelta(seconds=sec)).timestamp() * 1000)
        rows.append((ts, o / PRICE_SCALE, h / PRICE_SCALE, l / PRICE_SCALE, c / PRICE_SCALE, float(v)))
    return pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])


def fetch_day(day: dt.date, side: str) -> pd.DataFrame:
    payload = fetch_payload(day, side)
    return decode_payload(day, payload)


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
    agg["timestamp"] = ((agg["ts"] - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1ms")).astype("int64")
    agg = agg[["timestamp", "open", "high", "low", "close", "volume"]]
    for c in ("open", "high", "low", "close"):
        agg[c] = agg[c].round(3)
    agg["volume"] = agg["volume"].round(4)
    return agg


def download_period(start: dt.date, end: dt.date, out_tag: str, workers: int = 4):
    days = []
    d = start
    while d < end:
        if d.weekday() != 5:  # skip Saturdays
            days.append(d)
        d += dt.timedelta(days=1)
    log(f"[{out_tag}] fetching {len(days)} days x 2 sides ({workers} workers)...", flush=True)
    data = {"BID": [], "ASK": []}
    jobs = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for day in days:
            for side in ("BID", "ASK"):
                jobs[ex.submit(fetch_day, day, side)] = (day, side)
        done = 0
        for fut in as_completed(jobs):
            day, side = jobs[fut]
            try:
                data[side].append(fut.result())
            except Exception as e:
                log(f"ERROR {day} {side} {e}", flush=True)
                raise
            done += 1
            if done % 50 == 0 or done == len(jobs):
                log(f"[{out_tag}] {done}/{len(jobs)} files", flush=True)
    manifest = {"period": f"{start} to {end} UTC", "source": "Dukascopy 1m BID/ASK candles", "files": {}}
    for side in ("BID", "ASK"):
        combined = pd.concat(data[side], ignore_index=True).sort_values("timestamp").drop_duplicates("timestamp")
        for tf, rule in (("m5", "5min"), ("m15", "15min")):
            agg = resample(combined, rule)
            path = OUT / f"xauusd-{tf}-{side.lower()}-{start.isoformat()}-{end.isoformat()}.csv"
            agg.to_csv(path, index=False)
            manifest["files"][str(path)] = {
                "rows": int(len(agg)),
                "first_utc": str(pd.to_datetime(agg.timestamp.min(), unit="ms", utc=True)),
                "last_utc": str(pd.to_datetime(agg.timestamp.max(), unit="ms", utc=True)),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            log(f"[{out_tag}] wrote {path} rows={len(agg)}", flush=True)
    (OUT / f"history_{out_tag}_manifest.json").write_text(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    download_period(dt.date(2024, 1, 1), dt.date(2026, 1, 1), "2024-2025")
    download_period(dt.date(2026, 11, 1), dt.date(2026, 12, 30), "2026-11-12")
