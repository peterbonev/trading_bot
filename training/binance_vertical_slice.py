#!/usr/bin/env python3
"""End-to-end real Binance archive -> normalized -> native MTF parity slice."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from decimal import Decimal

from binance_public_acquisition import aggregate_klines, canonical, read_klines

INTERVALS = {"5m": 5, "15m": 15, "30m": 30, "1h": 60, "4h": 240}
FRAMES = {1: 0, 5: 1, 15: 2, 30: 3, 60: 4, 240: 5}
COMPARE_FIELDS = (
    "open", "high", "low", "close", "volume", "quote_volume", "trade_count",
    "taker_buy_base", "taker_buy_quote",
)


def archive_path(root, market_type, symbol, interval, date):
    return (Path(root) / market_type.lower() / symbol / "klines" /
            interval / "daily" / f"{symbol}-{interval}-{date}.zip")


def load_archive(root, market_type, symbol, interval, date):
    path = archive_path(root, market_type, symbol, interval, date)
    receipt_path = Path(str(path) + ".receipt.json")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    rows, summary = read_klines(path, receipt, expected_interval=interval)
    return rows, summary, receipt


def compare_klines(expected, actual):
    mismatches = []
    if len(expected) != len(actual):
        return [{"kind": "count", "expected": len(expected), "actual": len(actual)}]
    for index, (want, got) in enumerate(zip(expected, actual)):
        if want["bucket_start_us"] != got["open_time_us"]:
            mismatches.append({"index": index, "field": "open_time_us"})
            continue
        for field in COMPARE_FIELDS:
            left = Decimal(str(want[field]))
            right = Decimal(str(got[field]))
            if left != right:
                mismatches.append({
                    "index": index, "field": field,
                    "expected": str(left), "actual": str(right),
                })
                if len(mismatches) >= 20:
                    return mismatches
    return mismatches


def native_parity(native_dump, rows, frames):
    lines = "\n".join(
        f"{row['bar_end_minute']} {row['open']} {row['high']} "
        f"{row['low']} {row['close']}"
        for row in rows
    ) + "\n"
    result = subprocess.run([str(native_dump)], input=lines, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=30, check=False)
    if result.returncode or result.stderr:
        raise RuntimeError(f"native frame dump failed: {result.returncode}: {result.stderr}")
    actual = {frame: [] for frame in FRAMES.values()}
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) != 8:
            raise ValueError("native frame row width")
        t, frame = int(parts[0]), int(parts[1])
        actual.setdefault(frame, []).append({
            "t": t,
            "o": float(parts[2]), "h": float(parts[3]),
            "l": float(parts[4]), "c": float(parts[5]),
            "count": int(parts[6]), "consecutive": int(parts[7]),
        })
    expected = {frame: [] for frame in FRAMES.values()}
    for row in rows:
        expected[0].append({
            "t": row["bar_end_minute"],
            "o": float(row["open"]), "h": float(row["high"]),
            "l": float(row["low"]), "c": float(row["close"]),
        })
    for step, frame in ((5, 1), (15, 2), (30, 3), (60, 4), (240, 5)):
        for item in frames[step]:
            expected[frame].append({
                "t": item["bucket_start_us"] // 60_000_000 + step,
                "o": float(item["open"]), "h": float(item["high"]),
                "l": float(item["low"]), "c": float(item["close"]),
            })
    checks = []
    max_diff = 0.0
    for frame, wanted in expected.items():
        got = actual.get(frame, [])
        mismatch = None
        if len(got) != len(wanted):
            mismatch = {"kind": "count", "expected": len(wanted), "actual": len(got)}
        else:
            for index, (want, have) in enumerate(zip(wanted, got)):
                if want["t"] != have["t"]:
                    mismatch = {"kind": "time", "index": index,
                                "expected": want["t"], "actual": have["t"]}
                    break
                for key in ("o", "h", "l", "c"):
                    diff = abs(want[key] - have[key])
                    max_diff = max(max_diff, diff)
                    if diff > 1e-10 * max(1.0, abs(want[key])):
                        mismatch = {"kind": key, "index": index,
                                    "expected": want[key], "actual": have[key]}
                        break
                if mismatch:
                    break
        last = got[-1] if got else None
        checks.append({
            "frame": frame,
            "matched": len(wanted) if mismatch is None else 0,
            "expected": len(wanted),
            "mismatch": mismatch,
            "last_count": last["count"] if last else 0,
            "last_consecutive": last["consecutive"] if last else 0,
        })
    return {
        "status": "PASS" if all(item["mismatch"] is None for item in checks) else "FAIL",
        "max_abs_ohlc_difference": max_diff,
        "frames": checks,
    }


def build(root, native_dump, *, market_type="BINANCE_SPOT", symbol="BTCUSDT",
          date="2024-01-01"):
    root = Path(root).resolve()
    native_dump = Path(native_dump).resolve()
    rows, summary, receipt = load_archive(root, market_type, symbol, "1m", date)
    day = dt.date.fromisoformat(date)
    start_us = int(dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc).timestamp()) * 1_000_000
    end_us = start_us + 1440 * 60_000_000
    source_complete = (
        summary["rows"] == 1440 and summary["missing_intervals"] == 0 and
        rows[0]["open_time_us"] == start_us and rows[-1]["close_time_us"] < end_us and
        rows[-1]["close_time_us"] >= end_us - 1000
    )
    frames, incomplete = aggregate_klines(rows, tuple(INTERVALS.values()))
    references = {}
    reference_pass = True
    receipts = {
        "1m": {k: receipt[k] for k in (
            "schema", "market_type", "dataset", "symbol", "interval", "period", "date",
            "timestamp_unit", "archive_url", "checksum_url", "official_filename",
            "archive_sha256", "bytes", "checksum_verified",
        )},
    }
    receipts["1m"]["archive_relpath"] = str(archive_path(root, market_type, symbol, "1m", date).relative_to(root))
    for name, step in INTERVALS.items():
        ref_rows, ref_summary, ref_receipt = load_archive(root, market_type, symbol, name, date)
        mismatches = compare_klines(frames[step], ref_rows)
        reference_pass &= not mismatches and not incomplete[step]
        references[name] = {
            "rows": len(ref_rows),
            "expected_rows": 1440 // step,
            "incomplete_buckets": len(incomplete[step]),
            "mismatch_count": len(mismatches),
            "mismatches": mismatches,
            "timestamp_unit": ref_summary["timestamp_unit"],
            "archive_sha256": ref_receipt["archive_sha256"],
            "status": "PASS" if not mismatches and not incomplete[step] else "FAIL",
        }
        receipts[name] = {k: ref_receipt[k] for k in (
            "schema", "market_type", "dataset", "symbol", "interval", "period", "date",
            "timestamp_unit", "archive_url", "checksum_url", "official_filename",
            "archive_sha256", "bytes", "checksum_verified",
        )}
        receipts[name]["archive_relpath"] = str(
            archive_path(root, market_type, symbol, name, date).relative_to(root))
    native = native_parity(native_dump, rows, frames)
    passed = source_complete and reference_pass and native["status"] == "PASS"
    report = {
        "schema": "TBBINANCEVERTICAL01",
        "status": "REAL_DATA_INGESTION_NATIVE_PARITY_PASS" if passed else "FAIL",
        "market_type": market_type,
        "instrument_class": "EXCHANGE_CRYPTO_RESEARCH_NOT_BROKER_CFD",
        "symbol": symbol,
        "date_utc": date,
        "price_kind": "TRADE_OHLC_NOT_QUOTE",
        "source": "official_binance_public_data",
        "archive_receipts": receipts,
        "source_1m": summary,
        "source_complete": source_complete,
        "provider_reference_parity": references,
        "native_multitimeframe_parity": native,
        "warmup_policy": {
            "ma200_requires_completed_bars": 200,
            "frames_ready_for_ma200": [
                item["frame"] for item in native["frames"]
                if item["last_consecutive"] >= 200
            ],
            "note": "No higher-frame warmup or gaps are fabricated.",
        },
        "authenticated_checksum": True,
        "source_authenticated": False,
        "training_qualified": False,
        "economic_qualified": False,
        "execution_qualified": False,
        "production_qualified": False,
    }
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--native-dump", type=Path, required=True)
    parser.add_argument("--market", default="BINANCE_SPOT")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--date", default="2024-01-01")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    report = build(args.root, args.native_dump, market_type=args.market,
                   symbol=args.symbol, date=args.date)
    encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=args.output.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, args.output)
    print(encoded, end="")
    return 0 if report["status"] == "REAL_DATA_INGESTION_NATIVE_PARITY_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
