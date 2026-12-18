#!/usr/bin/env python3
"""Acquire official Binance public-data archives with checksummed receipts.

This is an offline/research acquisition client. It never contacts trading APIs
or creates orders. Raw archives live outside Git under the caller's data root.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE = "https://data.binance.vision/data"
MAX_ARCHIVE_BYTES = 128 * 1024 * 1024
MAX_CHECKSUM_BYTES = 1024 * 1024
MAX_MEMBER_BYTES = 1024 * 1024 * 1024
UTC = dt.timezone.utc
MARKET_NAMESPACES = {
    "BINANCE_SPOT": "spot",
    "BINANCE_USDM_FUTURES": "futures/um",
    "BINANCE_COINM_FUTURES": "futures/cm",
}
DATASETS = {"klines", "aggTrades", "trades", "bookTicker"}
INTERVALS = {
    "1m": 1, "3m": 3, "5m": 5, "15m": 15, "30m": 30, "1h": 60,
    "2h": 120, "4h": 240, "6h": 360, "8h": 480, "12h": 720,
    "1d": 1440, "3d": 4320, "1w": 10080, "1mo": 0,
}
KLINE_HEADER = [
    "open_time", "open", "high", "low", "close", "volume", "close_time",
    "quote_volume", "trade_count", "taker_buy_base", "taker_buy_quote", "ignore",
]
SYMBOL_RE = re.compile(r"[A-Z0-9]{3,24}")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def pin(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def file_sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_date(period, value):
    need(period in ("daily", "monthly"), "period")
    if period == "daily":
        parsed = dt.date.fromisoformat(value)
        need(parsed.isoformat() == value, "daily date")
    else:
        need(re.fullmatch(r"\d{4}-\d{2}", value) is not None, "monthly date")
        year, month = map(int, value.split("-"))
        need(1 <= month <= 12, "month")
        parsed = dt.date(year, month, 1)
    return parsed


def timestamp_unit(market_type, date_value):
    need(market_type in MARKET_NAMESPACES, "market type")
    parsed = validate_date("daily", date_value) if len(date_value) == 10 else validate_date(
        "monthly", date_value)
    if market_type == "BINANCE_SPOT" and parsed >= dt.date(2025, 1, 1):
        return "microseconds"
    return "milliseconds"


def plan_download(market_type, dataset, symbol, interval, period, date):
    need(market_type in MARKET_NAMESPACES and dataset in DATASETS, "market/dataset")
    need(type(symbol) is str and SYMBOL_RE.fullmatch(symbol), "symbol")
    validate_date(period, date)
    if market_type != "BINANCE_SPOT" and dataset == "bookTicker":
        raise ValueError("bookTicker archive is not documented for this market type")
    if dataset == "klines":
        need(interval in INTERVALS and INTERVALS[interval] > 0, "supported kline interval")
        filename = f"{symbol}-{interval}-{date}.zip"
        middle = f"klines/{symbol}/{interval}"
    else:
        interval = ""
        filename = f"{symbol}-{dataset}-{date}.zip"
        middle = f"{dataset}/{symbol}"
    namespace = MARKET_NAMESPACES[market_type]
    archive_url = f"{BASE}/{namespace}/{period}/{middle}/{filename}"
    checksum_url = archive_url + ".CHECKSUM"
    return {
        "schema": "TBBINANCEDOWNLOADPLAN01",
        "market_type": market_type,
        "namespace": namespace,
        "dataset": dataset,
        "symbol": symbol,
        "interval": interval,
        "period": period,
        "date": date,
        "filename": filename,
        "archive_url": archive_url,
        "checksum_url": checksum_url,
        "timestamp_unit": timestamp_unit(market_type, date),
        "source": "data.binance.vision",
        "market_terms_required": True,
    }


def parse_checksum(raw, filename):
    need(type(raw) is bytes and 0 < len(raw) <= MAX_CHECKSUM_BYTES, "checksum size")
    text = raw.decode("ascii", "strict").strip()
    need("\n" not in text and "\r" not in text, "single checksum line")
    match = re.fullmatch(r"([0-9a-f]{64})  (.+)", text)
    need(match is not None and match.group(2) == filename, "checksum filename")
    return match.group(1)


class HttpTransport:
    """Bounded HTTPS transport. Only the official public-data host is allowed."""
    def __init__(self, timeout=60, retries=3):
        need(type(timeout) is int and 0 < timeout <= 120, "timeout")
        need(type(retries) is int and 0 <= retries <= 5, "retries")
        self.timeout = timeout
        self.retries = retries

    def _open(self, url, headers=None):
        parts = urlsplit(url)
        need(parts.scheme == "https" and parts.hostname == "data.binance.vision" and
             parts.path.startswith("/data/"), "official Binance public-data URL required")
        request = Request(url, headers={
            "User-Agent": "options-trader-binance-public/1",
            **(headers or {}),
        })
        class OfficialRedirect(HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                target = urlsplit(newurl)
                need(target.scheme == "https" and target.hostname == "data.binance.vision" and
                     target.path.startswith("/data/"), "unexpected public-data redirect")
                return super().redirect_request(req, fp, code, msg, headers, newurl)

        return build_opener(OfficialRedirect()).open(request, timeout=self.timeout)

    def fetch_bytes(self, url, max_bytes):
        last = None
        for attempt in range(self.retries + 1):
            try:
                with self._open(url) as response:
                    data = response.read(max_bytes + 1)
                    need(len(data) <= max_bytes, "response size bound")
                    return data
            except HTTPError as exc:
                last = exc
                if exc.code < 500 or attempt == self.retries:
                    raise
            except (URLError, TimeoutError, OSError) as exc:
                last = exc
                if attempt == self.retries:
                    raise
            time.sleep(min(2 ** attempt, 8))
        raise last

    def download_resumable(self, url, part_path, expected_sha256, max_bytes):
        part_path = Path(part_path)
        offset = part_path.stat().st_size if part_path.exists() else 0
        need(0 <= offset < max_bytes, "partial archive size")
        last = None
        for attempt in range(self.retries + 1):
            headers = {"Range": f"bytes={offset}-"} if offset else {}
            try:
                with self._open(url, headers) as response:
                    code = getattr(response, "status", response.getcode())
                    if offset and code == 206:
                        mode = "ab"
                        expected_start = f"bytes {offset}-"
                        content_range = response.headers.get("Content-Range", "")
                        need(content_range.startswith(expected_start), "range response mismatch")
                    elif code in (200, 206):
                        if code == 200 and offset:
                            part_path.unlink(missing_ok=True)
                            offset = 0
                        mode = "wb"
                    else:
                        raise ValueError(f"unexpected HTTP status {code}")
                    total = offset
                    with part_path.open(mode) as handle:
                        while True:
                            block = response.read(64 * 1024)
                            if not block:
                                break
                            total += len(block)
                            need(total <= max_bytes, "archive exceeds byte bound")
                            handle.write(block)
                        handle.flush()
                        os.fsync(handle.fileno())
                    actual = file_sha(part_path)
                    if actual != expected_sha256:
                        rejected = part_path.with_name(
                            part_path.name + ".checksum-mismatch." + actual[:12])
                        os.replace(part_path, rejected)
                        raise ValueError("archive checksum mismatch")
                    return actual
            except HTTPError as exc:
                last = exc
                if exc.code == 416 and part_path.exists() and file_sha(part_path) == expected_sha256:
                    return expected_sha256
                if exc.code < 500 or attempt == self.retries:
                    raise
            except (URLError, TimeoutError, OSError) as exc:
                last = exc
                if attempt == self.retries:
                    raise
            offset = part_path.stat().st_size if part_path.exists() else 0
            time.sleep(min(2 ** attempt, 8))
        raise last


def _atomic_write(path, data, mode=0o600):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        dirfd = os.open(str(path.parent), os.O_RDONLY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
    finally:
        Path(temporary).unlink(missing_ok=True)


def receipt_path(archive_path):
    return Path(str(archive_path) + ".receipt.json")


def verify_receipt(archive_path, plan):
    archive_path = Path(archive_path)
    receipt_file = receipt_path(archive_path)
    if not archive_path.is_file() or not receipt_file.is_file():
        return None
    try:
        receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("corrupt acquisition receipt")
    expected_fields = {
        "schema": "TBBINANCEACQUIRE01",
        "market_type": plan["market_type"], "dataset": plan["dataset"],
        "symbol": plan["symbol"], "interval": plan["interval"],
        "period": plan["period"], "date": plan["date"],
        "archive_url": plan["archive_url"], "checksum_url": plan["checksum_url"],
        "official_filename": plan["filename"],
    }
    need(all(receipt.get(k) == v for k, v in expected_fields.items()), "receipt plan mismatch")
    actual = file_sha(archive_path)
    need(actual == receipt.get("archive_sha256"), "existing archive corrupted")
    need(archive_path.stat().st_size == receipt.get("bytes"), "existing archive size")
    return receipt


def _fsync_directory(path):
    directory = os.open(str(path), os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def _preserve_copy(source, target_dir, name, expected_sha256):
    source = Path(source)
    target_dir = Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / name
    actual = file_sha(source)
    need(actual == expected_sha256, "preservation source hash mismatch")
    if target.exists():
        need(file_sha(target) == expected_sha256, "preserved artifact mismatch")
        return target
    fd, temporary = tempfile.mkstemp(prefix=f".{target.name}.", dir=target_dir)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as output, source.open("rb") as input_file:
            while True:
                block = input_file.read(1024 * 1024)
                if not block:
                    break
                output.write(block)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, target)
        _fsync_directory(target_dir)
    finally:
        Path(temporary).unlink(missing_ok=True)
    need(file_sha(target) == expected_sha256, "preserved artifact changed")
    return target


def acquire_archive(root, plan, *, transport=None, refresh=False):
    need(plan.get("schema") == "TBBINANCEDOWNLOADPLAN01", "download plan")
    need(type(refresh) is bool, "refresh flag")
    transport = transport or HttpTransport()
    root = Path(root).resolve()
    archive_dir = (root / plan["market_type"].lower() / plan["symbol"] /
                   plan["dataset"] / (plan["interval"] or "none") / plan["period"])
    archive_dir.mkdir(parents=True, exist_ok=True)
    archive_path = archive_dir / plan["filename"]
    lock_path = archive_dir / f".{plan['filename']}.lock"
    with lock_path.open("a+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        existing = None
        receipt_needs_rebuild = False
        try:
            existing = verify_receipt(archive_path, plan)
        except ValueError:
            if not refresh:
                raise
            receipt_needs_rebuild = True
        if existing is not None and not refresh:
            return dict(existing, reused=True)
        checksum_raw = transport.fetch_bytes(plan["checksum_url"], MAX_CHECKSUM_BYTES)
        expected = parse_checksum(checksum_raw, plan["filename"])
        if existing is not None and existing.get("archive_sha256") == expected:
            return dict(existing, reused=True)

        superseded_sha = None
        quarantined_sha = None
        reused = False
        if archive_path.exists():
            actual = file_sha(archive_path)
            if actual == expected:
                reused = True
                if receipt_needs_rebuild and receipt_path(archive_path).exists():
                    receipt_path(archive_path).unlink()
            else:
                if existing is not None:
                    old_sha = existing.get("archive_sha256")
                    need(type(old_sha) is str and re.fullmatch(r"[0-9a-f]{64}", old_sha) is not None,
                         "existing receipt hash")
                    superseded_dir = archive_dir / "superseded" / old_sha
                    _preserve_copy(archive_path, superseded_dir, plan["filename"], old_sha)
                    old_receipt = receipt_path(archive_path)
                    if old_receipt.exists():
                        _preserve_copy(old_receipt, superseded_dir, old_receipt.name,
                                       file_sha(old_receipt))
                    superseded_sha = old_sha
                else:
                    need(refresh, "existing archive checksum mismatch")
                    quarantined_sha = actual
                    _preserve_copy(archive_path, archive_dir / "quarantine" / actual,
                                   plan["filename"], actual)
                    old_receipt = receipt_path(archive_path)
                    if old_receipt.exists():
                        _preserve_copy(old_receipt, archive_dir / "quarantine" / actual,
                                       old_receipt.name, file_sha(old_receipt))
                part = archive_dir / (plan["filename"] + ".part")
                actual = transport.download_resumable(
                    plan["archive_url"], part, expected, MAX_ARCHIVE_BYTES)
                os.replace(part, archive_path)
                _fsync_directory(archive_dir)
        else:
            part = archive_dir / (plan["filename"] + ".part")
            actual = transport.download_resumable(
                plan["archive_url"], part, expected, MAX_ARCHIVE_BYTES)
            os.replace(part, archive_path)
            _fsync_directory(archive_dir)
        need(actual == expected, "archive checksum mismatch")
        receipt = {
            "schema": "TBBINANCEACQUIRE01",
            "provider": "binance_public_data",
            "market_type": plan["market_type"],
            "namespace": plan["namespace"],
            "dataset": plan["dataset"],
            "symbol": plan["symbol"],
            "interval": plan["interval"],
            "period": plan["period"],
            "date": plan["date"],
            "timestamp_unit": plan["timestamp_unit"],
            "archive_url": plan["archive_url"],
            "checksum_url": plan["checksum_url"],
            "official_filename": plan["filename"],
            "archive_sha256": actual,
            "expected_checksum_sha256": expected,
            "checksum_verified": True,
            "bytes": archive_path.stat().st_size,
            "path": str(archive_path),
            "retrieved_utc": dt.datetime.now(UTC).isoformat(),
            "reused": reused,
            "refresh": refresh,
            "superseded_sha256": superseded_sha,
            "quarantined_sha256": quarantined_sha,
            "source_authenticated": False,
            "execution_qualified": False,
            "training_qualified": False,
            "economic_qualified": False,
            "production_qualified": False,
        }
        _atomic_write(receipt_path(archive_path), canonical(receipt) + b"\n")
        return dict(receipt, reused=reused)


def parse_decimal(text, *, positive=True):
    need(type(text) is str and text and len(text) <= 64, "decimal field")
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("invalid decimal") from exc
    need(value.is_finite() and (value > 0 if positive else value >= 0), "decimal bounds")
    return value


def read_klines(archive_path, receipt, *, expected_interval=None):
    archive_path = Path(archive_path)
    receipt_file = receipt_path(archive_path)
    receipt_sha256 = file_sha(receipt_file)
    recorded = json.loads(receipt_file.read_text(encoding="utf-8"))
    need(recorded.get("schema") == "TBBINANCEACQUIRE01" and
         recorded.get("archive_sha256") == file_sha(archive_path), "receipt/archive hash")
    need(recorded.get("dataset") == "klines", "kline archive required")
    interval = recorded["interval"]
    if expected_interval is not None:
        need(interval == expected_interval, "interval mismatch")
    minutes = INTERVALS.get(interval)
    need(isinstance(minutes, int) and minutes > 0, "fixed-minute kline interval required")
    unit = recorded["timestamp_unit"]
    factor = 1000 if unit == "milliseconds" else 1
    need(unit in ("milliseconds", "microseconds"), "timestamp unit")
    interval_us = minutes * 60_000_000
    rows = []
    missing = []
    missing_periods = []
    duplicates = 0
    previous_open = None
    previous_close = None
    gap_before = False
    header_present = False
    with archive_path.open("rb") as raw:
        with __import__("zipfile").ZipFile(raw) as archive:
            members = [m for m in archive.infolist() if not m.is_dir()]
            expected_member = archive_path.stem + ".csv"
            need(len(members) == 1 and members[0].filename == expected_member and
                 0 < members[0].file_size <= MAX_MEMBER_BYTES, "archive member")
            with archive.open(members[0]) as member:
                text = io.TextIOWrapper(member, encoding="utf-8", newline="")
                reader = csv.reader(text)
                for line_no, row in enumerate(reader, 1):
                    if line_no == 1 and row == KLINE_HEADER:
                        header_present = True
                        continue
                    if line_no == 1 and row and row[0] == "open_time":
                        raise ValueError("unexpected kline header")
                    need(len(row) == 12, "kline width")
                    need(row[11] == "0", "kline ignore field")
                    open_raw, close_raw = int(row[0]), int(row[6])
                    expected_digits = 16 if unit == "microseconds" else 13
                    need(len(row[0]) == len(row[6]) == expected_digits, "timestamp precision")
                    open_us, close_us = open_raw * factor, close_raw * factor
                    need(open_us > 0 and open_us % interval_us == 0, "UTC alignment")
                    need(close_raw == open_raw + interval_us // factor - 1, "close time")
                    if previous_open is not None:
                        need(open_us > previous_open, "duplicate/reordered kline")
                        if open_us != previous_open + interval_us:
                            gap = (open_us - previous_open) // interval_us - 1
                            missing.extend(range(1, gap + 1))
                            missing_periods.append({
                                "after_open_time_us": previous_open,
                                "before_open_time_us": open_us,
                                "missing_intervals": gap,
                            })
                            gap_before = True
                    open_p, high_p, low_p, close_p = [
                        parse_decimal(row[i]) for i in (1, 2, 3, 4)
                    ]
                    volume = parse_decimal(row[5], positive=False)
                    quote_volume = parse_decimal(row[7], positive=False)
                    trades = int(row[8])
                    taker_base = parse_decimal(row[9], positive=False)
                    taker_quote = parse_decimal(row[10], positive=False)
                    need(trades >= 0 and low_p <= min(open_p, close_p) <= max(open_p, close_p) <= high_p,
                         "OHLC order")
                    record = {
                        "sequence": len(rows) + 1,
                        "provider": "binance_public_data",
                        "provider_identity_version": 1,
                        "market_type": recorded["market_type"],
                        "market_class": recorded["market_type"],
                        "dataset": "klines",
                        "symbol": recorded["symbol"],
                        "interval": interval,
                        "open_time_us": open_us,
                        "close_time_us": close_us,
                        "open": row[1], "high": row[2], "low": row[3], "close": row[4],
                        "volume": row[5], "quote_volume": row[7],
                        "trade_count": trades, "taker_buy_base": row[9],
                        "taker_buy_quote": row[10],
                        "bar_end_minute": open_us // 60_000_000 + minutes,
                        "timestamp_resolution_us": factor,
                        "calendar_id": "BINANCE_UTC_24_7",
                        "data_quality_flags": 1 if gap_before else 0,
                        "price_kind": "TRADE_OHLC_NOT_QUOTE",
                        "normalization_abi": "TBBINNORM01",
                        "archive_sha256": recorded["archive_sha256"],
                        "raw_archive_receipt_sha256": receipt_sha256,
                    }
                    rows.append(record)
                    previous_open, previous_close = open_us, close_us
                    gap_before = False
    need(rows, "empty kline archive")
    return rows, {
        "rows": len(rows), "interval_minutes": minutes, "timestamp_unit": unit,
        "timestamp_resolution_us": factor,
        "header_present": header_present, "missing_intervals": len(missing),
        "missing_periods": missing_periods,
        "first_open_us": rows[0]["open_time_us"], "last_close_us": rows[-1]["close_time_us"],
        "duplicates_or_reorder": duplicates,
        "price_kind": "TRADE_OHLC_NOT_QUOTE",
    }


def aggregate_klines(rows, steps):
    """Aggregate complete M1 bars into UTC-aligned frames; never fill gaps."""
    need(rows and all(r["interval"] == "1m" for r in rows), "M1 source required")
    need(len({r["market_type"] for r in rows}) == 1 and len({r["symbol"] for r in rows}) == 1,
         "mixed market or symbol")
    minute_us = 60_000_000
    result = {}
    incomplete = {}
    for step in steps:
        need(type(step) is int and step > 1, "frame step")
        step_us = step * minute_us
        buckets = {}
        for row in rows:
            if row["open_time_us"] % minute_us:
                raise ValueError("non-minute M1 timestamp")
            start = row["open_time_us"] // step_us * step_us
            buckets.setdefault(start, []).append(row)
        output = []
        missing = []
        for start in sorted(buckets):
            group = buckets[start]
            expected = [start + i * minute_us for i in range(step)]
            if [item["open_time_us"] for item in group] != expected:
                missing.append(start)
                continue
            volumes = sum((Decimal(item["volume"]) for item in group), Decimal(0))
            quote_volumes = sum((Decimal(item["quote_volume"]) for item in group), Decimal(0))
            taker_base = sum((Decimal(item["taker_buy_base"]) for item in group), Decimal(0))
            taker_quote = sum((Decimal(item["taker_buy_quote"]) for item in group), Decimal(0))
            output.append({
                "provider": "binance_public_data",
                "market_type": group[0]["market_type"],
                "symbol": group[0]["symbol"],
                "calendar_id": group[0]["calendar_id"],
                "price_kind": "TRADE_OHLC_NOT_QUOTE",
                "normalization_abi": group[0]["normalization_abi"],
                "bucket_start_us": start,
                "close_time_us": start + step_us - group[0].get("timestamp_resolution_us", 1),
                "open": group[0]["open"],
                "high": str(max(Decimal(item["high"]) for item in group)),
                "low": str(min(Decimal(item["low"]) for item in group)),
                "close": group[-1]["close"],
                "volume": format(volumes, "f"),
                "quote_volume": format(quote_volumes, "f"),
                "trade_count": sum(item["trade_count"] for item in group),
                "taker_buy_base": format(taker_base, "f"),
                "taker_buy_quote": format(taker_quote, "f"),
                "complete": True,
            })
        result[step] = output
        incomplete[step] = missing
    return result, incomplete


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "acquire"):
        p = sub.add_parser(name)
        p.add_argument("--market", required=True, choices=sorted(MARKET_NAMESPACES))
        p.add_argument("--dataset", required=True, choices=sorted(DATASETS))
        p.add_argument("--symbol", required=True)
        p.add_argument("--interval", default="1m")
        p.add_argument("--period", required=True, choices=("daily", "monthly"))
        p.add_argument("--date", required=True)
        if name == "acquire":
            p.add_argument("--root", required=True, type=Path)
            p.add_argument("--timeout", type=int, default=60)
            p.add_argument("--retries", type=int, default=3)
    args = parser.parse_args(argv)
    plan = plan_download(args.market, args.dataset, args.symbol,
                         args.interval, args.period, args.date)
    if args.command == "plan":
        print(json.dumps(plan, indent=2, sort_keys=True))
        return 0
    receipt = acquire_archive(args.root, plan,
                              transport=HttpTransport(args.timeout, args.retries))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
