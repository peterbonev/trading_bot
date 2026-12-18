"""Offline tests for multi-day Binance overlap and missing-archive handling."""
from __future__ import annotations

import copy
import tempfile
import unittest
from urllib.error import HTTPError

from binance_multiday import acquire_many, combine_m1


def row(open_us, close="100"):
    return {
        "provider": "binance_public_data", "market_type": "BINANCE_SPOT",
        "symbol": "BTCUSDT", "interval": "1m", "open_time_us": open_us,
        "close_time_us": open_us + 59_999_999, "open": "99", "high": "101",
        "low": "98", "close": close, "volume": "2", "quote_volume": "200",
        "trade_count": 5, "taker_buy_base": "1", "taker_buy_quote": "100",
        "archive_sha256": "a" * 64,
    }


class FailureTransport:
    def fetch_bytes(self, url, max_bytes):
        raise HTTPError(url, 404, "Not Found", {}, None)


class BinanceMultidayTest(unittest.TestCase):
    def test_exact_daily_monthly_overlap_is_deduplicated(self):
        first = [row(1704067200000000), row(1704067260000000)]
        second = [copy.deepcopy(item) for item in first]
        for item in second:
            item["archive_sha256"] = "b" * 64
        merged, report = combine_m1([("daily", first), ("monthly", second)])
        self.assertEqual(len(merged), 2)
        self.assertEqual(report["duplicates_deduplicated"], 2)
        self.assertEqual(report["conflicts"], [])
        self.assertEqual(report["missing_intervals"], 0)

    def test_conflicting_overlap_and_missing_interval_are_explicit(self):
        first = [row(1704067200000000, "100"), row(1704067320000000, "101")]
        conflict = [row(1704067200000000, "100.5")]
        merged, report = combine_m1([("daily", first), ("monthly", conflict)])
        self.assertEqual(len(merged), 2)
        self.assertEqual(len(report["conflicts"]), 1)
        self.assertEqual(report["missing_intervals"], 1)
        self.assertEqual(report["missing_open_time_us"], [1704067260000000])

    def test_missing_archive_is_reported_not_fabricated(self):
        specs = [dict(market="BINANCE_SPOT", dataset="klines", symbol="BTCUSDT",
                      interval="1m", period="daily", date="2024-01-31")]
        with tempfile.TemporaryDirectory() as directory:
            receipts, missing = acquire_many(directory, specs, transport=FailureTransport())
        self.assertEqual(receipts, [])
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0]["status"], "MISSING_404")


if __name__ == "__main__":
    unittest.main()

