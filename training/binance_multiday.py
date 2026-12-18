#!/usr/bin/env python3
"""Multi-day Binance acquisition, overlap reconciliation and native MTF parity."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import tempfile
from urllib.error import HTTPError

from binance_public_acquisition import (
    acquire_archive, aggregate_klines, plan_download, read_klines,
)
from binance_vertical_slice import compare_klines, native_parity

INTERVALS = ("1m", "5m", "15m", "30m", "1h", "4h")
STEPS = {"5m": 5, "15m": 15, "30m": 30, "1h": 60, "4h": 240}
SIGNATURE_FIELDS = (
    "market_type", "symbol", "open_time_us", "close_time_us", "open", "high",
    "low", "close", "volume", "quote_volume", "trade_count", "taker_buy_base",
    "taker_buy_quote",
)


def archive_path(root, plan):
    return (Path(root) / plan["market_type"].lower() / plan["symbol"] /
            plan["dataset"] / (plan["interval"] or "none") / plan["period"] /
            plan["filename"])


def acquire_many(root, specs, *, transport=None):
    receipts, missing = [], []
    for spec in specs:
        plan = plan_download(spec["market"], spec["dataset"], spec["symbol"],
                             spec.get("interval", ""), spec["period"], spec["date"])
        try:
            receipt = acquire_archive(root, plan, transport=transport)
            receipts.append(receipt)
        except HTTPError as exc:
            if exc.code != 404:
                raise
            missing.append(dict(plan=plan, status="MISSING_404"))
    return receipts, missing


def signature(row):
    return tuple(str(row[field]) for field in SIGNATURE_FIELDS)


def combine_m1(sources):
    """Merge source normalizations with exact duplicate agreement only."""
    merged = {}
    provenance = {}
    duplicates = 0
    conflicts = []
    for label, rows in sources:
        for row in rows:
            key = row["open_time_us"]
            current = merged.get(key)
            if current is None:
                merged[key] = row
                provenance[key] = [label]
                continue
            if signature(current) != signature(row):
                conflicts.append({"open_time_us": key, "sources": provenance[key] + [label]})
                continue
            duplicates += 1
            provenance[key].append(label)
            if len(provenance[key]) > 2:
                provenance[key] = provenance[key][:2]
    ordered = [merged[key] for key in sorted(merged)]
    missing = []
    if ordered:
        expected = ordered[0]["open_time_us"]
        for row in ordered:
            while expected < row["open_time_us"]:
                missing.append(expected)
                expected += 60_000_000
            expected = row["open_time_us"] + 60_000_000
    return ordered, {
        "rows": len(ordered),
        "duplicates_deduplicated": duplicates,
        "conflicts": conflicts,
        "missing_intervals": len(missing),
        "missing_open_time_us": missing[:100],
        "first_open_us": ordered[0]["open_time_us"] if ordered else None,
        "last_close_us": ordered[-1]["close_time_us"] if ordered else None,
    }


def interval_start_us(date):
    d = dt.date.fromisoformat(date)
    return int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp()) * 1_000_000


def load_spec(root, *, market, symbol, interval, period, date):
    plan = plan_download(market, "klines", symbol, interval, period, date)
    path = archive_path(root, plan)
    receipt_path = Path(str(path) + ".receipt.json")
    if not path.is_file() or not receipt_path.is_file():
        return None, None
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    rows, summary = read_klines(path, receipt, expected_interval=interval)
    return rows, dict(receipt=receipt, summary=summary, path=path)


def build(root, native_dump, *, market="BINANCE_SPOT", symbol="BTCUSDT",
          dates=("2024-01-31", "2024-02-01"), monthly=("2024-01", "2024-02")):
    root = Path(root).resolve()
    native_dump = Path(native_dump).resolve()
    sources = []
    receipts = []
    missing = []
    references = {}
    expected_m1 = len(dates) * 1440
    for date in dates:
        for interval in INTERVALS:
            rows, info = load_spec(root, market=market, symbol=symbol,
                                   interval=interval, period="daily", date=date)
            if rows is None:
                missing.append(dict(interval=interval, period="daily", date=date))
                continue
            receipts.append({k: info["receipt"][k] for k in (
                "schema", "market_type", "dataset", "symbol", "interval", "period",
                "date", "timestamp_unit", "archive_url", "checksum_url",
                "official_filename", "archive_sha256", "bytes", "checksum_verified",
            )})
            if interval == "1m":
                sources.append((f"daily:{date}:1m", rows))
            else:
                references.setdefault(interval, []).extend(rows)
    for month in monthly:
        rows, info = load_spec(root, market=market, symbol=symbol,
                               interval="1m", period="monthly", date=month)
        if rows is None:
            missing.append(dict(interval="1m", period="monthly", date=month))
            continue
        start = min(interval_start_us(date) for date in dates)
        end = max(interval_start_us(date) for date in dates) + 1440 * 60_000_000
        rows = [row for row in rows if start <= row["open_time_us"] < end]
        sources.append((f"monthly:{month}:1m", rows))
        receipts.append({k: info["receipt"][k] for k in (
            "schema", "market_type", "dataset", "symbol", "interval", "period",
            "date", "timestamp_unit", "archive_url", "checksum_url",
            "official_filename", "archive_sha256", "bytes", "checksum_verified",
        )})
    combined, merge = combine_m1(sources)
    frames, incomplete = aggregate_klines(combined, tuple(STEPS.values()))
    reference_checks = {}
    for interval, step in STEPS.items():
        ref = sorted(references.get(interval, []), key=lambda row: row["open_time_us"])
        mismatches = compare_klines(frames[step], ref)
        reference_checks[interval] = {
            "expected_rows": len(frames[step]), "reference_rows": len(ref),
            "incomplete_buckets": len(incomplete[step]),
            "mismatch_count": len(mismatches), "mismatches": mismatches,
            "status": "PASS" if ref and not mismatches and not incomplete[step] else "FAIL",
        }
    native = native_parity(native_dump, combined, frames)
    contiguous = merge["rows"] == expected_m1 and merge["missing_intervals"] == 0
    passed = (
        not missing and not merge["conflicts"] and contiguous and
        all(item["status"] == "PASS" for item in reference_checks.values()) and
        native["status"] == "PASS"
    )
    return {
        "schema": "TBBINANCEMULTIDAY01",
        "status": "REAL_MULTI_DAY_NATIVE_PARITY_PASS" if passed else "FAIL",
        "market_type": market,
        "instrument_class": "EXCHANGE_CRYPTO_RESEARCH_NOT_BROKER_CFD",
        "symbol": symbol,
        "dates_utc": list(dates),
        "monthly_overlap_sources": list(monthly),
        "archive_receipts": receipts,
        "missing_archives": missing,
        "m1_merge": merge,
        "expected_m1": expected_m1,
        "provider_reference_parity": reference_checks,
        "native_multitimeframe_parity": native,
        "price_kind": "TRADE_OHLC_NOT_QUOTE",
        "source_authenticated": False,
        "training_qualified": False,
        "economic_qualified": False,
        "execution_qualified": False,
        "production_qualified": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--native-dump", type=Path)
    parser.add_argument("--market", default="BINANCE_SPOT")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--dates", default="2024-01-31,2024-02-01")
    parser.add_argument("--monthly", default="2024-01,2024-02")
    parser.add_argument("--acquire", action="store_true")
    parser.add_argument("--intervals", default="1m,5m,15m,30m,1h,4h")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    dates = [item for item in args.dates.split(",") if item]
    months = [item for item in args.monthly.split(",") if item]
    intervals = [item for item in args.intervals.split(",") if item]
    if args.acquire:
        specs = []
        for date in dates:
            for interval in intervals:
                specs.append(dict(market=args.market, dataset="klines", symbol=args.symbol,
                                  interval=interval, period="daily", date=date))
        for month in months:
            specs.append(dict(market=args.market, dataset="klines", symbol=args.symbol,
                              interval="1m", period="monthly", date=month))
        _, missing = acquire_many(args.root, specs)
        if missing:
            print(json.dumps({"missing": missing}, indent=2, sort_keys=True))
    if not args.native_dump:
        parser.error("--native-dump is required for parity")
    report = build(args.root, args.native_dump, market=args.market, symbol=args.symbol,
                   dates=tuple(dates), monthly=tuple(months))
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
    return 0 if report["status"] == "REAL_MULTI_DAY_NATIVE_PARITY_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

