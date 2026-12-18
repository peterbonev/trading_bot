"""Async cTrader protocol-router qualification with scripted transports."""
from __future__ import annotations

from collections import deque
import json
import time
import unittest

from ctrader_historical_sides import HOUR, MINUTE, pin, requests, scope
from ctrader_protocol import (
    COMMON_ERROR, HEARTBEAT, OA_ERROR, SPOT_EVENT, TYPES,
    ProtocolError, RateLimitError, ResponseError, TransportError,
)
from ctrader_readonly_collector import Client
from ctrader_router import ProtocolRouter


def response_for(message, *, payload_type=None, payload=None, client_msg_id=None):
    msg_id = client_msg_id if client_msg_id is not None else message.get("clientMsgId")
    envelope = {"payloadType": payload_type if payload_type is not None else TYPES[message["payloadType"]],
                "payload": {} if payload is None else payload}
    if msg_id is not None:
        envelope["clientMsgId"] = msg_id
    return envelope


class Clock:
    def __init__(self, value=100.0):
        self.value = value
    def __call__(self):
        return self.value


class ScriptedTransport:
    def __init__(self, responder=None, *, auto=True):
        self.responder = responder
        self.auto = auto
        self.sent = []
        self.queue = deque()
        self.fail = False
        self.closed = False
        self.timeouts = []

    def send(self, raw):
        if self.fail:
            raise OSError("disconnected")
        message = json.loads(raw)
        self.sent.append(message)
        if self.auto and self.responder is not None:
            for reply in self.responder(message) or []:
                self.queue.append(reply if isinstance(reply, str) else json.dumps(reply))

    def settimeout(self, value):
        self.timeouts.append(value)

    def recv(self):
        if self.queue:
            return self.queue.popleft()
        if self.fail:
            raise OSError("disconnected")
        raise TimeoutError

    def close(self):
        self.closed = True


def auth_responder(message):
    kind = message["payloadType"]
    common = {"clientMsgId": message.get("clientMsgId")}
    if kind == 2100:
        return [{**common, "payloadType": 2101, "payload": {}}]
    if kind == 2149:
        return [{**common, "payloadType": 2150, "payload": {
            "permissionScope": 0,
            "ctidTraderAccount": [{"ctidTraderAccountId": 1, "isLive": False,
                                   "brokerTitleShort": "fixture"}],
        }}]
    if kind == 2102:
        return [{**common, "payloadType": 2103, "payload": {"ctidTraderAccountId": 1}}]
    if kind == 2114:
        return [{**common, "payloadType": 2115, "payload": {
            "ctidTraderAccountId": 1,
            "symbol": [{"symbolId": 7, "symbolName": "XAUUSD", "enabled": True}],
        }}]
    if kind == 2116:
        return [{**common, "payloadType": 2117, "payload": {
            "ctidTraderAccountId": 1, "symbol": [{"symbolId": 7, "digits": 2}],
        }}]
    if kind in (2127, 2135):
        return [{**common, "payloadType": 2128 if kind == 2127 else 2136, "payload": {}}]
    if kind == 2137:
        return [{**common, "payloadType": 2138, "payload": {
            "ctidTraderAccountId": 1, "symbolId": 7, "period": message["payload"]["period"],
            "trendbar": [{"period": message["payload"]["period"], "low": 10000000,
                          "deltaOpen": 1000, "deltaHigh": 3000, "deltaClose": 2000,
                          "volume": 55, "utcTimestampInMinutes": 28333333}],
        }}]
    if kind == 2145:
        return [{**common, "payloadType": 2146, "payload": {
            "ctidTraderAccountId": 1, "hasMore": False, "tickData": [],
        }}]
    raise AssertionError(kind)


def identity():
    return scope("fixture", "demo", "alias", "XAUUSD", 7, 2)


def authenticate(client):
    client.authenticate(identity(), 1, "id", "secret-token", "access-token",
                        "fixture", "XAUUSD")


def history_message(account=1):
    return {"payloadType": 2145, "clientMsgId": "history",
            "payload": {"ctidTraderAccountId": account, "symbolId": 7,
                        "type": 1, "fromTimestamp": 1, "toTimestamp": 2}}


def history_response(msg, *, has_more=False, msg_id=None):
    return response_for(msg, payload_type=2146, client_msg_id=msg_id or msg.get("clientMsgId"),
                        payload={"ctidTraderAccountId": 1, "hasMore": has_more,
                                 "tickData": [{"timestamp": 1600000000000, "tick": 10000000}]})


def spot_event(symbol=7, bid=None, ask=None, timestamp=1700000000000):
    payload = {"ctidTraderAccountId": 1, "symbolId": symbol, "timestamp": timestamp}
    if bid is not None:
        payload["bid"] = bid
    if ask is not None:
        payload["ask"] = ask
    return {"payloadType": SPOT_EVENT, "payload": payload}


class CtraderAsyncRouterTest(unittest.TestCase):
    def test_spot_event_and_heartbeat_survive_pending_history_request(self):
        transport = ScriptedTransport(auto=False)
        router = ProtocolRouter(transport)
        router.set_session(1, [7, 8])
        msg_id = router.begin(2145, history_message()["payload"], 5)
        request = transport.sent[-1]
        transport.queue.extend([
            json.dumps({"payloadType": HEARTBEAT}),
            json.dumps(spot_event(7, bid=10000000)),
            json.dumps(history_response(request)),
        ])
        response = router.wait(msg_id)
        self.assertEqual(response["payloadType"], 2146)
        events = router.take_events()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["payload"]["symbolId"], 7)
        self.assertEqual(events[0]["payload"]["bid"], 10000000)
        self.assertNotIn(HEARTBEAT, [e["payloadType"] for e in events])

    def test_multiple_pending_requests_out_of_order_and_delayed(self):
        transport = ScriptedTransport(auto=False)
        router = ProtocolRouter(transport)
        first = router.begin(2145, {"ctidTraderAccountId": 1, "symbolId": 7,
                                    "type": 1, "fromTimestamp": 1, "toTimestamp": 2}, 5)
        second = router.begin(2137, {"ctidTraderAccountId": 1, "symbolId": 7,
                                     "period": 1, "fromTimestamp": 1, "toTimestamp": 2}, 5)
        first_req, second_req = transport.sent[-2], transport.sent[-1]
        transport.queue.extend([
            json.dumps({"payloadType": HEARTBEAT}),
            json.dumps(response_for(second_req, payload_type=2138,
                                    payload={"ctidTraderAccountId": 1, "symbolId": 7,
                                             "period": 1, "trendbar": []})),
            json.dumps({"payloadType": HEARTBEAT}),
            json.dumps(history_response(first_req)),
        ])
        got_first = router.wait(first)
        got_second = router.wait(second)
        self.assertEqual(got_first["payloadType"], 2146)
        self.assertEqual(got_second["payloadType"], 2138)
        self.assertEqual(len(router.pending), 0)

    def test_duplicate_unknown_and_malformed_responses_fail_closed(self):
        for queued, expected in (
            (json.dumps(history_response(history_message(), msg_id="unknown")), "unknown"),
            ("{not-json", "invalid JSON"),
            (json.dumps({"payloadType": 2146, "payload": {}}), "clientMsgId"),
        ):
            with self.subTest(expected=expected):
                transport = ScriptedTransport(auto=False)
                router = ProtocolRouter(transport)
                msg_id = router.begin(2145, history_message()["payload"], 5)
                transport.queue.append(queued)
                with self.assertRaises(ProtocolError) as ctx:
                    router.wait(msg_id)
                self.assertIn(expected, str(ctx.exception))
                self.assertTrue(router.failed)
                self.assertTrue(transport.closed)

        transport = ScriptedTransport(auto=False)
        router = ProtocolRouter(transport)
        first = router.begin(2145, history_message()["payload"], 5)
        first_req = transport.sent[-1]
        transport.queue.append(json.dumps(history_response(first_req)))
        router.wait(first)
        second = router.begin(2145, history_message()["payload"], 5)
        transport.queue.append(json.dumps(history_response(first_req)))
        with self.assertRaises(ProtocolError) as ctx:
            router.wait(second)
        self.assertIn("duplicate", str(ctx.exception))
        self.assertEqual(router.duplicate_responses, 1)

    def test_rate_limit_rejection_and_recovery(self):
        clock = Clock()
        calls = {"history": 0}
        def responder(message):
            if message["payloadType"] != 2145:
                return auth_responder(message)
            calls["history"] += 1
            if calls["history"] == 1:
                return [{"clientMsgId": message["clientMsgId"], "payloadType": OA_ERROR,
                         "payload": {"errorCode": "BLOCKED_PAYLOAD_TYPE", "retryAfter": 5}}]
            return [history_response(message)]
        transport = ScriptedTransport(responder)
        router = ProtocolRouter(transport, clock=clock)
        first = router.begin(2145, history_message()["payload"], 5)
        with self.assertRaises(RateLimitError) as ctx:
            router.wait(first)
        self.assertEqual(ctx.exception.retry_after, 5)
        self.assertFalse(router.failed)
        sent_before = len(transport.sent)
        with self.assertRaises(RateLimitError):
            router.begin(2145, history_message()["payload"], 5)
        self.assertEqual(len(transport.sent), sent_before)
        clock.value += 6
        second = router.begin(2145, history_message()["payload"], 5)
        self.assertEqual(router.wait(second)["payloadType"], 2146)

    def test_non_rate_server_error_and_error_without_correlation_fail(self):
        transport = ScriptedTransport(lambda message: [{
            "clientMsgId": message["clientMsgId"], "payloadType": COMMON_ERROR,
            "payload": {"errorCode": "INVALID_REQUEST", "description": "bad"},
        }])
        router = ProtocolRouter(transport)
        msg_id = router.begin(2145, history_message()["payload"], 5)
        with self.assertRaises(ResponseError):
            router.wait(msg_id)
        self.assertTrue(router.failed)
        self.assertTrue(transport.closed)

        transport = ScriptedTransport(auto=False)
        router = ProtocolRouter(transport)
        router.begin(2145, history_message()["payload"], 5)
        transport.queue.append(json.dumps({"payloadType": OA_ERROR,
                                           "payload": {"errorCode": "BLOCKED_PAYLOAD_TYPE",
                                                       "retryAfter": 1}}))
        router.begin(2145, history_message()["payload"], 5)
        with self.assertRaises(ProtocolError) as ctx:
            router.wait(transport.sent[-1]["clientMsgId"])
        self.assertIn("ambiguous", str(ctx.exception))

    def test_bounded_pending_events_and_symbol_identity(self):
        transport = ScriptedTransport(auto=False)
        router = ProtocolRouter(transport, max_pending=2, max_events=2)
        router.set_session(1, [7, 8])
        router.begin(2145, history_message()["payload"], 5)
        router.begin(2145, history_message()["payload"], 5)
        with self.assertRaises(ProtocolError):
            router.begin(2145, history_message()["payload"], 5)
        transport.queue.extend([json.dumps(spot_event(8, bid=10000000)),
                                json.dumps(spot_event(7, ask=10002000))])
        router.pump_once()
        router.pump_once()
        transport.queue.append(json.dumps(spot_event(7, bid=10000001)))
        with self.assertRaises(ProtocolError):
            router.pump_once()
        events = router.take_events()
        self.assertEqual([event["payload"]["symbolId"] for event in events], [8, 7])

    def test_client_preserves_events_and_remaps_pending_on_reconnect(self):
        first = ScriptedTransport(auth_responder)
        second = ScriptedTransport(auth_responder)
        transports = [first, second]
        cursor = {"i": 1}
        def factory():
            value = transports[cursor["i"]]
            cursor["i"] += 1
            return value
        client = Client(first, factory=factory, mode="CTRADER_DATA_ONLY")
        authenticate(client)
        client.subscribe_live(["M1"])
        first.auto = False
        page_req = {"identity_sha256": pin(identity()), "symbolId": 7, "period": "M1",
                    "fromTimestamp": 1700000000000, "toTimestamp": 1700000060000}
        msg_id = client.begin_trendbars(page_req, timeout=5)
        first.queue.append(json.dumps(spot_event(7, bid=10000000)))
        client.router.pump_once()
        first.fail = True
        with self.assertRaises(TransportError):
            client.await_response(msg_id)
        reconnected = client.reconnect(identity(), 1, "id", "secret-token",
                                       "access-token", "fixture", "XAUUSD")
        self.assertTrue(reconnected["resubscribed"])
        self.assertIn(msg_id, reconnected["remapped_requests"])
        new_id = reconnected["remapped_requests"][msg_id]
        response = client.await_response(new_id)
        self.assertEqual(response["payloadType"], 2138)
        live = client.receive_live(max_messages=1, timeout=1)
        self.assertEqual(live[0]["spot"]["bid"], "100.00")

    def test_client_malformed_auth_and_interleaved_live_quotes(self):
        def malformed(message):
            if message["payloadType"] == 2149:
                return [{"clientMsgId": message["clientMsgId"], "payloadType": 2150,
                         "payload": {"permissionScope": 1, "ctidTraderAccount": []}}]
            return auth_responder(message)
        bad = Client(ScriptedTransport(malformed))
        with self.assertRaises(RuntimeError):
            authenticate(bad)
        self.assertTrue(bad.dead)

        transport = ScriptedTransport(auth_responder)
        client = Client(transport)
        authenticate(client)
        client.subscribe_live(["M1"])
        transport.queue.extend([
            json.dumps(spot_event(7, bid=10000000, timestamp=1000)),
            json.dumps(spot_event(7, ask=10002000, timestamp=1001)),
            json.dumps(spot_event(7, bid=10000000, ask=10001000, timestamp=1002)),
        ])
        events = client.receive_live(max_messages=3, timeout=1)
        self.assertEqual([e["spot"]["quote_kind"] for e in events],
                         ["BID_ONLY", "ASK_ONLY", "BBO_BOTH"])
        self.assertIsNone(events[0]["spot"]["ask"])
        self.assertIsNone(events[1]["spot"]["bid"])


if __name__ == "__main__":
    unittest.main()
