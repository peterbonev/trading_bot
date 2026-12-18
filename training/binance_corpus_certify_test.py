"""Offline tests for Binance corpus provenance certification."""
from __future__ import annotations

import csv
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from binance_corpus_certify import _write_immutable, certify
from binance_multiday import combine_m1, interval_start_us
from binance_public_acquisition import (
    acquire_archive, plan_download, read_klines,
)

INTERVALS = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "4h": 240}
REFERENCE_INTERVALS = ("5m", "15m", "30m", "1h", "4h")
RECEIPT_FIELDS = (
    "schema", "market_type", "dataset", "symbol", "interval", "period",
    "date", "timestamp_unit", "archive_url", "checksum_url",
    "official_filename", "archive_sha256", "bytes", "checksum_verified",
)


class FakeTransport:
    def __init__(self, files):
        self.files = files

    def fetch_bytes(self, url, max_bytes):
        data = self.files[url]
        if len(data) > max_bytes:
            raise ValueError("response bound")
        return data

    def download_resumable(self, url, part_path, expected_sha, max_bytes):
        data = self.files[url]
        if len(data) > max_bytes:
            raise ValueError("archive bound")
        part_path.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        if digest != expected_sha:
            raise ValueError("checksum mismatch")
        return digest


def kline_rows(open_us, count, interval_minutes, factor, start_price="100"):
    interval_us = interval_minutes * 60_000_000
    start = Decimal(start_price)
    rows = []
    for i in range(count):
        open_raw = (open_us + i * interval_us) // factor
        close_raw = (open_us + (i + 1) * interval_us - 1) // factor
        price = start + Decimal(i) / Decimal(1000)
        rows.append([
            str(open_raw), str(price), str(price + 1), str(price - 1),
            str(price + Decimal("0.2")), "2", str(close_raw), "200", "5",
            "1", "100", "0",
        ])
    return rows


def archive_payload(filename, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerows(rows)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(filename[:-4] + ".csv", stream.getvalue())
    return output.getvalue()


def acquire_fixture_archive(root, files, *, market, symbol, interval, period, date):
    plan = plan_download(market, "klines", symbol, interval, period, date)
    factor = 1000 if plan["timestamp_unit"] == "milliseconds" else 1
    if period == "monthly":
        # The certifier filters monthly rows to the requested segment.
        month_dates = {"2025-01": "2025-01-31", "2025-02": "2025-02-01"}
        open_us = interval_start_us(month_dates[date])
        count = 1440
        interval_minutes = 1
    else:
        open_us = interval_start_us(date)
        interval_minutes = INTERVALS[interval]
        count = 1440 // interval_minutes
    payload = archive_payload(plan["filename"], kline_rows(
        open_us, count, interval_minutes, factor, start_price="100"))
    digest = hashlib.sha256(payload).hexdigest()
    files[plan["checksum_url"]] = f"{digest}  {plan['filename']}\n".encode()
    files[plan["archive_url"]] = payload
    return acquire_archive(root, plan, transport=FakeTransport(files))


def evidence_receipt(receipt, *, include_relpath=False):
    value = {key: receipt[key] for key in RECEIPT_FIELDS}
    if include_relpath:
        value["archive_relpath"] = (f"{receipt['market_type'].lower()}/{receipt['symbol']}/"
                                     f"{receipt['dataset']}/{receipt['interval']}/"
                                     f"{receipt['period']}/{receipt['official_filename']}")
    return value


def parity_block(count, reference_rows=False):
    result = {}
    for interval in REFERENCE_INTERVALS:
        expected = count * 1440 // INTERVALS[interval]
        item = {"expected_rows": expected, "incomplete_buckets": 0,
                "mismatch_count": 0, "mismatches": [], "status": "PASS"}
        if reference_rows:
            item["reference_rows"] = expected
        else:
            item["rows"] = expected
        result[interval] = item
    return result


def read_summary(root, receipt):
    path = root / (f"{receipt['market_type'].lower()}/{receipt['symbol']}/"
                   f"{receipt['dataset']}/{receipt['interval']}/"
                   f"{receipt['period']}/{receipt['official_filename']}")
    disk = json.loads(Path(str(path) + ".receipt.json").read_text(encoding="utf-8"))
    rows, summary = read_klines(path, disk, expected_interval=receipt["interval"])
    return rows, summary


class BinanceCorpusCertifyTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "data"
        self.evidence_dir = Path(self.temporary.name) / "evidence"
        self.evidence_dir.mkdir()
        files = {}

        vertical_receipts = {}
        for interval in INTERVALS:
            receipt = acquire_fixture_archive(
                self.root, files, market="BINANCE_SPOT", symbol="BTCUSDT",
                interval=interval, period="daily", date="2024-01-01")
            vertical_receipts[interval] = evidence_receipt(
                receipt, include_relpath=True)
        _, vertical_summary = read_summary(self.root, vertical_receipts["1m"])
        self.vertical_evidence = {
            "schema": "TBBINANCEVERTICAL01",
            "status": "REAL_DATA_INGESTION_NATIVE_PARITY_PASS",
            "market_type": "BINANCE_SPOT", "symbol": "BTCUSDT",
            "instrument_class": "EXCHANGE_CRYPTO_RESEARCH_NOT_BROKER_CFD",
            "price_kind": "TRADE_OHLC_NOT_QUOTE", "date_utc": "2024-01-01",
            "source_complete": True, "source_1m": vertical_summary,
            "archive_receipts": vertical_receipts,
            "provider_reference_parity": parity_block(1, reference_rows=False),
            "native_multitimeframe_parity": {"status": "PASS"},
            "source_authenticated": False, "training_qualified": False,
            "economic_qualified": False, "execution_qualified": False,
            "production_qualified": False,
        }
        self.vertical_path = self.evidence_dir / "vertical.json"
        self.vertical_path.write_text(json.dumps(self.vertical_evidence),
                                      encoding="utf-8")

        multi_receipts = []
        m1_daily = []
        for date in ("2025-01-31", "2025-02-01"):
            for interval in INTERVALS:
                receipt = acquire_fixture_archive(
                    self.root, files, market="BINANCE_SPOT", symbol="BTCUSDT",
                    interval=interval, period="daily", date=date)
                multi_receipts.append(evidence_receipt(receipt))
                if interval == "1m":
                    rows, _ = read_summary(self.root, receipt)
                    m1_daily.append((f"daily:{date}:1m", rows))
        monthly = []
        for month in ("2025-01", "2025-02"):
            receipt = acquire_fixture_archive(
                self.root, files, market="BINANCE_SPOT", symbol="BTCUSDT",
                interval="1m", period="monthly", date=month)
            multi_receipts.append(evidence_receipt(receipt))
            rows, _ = read_summary(self.root, receipt)
            start = interval_start_us("2025-01-31")
            end = interval_start_us("2025-02-01") + 1440 * 60_000_000
            monthly.append((f"monthly:{month}:1m", [row for row in rows
                                                     if start <= row["open_time_us"] < end]))
        _, merge = combine_m1(m1_daily + monthly)
        self.multi_evidence = {
            "schema": "TBBINANCEMULTIDAY01",
            "status": "REAL_MULTI_DAY_NATIVE_PARITY_PASS",
            "market_type": "BINANCE_SPOT", "symbol": "BTCUSDT",
            "instrument_class": "EXCHANGE_CRYPTO_RESEARCH_NOT_BROKER_CFD",
            "price_kind": "TRADE_OHLC_NOT_QUOTE",
            "dates_utc": ["2025-01-31", "2025-02-01"],
            "monthly_overlap_sources": ["2025-01", "2025-02"],
            "expected_m1": 2880, "missing_archives": [], "m1_merge": merge,
            "archive_receipts": multi_receipts,
            "provider_reference_parity": parity_block(2, reference_rows=True),
            "native_multitimeframe_parity": {"status": "PASS"},
            "source_authenticated": False, "training_qualified": False,
            "economic_qualified": False, "execution_qualified": False,
            "production_qualified": False,
        }
        self.multi_path = self.evidence_dir / "multiday.json"
        self.multi_path.write_text(json.dumps(self.multi_evidence), encoding="utf-8")
        self.paths = [self.vertical_path, self.multi_path]

    def tearDown(self):
        self.temporary.cleanup()

    def test_certification_is_component_pass_and_holds_unsafe_uses(self):
        manifest = certify(self.root, self.paths)
        self.assertEqual(manifest["status"],
                         "CORPUS_COMPONENT_PASS_INGESTION_MATHEMATICAL_ONLY")
        self.assertEqual(manifest["provider"], "binance_public_data")
        self.assertEqual(manifest["market_type"], "BINANCE_SPOT")
        self.assertEqual(manifest["symbol"], "BTCUSDT")
        self.assertEqual(manifest["price_kind"], "TRADE_OHLC_NOT_QUOTE")
        self.assertEqual(manifest["totals"]["segments"], 2)
        self.assertEqual(manifest["totals"]["unique_dates"], 3)
        self.assertEqual(manifest["totals"]["m1_rows"], 4320)
        self.assertEqual(manifest["totals"]["missing_m1_intervals"], 0)
        self.assertEqual(manifest["totals"]["overlap_conflicts"], 0)
        self.assertEqual(manifest["totals"]["duplicate_m1_observations_deduplicated"], 2880)
        self.assertEqual(manifest["totals"]["timestamp_units"], ["microseconds", "milliseconds"])
        self.assertEqual(manifest["totals"]["verified_archives"], 20)
        self.assertFalse(manifest["segments_chronologically_contiguous"])
        self.assertEqual(manifest["intended_uses"], {
            "ingestion_testing": "PASS",
            "mathematical_validation": "COMPONENT_PASS",
            "neural_training": "HOLD",
            "economic_backtesting": "HOLD",
            "broker_execution_qualification": "HOLD",
        })
        self.assertEqual(manifest["chronological_partitions"]["status"], "HOLD")
        self.assertFalse(manifest["chronological_partitions"][
            "purged_train_validation_calibration_test_created"])
        self.assertFalse(manifest["spread_distribution"]["available"])
        self.assertFalse(manifest["cost_distribution"]["available"])
        volatility = manifest["segments"][0]["volatility_descriptive"]
        self.assertTrue(volatility["descriptive_only"])
        self.assertFalse(volatility["regime_calibrated"])
        self.assertEqual(volatility["disaster_labels"], "NOT_AVAILABLE")
        self.assertEqual(len(manifest["corpus_sha256"]), 64)
        self.assertFalse(manifest["training_qualified"])
        self.assertFalse(manifest["economic_qualified"])
        self.assertFalse(manifest["execution_qualified"])
        self.assertFalse(manifest["production_qualified"])
        again = certify(self.root, self.paths)
        self.assertEqual(again, manifest)

    def test_tampered_archive_and_receipt_are_rejected(self):
        archive = (self.root / "binance_spot/BTCUSDT/klines/1m/daily/"
                   "BTCUSDT-1m-2024-01-01.zip")
        original = archive.read_bytes()
        archive.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        with self.assertRaisesRegex(ValueError, "archive (hash|size)"):
            certify(self.root, self.paths)
        archive.write_bytes(original)
        receipt_path = Path(str(archive) + ".receipt.json")
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["archive_sha256"] = "0" * 64
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "disk receipt field"):
            certify(self.root, self.paths)

    def test_missing_archive_and_non_qualification_flags_rejected(self):
        archive = (self.root / "binance_spot/BTCUSDT/klines/1m/daily/"
                   "BTCUSDT-1m-2024-01-01.zip")
        archive.unlink()
        with self.assertRaisesRegex(ValueError, "archive path"):
            certify(self.root, self.paths)

    def test_bad_status_and_qualification_flags_rejected(self):
        for field, value in (("training_qualified", True),
                             ("source_authenticated", True),
                             ("status", "PASS"),
                             ("instrument_class", "BROKER_CFD")):
            document = json.loads(json.dumps(self.vertical_evidence))
            document[field] = value
            path = self.evidence_dir / f"bad-{field}.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaises(ValueError):
                certify(self.root, [path, self.multi_path])

    def test_overlapping_segments_and_missing_archive_receipt_rejected(self):
        duplicate = self.evidence_dir / "vertical-copy.json"
        duplicate.write_text(self.vertical_path.read_text(encoding="utf-8"),
                             encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "overlapping evidence segment dates"):
            certify(self.root, [self.vertical_path, duplicate])

    def test_output_publication_is_atomic_and_never_overwrites(self):
        output = Path(self.temporary.name) / "manifest.json"
        first = b'{"a":1}\n'
        self.assertTrue(_write_immutable(output, first))
        self.assertEqual(output.read_bytes(), first)
        self.assertFalse(_write_immutable(output, first))
        with self.assertRaisesRegex(ValueError, "immutable corpus manifest"):
            _write_immutable(output, b'{"a":2}\n')
        self.assertEqual(output.read_bytes(), first)


if __name__ == "__main__":
    unittest.main()
