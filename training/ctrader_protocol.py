"""Pure cTrader JSON protocol framing, allowlists and observation decoders.

No network, credentials, retries or order commands live in this module.
"""
from __future__ import annotations

import json
import time

MODE_DATA_ONLY = "CTRADER_DATA_ONLY"
MODE_SHADOW = "CTRADER_SHADOW"
MODE_DEMO = "CTRADER_DEMO"
MODE_LIVE = "CTRADER_LIVE"
READ_ONLY_MODES = {MODE_DATA_ONLY, MODE_SHADOW}

TYPES = {
    2100: 2101, 2149: 2150, 2102: 2103, 2114: 2115, 2116: 2117,
    2127: 2128, 2135: 2136, 2137: 2138, 2145: 2146,
}
RESPONSE_TO_REQUEST = {response: request for request, response in TYPES.items()}
TRENDBAR_PERIODS = {"M1": 1, "M5": 5, "M15": 7, "M30": 8, "H1": 9, "H4": 10}
SPOT_EVENT = 2131
HEARTBEAT = 51
COMMON_ERROR = 50
OA_ERROR = 2142
MAX_MESSAGE_BYTES = 32 * 1024 * 1024
MAX_PENDING_REQUESTS = 64
MAX_EVENT_QUEUE = 4096
MAX_COMPLETED_RESPONSES = 64
MAX_SEEN_RESPONSES = 1024


class ProtocolError(ValueError):
    """Malformed, ambiguous or disallowed protocol state."""


class TransportError(ProtocolError):
    """The underlying transport disconnected or failed."""


class ResponseError(ProtocolError):
    """A non-rate-limit server error response for a request."""

    def __init__(self, message, *, error_code="", description="", request_type=None):
        super().__init__(message)
        self.error_code = error_code
        self.description = description
        self.request_type = request_type


class RateLimitError(ProtocolError):
    """Server rate limit response; caller may retry after retry_after seconds."""

    def __init__(self, request_type, retry_after):
        super().__init__(f"rate limited payload type {request_type} for {retry_after}s")
        self.request_type = request_type
        self.retry_after = retry_after


def need(ok, message):
    if not ok:
        raise ValueError(message)


def price_string(relative, digits):
    need(type(relative) is int and relative > 0 and type(digits) is int and 0 <= digits <= 5,
         "price conversion")
    whole, frac = divmod(relative, 100000)
    if digits == 0:
        return str(whole)
    return f"{whole}.{frac // (10 ** (5 - digits)):0{digits}d}"


def encode_request(payload_type, payload, client_msg_id):
    need(type(payload_type) is int and payload_type in TYPES, "read-only request type")
    need(type(payload) is dict, "request payload")
    need(type(client_msg_id) is str and 0 < len(client_msg_id) <= 128, "clientMsgId")
    return json.dumps({"clientMsgId": client_msg_id, "payloadType": payload_type,
                       "payload": payload}, separators=(",", ":"), allow_nan=False)


def encode_heartbeat():
    return json.dumps({"payloadType": HEARTBEAT}, separators=(",", ":"))


def decode_envelope(raw):
    need(type(raw) is str and 0 < len(raw) <= MAX_MESSAGE_BYTES, "message bounds")
    try:
        message = json.loads(raw)
    except json.JSONDecodeError:
        raise ProtocolError("invalid JSON message") from None
    need(type(message) is dict, "message object")
    payload_type = message.get("payloadType")
    need(type(payload_type) is int and payload_type not in TYPES, "unexpected server request type")
    client_id = message.get("clientMsgId")
    if client_id is not None:
        need(type(client_id) is str and 0 < len(client_id) <= 128, "clientMsgId bounds")
    if payload_type == HEARTBEAT:
        payload = message.get("payload", {})
        need(type(payload) is dict, "heartbeat payload")
    else:
        payload = message.get("payload")
        need(type(payload) is dict, "message payload object")
    return dict(payloadType=payload_type, clientMsgId=client_id, payload=payload)


def decode_spot_payload(payload, account, symbol_id, digits, received_ns=None):
    need(type(payload) is dict and payload.get("ctidTraderAccountId") == account and
         payload.get("symbolId") == symbol_id, "spot identity")
    step = 10 ** (5 - digits)

    def side(name):
        if name not in payload or payload[name] is None:
            return None
        value = payload[name]
        need(type(value) is int and 0 < value < 2 ** 64 and value % step == 0,
             "spot price precision")
        return value

    bid, ask = side("bid"), side("ask")
    need(bid is not None or ask is not None, "empty spot event")
    need(bid is None or ask is None or bid <= ask, "crossed spot event")
    timestamp = payload.get("timestamp")
    need(timestamp is None or type(timestamp) is int and 0 < timestamp < 2 ** 63,
         "spot timestamp")
    kind = "BBO_BOTH" if bid is not None and ask is not None else (
        "BID_ONLY" if bid is not None else "ASK_ONLY")
    if received_ns is None:
        received_ns = time.time_ns()
    return dict(
        symbol_id=symbol_id, bid_rel=bid, ask_rel=ask,
        bid=None if bid is None else price_string(bid, digits),
        ask=None if ask is None else price_string(ask, digits),
        quote_kind=kind, timestamp_ms=timestamp, local_received_ns=received_ns,
        source_authenticated=False,
    )


def decode_trendbar_list(payload, account, symbol_id, digits):
    need(type(payload) is dict and payload.get("ctidTraderAccountId") == account and
         payload.get("symbolId") == symbol_id, "trendbar event scope")
    if "trendbar" not in payload or payload["trendbar"] is None:
        return []
    need(isinstance(payload["trendbar"], list), "trendbar array")
    step = 10 ** (5 - digits)
    output = []
    for raw in payload["trendbar"]:
        need(type(raw) is dict and raw.get("period") in TRENDBAR_PERIODS.values() and
             type(raw.get("low")) is int and raw["low"] > 0 and raw["low"] % step == 0,
             "trendbar identity")
        for field in ("deltaOpen", "deltaHigh", "deltaClose"):
            value = raw.get(field, 0)
            need(type(value) is int and value >= 0 and (raw["low"] + value) % step == 0,
                 "trendbar delta precision")
        need(type(raw.get("utcTimestampInMinutes")) is int and raw["utcTimestampInMinutes"] >= 0 and
             type(raw.get("volume", 0)) is int and raw.get("volume", 0) >= 0,
             "trendbar timestamp or volume")
        low = raw["low"]
        delta_open = raw.get("deltaOpen", 0)
        delta_high = raw.get("deltaHigh", 0)
        delta_close = raw.get("deltaClose", 0)
        need(delta_high >= max(delta_open, delta_close), "trendbar OHLC order")
        output.append(dict(
            symbol_id=symbol_id, period=raw["period"],
            start_minute=raw["utcTimestampInMinutes"], low_rel=low,
            open_rel=low + delta_open, high_rel=low + delta_high,
            close_rel=low + delta_close, volume=raw.get("volume", 0),
            source_authenticated=False,
        ))
    return output
