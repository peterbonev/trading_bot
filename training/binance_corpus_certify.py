#!/usr/bin/env python3
"""Certify verified Binance public-data segments and their provenance.

This produces an immutable component manifest. Exchange-traded crypto OHLC
does not qualify neural training, broker execution, economic backtesting or
production use for the Forex/metals trading system.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile

from binance_multiday import combine_m1, interval_start_us
from binance_public_acquisition import canonical, file_sha, parse_checksum, read_klines

ALLOWED_STATUSES = {
    "REAL_DATA_INGESTION_NATIVE_PARITY_PASS",
    "REAL_MULTI_DAY_NATIVE_PARITY_PASS",
}
REFERENCE_INTERVALS = ("5m", "15m", "30m", "1h", "4h")
REQUIRED_RECEIPT_FIELDS = (
    "schema", "market_type", "dataset", "symbol", "interval", "period",
    "date", "timestamp_unit", "archive_url", "checksum_url",
    "official_filename", "archive_sha256", "bytes", "checksum_verified",
)


def need(ok, message):
    if not ok:
        raise ValueError(message)


def pin(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _is_relative_to(path, root):
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _evidence_dates(document):
    if "dates_utc" in document:
        dates = document["dates_utc"]
        need(isinstance(dates, list) and dates, "segment dates")
    elif "date_utc" in document:
        dates = [document["date_utc"]]
    else:
        raise ValueError("segment dates missing")
    parsed = []
    for value in dates:
        day = dt.date.fromisoformat(value)
        need(day.isoformat() == value, "canonical UTC date")
        parsed.append(day)
    need(parsed == sorted(parsed) and len(set(parsed)) == len(parsed),
         "dates must be strictly ordered")
    for previous, current in zip(parsed, parsed[1:]):
        need((current - previous).days == 1, "segment dates must be consecutive")
    return parsed


def _validate_evidence(document, path):
    need(isinstance(document, dict), "evidence object")
    need(document.get("status") in ALLOWED_STATUSES, "evidence status not qualified for ingestion")
    need(document.get("instrument_class") == "EXCHANGE_CRYPTO_RESEARCH_NOT_BROKER_CFD",
         "instrument class must remain exchange-crypto research")
    need(document.get("price_kind") == "TRADE_OHLC_NOT_QUOTE", "OHLC trade data required")
    for flag in ("training_qualified", "economic_qualified", "execution_qualified",
                 "production_qualified", "source_authenticated"):
        need(document.get(flag) is False, f"non-qualification flag {flag} must be false")
    need(document.get("market_type") in ("BINANCE_SPOT", "BINANCE_USDM_FUTURES",
                                         "BINANCE_COINM_FUTURES"), "market type")
    symbol = document.get("symbol")
    need(isinstance(symbol, str) and symbol, "symbol")
    reference = document.get("provider_reference_parity")
    need(isinstance(reference, dict), "provider reference parity")
    for interval in REFERENCE_INTERVALS:
        item = reference.get(interval)
        need(isinstance(item, dict) and item.get("status") == "PASS" and
             item.get("mismatch_count") == 0 and
             item.get("incomplete_buckets") == 0 and
             isinstance(item.get("expected_rows"), int) and item["expected_rows"] > 0 and
             (item.get("reference_rows", item.get("rows")) == item["expected_rows"]),
             f"provider parity {interval}")
    native = document.get("native_multitimeframe_parity")
    need(isinstance(native, dict) and native.get("status") == "PASS",
         "native multitimeframe parity")
    return _evidence_dates(document)


def _archive_relative_path(receipt):
    return (Path(receipt["market_type"].lower()) / receipt["symbol"] /
            receipt["dataset"] / (receipt["interval"] or "none") /
            receipt["period"] / receipt["official_filename"])


def _receipts(document):
    receipts = document.get("archive_receipts")
    if isinstance(receipts, dict):
        result = []
        for key, receipt in sorted(receipts.items()):
            need(isinstance(receipt, dict) and receipt.get("interval") == key,
                 "vertical receipt map key")
            result.append(receipt)
        return result
    need(isinstance(receipts, list) and receipts, "archive receipts")
    return receipts


def verify_raw_archives(root, document, evidence_path, evidence_label=None):
    root = Path(root).resolve()
    verified = []
    seen = set()
    for receipt in _receipts(document):
        need(isinstance(receipt, dict), "archive receipt object")
        for field in REQUIRED_RECEIPT_FIELDS:
            need(field in receipt, f"receipt field {field}")
        need(receipt["schema"] == "TBBINANCEACQUIRE01", "receipt schema")
        need(receipt["checksum_verified"] is True, "receipt checksum verification")
        need(receipt["market_type"] == document["market_type"] and
             receipt["symbol"] == document["symbol"], "receipt market/symbol")
        sha = receipt["archive_sha256"]
        need(isinstance(sha, str) and len(sha) == 64, "receipt checksum format")
        need(receipt["archive_url"].startswith("https://data.binance.vision/data/") and
             receipt["checksum_url"] == receipt["archive_url"] + ".CHECKSUM",
             "official public-data URLs")
        relative = _archive_relative_path(receipt)
        if "archive_relpath" in receipt:
            need(receipt["archive_relpath"] == str(relative).replace(os.sep, "/"),
                 "receipt archive relative path")
        need(relative not in seen, "duplicate archive receipt")
        seen.add(relative)
        path = (root / relative).resolve()
        need(_is_relative_to(path, root) and path.is_file() and not path.is_symlink(),
             f"archive path {relative}")
        need(path.stat().st_size == receipt["bytes"], f"archive size {relative}")
        actual = file_sha(path)
        need(actual == sha, f"archive hash {relative}")
        receipt_file = Path(str(path) + ".receipt.json")
        need(receipt_file.is_file() and not receipt_file.is_symlink(),
             f"sidecar receipt {relative}")
        disk_receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
        for field in REQUIRED_RECEIPT_FIELDS:
            need(disk_receipt.get(field) == receipt[field],
                 f"disk receipt field {field} for {relative}")
        need(disk_receipt.get("expected_checksum_sha256") == sha,
             f"disk receipt expected checksum {relative}")
        sidecar = Path(str(path) + ".CHECKSUM")
        sidecar_verified = None
        if sidecar.is_file():
            sidecar_verified = parse_checksum(sidecar.read_bytes(), receipt["official_filename"]) == sha
            need(sidecar_verified, f"checksum sidecar {relative}")
        verified.append({
            "root_relative_path": str(relative).replace(os.sep, "/"),
            "dataset": receipt["dataset"],
            "interval": receipt["interval"],
            "period": receipt["period"],
            "date": receipt["date"],
            "timestamp_unit": receipt["timestamp_unit"],
            "archive_sha256": sha,
            "bytes": receipt["bytes"],
            "receipt_sha256": file_sha(receipt_file),
            "checksum_sidecar_present": sidecar.is_file(),
            "checksum_sidecar_verified": sidecar_verified,
            "evidence_file": evidence_label or str(evidence_path),
            "evidence_sha256": file_sha(evidence_path),
        })
    return verified


def _find_receipt(verified, *, interval, period, date):
    matches = [item for item in verified
               if item["dataset"] == "klines" and item["interval"] == interval and
               item["period"] == period and item["date"] == date]
    need(len(matches) == 1, f"unique {interval}/{period}/{date} archive")
    return matches[0]


def _read_m1(root, record):
    path = Path(root) / record["root_relative_path"]
    receipt = json.loads(Path(str(path) + ".receipt.json").read_text(encoding="utf-8"))
    rows, summary = read_klines(path, receipt, expected_interval="1m")
    need(summary["rows"] == len(rows) and summary["duplicates_or_reorder"] == 0,
         "M1 normalization summary")
    return rows, summary


def _descriptive_volatility(rows):
    need(len(rows) >= 2, "M1 return sample")
    closes = [float(row["close"]) for row in rows]
    returns = [10_000.0 * math.log(closes[i] / closes[i - 1])
               for i in range(1, len(closes))]
    need(all(math.isfinite(value) for value in returns), "finite M1 returns")
    rms = math.sqrt(sum(value * value for value in returns) / len(returns))
    top = sorted((abs(value) for value in returns), reverse=True)[:5]
    rolling = []
    window = 60
    if len(returns) >= window:
        rolling = [math.sqrt(sum(value * value for value in returns[i:i + window]) / window)
                   for i in range(len(returns) - window + 1)]
    quantiles = None
    if rolling:
        ordered = sorted(rolling)
        q1 = ordered[len(ordered) // 3]
        q2 = ordered[(2 * len(ordered)) // 3]
        quantiles = {
            "low": sum(value < q1 for value in rolling),
            "medium": sum(q1 <= value < q2 for value in rolling),
            "high": sum(value >= q2 for value in rolling),
            "cut_low_rms_bps": q1,
            "cut_high_rms_bps": q2,
        }
    return {
        "basis": "1m_close_log_return_bps",
        "return_count": len(returns),
        "rms_bps": rms,
        "mean_bps": sum(returns) / len(returns),
        "max_abs_bps": max(abs(value) for value in returns),
        "top_5_abs_bps": top,
        "close_min": min(closes),
        "close_max": max(closes),
        "total_close_return_bps": 10_000.0 * math.log(closes[-1] / closes[0]),
        "rolling_window_minutes": window,
        "rolling_windows": len(rolling),
        "empirical_tertiles": quantiles,
        "descriptive_only": True,
        "regime_calibrated": False,
        "disaster_labels": "NOT_AVAILABLE",
    }


def certify_segment(root, evidence_path, document, evidence_label=None):
    root = Path(root).resolve()
    dates = _validate_evidence(document, evidence_path)
    verified = verify_raw_archives(root, document, evidence_path, evidence_label)
    expected_rows = 1440 * len(dates)
    daily_sources = []
    monthly_sources = []
    m1_records = []
    timestamp_units = set()
    last_daily_close = None
    for day in dates:
        record = _find_receipt(verified, interval="1m", period="daily", date=day.isoformat())
        rows, summary = _read_m1(root, record)
        need(summary["rows"] == 1440 and summary["missing_intervals"] == 0,
             f"daily M1 completeness {day}")
        need(summary["first_open_us"] == interval_start_us(day.isoformat()) and
             summary["last_close_us"] ==
             interval_start_us(day.isoformat()) + 1440 * 60_000_000 -
             summary["timestamp_resolution_us"], f"daily M1 UTC bounds {day}")
        last_daily_close = summary["last_close_us"]
        daily_sources.append((f"daily:{day}:1m", rows))
        m1_records.append(record)
        timestamp_units.add(summary["timestamp_unit"])

    if "monthly_overlap_sources" in document:
        months = document["monthly_overlap_sources"]
        need(isinstance(months, list) and all(isinstance(month, str) for month in months),
             "monthly overlap list")
        segment_start = interval_start_us(dates[0].isoformat())
        segment_end = interval_start_us(dates[-1].isoformat()) + 1440 * 60_000_000
        for month in months:
            record = _find_receipt(verified, interval="1m", period="monthly", date=month)
            rows, _ = _read_m1(root, record)
            filtered = [row for row in rows
                        if segment_start <= row["open_time_us"] < segment_end]
            need(filtered, f"monthly overlap rows for {month}")
            monthly_sources.append((f"monthly:{month}:1m", filtered))
            m1_records.append(record)
            timestamp_units.add(record["timestamp_unit"])

    combined, merge = combine_m1(daily_sources + monthly_sources)
    need(merge["rows"] == expected_rows and merge["missing_intervals"] == 0 and
         merge["conflicts"] == [], "combined M1 continuity")
    for i in range(1, len(combined)):
        need(combined[i]["open_time_us"] - combined[i - 1]["open_time_us"] == 60_000_000,
             "contiguous 60-second open timestamps")
    need(combined[0]["open_time_us"] == interval_start_us(dates[0].isoformat()) and
         combined[-1]["close_time_us"] == last_daily_close,
         "combined segment bounds")

    if "source_1m" in document:
        summary = document["source_1m"]
        need(document.get("source_complete") is True, "single-day source complete flag")
        need(summary.get("rows") == len(combined) and
             summary.get("missing_intervals") == 0 and
             summary.get("duplicates_or_reorder") == 0 and
             summary.get("first_open_us") == combined[0]["open_time_us"] and
             summary.get("last_close_us") == combined[-1]["close_time_us"],
             "single-day evidence summary mismatch")
    else:
        need(document.get("expected_m1") == expected_rows, "multi-day expected M1 count")
        summary = document.get("m1_merge")
        need(isinstance(summary, dict) and summary.get("rows") == len(combined) and
             summary.get("missing_intervals") == 0 and
             summary.get("conflicts") == [] and
             summary.get("duplicates_deduplicated") == merge["duplicates_deduplicated"] and
             document.get("missing_archives") == [], "multi-day merge summary mismatch")

    return {
        "evidence_file": evidence_label or str(evidence_path),
        "evidence_sha256": file_sha(evidence_path),
        "evidence_status": document["status"],
        "dates_utc": [day.isoformat() for day in dates],
        "m1_rows": len(combined),
        "expected_m1_rows": expected_rows,
        "first_open_time_us": combined[0]["open_time_us"],
        "last_close_time_us": combined[-1]["close_time_us"],
        "missing_m1_intervals": merge["missing_intervals"],
        "duplicate_m1_observations_deduplicated": merge["duplicates_deduplicated"],
        "overlap_conflicts": merge["conflicts"],
        "timestamp_units": sorted(timestamp_units),
        "calendar": "BINANCE_UTC_24_7",
        "provider_reference_parity": "PASS",
        "native_multitimeframe_parity": "PASS",
        "m1_archive_receipts": m1_records,
        "volatility_descriptive": _descriptive_volatility(combined),
    }, verified


def _native_recheck(root, document, native_dump):
    from binance_multiday import build as build_multiday
    from binance_vertical_slice import build as build_vertical
    if "dates_utc" in document:
        report = build_multiday(
            root, native_dump, market=document["market_type"],
            symbol=document["symbol"], dates=tuple(document["dates_utc"]),
            monthly=tuple(document.get("monthly_overlap_sources", [])))
    else:
        report = build_vertical(
            root, native_dump, market_type=document["market_type"],
            symbol=document["symbol"], date=document["date_utc"])
    need(report.get("status") == document["status"] and
         report.get("native_multitimeframe_parity", {}).get("status") == "PASS",
         "native multitimeframe recheck")
    return {
        "native_dump_sha256": file_sha(native_dump),
        "report_sha256": pin(report),
    }


def certify(root, evidence_paths, *, native_dump=None):
    root = Path(root).resolve()
    labels = [Path(path) for path in evidence_paths]
    paths = [path.resolve() for path in labels]
    need(paths, "at least one evidence document")
    need(len(set(paths)) == len(paths), "duplicate evidence document")
    if native_dump is not None:
        native_dump = Path(native_dump).resolve()
        need(native_dump.is_file(), "native frame dump executable")
    segments = []
    raw_rows = []
    market_type = symbol = None
    seen_dates = set()
    for label, path in zip(labels, paths):
        need(path.is_file() and not path.is_symlink(), "evidence file")
        raw = path.read_bytes()
        document = json.loads(raw)
        if market_type is None:
            market_type, symbol = document.get("market_type"), document.get("symbol")
        else:
            need(document.get("market_type") == market_type and
                 document.get("symbol") == symbol, "mixed market or symbol")
        segment, verified = certify_segment(root, path, document, str(label))
        dates = segment["dates_utc"]
        need(not (seen_dates & set(dates)), "overlapping evidence segment dates")
        seen_dates.update(dates)
        if native_dump is not None:
            segment["native_recheck"] = _native_recheck(root, document, native_dump)
        segments.append(segment)
        known = {item["root_relative_path"]: item for item in raw_rows}
        for item in verified:
            prior = known.get(item["root_relative_path"])
            if prior is not None:
                need(prior["archive_sha256"] == item["archive_sha256"],
                     "shared archive hash mismatch across segments")
            else:
                known[item["root_relative_path"]] = item
                raw_rows.append(item)
    segments.sort(key=lambda item: item["dates_utc"][0])

    contiguous = True
    for left, right in zip(segments, segments[1:]):
        left_end = dt.date.fromisoformat(left["dates_utc"][-1])
        right_start = dt.date.fromisoformat(right["dates_utc"][0])
        if (right_start - left_end).days != 1:
            contiguous = False

    dates = sorted(seen_dates)
    body = {
        "schema": "TBBINANCECORPUSCERT01",
        "provider": "binance_public_data",
        "market_type": market_type,
        "symbol": symbol,
        "instrument_class": "EXCHANGE_CRYPTO_RESEARCH_NOT_BROKER_CFD",
        "price_kind": "TRADE_OHLC_NOT_QUOTE",
        "quote_sides": ["trade_ohlc_no_bid_ask"],
        "provider_identity_version": 1,
        "normalization_abi": "TBBINNORM01",
        "calendar": {
            "id": "BINANCE_UTC_24_7",
            "scheduled_closures": [],
            "timezone": "UTC",
            "broker_trading_sessions": False,
        },
        "acquired_dates_utc": dates,
        "segments_chronologically_contiguous": contiguous,
        "segments": segments,
        "totals": {
            "segments": len(segments),
            "unique_dates": len(dates),
            "m1_rows": sum(segment["m1_rows"] for segment in segments),
            "verified_archives": len(raw_rows),
            "verified_raw_bytes": sum(item["bytes"] for item in raw_rows),
            "missing_m1_intervals": sum(segment["missing_m1_intervals"] for segment in segments),
            "overlap_conflicts": sum(len(segment["overlap_conflicts"]) for segment in segments),
            "duplicate_m1_observations_deduplicated": sum(
                segment["duplicate_m1_observations_deduplicated"] for segment in segments),
            "timestamp_units": sorted({item["timestamp_unit"] for item in raw_rows}),
        },
        "archive_receipts": raw_rows,
        "spread_distribution": {
            "available": False,
            "status": "NOT_AVAILABLE",
            "reason": "BINANCE_KLINE_HAS_NO_BID_ASK_QUOTES",
        },
        "cost_distribution": {
            "available": False,
            "status": "HOLD",
            "reason": "NO_BROKER_COMMISSION_SLIPPAGE_OR_SWAP_RECEIPTS",
        },
        "chronological_partitions": {
            "status": "HOLD",
            "purged_train_validation_calibration_test_created": False,
            "reason": "INSUFFICIENT_SPAN_AND_EXCHANGE_CRYPTO_DATA_NOT_BROKER_EXECUTION_CORPUS",
        },
        "intended_uses": {
            "ingestion_testing": "PASS",
            "mathematical_validation": "COMPONENT_PASS",
            "neural_training": "HOLD",
            "economic_backtesting": "HOLD",
            "broker_execution_qualification": "HOLD",
        },
        "intended_use_reasons": {
            "neural_training": [
                "EXCHANGE_CRYPTO_RESEARCH_NOT_BROKER_CFD",
                "INSUFFICIENT_CHRONOLOGICAL_SPAN",
                "NO_BROKER_COSTS_OR_BID_ASK_QUOTES",
            ],
            "economic_backtesting": [
                "NO_BID_ASK_SPREAD",
                "NO_BROKER_COMMISSION_OR_SLIPPAGE_EVIDENCE",
                "WRONG_MARKET_CLASS_FOR_PRODUCTION_STRATEGY",
            ],
            "broker_execution_qualification": [
                "BINANCE_SPOT_NOT_CTRADER_FOREX_CFD",
                "NO_BROKER_OR_ACCOUNT_IDENTITY",
            ],
        },
        "status": "CORPUS_COMPONENT_PASS_INGESTION_MATHEMATICAL_ONLY",
        "source_authenticated": False,
        "license_review": "HOLD",
        "training_qualified": False,
        "economic_qualified": False,
        "execution_qualified": False,
        "production_qualified": False,
    }
    body["corpus_sha256"] = pin(body)
    return body


def _write_immutable(output, encoded):
    output = Path(output)
    if output.exists():
        need(output.read_bytes() == encoded, "refusing to overwrite immutable corpus manifest")
        return False
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{output.name}.", dir=output.parent)
    try:
        os.fchmod(fd, 0o644)
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, output)
        directory = os.open(str(output.parent), os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--evidence", action="append", type=Path, required=True)
    parser.add_argument("--native-dump", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    manifest = certify(args.root, args.evidence, native_dump=args.native_dump)
    encoded = (json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    if args.output:
        _write_immutable(args.output, encoded)
    print(encoded.decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
