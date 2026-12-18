"""Bounded asynchronous cTrader protocol router.

Transport I/O is isolated here. Unsolicited spot/trendbar events are queued
while request responses are correlated by clientMsgId, without dropping events
during historical requests.
"""
from __future__ import annotations

from collections import OrderedDict, deque
from dataclasses import dataclass
import time
import uuid

from ctrader_protocol import (
    COMMON_ERROR, HEARTBEAT, MAX_COMPLETED_RESPONSES, MAX_EVENT_QUEUE,
    MAX_PENDING_REQUESTS, MAX_SEEN_RESPONSES, OA_ERROR, RESPONSE_TO_REQUEST,
    SPOT_EVENT, TYPES, ProtocolError, RateLimitError, ResponseError,
    TransportError, decode_envelope, encode_heartbeat, encode_request,
)


@dataclass
class PendingRequest:
    msg_id: str
    request_type: int
    expected_response: int
    payload: dict
    created: float
    deadline: float


class ProtocolRouter:
    def __init__(self, transport, *, clock=time.monotonic,
                 max_pending=MAX_PENDING_REQUESTS, max_events=MAX_EVENT_QUEUE,
                 max_completed=MAX_COMPLETED_RESPONSES, max_seen=MAX_SEEN_RESPONSES):
        self.transport = transport
        self.clock = clock
        self.max_pending = max_pending
        self.max_events = max_events
        self.max_completed = max_completed
        self.max_seen = max_seen
        self.pending = OrderedDict()
        self.completed = OrderedDict()
        self.errors = OrderedDict()
        self.seen_responses = OrderedDict()
        self.events = deque()
        self.blocked_until = {}
        self.duplicate_responses = 0
        self.failed = False
        self.closed = False
        self.disconnected = False
        self.failure = None
        self.session_account = None
        self.session_symbols = set()
        self.last_activity = clock()

    def set_session(self, account, symbol_ids):
        if type(account) is not int or account <= 0:
            raise ProtocolError("session account")
        if type(symbol_ids) not in (list, tuple, set) or not symbol_ids or not all(
                type(x) is int and x > 0 for x in symbol_ids):
            raise ProtocolError("session symbols")
        self.session_account = account
        self.session_symbols = set(symbol_ids)

    def _prune(self, mapping, limit):
        while len(mapping) > limit:
            mapping.popitem(last=False)

    def _mark_seen(self, msg_id):
        if msg_id in self.seen_responses:
            self.duplicate_responses += 1
            self._fatal(ProtocolError("duplicate response clientMsgId"))
        self.seen_responses[msg_id] = None
        self._prune(self.seen_responses, self.max_seen)

    def _fatal(self, error):
        if self.failure is None:
            self.failure = error
        self.failed = True
        if not self.closed:
            try:
                self.transport.close()
            except Exception:
                pass
            self.closed = True
        raise self.failure

    def begin(self, request_type, payload, timeout=8.0):
        if self.failed or self.closed:
            raise self.failure or ProtocolError("router unavailable")
        if type(request_type) is not int or request_type not in TYPES:
            raise ProtocolError("read-only request type")
        if type(payload) is not dict:
            raise ProtocolError("request payload")
        if type(timeout) not in (int, float) or not (0 < timeout <= 600):
            raise ProtocolError("request timeout")
        if len(self.pending) >= self.max_pending:
            raise ProtocolError("pending request bound reached")
        now = self.clock()
        until = self.blocked_until.get(request_type, 0)
        if until > now:
            raise RateLimitError(request_type, max(1, int(until - now + .999999)))
        msg_id = uuid.uuid4().hex
        pending = PendingRequest(msg_id, request_type, TYPES[request_type],
                                 dict(payload), now, now + float(timeout))
        self.pending[msg_id] = pending
        try:
            self.transport.send(encode_request(request_type, payload, msg_id))
        except Exception as exc:
            self.disconnected = True
            transport_error = TransportError("transport send failed")
            self._fatal(transport_error)
        self.last_activity = self.clock()
        return msg_id

    def _handle_response(self, envelope):
        msg_id = envelope.get("clientMsgId")
        if msg_id is None:
            self._fatal(ProtocolError("response missing clientMsgId"))
        pending = self.pending.pop(msg_id, None)
        if pending is None:
            if msg_id in self.seen_responses:
                self.duplicate_responses += 1
                self._fatal(ProtocolError("duplicate response clientMsgId"))
            self._fatal(ProtocolError("unknown response clientMsgId"))
        self._mark_seen(msg_id)
        if envelope["payloadType"] != pending.expected_response:
            self._fatal(ProtocolError("response payload type mismatch"))
        self.completed[msg_id] = (pending, envelope)
        self._prune(self.completed, self.max_completed)

    def _retry_after(self, value):
        if type(value) is int and value > 0:
            return value
        if type(value) is str and value.isdigit() and int(value) > 0:
            return int(value)
        return None

    def _handle_error(self, envelope):
        payload = envelope["payload"]
        code = payload.get("errorCode")
        if type(code) is not str or not code:
            self._fatal(ProtocolError("server error missing errorCode"))
        description = payload.get("description", "")
        if type(description) is not str:
            self._fatal(ProtocolError("server error description"))
        msg_id = envelope.get("clientMsgId")
        if msg_id is None:
            if len(self.pending) != 1:
                self._fatal(ProtocolError("ambiguous server error without clientMsgId"))
            msg_id = next(iter(self.pending))
        pending = self.pending.pop(msg_id, None)
        if pending is None:
            self._fatal(ProtocolError("unmatched server error clientMsgId"))
        if code == "BLOCKED_PAYLOAD_TYPE":
            retry_after = self._retry_after(payload.get("retryAfter"))
            if retry_after is None or retry_after > 86400:
                self._fatal(ProtocolError("invalid rate-limit retryAfter"))
            self.blocked_until[pending.request_type] = self.clock() + retry_after
            self.errors[msg_id] = (pending, envelope)
            self._prune(self.errors, self.max_completed)
            return
        error = ResponseError(f"server error {code}: {description}",
                              error_code=code, description=description,
                              request_type=pending.request_type)
        self.errors[msg_id] = (pending, envelope)
        self._prune(self.errors, self.max_completed)
        self._fatal(error)

    def _enqueue_event(self, envelope):
        payload = envelope["payload"]
        account = payload.get("ctidTraderAccountId")
        symbol = payload.get("symbolId")
        if self.session_account is None or account != self.session_account or                 symbol not in self.session_symbols:
            self._fatal(ProtocolError("spot event outside authenticated session scope"))
        if len(self.events) >= self.max_events:
            self._fatal(ProtocolError("event queue bound reached"))
        self.events.append(envelope)

    def pump_once(self, timeout=0.2):
        if self.failed or self.closed:
            raise self.failure or ProtocolError("router unavailable")
        self.transport.settimeout(max(.001, min(float(timeout), 1.0)))
        try:
            raw = self.transport.recv()
        except TimeoutError:
            return False
        except Exception:
            self.disconnected = True
            self._fatal(TransportError("transport disconnected"))
        try:
            envelope = decode_envelope(raw)
        except ProtocolError as exc:
            self._fatal(exc)
        kind = envelope["payloadType"]
        self.last_activity = self.clock()
        if kind == HEARTBEAT:
            return True
        if kind in (COMMON_ERROR, OA_ERROR):
            self._handle_error(envelope)
            return True
        if kind == SPOT_EVENT:
            self._enqueue_event(envelope)
            return True
        if kind in RESPONSE_TO_REQUEST:
            self._handle_response(envelope)
            return True
        self._fatal(ProtocolError("unexpected server payload type"))

    def wait(self, msg_id, timeout=None):
        while True:
            if msg_id in self.completed:
                _, envelope = self.completed.pop(msg_id)
                return envelope
            if msg_id in self.errors:
                pending, envelope = self.errors.pop(msg_id)
                code = envelope["payload"].get("errorCode")
                if code == "BLOCKED_PAYLOAD_TYPE":
                    retry_after = self._retry_after(envelope["payload"].get("retryAfter"))
                    raise RateLimitError(pending.request_type, retry_after)
                raise ResponseError(f"server error {code}",
                                    error_code=code,
                                    description=envelope["payload"].get("description", ""),
                                    request_type=pending.request_type)
            if self.failed:
                raise self.failure or ProtocolError("router failed")
            pending = self.pending.get(msg_id)
            if pending is None:
                raise ProtocolError("response timeout or unknown request")
            deadline = pending.deadline
            if timeout is not None:
                deadline = min(deadline, self.clock() + float(timeout))
            if self.clock() >= deadline:
                self.pending.pop(msg_id, None)
                raise ProtocolError("response timeout")
            self.pump_once(min(.2, max(.001, deadline - self.clock())))

    def request(self, request_type, payload, timeout=8.0):
        return self.wait(self.begin(request_type, payload, timeout))

    def send_heartbeat(self):
        if self.failed or self.closed:
            raise self.failure or ProtocolError("router unavailable")
        try:
            self.transport.send(encode_heartbeat())
        except Exception:
            self.disconnected = True
            self._fatal(TransportError("heartbeat transport failed"))
        self.last_activity = self.clock()
        return True

    def take_events(self):
        events = list(self.events)
        self.events.clear()
        return events

    def seed_events(self, events):
        if len(self.events) + len(events) > self.max_events:
            self._fatal(ProtocolError("reconnect event bound exceeded"))
        self.events.extend(events)

    def export_reconnect_state(self):
        state = {
            "pending": [dict(msg_id=item.msg_id, request_type=item.request_type,
                             payload=dict(item.payload),
                             remaining=max(.1, item.deadline - self.clock()))
                        for item in self.pending.values()],
            "completed": dict(self.completed),
            "errors": dict(self.errors),
            "events": list(self.events),
        }
        self.pending.clear()
        self.completed.clear()
        self.errors.clear()
        self.events.clear()
        return state

    def import_reconnect_state(self, state):
        self.completed.update(state.get("completed", {}))
        self.errors.update(state.get("errors", {}))
        self.seed_events(state.get("events", []))
        self._prune(self.completed, self.max_completed)
        self._prune(self.errors, self.max_completed)

    def close(self):
        self.closed = True
        self.failed = True
        if self.failure is None:
            self.failure = ProtocolError("router closed")
        try:
            self.transport.close()
        except Exception:
            pass
