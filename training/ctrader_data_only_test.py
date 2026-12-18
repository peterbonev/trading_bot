"""Offline protocol contracts for cTrader data-only mode, live quotes, reconnect and resume."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from ctrader_historical_sides import HOUR, MINUTE, scope
from ctrader_readonly_collector import (
    Client, HEARTBEAT, MODE_DATA_ONLY, MODE_DEMO, MODE_LIVE, MODE_SHADOW,
    SPOT_EVENT, collect,
)


class Wire:
    def __init__(self, *, fail_history_at=None):
        self.sent = []
        self.live = []
        self.closed = False
        self.fail_history_at = fail_history_at
        self.history_calls = 0

    def send(self, raw):
        message = json.loads(raw)
        self.sent.append(message)
        if message.get("payloadType") == 2145:
            self.history_calls += 1

    def settimeout(self, _timeout):
        pass

    def close(self):
        self.closed = True

    def recv(self):
        if self.live:
            item = self.live.pop(0)
            if isinstance(item, Exception):
                raise item
            return json.dumps(item)
        message = self.sent[-1]
        kind, payload = message["payloadType"], message["payload"]
        common = {"clientMsgId": message.get("clientMsgId")}
        if kind == 2100:
            return json.dumps({**common, "payloadType": 2101, "payload": {}})
        if kind == 2149:
            return json.dumps({**common, "payloadType": 2150, "payload": {
                "permissionScope": 0,
                "ctidTraderAccount": [{"ctidTraderAccountId": 1, "isLive": False,
                                       "brokerTitleShort": "fixture"}],
            }})
        if kind == 2102:
            return json.dumps({**common, "payloadType": 2103, "payload": {"ctidTraderAccountId": 1}})
        if kind == 2114:
            return json.dumps({**common, "payloadType": 2115, "payload": {
                "ctidTraderAccountId": 1,
                "symbol": [{"symbolId": 7, "symbolName": "XAUUSD", "enabled": True}],
            }})
        if kind == 2116:
            return json.dumps({**common, "payloadType": 2117, "payload": {
                "ctidTraderAccountId": 1,
                "symbol": [{"symbolId": 7, "digits": 2}],
            }})
        if kind in (2127, 2135):
            return json.dumps({**common, "payloadType": 2128 if kind == 2127 else 2136,
                               "payload": {}})
        if kind == 2137:
            return json.dumps({**common, "payloadType": 2138, "payload": {
                "ctidTraderAccountId": 1, "symbolId": 7, "period": payload["period"],
                "trendbar": [{
                    "period": payload["period"], "low": 10000000,
                    "deltaOpen": 1000, "deltaHigh": 3000, "deltaClose": 2000,
                    "volume": 55, "utcTimestampInMinutes": 28333333,
                }],
            }})
        if kind == 2145:
            if self.fail_history_at == self.history_calls:
                raise OSError("simulated disconnect")
            rows = []
            times = list(range(payload["fromTimestamp"], payload["toTimestamp"] + 1, MINUTE))
            newer = None
            for t in reversed(times):
                delta = t if newer is None else t - newer
                rows.append({"timestamp": delta,
                             "tick": 10002000 if payload["type"] == 2 else 10000000})
                newer = t
            return json.dumps({**common, "payloadType": 2146, "payload": {
                "ctidTraderAccountId": 1, "hasMore": False, "tickData": rows,
            }})
        raise AssertionError(f"unexpected request {kind}")


def identity():
    return scope("fixture", "demo", "alias", "XAUUSD", 7, 2)


def authenticate(client):
    client.authenticate(identity(), 1, "id", "secret-token", "access-token",
                        "fixture", "XAUUSD")


class CtraderDataOnlyTest(unittest.TestCase):
    def test_authority_modes_and_order_gate(self):
        for mode in (MODE_DEMO, MODE_LIVE):
            with self.assertRaises(ValueError):
                Client(Wire(), mode=mode)
        client = Client(Wire(), mode=MODE_SHADOW)
        with self.assertRaises(ValueError):
            client._call(2106, {})
        self.assertEqual(client.wire.sent, [])

    def test_subscribe_spot_before_live_bars_heartbeat_and_partial_quotes(self):
        wire = Wire()
        client = Client(wire, mode=MODE_DATA_ONLY)
        authenticate(client)
        result = client.subscribe_live(["M1", "H1"])
        self.assertEqual(result, {"spots": True, "periods": ["H1", "M1"]})
        self.assertEqual([m["payloadType"] for m in wire.sent[-3:]], [2127, 2135, 2135])
        self.assertEqual([m["payload"]["period"] for m in wire.sent[-2:]], [1, 9])
        self.assertTrue(wire.sent[-3]["payload"]["subscribeToSpotTimestamp"])

        client.last_activity -= 11
        self.assertTrue(client.heartbeat())
        self.assertEqual(wire.sent[-1], {"payloadType": HEARTBEAT})

        wire.live = [
            {"payloadType": HEARTBEAT},
            {"payloadType": SPOT_EVENT, "payload": {
                "ctidTraderAccountId": 1, "symbolId": 7, "bid": 10000000,
                "timestamp": 1700000000000,
                "trendbar": [{"period": 9, "low": 10000000, "deltaOpen": 1000,
                              "deltaHigh": 3000, "deltaClose": 2000, "volume": 55,
                              "utcTimestampInMinutes": 28333333}],
            }},
            {"payloadType": SPOT_EVENT, "payload": {
                "ctidTraderAccountId": 1, "symbolId": 7, "ask": 10002000,
                "timestamp": 1700000000500,
            }},
        ]
        events = client.receive_live(max_messages=2, timeout=1, now=client.last_activity)
        self.assertEqual(len(events), 2)
        bid = events[0]["spot"]
        self.assertEqual((bid["quote_kind"], bid["bid"], bid["ask"]), ("BID_ONLY", "100.00", None))
        self.assertEqual(events[0]["trendbars"][0]["period"], 9)
        self.assertEqual(events[0]["trendbars"][0]["high_rel"], 10003000)
        ask = events[1]["spot"]
        self.assertEqual((ask["quote_kind"], ask["bid"], ask["ask"]), ("ASK_ONLY", None, "100.02"))

    def test_trendbar_request_and_reconnect_resubscription(self):
        wires = [Wire(), Wire()]
        current = {"wire": wires[0]}
        client = Client(wires[0], factory=lambda: (current.__setitem__("wire", wires[1]) or wires[1]),
                        mode=MODE_DATA_ONLY)
        authenticate(client)
        req = {"identity_sha256": __import__("ctrader_historical_sides").pin(identity()),
               "symbolId": 7, "period": "M1", "fromTimestamp": 1700000000000,
               "toTimestamp": 1700000060000, "count": 2}
        msg = client.get_trendbars(req)
        self.assertEqual(msg["payloadType"], 2138)
        self.assertEqual(msg["payload"]["trendbar"][0]["period"], 1)
        self.assertEqual(wires[0].sent[-1]["payload"], {
            "ctidTraderAccountId": 1, "symbolId": 7, "period": 1,
            "fromTimestamp": 1700000000000, "toTimestamp": 1700000060000, "count": 2,
        })
        client.subscribe_live(["M1"])
        resumed = client.reconnect(identity(), 1, "id", "secret-token", "access-token",
                                   "fixture", "XAUUSD")
        self.assertTrue(wires[0].closed)
        self.assertTrue(resumed["resubscribed"])
        self.assertEqual(resumed["periods"], ["M1"])
        self.assertEqual([m["payloadType"] for m in wires[1].sent[-2:]], [2127, 2135])

    def test_resume_does_not_duplicate_accepted_page(self):
        start = HOUR * 400000
        end = start + 2 * HOUR
        calendar = {"start": start // MINUTE, "end": end // MINUTE,
                    "sessions": [[start // MINUTE, end // MINUTE]]}
        reqs = []
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "capture"
            first = Wire(fail_history_at=2)
            client = Client(first, mode=MODE_DATA_ONLY)
            authenticate(client)
            with self.assertRaises(RuntimeError):
                collect(client, calendar, start, end, 2, root)
            self.assertTrue((root / "state.json").is_file())
            state = json.loads((root / "state.json").read_text())
            self.assertEqual(len(state["pending"]), 1)
            self.assertEqual(len(state["accepted"]), 1)
            self.assertEqual(state["attempts"], 2)
            # Existing accepted page remains immutable; resume uses a fresh session.
            second = Wire()
            resumed = Client(second, mode=MODE_DATA_ONLY)
            authenticate(resumed)
            report = collect(resumed, calendar, start, end, 2, root, resume=True)
            self.assertEqual(report["status"], "HOLD")  # only diagnostic side coverage
            self.assertTrue((root / "result.json").is_file())
            self.assertEqual(len(list(root.glob("page-*.json"))), 2)
            self.assertFalse((root / "state.json").exists())


if __name__ == "__main__":
    unittest.main()
