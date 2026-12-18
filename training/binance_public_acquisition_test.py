"""Offline contracts for Binance public-data acquisition and kline normalization."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from decimal import Decimal

from binance_public_acquisition import (
    HttpTransport, acquire_archive, aggregate_klines, parse_checksum,
    plan_download, read_klines,
)


class FakeTransport:
    def __init__(self, files):
        self.files = files
        self.calls = []

    def fetch_bytes(self, url, max_bytes):
        self.calls.append(("get", url))
        data = self.files[url]
        if len(data) > max_bytes:
            raise ValueError("response size bound")
        return data

    def download_resumable(self, url, part_path, expected_sha, max_bytes):
        self.calls.append(("download", url))
        data = self.files[url]
        offset = part_path.stat().st_size if part_path.exists() else 0
        with part_path.open("ab") as handle:
            handle.write(data[offset:])
            handle.flush()
        actual = hashlib.sha256(part_path.read_bytes()).hexdigest()
        if actual != expected_sha:
            rejected = part_path.with_name(part_path.name + ".checksum-mismatch." + actual[:12])
            part_path.replace(rejected)
            raise ValueError("archive checksum mismatch")
        return actual


class FakeResponse:
    def __init__(self, status, headers, payload):
        self.status = status
        self.headers = headers
        self.payload = payload
        self.offset = 0

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def getcode(self):
        return self.status

    def read(self, size):
        block = self.payload[self.offset:self.offset + size]
        self.offset += len(block)
        return block


def archive_bytes(rows, header=False):
    stream = io.StringIO(newline="")
    import csv
    writer = csv.writer(stream, lineterminator="\n")
    if header:
        writer.writerow(["open_time", "open", "high", "low", "close", "volume",
                         "close_time", "quote_volume", "trade_count",
                         "taker_buy_base", "taker_buy_quote", "ignore"])
    writer.writerows(rows)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("BTCUSDT-1m-2024-01-01.csv", stream.getvalue())
    return output.getvalue()


def kline_rows(open_us, count, unit_factor, start_price="100"):
    rows = []
    interval_us = 60_000_000
    for i in range(count):
        raw = (open_us + i * interval_us) // unit_factor
        close_us = open_us + (i + 1) * interval_us - 1
        price = Decimal(start_price) + Decimal(i) / 10
        rows.append([
            str(raw), str(price), str(price + 1), str(price - 1), str(price + Decimal("0.2")),
            "2", str(close_us // unit_factor), "200", "5", "1", "100", "0",
        ])
    return rows


class BinanceAcquisitionTest(unittest.TestCase):
    def test_plan_and_timestamp_precision(self):
        old = plan_download("BINANCE_SPOT", "klines", "BTCUSDT", "1m", "daily", "2024-01-01")
        new = plan_download("BINANCE_SPOT", "klines", "BTCUSDT", "1m", "daily", "2025-01-01")
        futures = plan_download("BINANCE_USDM_FUTURES", "klines", "BTCUSDT", "1m", "daily", "2025-01-01")
        self.assertEqual(old["timestamp_unit"], "milliseconds")
        self.assertEqual(new["timestamp_unit"], "microseconds")
        self.assertEqual(futures["timestamp_unit"], "milliseconds")
        self.assertIn("/spot/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2024-01-01.zip", old["archive_url"])
        self.assertIn("/futures/um/daily/klines/BTCUSDT/1m/", futures["archive_url"])
        with self.assertRaises(ValueError):
            plan_download("BINANCE_USDM_FUTURES", "bookTicker", "BTCUSDT", "", "daily", "2024-01-01")
        with self.assertRaises(ValueError):
            plan_download("BINANCE_SPOT", "klines", "BTCUSDT", "7m", "daily", "2024-01-01")

    def test_checksum_parse(self):
        digest = "a" * 64
        self.assertEqual(parse_checksum(f"{digest}  file.zip\n".encode(), "file.zip"), digest)
        with self.assertRaises(ValueError):
            parse_checksum(f"{digest}  other.zip\n".encode(), "file.zip")
        with self.assertRaises(ValueError):
            parse_checksum(f"{digest}  file.zip\nextra".encode(), "file.zip")

    def test_acquire_resume_reuse_and_checksum(self):
        plan = plan_download("BINANCE_SPOT", "klines", "BTCUSDT", "1m", "daily", "2024-01-01")
        rows = kline_rows(1704067200000 * 1000, 5, 1000)
        payload = archive_bytes(rows)
        digest = hashlib.sha256(payload).hexdigest()
        transport = FakeTransport({
            plan["checksum_url"]: f"{digest}  {plan['filename']}\n".encode(),
            plan["archive_url"]: payload,
        })
        with tempfile.TemporaryDirectory() as directory:
            first = acquire_archive(directory, plan, transport=transport)
            self.assertTrue(first["checksum_verified"])
            self.assertFalse(first["reused"])
            path = Path(first["path"])
            part = path.with_name(path.name + ".part")
            part.write_bytes(payload[:10])
            if path.exists():
                path.unlink()
            receipt = path.with_name(path.name + ".receipt.json")
            if receipt.exists():
                receipt.unlink()
            second = acquire_archive(directory, plan, transport=transport)
            self.assertEqual(second["archive_sha256"], digest)
            self.assertTrue(path.is_file())
            before = len(transport.calls)
            third = acquire_archive(directory, plan, transport=transport)
            self.assertTrue(third["reused"])
            self.assertEqual(len(transport.calls), before)
        with tempfile.TemporaryDirectory() as directory:
            bad = FakeTransport({
                plan["checksum_url"]: f"{'b' * 64}  {plan['filename']}\n".encode(),
                plan["archive_url"]: payload,
            })
            with self.assertRaises(ValueError):
                acquire_archive(directory, plan, transport=bad)

    def test_refresh_replaces_superseded_archive_and_quarantines_corruption(self):
        plan = plan_download("BINANCE_SPOT", "klines", "BTCUSDT", "1m", "daily", "2024-01-01")
        first_rows = kline_rows(1704067200000 * 1000, 5, 1000, start_price="100")
        second_rows = kline_rows(1704067200000 * 1000, 5, 1000, start_price="101")
        first_payload, second_payload = archive_bytes(first_rows), archive_bytes(second_rows)
        first_digest = hashlib.sha256(first_payload).hexdigest()
        second_digest = hashlib.sha256(second_payload).hexdigest()
        transport = FakeTransport({
            plan["checksum_url"]: f"{first_digest}  {plan['filename']}\n".encode(),
            plan["archive_url"]: first_payload,
        })
        with tempfile.TemporaryDirectory() as directory:
            initial = acquire_archive(directory, plan, transport=transport)
            path = Path(initial["path"])
            self.assertEqual(initial["archive_sha256"], first_digest)

            transport.files = {
                plan["checksum_url"]: f"{second_digest}  {plan['filename']}\n".encode(),
                plan["archive_url"]: second_payload,
            }
            calls = len(transport.calls)
            stale = acquire_archive(directory, plan, transport=transport)
            self.assertTrue(stale["reused"])
            self.assertEqual(stale["archive_sha256"], first_digest)
            self.assertEqual(len(transport.calls), calls)

            replaced = acquire_archive(directory, plan, transport=transport, refresh=True)
            self.assertFalse(replaced["reused"])
            self.assertEqual(replaced["archive_sha256"], second_digest)
            self.assertEqual(replaced["superseded_sha256"], first_digest)
            self.assertEqual(path.read_bytes(), second_payload)
            superseded = path.parent / "superseded" / first_digest
            self.assertEqual((superseded / plan["filename"]).read_bytes(), first_payload)
            self.assertTrue((superseded / (plan["filename"] + ".receipt.json")).is_file())

            calls = len(transport.calls)
            current = acquire_archive(directory, plan, transport=transport, refresh=True)
            self.assertTrue(current["reused"])
            self.assertEqual(current["archive_sha256"], second_digest)
            self.assertEqual(len(transport.calls), calls + 1)

            corrupt = b"corrupt-local-archive"
            path.write_bytes(corrupt)
            corrupt_sha = hashlib.sha256(corrupt).hexdigest()
            recovered = acquire_archive(directory, plan, transport=transport, refresh=True)
            self.assertEqual(recovered["archive_sha256"], second_digest)
            self.assertEqual(recovered["quarantined_sha256"], corrupt_sha)
            self.assertFalse(recovered["reused"])
            self.assertEqual(path.read_bytes(), second_payload)
            quarantine = path.parent / "quarantine" / corrupt_sha
            self.assertEqual((quarantine / plan["filename"]).read_bytes(), corrupt)
            self.assertTrue((quarantine / (plan["filename"] + ".receipt.json")).is_file())

        with self.assertRaises(ValueError):
            acquire_archive(directory, plan, transport=transport, refresh=1)

    def test_http_transport_resume_restart_and_checksum_quarantine(self):
        payload = b"abcdefghij" * 100
        digest = hashlib.sha256(payload).hexdigest()
        url = "https://data.binance.vision/data/spot/daily/klines/BTCUSDT/1m/demo.zip"
        with tempfile.TemporaryDirectory() as directory:
            part = Path(directory) / "demo.zip.part"
            part.write_bytes(payload[:37])
            seen = []
            transport = HttpTransport(retries=0)

            def resumed(_url, headers=None):
                seen.append(dict(headers or {}))
                return FakeResponse(206, {"Content-Range": "bytes 37-"}, payload[37:])

            transport._open = resumed
            self.assertEqual(transport.download_resumable(url, part, digest, 100000), digest)
            self.assertEqual(part.read_bytes(), payload)
            self.assertEqual(seen[0].get("Range"), "bytes=37-")

            part.write_bytes(payload[:10])

            def restarted(_url, headers=None):
                seen.append(dict(headers or {}))
                return FakeResponse(200, {}, payload)

            transport._open = restarted
            self.assertEqual(transport.download_resumable(url, part, digest, 100000), digest)
            self.assertEqual(part.read_bytes(), payload)
            self.assertEqual(seen[-1].get("Range"), "bytes=10-")

            part.write_bytes(payload[:12])

            def wrong_range(_url, headers=None):
                return FakeResponse(206, {"Content-Range": "bytes 0-"}, payload[12:])

            transport._open = wrong_range
            with self.assertRaises(ValueError):
                transport.download_resumable(url, part, digest, 100000)

            part.write_bytes(b"")

            def wrong_checksum(_url, headers=None):
                return FakeResponse(200, {}, payload)

            transport._open = wrong_checksum
            with self.assertRaises(ValueError):
                transport.download_resumable(url, part, "0" * 64, 100000)
            self.assertFalse(part.exists())
            rejected = part.with_name(part.name + ".checksum-mismatch." + digest[:12])
            self.assertEqual(rejected.read_bytes(), payload)

    def write_archive(self, root, plan, rows, *, header=False):
        payload = archive_bytes(rows, header=header)
        payload = payload.replace(b"BTCUSDT-1m-2024-01-01.csv",
                                  (plan["symbol"] + "-" + plan["interval"] + "-" + plan["date"] + ".csv").encode())
        digest = hashlib.sha256(payload).hexdigest()
        path = Path(root) / plan["filename"]
        path.write_bytes(payload)
        receipt = {
            "schema": "TBBINANCEACQUIRE01", "provider": "binance_public_data",
            "market_type": plan["market_type"], "namespace": plan["namespace"],
            "dataset": plan["dataset"], "symbol": plan["symbol"],
            "interval": plan["interval"], "period": plan["period"], "date": plan["date"],
            "timestamp_unit": plan["timestamp_unit"], "archive_url": plan["archive_url"],
            "checksum_url": plan["checksum_url"], "official_filename": plan["filename"],
            "archive_sha256": digest, "expected_checksum_sha256": digest,
            "checksum_verified": True, "bytes": len(payload), "path": str(path),
            "retrieved_utc": "2026-12-18T00:00:00+00:00", "reused": False,
            "source_authenticated": False, "execution_qualified": False,
            "training_qualified": False, "economic_qualified": False,
            "production_qualified": False,
        }
        path.with_name(path.name + ".receipt.json").write_text(
            json.dumps(receipt, sort_keys=True, separators=(",", ":")), encoding="utf-8")
        return path, receipt

    def test_normalize_millisecond_and_microsecond_klines(self):
        for date, unit, factor in (("2024-01-01", "milliseconds", 1000),
                                   ("2025-01-01", "microseconds", 1)):
            plan = plan_download("BINANCE_SPOT", "klines", "BTCUSDT", "1m", "daily", date)
            open_ms = int(__import__("datetime").datetime.fromisoformat(date + "T00:00:00+00:00").timestamp() * 1000)
            rows = kline_rows(open_ms * 1000, 3, factor)
            with tempfile.TemporaryDirectory() as directory:
                path, receipt = self.write_archive(directory, plan, rows, header=(factor == 1))
                normalized, summary = read_klines(path, receipt)
                self.assertEqual(len(normalized), 3)
                self.assertEqual(summary["timestamp_unit"], unit)
                self.assertEqual(normalized[0]["price_kind"], "TRADE_OHLC_NOT_QUOTE")
                self.assertEqual(normalized[0]["open_time_us"], open_ms * 1000)
                expected_resolution = 1000 if unit == "milliseconds" else 1
                self.assertEqual(normalized[-1]["close_time_us"],
                                 open_ms * 1000 + 3 * 60_000_000 - expected_resolution)
                self.assertEqual(summary["missing_intervals"], 0)

    def test_normalization_rejects_bad_precision_and_records_gaps(self):
        plan = plan_download("BINANCE_SPOT", "klines", "BTCUSDT", "1m", "daily", "2025-01-01")
        open_ms = 1735689600000
        rows = kline_rows(open_ms * 1000, 3, 1)
        rows.pop(1)
        with tempfile.TemporaryDirectory() as directory:
            path, receipt = self.write_archive(directory, plan, rows)
            normalized, summary = read_klines(path, receipt)
            self.assertEqual(len(normalized), 2)
            self.assertEqual(summary["missing_intervals"], 1)
            self.assertEqual(summary["missing_periods"][0]["missing_intervals"], 1)
        bad = kline_rows(open_ms * 1000, 2, 1000)
        plan2025 = plan_download("BINANCE_SPOT", "klines", "BTCUSDT", "1m", "daily", "2025-01-01")
        with tempfile.TemporaryDirectory() as directory:
            path, receipt = self.write_archive(directory, plan2025, bad)
            with self.assertRaises(ValueError):
                read_klines(path, receipt)

    def test_m1_to_multitimeframe_complete_and_gap(self):
        plan = plan_download("BINANCE_SPOT", "klines", "BTCUSDT", "1m", "daily", "2024-01-01")
        rows = kline_rows(1704067200000 * 1000, 240, 1000)
        with tempfile.TemporaryDirectory() as directory:
            path, receipt = self.write_archive(directory, plan, rows)
            normalized, _ = read_klines(path, receipt)
        frames, incomplete = aggregate_klines(normalized, (5, 15, 30, 60, 240))
        self.assertEqual({k: len(v) for k, v in frames.items()},
                         {5: 48, 15: 16, 30: 8, 60: 4, 240: 1})
        first5 = frames[5][0]
        self.assertEqual(first5["open"], normalized[0]["open"])
        self.assertEqual(first5["close"], normalized[4]["close"])
        self.assertEqual(first5["trade_count"], 25)
        self.assertEqual(first5["volume"], "10")
        self.assertEqual(incomplete, {5: [], 15: [], 30: [], 60: [], 240: []})
        del normalized[3]
        _, hole = aggregate_klines(normalized, (5, 15))
        self.assertEqual(len(hole[5]), 1)
        self.assertGreaterEqual(len(hole[15]), 1)


if __name__ == "__main__":
    unittest.main()
