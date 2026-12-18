"""Offline tests for immutable cTrader campaign provenance manifests."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile
import unittest

from ctrader_campaign_manifest import build, file_sha
from ctrader_capture_review import verify as review_capture
from ctrader_capture_stream import build as build_stream
from ctrader_historical_sides import HOUR, MINUTE, pin, scope
from ctrader_readonly_collector import Client, collect


class FixtureWire:
    def __init__(self, *, symbol, symbol_id, digits, account=1):
        self.sent = []
        self.closed = False
        self.trade = False
        self.bad = False
        self.truncate = False
        self.symbol = symbol
        self.symbol_id = symbol_id
        self.digits = digits
        self.account = account
        self.price = 200000000 if digits == 2 else 108500

    def settimeout(self, timeout):
        pass

    def send(self, raw):
        self.sent.append(json.loads(raw))

    def close(self):
        self.closed = True

    def recv(self):
        message = self.sent[-1]
        kind = message["payloadType"]
        payload = message["payload"]
        account = self.account
        if kind == 2100:
            result, response = {}, 2101
        elif kind == 2149:
            result = {"permissionScope": 1 if self.trade else 0,
                      "ctidTraderAccount": [{"ctidTraderAccountId": account,
                                             "isLive": False,
                                             "brokerTitleShort": "fixture"}]}
            response = 2150
        elif kind == 2102:
            result, response = {"ctidTraderAccountId": account}, 2103
        elif kind == 2114:
            result = {"ctidTraderAccountId": account,
                      "symbol": [{"symbolId": self.symbol_id,
                                  "symbolName": self.symbol,
                                  "enabled": True}]}
            response = 2115
        elif kind == 2116:
            result = {"ctidTraderAccountId": account,
                      "symbol": [{"symbolId": self.symbol_id,
                                  "digits": self.digits}]}
            response = 2117
        elif kind == 2145:
            response = 2146
            start = payload["fromTimestamp"]
            end = payload["toTimestamp"]
            offset = 1000 if payload["type"] == 2 else 0
            times = list(range(start + offset, end + 1, MINUTE))[::-1]
            tick = self.price + (1000 if payload["type"] == 2 else 0)
            rows = []
            for j, timestamp in enumerate(times):
                rows.append({"timestamp": timestamp if j == 0 else timestamp - times[j - 1],
                             "tick": tick})
            result = {"ctidTraderAccountId": account, "hasMore": self.truncate,
                      "tickData": rows}
            self.truncate = False
        else:
            raise AssertionError(kind)
        return json.dumps({
            "clientMsgId": "wrong" if self.bad else message.get("clientMsgId"),
            "payloadType": response,
            "payload": result,
        })


def make_capture(base, name, *, symbol, symbol_id, digits,
                 start_hour=400000, hours=102, account=1, with_stream=True):
    capture = base / f"{name}-capture"
    stream = base / f"{name}-stream"
    identity = scope("fixture", "demo", f"{symbol}-alias", symbol, symbol_id, digits)
    start = start_hour * HOUR
    end = start + hours * HOUR
    calendar = {"start": start // MINUTE, "end": end // MINUTE,
                "sessions": [[start // MINUTE, end // MINUTE]]}
    wire = FixtureWire(symbol=symbol, symbol_id=symbol_id, digits=digits,
                       account=account)
    client = Client(wire)
    client.authenticate(identity, account, "id", "secret", "token",
                        "fixture", symbol)
    report = collect(client, calendar, start, end, 2, capture)
    assert report["paired_h1"] == hours
    review = review_capture(capture, account)
    if with_stream:
        build_stream(capture, account, pin(review), 60000, 60000, stream)
    return capture, stream if with_stream else None


def write_plan(base, entries):
    path = base / "plan.json"
    path.write_text(json.dumps({"schema": "TBCTRADERCAMPAIGNPLAN01",
                                "entries": entries}), encoding="utf-8")
    return path


class CTraderCampaignManifestTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def test_multi_stream_manifest_preserves_independent_provenance(self):
        xau_capture, xau_stream = make_capture(
            self.base, "xau", symbol="XAUUSD", symbol_id=7, digits=2)
        eur_capture, eur_stream = make_capture(
            self.base, "eur", symbol="EURUSD", symbol_id=8, digits=5)
        plan = write_plan(self.base, [
            {"capture": "xau-capture", "stream": "xau-stream", "account": 1},
            {"capture": "eur-capture", "stream": "eur-stream", "account": 1},
        ])
        manifest = build(plan)
        self.assertEqual(manifest["status"],
                         "CTRADER_CAMPAIGN_COMPONENT_PASS_DIAGNOSTIC_ONLY")
        self.assertEqual(manifest["totals"]["captures"], 2)
        self.assertEqual(manifest["totals"]["unique_captures"], 2)
        self.assertEqual(manifest["totals"]["duplicates"], 0)
        self.assertEqual(manifest["totals"]["streams"], 2)
        self.assertEqual(manifest["totals"]["windows"], 2)
        self.assertEqual(manifest["totals"]["normalized_streams"], 2)
        self.assertEqual(len(manifest["streams"]), 2)
        self.assertNotEqual(manifest["streams"][0]["identity_sha256"],
                            manifest["streams"][1]["identity_sha256"])
        self.assertNotEqual(manifest["streams"][0]["symbol"],
                            manifest["streams"][1]["symbol"])
        self.assertNotIn('"account"', json.dumps(manifest))
        self.assertFalse(manifest["source_authenticated"])
        self.assertFalse(manifest["training_qualified"])
        self.assertFalse(manifest["execution_qualified"])
        self.assertFalse(manifest["production_qualified"])
        self.assertTrue(manifest["bbo_hold"])
        for entry in manifest["entries"]:
            stream_dir = self.base / entry["stream_path"]
            self.assertEqual(entry["normalized_stream"]["stream_sha256"],
                             file_sha(stream_dir / "quotes.tbq"))
            self.assertEqual(entry["normalized_stream"]["sidecar_sha256"],
                             file_sha(stream_dir / "quotes.evidence.jsonl"))
            self.assertEqual(entry["normalized_stream"]["report_sha256"],
                             file_sha(stream_dir / "report.json"))
        self.assertEqual(len(manifest["campaign_sha256"]), 64)
        self.assertEqual(build(plan), manifest)

    def test_identical_duplicate_deduplicated_and_overlap_conflict_rejected(self):
        capture, stream = make_capture(
            self.base, "xau", symbol="XAUUSD", symbol_id=7, digits=2)
        shutil.copytree(capture, self.base / "copy-capture")
        shutil.copytree(stream, self.base / "copy-stream")
        plan = write_plan(self.base, [
            {"capture": "xau-capture", "stream": "xau-stream", "account": 1},
            {"capture": "copy-capture", "stream": "copy-stream", "account": 1},
        ])
        manifest = build(plan)
        self.assertEqual(manifest["totals"]["captures"], 2)
        self.assertEqual(manifest["totals"]["unique_captures"], 1)
        self.assertEqual(manifest["totals"]["duplicates"], 1)
        self.assertEqual(manifest["totals"]["streams"], 1)
        self.assertEqual(manifest["totals"]["windows"], 1)
        self.assertEqual(manifest["entries"][1]["duplicate_of"], 0)

        overlapping, _ = make_capture(
            self.base, "xau2", symbol="XAUUSD", symbol_id=7, digits=2,
            start_hour=400001, with_stream=False)
        conflict_plan = write_plan(self.base, [
            {"capture": "xau-capture", "stream": "xau-stream", "account": 1},
            {"capture": "xau2-capture", "account": 1},
        ])
        with self.assertRaisesRegex(ValueError, "overlapping conflicting"):
            build(conflict_plan)

    def test_tampered_stream_capture_and_unsafe_paths_rejected(self):
        capture, stream = make_capture(
            self.base, "xau", symbol="XAUUSD", symbol_id=7, digits=2)
        plan = write_plan(self.base, [
            {"capture": "xau-capture", "stream": "xau-stream", "account": 1},
        ])
        quotes = stream / "quotes.tbq"
        original = quotes.read_bytes()
        quotes.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        with self.assertRaisesRegex(ValueError, "normalized stream hashes"):
            build(plan)
        quotes.write_bytes(original)
        page = capture / "page-000001.json"
        data = json.loads(page.read_bytes())
        data["request"]["type"] = "ASK"
        page.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            build(plan)

        escape_plan = write_plan(self.base, [
            {"capture": "../escape", "account": 1},
        ])
        with self.assertRaisesRegex(ValueError, "relative path"):
            build(escape_plan)

    def test_capture_without_normalized_stream_remains_diagnostic_only(self):
        make_capture(self.base, "eur", symbol="EURUSD", symbol_id=8, digits=5,
                     with_stream=False)
        plan = write_plan(self.base, [
            {"capture": "eur-capture", "account": 1},
        ])
        manifest = build(plan)
        self.assertEqual(manifest["totals"]["normalized_streams"], 0)
        self.assertEqual(manifest["totals"]["windows"], 1)
        self.assertIsNone(manifest["entries"][0]["normalized_stream"])
        self.assertFalse(manifest["execution_qualified"])


if __name__ == "__main__":
    unittest.main()
