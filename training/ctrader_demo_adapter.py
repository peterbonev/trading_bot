"""Isolated offline cTrader demo lifecycle adapter; no network or real orders.

Official message identifiers follow help.ctrader.com/open-api. This module
accepts only an injected mock transport with `network_access=False`; it cannot
contact a broker, authenticate with real credentials or submit a real order.
"""
from __future__ import annotations

import copy
from collections import deque
from dataclasses import asdict, dataclass
from decimal import Decimal, DecimalException, InvalidOperation, ROUND_HALF_UP
import fcntl
import json
import os
from pathlib import Path
import re

from demo_authorization import gate, status as authorization_status, validate as validate_authorization
from demo_execution_journal import canonical
from demo_position_reconciliation import need, pin, uint

# Official ProtoOAPayloadType values from the cTrader Open API documentation.
NEW_ORDER_REQ = 2106
CANCEL_ORDER_REQ = 2108
AMEND_ORDER_REQ = 2109
AMEND_POSITION_SLTP_REQ = 2110
CLOSE_POSITION_REQ = 2111
RECONCILE_REQ = 2124
RECONCILE_RES = 2125
EXECUTION_EVENT = 2126
COMMON_ERROR = 50
OA_ERROR_RES = 2142
HEARTBEAT = 51

# Official ProtoOAOrderType / ProtoOATradeSide / ProtoOAExecutionType /
# ProtoOADealStatus values verified from the Open API model messages.
ORDER_TYPE_MARKET = 1
TRADE_SIDE_BUY = 1
TRADE_SIDE_SELL = 2
EXEC_ORDER_ACCEPTED = 2
EXEC_ORDER_FILLED = 3
EXEC_ORDER_REPLACED = 4
EXEC_ORDER_CANCELLED = 5
EXEC_ORDER_EXPIRED = 6
EXEC_ORDER_REJECTED = 7
EXEC_ORDER_CANCEL_REJECTED = 8
EXEC_ORDER_PARTIAL_FILL = 11
DEAL_FILLED = 2
DEAL_PARTIALLY_FILLED = 3
DEAL_REJECTED = 4
DEAL_INTERNALLY_REJECTED = 5
DEAL_ERROR = 6
DEAL_MISSED = 7
ORDER_STATUS_ACCEPTED = 1
ORDER_STATUS_FILLED = 2
ORDER_STATUS_REJECTED = 3
ORDER_STATUS_EXPIRED = 4
ORDER_STATUS_CANCELLED = 5
POSITION_STATUS_OPEN = 1

ORDER_STATES = {"PENDING", "ACCEPTED", "PARTIAL", "FILLED", "REJECTED", "CANCELLED", "UNKNOWN"}
UNRESOLVED_ORDER_STATES = {"PENDING", "ACCEPTED", "PARTIAL", "UNKNOWN"}
JOURNAL_RECORD_LIMIT = 65536


class CTraderDemoProtocolError(ValueError):
    """Malformed, unmatched or unsafe cTrader demo protocol state."""


def _decimal(value, *, positive=True, nonnegative=False):
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, (int, float, str)) and not isinstance(value, bool):
        try:
            result = Decimal(str(value))
        except InvalidOperation:
            raise ValueError("invalid decimal") from None
    else:
        raise ValueError("invalid decimal")
    need(result.is_finite(), "non-finite decimal")
    if positive:
        need(result > 0, "positive decimal required")
    elif nonnegative:
        need(result >= 0, "nonnegative decimal required")
    return result


def _within(a, b, tolerance="1e-8"):
    return abs(a - b) <= Decimal(tolerance) * max(Decimal(1), abs(a), abs(b))


def _price_text(contract, value):
    return f"{_decimal(value):.{contract.digits}f}"


def _optional_price(contract, value):
    if value is None or (isinstance(value, (int, float)) and not isinstance(value, bool) and
                         value == 0):
        return None
    return contract.validate_price(value)


def _reason_text(value, default="REJECTED"):
    text = default if value is None else str(value)
    return text[:512] if text else default


@dataclass(frozen=True)
class DemoContract:
    """Explicit mock broker contract profile; never inferred from OHLC."""
    symbol: str
    symbol_id: int
    digits: int
    tick_size: str
    min_volume: int
    max_volume: int
    volume_step: int
    base_units_per_lot: str
    max_leverage: int
    min_stop_distance: str

    def __post_init__(self):
        need(type(self.symbol) is str and bool(self.symbol.strip()), "contract symbol")
        need(uint(self.symbol_id), "contract symbol id")
        need(type(self.digits) is int and not isinstance(self.digits, bool) and
             0 <= self.digits <= 5, "contract digits")
        tick = _decimal(self.tick_size)
        quantum = Decimal(1).scaleb(-self.digits)
        need(tick % quantum == 0, "contract tick size precision")
        for name in ("min_volume", "max_volume", "volume_step"):
            value = getattr(self, name)
            need(type(value) is int and not isinstance(value, bool) and value > 0, name)
        need(self.min_volume <= self.max_volume and self.volume_step <= self.max_volume,
             "contract volume bounds")
        need(self.min_volume % self.volume_step == 0, "contract minimum volume step")
        need(self.max_volume % self.volume_step == 0, "contract maximum volume step")
        _decimal(self.base_units_per_lot)
        need(type(self.max_leverage) is int and not isinstance(self.max_leverage, bool) and
             1 <= self.max_leverage <= 1000, "contract max leverage")
        stop = _decimal(self.min_stop_distance, nonnegative=True)
        need(stop % tick == 0, "contract minimum stop alignment")

    @property
    def tick(self):
        return Decimal(self.tick_size)

    @property
    def stop_distance(self):
        return Decimal(self.min_stop_distance)

    @property
    def lot_size(self):
        return Decimal(self.base_units_per_lot)

    def quantity(self, volume):
        return Decimal(volume) / Decimal(100)

    def exposure(self, volume, reference_price):
        return self.quantity(volume) * self.lot_size * reference_price

    def margin(self, volume, reference_price, leverage):
        return self.exposure(volume, reference_price) / Decimal(leverage)

    def validate_price(self, value):
        parsed = _decimal(value)
        need(parsed % self.tick == 0, "price tick alignment")
        need(max(0, -parsed.as_tuple().exponent) <= self.digits, "price digits")
        return parsed


class DurableLifecycleLog:
    """Append-only fsync hash chain; replay refuses torn or altered records."""

    def __init__(self, path=None):
        self.path = None if path is None else Path(path)
        self.records = []
        self.head = "0" * 64
        self._size = 0
        if self.path is not None:
            if self.path.exists():
                need(self.path.is_file() and not self.path.is_symlink(), "journal path")
                self._replay()
            else:
                self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)

    def _replay(self):
        size = 0
        with self.path.open("rb") as handle:
            for line in handle:
                need(line.endswith(b"\n") and 0 < len(line) <= JOURNAL_RECORD_LIMIT,
                     "torn or oversized journal record")
                size += len(line)
                row = json.loads(line)
                need(isinstance(row, dict) and
                     set(row) == {"seq", "prev", "kind", "payload", "hash"},
                     "journal record schema")
                need(type(row["seq"]) is int and not isinstance(row["seq"], bool) and
                     row["seq"] == len(self.records) + 1 and row["prev"] == self.head,
                     "journal sequence/chain")
                body = {key: row[key] for key in ("seq", "prev", "kind", "payload")}
                need(pin(body) == row["hash"], "journal record hash")
                self.records.append(row)
                self.head = row["hash"]
            need(os.fstat(handle.fileno()).st_size == size, "journal changed during replay")
        self._size = size

    def append(self, kind, payload):
        need(type(kind) is str and kind, "journal kind")
        seq = len(self.records) + 1
        body = {"seq": seq, "prev": self.head, "kind": kind, "payload": payload}
        row = dict(body, hash=pin(body))
        raw = canonical(row) + b"\n"
        need(len(raw) <= JOURNAL_RECORD_LIMIT, "journal record size")
        if self.path is not None:
            existed = self.path.exists()
            flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(self.path, flags, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                current = os.fstat(fd).st_size
                need(current == self._size, "concurrent journal modification")
                need(os.write(fd, raw) == len(raw), "short journal write")
                os.fsync(fd)
                self._size = current + len(raw)
            finally:
                os.close(fd)
            if not existed:
                directory = os.open(str(self.path.parent), os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
        self.records.append(row)
        self.head = row["hash"]
        return seq


class MockCTraderDemoTransport:
    """Deterministic broker double using cTrader payload names and IDs.

    There is no socket, URL, OAuth token or network path in this class.
    """
    environment = "MOCK_CTRADER_DEMO"
    network_access = False
    is_live = False

    def __init__(self, *, account_id, broker, account_alias, contracts, fill_prices):
        need(uint(account_id) and type(broker) is str and broker.strip() and
             type(account_alias) is str and account_alias.strip(), "mock account identity")
        need(isinstance(contracts, dict) and contracts and
             all(isinstance(item, DemoContract) and symbol == item.symbol
                 for symbol, item in contracts.items()), "mock contracts")
        need(len({item.symbol_id for item in contracts.values()}) == len(contracts),
             "mock symbol ids unique")
        need(isinstance(fill_prices, dict) and set(fill_prices) == set(contracts),
             "mock fill price scope")
        self.account_id = account_id
        self.broker = broker
        self.account_alias = account_alias
        self.contracts = dict(contracts)
        self.fill_prices = {}
        self.close_prices = {}
        for symbol, value in fill_prices.items():
            self.fill_prices[symbol] = contracts[symbol].validate_price(value)
            self.close_prices[symbol] = self.fill_prices[symbol]
        self.sent = []
        self.incoming = deque()
        self.disconnected = False
        self.disconnect_on_amend = False
        self.orders = {}
        self.positions = {}
        self.by_client_order = {}
        self.behaviors = {}
        self.next_order_id = 1000
        self.next_deal_id = 5000
        self.next_position_id = 7000
        self.clock_ms = 1_000_000

    def contract(self, symbol):
        return self.contracts.get(symbol)

    def queue_behavior(self, client_order_id, behavior):
        need(isinstance(client_order_id, str) and client_order_id and
             behavior in {"accept_fill", "accept_partial", "accept_only",
                         "reject", "silent", "disconnect"},
             "mock order behavior")
        self.behaviors[client_order_id] = behavior

    def set_disconnected(self, value):
        need(type(value) is bool, "disconnect flag")
        self.disconnected = value

    def set_disconnect_on_amend(self, value):
        need(type(value) is bool, "disconnect-on-amend flag")
        self.disconnect_on_amend = value

    def set_close_price(self, symbol, value):
        need(symbol in self.contracts, "mock close symbol")
        self.close_prices[symbol] = self.contracts[symbol].validate_price(value)

    def reconnect(self):
        self.disconnected = False

    def inject(self, payload_type, payload, client_msg_id=None):
        message = {"payloadType": payload_type, "payload": copy.deepcopy(payload)}
        if client_msg_id is not None:
            need(type(client_msg_id) is str and bool(client_msg_id), "clientMsgId")
            message["clientMsgId"] = client_msg_id
        self.incoming.append(message)

    def poll(self):
        if self.disconnected:
            raise ConnectionError("mock cTrader demo transport disconnected")
        if not self.incoming:
            return None
        return self.incoming.popleft()

    def _timestamp(self):
        self.clock_ms += 1
        return self.clock_ms

    def _enqueue_execution(self, payload):
        self.incoming.append({"payloadType": EXECUTION_EVENT, "payload": payload})

    def _public_order(self, order):
        return {key: copy.deepcopy(value) for key, value in order.items() if not key.startswith("_")}

    def _contract_by_id(self, symbol_id):
        matches = [item for item in self.contracts.values() if item.symbol_id == symbol_id]
        need(len(matches) == 1, "mock symbol id")
        return matches[0]

    def _opposite_side(self, side):
        return TRADE_SIDE_SELL if side == TRADE_SIDE_BUY else TRADE_SIDE_BUY

    def _broker_fill(self, order, filled_volume, fill_price, *, partial):
        contract = self._contract_by_id(order["tradeData"]["symbolId"])
        need(type(filled_volume) is int and filled_volume > 0 and
             order["executedVolume"] + filled_volume <= order["tradeData"]["volume"],
             "mock fill volume")
        filled_volume = int(filled_volume)
        price_value = contract.validate_price(fill_price)
        order["executedVolume"] += filled_volume
        order["orderStatus"] = (ORDER_STATUS_ACCEPTED if order["executedVolume"] <
                                order["tradeData"]["volume"] else ORDER_STATUS_FILLED)
        if "_positionId" not in order:
            position_id = self.next_position_id
            self.next_position_id += 1
            order["_positionId"] = position_id
            self.positions[position_id] = {
                "positionId": position_id,
                "tradeData": {"symbolId": order["tradeData"]["symbolId"],
                              "volume": filled_volume,
                              "tradeSide": order["tradeData"]["tradeSide"]},
                "positionStatus": POSITION_STATUS_OPEN,
                "price": float(price_value),
                "stopLoss": None,
                "takeProfit": None,
            }
        else:
            position = self.positions[order["_positionId"]]
            old_volume = position["tradeData"]["volume"]
            old_price = contract.validate_price(position["price"])
            average = ((old_price * Decimal(old_volume) + price_value * Decimal(filled_volume)) /
                       Decimal(old_volume + filled_volume))
            tick_price = ((average / contract.tick).quantize(Decimal("1"), rounding=ROUND_HALF_UP) *
                          contract.tick)
            position["price"] = float(tick_price)
            position["tradeData"]["volume"] = old_volume + filled_volume
        position = self.positions[order["_positionId"]]
        deal_id = self.next_deal_id
        self.next_deal_id += 1
        timestamp = self._timestamp()
        deal = {
            "dealId": deal_id,
            "orderId": order["orderId"],
            "positionId": position["positionId"],
            "volume": order["tradeData"]["volume"],
            "filledVolume": filled_volume,
            "symbolId": order["tradeData"]["symbolId"],
            "createTimestamp": timestamp,
            "executionTimestamp": timestamp,
            "executionPrice": float(price_value),
            "tradeSide": order["tradeData"]["tradeSide"],
            "dealStatus": DEAL_PARTIALLY_FILLED if partial else DEAL_FILLED,
        }
        self._enqueue_execution({
            "ctidTraderAccountId": self.account_id,
            "executionType": EXEC_ORDER_PARTIAL_FILL if partial else EXEC_ORDER_FILLED,
            "order": self._public_order(order),
            "deal": deal,
            "position": copy.deepcopy(position),
        })
        return deal

    def fill_remaining(self, client_order_id, fill_price=None):
        need(client_order_id in self.by_client_order, "mock order identity")
        order = self.orders[self.by_client_order[client_order_id]]
        remaining = order["tradeData"]["volume"] - order["executedVolume"]
        need(remaining > 0, "mock order already filled")
        if fill_price is None:
            symbol = self._contract_by_id(order["tradeData"]["symbolId"]).symbol
            fill_price = self.fill_prices[symbol]
        return self._broker_fill(order, remaining, fill_price, partial=False)

    def _on_new_order(self, payload):
        required = {"ctidTraderAccountId", "symbolId", "orderType", "tradeSide",
                    "volume", "clientOrderId"}
        need(required <= set(payload) and payload["ctidTraderAccountId"] == self.account_id,
             "mock NewOrderReq fields")
        need("stopLoss" not in payload and "takeProfit" not in payload,
             "market order must not carry absolute SL/TP")
        contract = self._contract_by_id(payload["symbolId"])
        need(payload["orderType"] == ORDER_TYPE_MARKET and
             payload["tradeSide"] in (TRADE_SIDE_BUY, TRADE_SIDE_SELL), "mock order type/side")
        volume = payload["volume"]
        need(type(volume) is int and not isinstance(volume, bool) and
             contract.min_volume <= volume <= contract.max_volume and
             volume % contract.volume_step == 0, "mock order volume")
        client_order_id = payload["clientOrderId"]
        need(type(client_order_id) is str and client_order_id and
             client_order_id not in self.by_client_order, "mock clientOrderId")
        order_id = self.next_order_id
        self.next_order_id += 1
        order = {
            "orderId": order_id,
            "clientOrderId": client_order_id,
            "tradeData": {"symbolId": payload["symbolId"], "volume": volume,
                          "tradeSide": payload["tradeSide"]},
            "orderType": payload["orderType"],
            "orderStatus": ORDER_STATUS_ACCEPTED,
            "executedVolume": 0,
        }
        self.orders[order_id] = order
        self.by_client_order[client_order_id] = order_id
        behavior = self.behaviors.get(client_order_id, "accept_fill")
        if behavior == "disconnect":
            self.disconnected = True
            raise ConnectionError("mock demo disconnect during order send")
        if behavior == "reject":
            order["orderStatus"] = ORDER_STATUS_REJECTED
            self._enqueue_execution({
                "ctidTraderAccountId": self.account_id,
                "executionType": EXEC_ORDER_REJECTED,
                "errorCode": "ORDER_REJECTED",
                "order": self._public_order(order),
            })
            return
        if behavior == "silent":
            return
        self._enqueue_execution({
            "ctidTraderAccountId": self.account_id,
            "executionType": EXEC_ORDER_ACCEPTED,
            "order": self._public_order(order),
        })
        if behavior == "accept_only":
            return
        if behavior == "accept_partial":
            partial = (volume // 2 // contract.volume_step) * contract.volume_step
            if partial <= 0 or partial >= volume:
                partial = volume
            self._broker_fill(order, partial, self.fill_prices[contract.symbol],
                              partial=partial < volume)
        else:
            self._broker_fill(order, volume, self.fill_prices[contract.symbol], partial=False)

    def _on_cancel(self, payload):
        need(set(payload) == {"ctidTraderAccountId", "orderId"} and
             payload["ctidTraderAccountId"] == self.account_id and
             uint(payload["orderId"]), "CancelOrderReq fields")
        order = self.orders.get(payload["orderId"])
        if order is None or order["orderStatus"] != ORDER_STATUS_ACCEPTED or order["executedVolume"]:
            self._enqueue_execution({
                "ctidTraderAccountId": self.account_id,
                "executionType": EXEC_ORDER_CANCEL_REJECTED,
                "errorCode": "ORDER_NOT_CANCELLABLE",
                "order": None if order is None else self._public_order(order),
            })
            return
        order["orderStatus"] = ORDER_STATUS_CANCELLED
        self._enqueue_execution({
            "ctidTraderAccountId": self.account_id,
            "executionType": EXEC_ORDER_CANCELLED,
            "order": self._public_order(order),
        })

    def _on_amend_sltp(self, payload):
        required = {"ctidTraderAccountId", "positionId", "stopLoss", "takeProfit"}
        need(required <= set(payload) and payload["ctidTraderAccountId"] == self.account_id and
             uint(payload["positionId"]), "AmendPositionSLTPReq fields")
        position = self.positions.get(payload["positionId"])
        need(position is not None, "mock position identity")
        contract = self._contract_by_id(position["tradeData"]["symbolId"])
        sl = contract.validate_price(payload["stopLoss"])
        tp = contract.validate_price(payload["takeProfit"])
        entry = contract.validate_price(position["price"])
        side = position["tradeData"]["tradeSide"]
        old_sl = _optional_price(contract, position.get("stopLoss"))
        if side == TRADE_SIDE_BUY:
            need(sl < entry < tp and entry - sl >= contract.stop_distance and
                 tp - entry >= contract.stop_distance, "mock long protection geometry")
            if old_sl is not None:
                need(entry - sl <= entry - old_sl, "mock risk widening forbidden")
        else:
            need(tp < entry < sl and sl - entry >= contract.stop_distance and
                 entry - tp >= contract.stop_distance, "mock short protection geometry")
            if old_sl is not None:
                need(sl - entry <= old_sl - entry, "mock risk widening forbidden")
        position["stopLoss"] = float(sl)
        position["takeProfit"] = float(tp)
        self._enqueue_execution({
            "ctidTraderAccountId": self.account_id,
            "executionType": EXEC_ORDER_REPLACED,
            "position": copy.deepcopy(position),
        })

    def _on_close(self, payload):
        required = {"ctidTraderAccountId", "positionId", "volume"}
        need(required <= set(payload) and payload["ctidTraderAccountId"] == self.account_id and
             uint(payload["positionId"]), "ClosePositionReq fields")
        position = self.positions.get(payload["positionId"])
        need(position is not None, "mock position identity")
        volume = payload["volume"]
        need(type(volume) is int and not isinstance(volume, bool) and
             0 < volume <= position["tradeData"]["volume"], "mock close volume")
        contract = self._contract_by_id(position["tradeData"]["symbolId"])
        close_price = self.close_prices[contract.symbol]
        close_order_id = self.next_order_id
        self.next_order_id += 1
        self.orders[close_order_id] = {
            "orderId": close_order_id,
            "clientOrderId": f"close-{position['positionId']}-{close_order_id}",
            "tradeData": {"symbolId": position["tradeData"]["symbolId"],
                          "volume": volume,
                          "tradeSide": self._opposite_side(position["tradeData"]["tradeSide"])},
            "orderType": ORDER_TYPE_MARKET,
            "orderStatus": ORDER_STATUS_FILLED,
            "executedVolume": volume,
        }
        deal_id = self.next_deal_id
        self.next_deal_id += 1
        timestamp = self._timestamp()
        deal = {
            "dealId": deal_id,
            "orderId": close_order_id,
            "positionId": position["positionId"],
            "volume": volume,
            "filledVolume": volume,
            "symbolId": position["tradeData"]["symbolId"],
            "createTimestamp": timestamp,
            "executionTimestamp": timestamp,
            "executionPrice": float(close_price),
            "tradeSide": self._opposite_side(position["tradeData"]["tradeSide"]),
            "dealStatus": DEAL_FILLED,
            "closePositionDetail": {
                "entryPrice": position["price"],
                "commission": 0,
                "swap": 0,
                "closedVolume": volume,
            },
        }
        remaining = position["tradeData"]["volume"] - volume
        if remaining:
            position["tradeData"]["volume"] = remaining
        else:
            self.positions.pop(position["positionId"], None)
        event = {
            "ctidTraderAccountId": self.account_id,
            "executionType": EXEC_ORDER_FILLED,
            "deal": deal,
        }
        if remaining:
            event["position"] = copy.deepcopy(position)
        self._enqueue_execution(event)

    def _on_reconcile(self, payload):
        need(set(payload) == {"ctidTraderAccountId", "returnProtectionOrders"} and
             payload["ctidTraderAccountId"] == self.account_id and
             payload["returnProtectionOrders"] is False, "ReconcileReq fields")
        active_orders = [self._public_order(order) for order in self.orders.values()
                         if order["orderStatus"] in (ORDER_STATUS_ACCEPTED, ORDER_STATUS_FILLED) and
                         order["executedVolume"] < order["tradeData"]["volume"]]
        self.incoming.append({"payloadType": RECONCILE_RES, "payload": {
            "ctidTraderAccountId": self.account_id,
            "position": [copy.deepcopy(item) for item in self.positions.values()],
            "order": active_orders,
            "returnProtectionOrders": False,
        }})

    def send(self, message):
        if self.disconnected:
            raise ConnectionError("mock cTrader demo transport disconnected")
        need(isinstance(message, dict) and type(message.get("payloadType")) is int and
             isinstance(message.get("payload"), dict), "demo message envelope")
        self.sent.append(json.loads(json.dumps(message)))
        kind = message["payloadType"]
        payload = message["payload"]
        if kind == NEW_ORDER_REQ:
            self._on_new_order(payload)
        elif kind == CANCEL_ORDER_REQ:
            self._on_cancel(payload)
        elif kind == AMEND_POSITION_SLTP_REQ:
            if self.disconnect_on_amend:
                self.disconnect_on_amend = False
                self.disconnected = True
                raise ConnectionError("mock demo disconnect during protection amend")
            self._on_amend_sltp(payload)
        elif kind == CLOSE_POSITION_REQ:
            self._on_close(payload)
        elif kind == RECONCILE_REQ:
            self._on_reconcile(payload)
        else:
            raise ValueError("unsupported mock cTrader demo request")
        return {"sent": True}


class CTraderDemoAdapter:
    """Offline cTrader demo lifecycle boundary with no network authority."""

    def __init__(self, transport, authorization=None, *, journal_path=None):
        need(isinstance(transport, MockCTraderDemoTransport) and
             getattr(transport, "environment", None) == "MOCK_CTRADER_DEMO" and
             getattr(transport, "network_access", None) is False and
             getattr(transport, "is_live", None) is False and
             type(getattr(transport, "broker", None)) is str and transport.broker.strip() and
             type(getattr(transport, "account_alias", None)) is str and transport.account_alias.strip() and
             uint(getattr(transport, "account_id", None)),
             "mock-only cTrader demo transport required")
        self.transport = transport
        self._authorization = None if authorization is None else copy.deepcopy(authorization)
        try:
            self._authorization_pin = (None if self._authorization is None else
                                       pin(self._authorization))
        except (TypeError, ValueError):
            self._authorization_pin = "INVALID"
        self.log = DurableLifecycleLog(journal_path)
        self.orders = {}
        self.positions = {}
        self.settlements = []
        self.freeze_reasons = []
        self.consecutive_losses = 0
        self.next_order_seq = 1
        self.broker_order_map = {}
        self.client_order_map = {}
        self.last_reconcile_status = None
        self.restart_reconcile_required = False
        scope = {
            "schema": "TBCTRADERDEMOJOURNAL01",
            "environment": transport.environment,
            "broker": transport.broker,
            "account_alias": transport.account_alias,
            "identity_pin": pin({
                "account_id": transport.account_id,
                "contracts": {symbol: asdict(item)
                              for symbol, item in sorted(transport.contracts.items())},
            }),
        }
        if not self.log.records:
            self.log.append("SCOPE", scope)
        else:
            need(self.log.records[0]["kind"] == "SCOPE" and
                 self.log.records[0]["payload"] == scope,
                 "journal scope mismatch")
            need(all(record["kind"] != "SCOPE" for record in self.log.records[1:]),
                 "duplicate journal scope")
        for record in self.log.records[1:]:
            self._apply_record(record["kind"], record["payload"])
        self.restart_reconcile_required = bool(
            self.positions or
            any(order["state"] in UNRESOLVED_ORDER_STATES for order in self.orders.values()))
        if (self.consecutive_losses >= 3 and
                "THREE_CONSECUTIVE_LOSSES" not in self.freeze_reasons):
            # Recover a crash between the third losing close and its freeze record.
            self._append("FREEZE", {"reason": "THREE_CONSECUTIVE_LOSSES",
                                     "detail": "recovered from consecutive losses"})
        if (any(order["state"] == "UNKNOWN" for order in self.orders.values()) and
                "BROKER_STATE_UNEXPLAINED" not in self.freeze_reasons):
            self._append("FREEZE", {"reason": "BROKER_STATE_UNEXPLAINED",
                                     "detail": "recovered unknown order state"})
        if (any(position["protection_pending"] for position in self.positions.values()) and
                "PROTECTION_PENDING" not in self.freeze_reasons):
            self._append("FREEZE", {"reason": "PROTECTION_PENDING",
                                     "detail": "recovered pending protection request"})
        elif (any(not position["protected"] for position in self.positions.values()) and
              "PROTECTION_REQUIRED" not in self.freeze_reasons):
            self._append("FREEZE", {"reason": "PROTECTION_REQUIRED",
                                     "detail": "recovered unprotected position"})

    @property
    def frozen(self):
        return self.freeze_reasons[0] if self.freeze_reasons else None

    @property
    def authorization(self):
        return None if self._authorization is None else copy.deepcopy(self._authorization)

    def _result(self, status, **fields):
        return dict({"status": status, "order_authorized": False,
                     "execution_qualified": False, "source_authenticated": False,
                     "production_qualified": False}, **fields)

    def _base_auth(self, now_ms):
        current = self._authorization
        if current is None:
            return False, "AUTHORIZATION_REQUIRED", None
        try:
            unchanged = self._authorization_pin == pin(current)
        except (TypeError, ValueError):
            unchanged = False
        if not unchanged:
            return False, "AUTHORIZATION_INVALID", None
        try:
            valid = validate_authorization(current, now_ms)
        except ValueError:
            return False, "AUTHORIZATION_INVALID", None
        if valid["broker"] != self.transport.broker or \
                valid["account_alias"] != self.transport.account_alias:
            return False, "AUTHORIZATION_INVALID", None
        # gate() revalidates the strict TBDEMOAUTH01 schema and rejects the
        # derived `pin` field returned by validate(), so keep the raw record.
        return True, "DEMO_METADATA_ALLOWED", current

    def _append(self, kind, payload):
        self.log.append(kind, payload)
        self._apply_record(kind, payload)

    def _add_freeze(self, reason, detail=""):
        if reason not in self.freeze_reasons:
            text = "" if detail is None else str(detail)
            self._append("FREEZE", {"reason": reason, "detail": text[:512]})

    def _remove_freeze(self, reason):
        if reason in self.freeze_reasons:
            self._append("UNFREEZE", {"reason": reason})

    def _apply_record(self, kind, payload):
        if kind == "INTENT":
            seq = payload["order_seq"]
            need(uint(seq) and seq not in self.orders and
                 payload["client_order_id"] not in self.client_order_map,
                 "lifecycle intent identity")
            order = {
                "order_seq": seq,
                "client_order_id": payload["client_order_id"],
                "symbol": payload["symbol"],
                "side": payload["side"],
                "volume": payload["volume"],
                "filled_volume": 0,
                "state": "PENDING",
                "broker_order_id": None,
                "position_id": None,
                "fills": [],
                "sl": Decimal(payload["sl"]),
                "tp": Decimal(payload["tp"]),
                "reference_price": Decimal(payload["reference_price"]),
                "leverage": payload["leverage"],
                "message": payload["message"],
                "rejection_reason": None,
            }
            self.orders[seq] = order
            self.client_order_map[payload["client_order_id"]] = seq
            self.next_order_seq = max(self.next_order_seq, seq + 1)
        elif kind == "ACK_ACCEPT":
            order = self.orders[payload["order_seq"]]
            if order["state"] in {"PENDING", "UNKNOWN"}:
                order["state"] = "ACCEPTED"
            else:
                need(order["state"] in {"ACCEPTED", "PARTIAL", "FILLED"},
                     "invalid accept transition")
            broker_id = payload["broker_order_id"]
            need(uint(broker_id), "broker order id")
            if order["broker_order_id"] is not None:
                need(order["broker_order_id"] == broker_id, "broker order id conflict")
            prior_seq = self.broker_order_map.get(broker_id)
            need(prior_seq is None or prior_seq == payload["order_seq"],
                 "broker order map conflict")
            order["broker_order_id"] = broker_id
            self.broker_order_map[broker_id] = payload["order_seq"]
        elif kind == "ACK_REJECT":
            order = self.orders[payload["order_seq"]]
            need(order["filled_volume"] == 0, "cannot reject a filled order")
            if order["state"] != "REJECTED":
                need(order["state"] in {"PENDING", "ACCEPTED", "UNKNOWN"},
                     "invalid reject transition")
                order["state"] = "REJECTED"
            order["rejection_reason"] = _reason_text(payload.get("reason"), "REJECTED")
        elif kind == "ACK_UNKNOWN":
            order = self.orders[payload["order_seq"]]
            need(order["state"] in {"PENDING", "UNKNOWN"},
                 "invalid unknown transition")
            order["state"] = "UNKNOWN"
        elif kind == "FILL":
            order = self.orders[payload["order_seq"]]
            deal_id = payload["deal_id"]
            need(uint(deal_id), "deal identity")
            existing = [fill for fill in order["fills"] if fill["deal_id"] == deal_id]
            if existing:
                fill = existing[0]
                need(fill["filled_volume"] == payload["filled_volume"] and
                     fill["price"] == payload["price"] and
                     fill["position_id"] == payload["position_id"] and
                     fill["deal_status"] == payload["deal_status"],
                     "conflicting duplicate deal")
                return
            need(order["state"] in {"ACCEPTED", "PARTIAL", "UNKNOWN"},
                 "fill requires accepted or unknown order")
            filled = payload["filled_volume"]
            need(type(filled) is int and not isinstance(filled, bool) and filled > 0 and
                 order["filled_volume"] + filled <= order["volume"], "fill volume")
            if payload["deal_status"] == DEAL_PARTIALLY_FILLED:
                need(order["filled_volume"] + filled < order["volume"],
                     "partial fill completed order")
            else:
                need(payload["deal_status"] == DEAL_FILLED and
                     order["filled_volume"] + filled == order["volume"],
                     "filled execution volume mismatch")
            price_value = _decimal(payload["price"])
            position_id = payload["position_id"]
            need(uint(position_id), "position identity")
            if order["position_id"] is not None:
                need(order["position_id"] == position_id, "position identity conflict")
            order["position_id"] = position_id
            order["fills"].append({
                "deal_id": deal_id,
                "filled_volume": filled,
                "price": payload["price"],
                "position_id": position_id,
                "deal_status": payload["deal_status"],
            })
            order["filled_volume"] += filled
            order["state"] = "FILLED" if order["filled_volume"] == order["volume"] else "PARTIAL"
            position_side = "LONG" if order["side"] == "BUY" else "SHORT"
            position = self.positions.get(position_id)
            if position is None:
                self.positions[position_id] = {
                    "position_id": position_id,
                    "symbol": order["symbol"],
                    "side": position_side,
                    "volume": filled,
                    "entry_price": price_value,
                    "sl": None,
                    "tp": None,
                    "target_sl": order["sl"],
                    "target_tp": order["tp"],
                    "leverage": order["leverage"],
                    "protected": False,
                    "protection_pending": False,
                }
            else:
                need(position["symbol"] == order["symbol"] and
                     position["side"] == position_side, "position contract conflict")
                need(position["target_sl"] == order["sl"] and
                     position["target_tp"] == order["tp"],
                     "protection target conflict")
                total = Decimal(position["volume"]) + Decimal(filled)
                average = (
                    position["entry_price"] * Decimal(position["volume"]) +
                    price_value * Decimal(filled)) / total
                contract = self.transport.contract(order["symbol"])
                position["entry_price"] = (
                    (average / contract.tick).quantize(Decimal("1"), rounding=ROUND_HALF_UP) *
                    contract.tick)
                position["volume"] += filled
        elif kind == "CANCEL_CONFIRMED":
            order = self.orders[payload["order_seq"]]
            if order["state"] == "CANCELLED":
                return
            need(order["state"] == "ACCEPTED" and order["filled_volume"] == 0,
                 "only unfilled accepted orders may be cancelled")
            order["state"] = "CANCELLED"
        elif kind == "PROTECTION_INTENT":
            position = self.positions[payload["position_id"]]
            order = self.orders[payload["order_seq"]]
            need(order["position_id"] == payload["position_id"],
                 "protection order identity")
            need(not position["protected"], "protection intent for protected position")
            contract = self.transport.contract(position["symbol"])
            current_risk = (None if position["sl"] is None else
                            abs(position["entry_price"] - position["sl"]))
            sl, tp = self._validate_protection(
                contract, position["side"], position["entry_price"],
                payload["sl"], payload["tp"], current_sl=current_risk)
            need(position["target_sl"] == sl and position["target_tp"] == tp,
                 "protection target mismatch")
            position["target_sl"] = sl
            position["target_tp"] = tp
            position["protection_pending"] = True
        elif kind == "PROTECTION_CHANGE":
            position = self.positions[payload["position_id"]]
            contract = self.transport.contract(position["symbol"])
            current_risk = (None if position["sl"] is None else
                            abs(position["entry_price"] - position["sl"]))
            sl, tp = self._validate_protection(
                contract, position["side"], position["entry_price"],
                payload["sl"], payload["tp"], current_sl=current_risk)
            if position["protection_pending"]:
                need(_within(sl, position["target_sl"]) and
                     _within(tp, position["target_tp"]),
                     "protection acknowledgement mismatch")
            position["sl"] = sl
            position["tp"] = tp
            position["target_sl"] = sl
            position["target_tp"] = tp
            position["protected"] = True
            position["protection_pending"] = False
        elif kind == "CLOSE_FILL":
            position_id = payload["position_id"]
            position = self.positions[position_id]
            need(payload.get("side", position["side"]) == position["side"],
                 "close position side")
            deal_id = payload["deal_id"]
            need(not any(item["deal_id"] == deal_id for item in self.settlements),
                 "duplicate settlement deal")
            volume = payload["filled_volume"]
            need(type(volume) is int and not isinstance(volume, bool) and
                 0 < volume <= position["volume"], "close volume")
            close_price = _decimal(payload["price"])
            contract = self.transport.contract(position["symbol"])
            quantity = contract.quantity(volume)
            direction = Decimal(1) if position["side"] == "LONG" else Decimal(-1)
            gross = ((close_price - position["entry_price"]) * contract.lot_size *
                     quantity * direction)
            commission = _decimal(payload.get("commission", "0"), positive=False, nonnegative=True)
            swap = _decimal(payload.get("swap", "0"), positive=False, nonnegative=True)
            net = gross - commission - swap
            position["volume"] -= volume
            if position["volume"] == 0:
                self.positions.pop(position_id)
            self.settlements.append({
                "position_id": position_id,
                "deal_id": deal_id,
                "filled_volume": volume,
                "symbol": position["symbol"],
                "side": position["side"],
                "price": _price_text(contract, close_price),
                "gross": str(gross),
                "commission": str(commission),
                "swap": str(swap),
                "net": str(net),
            })
            if net < 0:
                self.consecutive_losses += 1
            else:
                self.consecutive_losses = 0
        elif kind == "FREEZE":
            reason = payload["reason"]
            need(type(reason) is str and reason, "freeze reason")
            if reason not in self.freeze_reasons:
                self.freeze_reasons.append(reason)
        elif kind == "UNFREEZE":
            reason = payload["reason"]
            if reason in self.freeze_reasons:
                self.freeze_reasons.remove(reason)
        elif kind == "OPERATOR_REVIEW":
            need(isinstance(payload, dict) and
                 set(payload) == {"confirmation_sha256", "removed_freezes"} and
                 type(payload["confirmation_sha256"]) is str and
                 len(payload["confirmation_sha256"]) == 64 and
                 all(c in "0123456789abcdef" for c in payload["confirmation_sha256"]) and
                 type(payload["removed_freezes"]) is list and
                 all(type(item) is str and item for item in payload["removed_freezes"]),
                 "operator review record")
        else:
            raise CTraderDemoProtocolError("unknown lifecycle journal kind")
        if kind in {"INTENT", "ACK_ACCEPT", "ACK_REJECT", "ACK_UNKNOWN", "FILL",
                    "CANCEL_CONFIRMED", "PROTECTION_INTENT", "PROTECTION_CHANGE",
                    "CLOSE_FILL"}:
            self.last_reconcile_status = None

    def _validate_protection(self, contract, side, entry, sl, tp, current_sl=None):
        sl = contract.validate_price(sl)
        tp = contract.validate_price(tp)
        entry = _decimal(entry)
        if side in ("BUY", "LONG"):
            need(sl < entry < tp, "long protection geometry")
            need(entry - sl >= contract.stop_distance and tp - entry >= contract.stop_distance,
                 "long minimum stop distance")
            if current_sl is not None:
                need(entry - sl <= Decimal(current_sl), "risk widening forbidden")
        else:
            need(tp < entry < sl, "short protection geometry")
            need(sl - entry >= contract.stop_distance and entry - tp >= contract.stop_distance,
                 "short minimum stop distance")
            if current_sl is not None:
                need(sl - entry <= Decimal(current_sl), "risk widening forbidden")
        return sl, tp

    def _projected_totals(self, contract, volume, reference_price, leverage):
        exposure = Decimal(0)
        margin = Decimal(0)
        symbol_quantity = Decimal(0)
        for position in self.positions.values():
            position_contract = self.transport.contract(position["symbol"])
            need(isinstance(position_contract, DemoContract), "position contract metadata")
            quantity = position_contract.quantity(position["volume"])
            position_exposure = position_contract.exposure(position["volume"], position["entry_price"])
            position_margin = position_exposure / Decimal(position["leverage"])
            exposure += position_exposure
            margin += position_margin
            if position["symbol"] == contract.symbol:
                symbol_quantity += quantity
        exposure += contract.exposure(volume, reference_price)
        margin += contract.margin(volume, reference_price, leverage)
        symbol_quantity += contract.quantity(volume)
        return exposure, margin, symbol_quantity

    def submit_order(self, intent, now_ms):
        auth_ok, auth_reason, valid = self._base_auth(now_ms)
        if not auth_ok:
            return self._result(auth_reason, auth_reason=auth_reason)
        if self.frozen:
            return self._result("FROZEN", reason=self.frozen)
        if self.transport.disconnected:
            return self._result("DISCONNECTED", reason="TRANSPORT_DISCONNECTED")
        if any(order["state"] in UNRESOLVED_ORDER_STATES for order in self.orders.values()):
            return self._result("FROZEN", reason="UNRESOLVED_ORDER")
        if any(position["protection_pending"] for position in self.positions.values()):
            return self._result("FROZEN", reason="PROTECTION_PENDING")
        if any(not position["protected"] for position in self.positions.values()):
            return self._result("FROZEN", reason="PROTECTION_REQUIRED")
        if self.restart_reconcile_required:
            return self._result("FROZEN", reason="RECONCILIATION_REQUIRED")
        need(isinstance(intent, dict), "order intent")
        required = {"client_order_id", "symbol", "side", "volume",
                    "reference_price", "sl", "tp"}
        need(required <= set(intent) <= required | {"leverage"}, "order intent fields")
        client_order_id = intent["client_order_id"]
        need(type(client_order_id) is str and re.fullmatch(r"[A-Za-z0-9._:-]{1,50}", client_order_id)
             is not None, "client_order_id")
        symbol = intent["symbol"]
        need(type(symbol) is str and symbol in valid["instruments"], "authorized instrument")
        contract = self.transport.contract(symbol)
        need(isinstance(contract, DemoContract), "instrument contract")
        side = intent["side"]
        need(side in ("BUY", "SELL"), "order side")
        volume = intent["volume"]
        need(type(volume) is int and not isinstance(volume, bool) and
             contract.min_volume <= volume <= contract.max_volume and
             volume % contract.volume_step == 0, "order volume")
        reference = contract.validate_price(intent["reference_price"])
        sl, tp = self._validate_protection(contract, side, reference, intent["sl"], intent["tp"])
        leverage = intent.get("leverage", contract.max_leverage)
        need(type(leverage) is int and not isinstance(leverage, bool) and
             1 <= leverage <= contract.max_leverage, "leverage policy")
        if client_order_id in self.client_order_map:
            prior = self.orders[self.client_order_map[client_order_id]]
            same = (prior["symbol"] == symbol and prior["side"] == side and
                    prior["volume"] == volume and prior["reference_price"] == reference and
                    prior["sl"] == sl and prior["tp"] == tp and
                    prior["leverage"] == leverage)
            return self._result("DUPLICATE_IGNORED" if same else "REJECTED",
                                reason="IDENTICAL_CLIENT_ORDER" if same else "CLIENT_ORDER_ID_CONFLICT")
        exposure, margin, symbol_quantity = self._projected_totals(
            contract, volume, reference, leverage)
        allowed, reason = gate(valid, "ORDER_SUBMIT", symbol, float(exposure),
                               float(margin), float(symbol_quantity), now_ms)
        if not allowed:
            return self._result("REJECTED", reason=reason, auth_reason=reason)
        message = {
            "clientMsgId": f"demo-order-{client_order_id}",
            "payloadType": NEW_ORDER_REQ,
            "payload": {
                "ctidTraderAccountId": self.transport.account_id,
                "symbolId": contract.symbol_id,
                "orderType": ORDER_TYPE_MARKET,
                "tradeSide": TRADE_SIDE_BUY if side == "BUY" else TRADE_SIDE_SELL,
                "volume": volume,
                "clientOrderId": client_order_id,
            },
        }
        order_seq = self.next_order_seq
        self._append("INTENT", {
            "order_seq": order_seq,
            "client_order_id": client_order_id,
            "symbol": symbol,
            "side": side,
            "volume": volume,
            "reference_price": str(reference),
            "sl": str(sl),
            "tp": str(tp),
            "leverage": leverage,
            "message": message,
        })
        try:
            self.transport.send(message)
        except (ConnectionError, OSError):
            self._append("ACK_UNKNOWN", {"order_seq": order_seq,
                                         "reason": "TRANSPORT_DISCONNECTED"})
            self._add_freeze("BROKER_STATE_UNEXPLAINED", "transport disconnected during order send")
            self._add_freeze("BROKER_DISCONNECTED", "transport disconnected during order send")
            return self._result("UNKNOWN", order_seq=order_seq,
                                client_order_id=client_order_id,
                                reason="TRANSPORT_DISCONNECTED")
        except ValueError as exc:
            reason = _reason_text(exc, "TRANSPORT_REJECTED")
            self._append("ACK_REJECT", {"order_seq": order_seq, "reason": reason})
            return self._result("REJECTED", order_seq=order_seq,
                                client_order_id=client_order_id, reason=reason)
        return self._result("SENT_PENDING_ACK", order_seq=order_seq,
                            client_order_id=client_order_id)

    def _resolve_order(self, payload):
        order_payload = payload.get("order") if isinstance(payload.get("order"), dict) else None
        deal_payload = payload.get("deal") if isinstance(payload.get("deal"), dict) else None
        candidates = set()
        if order_payload is not None:
            client_id = order_payload.get("clientOrderId")
            if type(client_id) is str and client_id in self.client_order_map:
                candidates.add(self.client_order_map[client_id])
            broker_id = order_payload.get("orderId")
            if type(broker_id) is int and broker_id in self.broker_order_map:
                candidates.add(self.broker_order_map[broker_id])
        if deal_payload is not None:
            broker_id = deal_payload.get("orderId")
            if type(broker_id) is int and broker_id in self.broker_order_map:
                candidates.add(self.broker_order_map[broker_id])
            client_id = deal_payload.get("clientOrderId")
            if type(client_id) is str and client_id in self.client_order_map:
                candidates.add(self.client_order_map[client_id])
        need(len(candidates) == 1, "unmatched or ambiguous broker order")
        return next(iter(candidates))

    def _validate_order_match(self, order, payload):
        order_payload = payload.get("order")
        if order_payload is not None:
            need(isinstance(order_payload, dict), "execution order payload")
            broker_id = order_payload.get("orderId")
            need(uint(broker_id), "execution order id")
            if order["broker_order_id"] is not None:
                need(broker_id == order["broker_order_id"], "broker order id mismatch")
            else:
                need(broker_id not in self.broker_order_map or
                     self.broker_order_map[broker_id] == order["order_seq"],
                     "broker order map conflict")
            client_id = order_payload.get("clientOrderId")
            if client_id is not None:
                need(client_id == order["client_order_id"], "client order id mismatch")
            trade = order_payload.get("tradeData")
            need(isinstance(trade, dict), "execution trade data")
            contract = self.transport.contract(order["symbol"])
            need(trade.get("symbolId") == contract.symbol_id and
                 trade.get("volume") == order["volume"] and
                 trade.get("tradeSide") == (TRADE_SIDE_BUY if order["side"] == "BUY" else TRADE_SIDE_SELL),
                 "execution order contract mismatch")

    def _send_protection(self, position_id, order_seq):
        position = self.positions[position_id]
        need(not position["protected"], "position already protected")
        need(position["target_sl"] is not None and position["target_tp"] is not None,
             "missing protection target")
        message = {
            "clientMsgId": f"demo-protect-{position_id}-{order_seq}",
            "payloadType": AMEND_POSITION_SLTP_REQ,
            "payload": {
                "ctidTraderAccountId": self.transport.account_id,
                "positionId": position_id,
                "stopLoss": float(position["target_sl"]),
                "takeProfit": float(position["target_tp"]),
            },
        }
        self._append("PROTECTION_INTENT", {
            "position_id": position_id,
            "order_seq": order_seq,
            "sl": str(position["target_sl"]),
            "tp": str(position["target_tp"]),
            "message": message,
        })
        try:
            self.transport.send(message)
        except (ConnectionError, OSError, ValueError) as exc:
            detail = _reason_text(exc, "PROTECTION_REQUEST_FAILED")
            self._add_freeze("PROTECTION_PENDING", detail)
            if isinstance(exc, (ConnectionError, OSError)):
                self._add_freeze("BROKER_DISCONNECTED", detail)
            return False
        return True

    def _process_fill(self, order, payload, execution_type):
        deal = payload.get("deal")
        need(isinstance(deal, dict), "execution deal missing")
        contract = self.transport.contract(order["symbol"])
        deal_id = deal.get("dealId")
        broker_id = deal.get("orderId")
        filled = deal.get("filledVolume")
        total_volume = deal.get("volume")
        position_id = deal.get("positionId")
        need(uint(deal_id) and uint(broker_id) and
             type(filled) is int and not isinstance(filled, bool) and
             filled > 0 and uint(position_id), "execution deal fields")
        need(type(total_volume) is int and not isinstance(total_volume, bool) and
             total_volume > 0 and filled <= total_volume and total_volume <= order["volume"],
             "execution deal volume mismatch")
        if order["broker_order_id"] is not None:
            need(broker_id == order["broker_order_id"], "execution deal order mismatch")
        need(deal.get("symbolId") == contract.symbol_id and
             deal.get("tradeSide") == (TRADE_SIDE_BUY if order["side"] == "BUY" else TRADE_SIDE_SELL),
             "execution deal identity")
        status = deal.get("dealStatus")
        if status in (DEAL_REJECTED, DEAL_INTERNALLY_REJECTED, DEAL_ERROR, DEAL_MISSED):
            need(execution_type == EXEC_ORDER_FILLED,
                 "partial execution cannot carry rejected deal status")
            self._append("ACK_REJECT", {"order_seq": order["order_seq"],
                                         "reason": f"DEAL_STATUS_{status}"})
            return self._result("REJECTED", order_seq=order["order_seq"])
        if execution_type == EXEC_ORDER_PARTIAL_FILL:
            need(status == DEAL_PARTIALLY_FILLED, "partial execution deal status")
        else:
            need(status == DEAL_FILLED, "filled execution deal status")
        price_value = contract.validate_price(deal.get("executionPrice"))
        existing = [fill for fill in order["fills"] if fill["deal_id"] == deal_id]
        if existing:
            fill = existing[0]
            need(fill["filled_volume"] == filled and
                 fill["position_id"] == position_id and
                 fill["deal_status"] == status and
                 Decimal(fill["price"]) == price_value,
                 "conflicting duplicate fill")
            return self._result("DUPLICATE_IGNORED", order_seq=order["order_seq"])
        new_filled = order["filled_volume"] + filled
        need(new_filled <= order["volume"], "execution overfill")
        if execution_type == EXEC_ORDER_PARTIAL_FILL:
            need(new_filled < order["volume"], "partial execution completed order")
        else:
            need(new_filled == order["volume"], "filled execution volume mismatch")
        if order["broker_order_id"] is None:
            need(order["state"] in {"PENDING", "UNKNOWN"}, "implicit acceptance state")
            self._append("ACK_ACCEPT", {"order_seq": order["order_seq"],
                                         "broker_order_id": broker_id})
        need(order["state"] in {"ACCEPTED", "PARTIAL", "UNKNOWN"},
             "order state cannot accept fill")
        self._append("FILL", {
            "order_seq": order["order_seq"], "deal_id": deal_id,
            "filled_volume": filled, "price": str(price_value),
            "position_id": position_id, "deal_status": status,
        })
        position = self.positions.get(position_id)
        if (position is not None and not position["protected"] and
                not position["protection_pending"]):
            self._send_protection(position_id, order["order_seq"])
        return self._result("FILLED" if order["state"] == "FILLED" else "PARTIAL",
                            order_seq=order["order_seq"], deal_id=deal_id,
                            position_id=position_id,
                            protection_pending=(position["protection_pending"]
                                                if position is not None else False))

    def _process_close(self, deal):
        need(isinstance(deal, dict), "close deal")
        position_id = deal.get("positionId")
        deal_id = deal.get("dealId")
        filled = deal.get("filledVolume")
        need(uint(position_id) and uint(deal_id) and uint(deal.get("orderId")) and
             type(filled) is int and not isinstance(filled, bool) and filled > 0 and
             deal.get("dealStatus") == DEAL_FILLED, "close deal fields")
        detail = deal.get("closePositionDetail")
        need(isinstance(detail, dict) and detail.get("closedVolume") == filled,
             "close detail volume")
        commission = _decimal(detail.get("commission", 0), positive=False, nonnegative=True)
        swap = _decimal(detail.get("swap", 0), positive=False, nonnegative=True)
        existing = [item for item in self.settlements if item["deal_id"] == deal_id]
        if existing:
            settlement = existing[0]
            contract = self.transport.contract(settlement["symbol"])
            price_value = contract.validate_price(deal.get("executionPrice"))
            expected_side = (TRADE_SIDE_SELL if settlement["side"] == "LONG"
                             else TRADE_SIDE_BUY)
            need(settlement["position_id"] == position_id and
                 settlement["filled_volume"] == filled and
                 deal.get("symbolId") == contract.symbol_id and
                 deal.get("tradeSide") == expected_side and
                 Decimal(settlement["price"]) == price_value,
                 "conflicting duplicate settlement")
            return self._result("DUPLICATE_IGNORED", deal_id=deal_id)
        need(position_id in self.positions, "close position identity")
        position = self.positions[position_id]
        contract = self.transport.contract(position["symbol"])
        need(filled <= position["volume"], "close deal volume")
        need(deal.get("symbolId") == contract.symbol_id, "close symbol identity")
        expected_side = (TRADE_SIDE_SELL if position["side"] == "LONG" else TRADE_SIDE_BUY)
        need(deal.get("tradeSide") == expected_side, "close trade side")
        price_value = contract.validate_price(deal.get("executionPrice"))
        self._append("CLOSE_FILL", {
            "position_id": position_id, "deal_id": deal_id,
            "filled_volume": filled, "price": str(price_value),
            "commission": str(commission), "swap": str(swap),
        })
        if self.consecutive_losses >= 3:
            self._add_freeze("THREE_CONSECUTIVE_LOSSES", "three consecutive losing settlements")
        return self._result("CLOSED" if position_id not in self.positions else "PARTIAL_CLOSE",
                            position_id=position_id, deal_id=deal_id)

    def _process_protection(self, position_payload):
        need(isinstance(position_payload, dict) and
             position_payload.get("positionId") in self.positions, "protection position identity")
        position_id = position_payload["positionId"]
        position = self.positions[position_id]
        contract = self.transport.contract(position["symbol"])
        trade = position_payload.get("tradeData")
        expected_side = (TRADE_SIDE_BUY if position["side"] == "LONG" else TRADE_SIDE_SELL)
        trade_volume = trade.get("volume") if isinstance(trade, dict) else None
        need(isinstance(trade, dict) and
             trade.get("symbolId") == contract.symbol_id and
             type(trade_volume) is int and not isinstance(trade_volume, bool) and
             0 < trade_volume <= position["volume"] and
             trade.get("tradeSide") == expected_side,
             "protection contract mismatch")
        need(position_payload.get("positionStatus") == POSITION_STATUS_OPEN,
             "protection position status")
        current_risk = (None if position["sl"] is None else
                        abs(position["entry_price"] - position["sl"]))
        sl, tp = self._validate_protection(
            contract, position["side"], position["entry_price"],
            position_payload.get("stopLoss"), position_payload.get("takeProfit"),
            current_sl=current_risk)
        if position["protection_pending"]:
            need(position["target_sl"] is not None and position["target_tp"] is not None and
                 _within(sl, position["target_sl"]) and _within(tp, position["target_tp"]),
                 "protection acknowledgement mismatch")
        if position["protected"] and sl == position["sl"] and tp == position["tp"]:
            return self._result("DUPLICATE_IGNORED", position_id=position_id)
        self._append("PROTECTION_CHANGE", {"position_id": position_id,
                                           "sl": str(sl), "tp": str(tp)})
        if all(item["protected"] and not item["protection_pending"]
               for item in self.positions.values()):
            for reason in ("PROTECTION_PENDING", "PROTECTION_REQUIRED"):
                if reason in self.freeze_reasons:
                    self._remove_freeze(reason)
        return self._result("PROTECTION_UPDATED", position_id=position_id)

    def _process_reconcile(self, payload):
        need(payload.get("ctidTraderAccountId") == self.transport.account_id and
             isinstance(payload.get("position"), list) and
             isinstance(payload.get("order"), list) and
             payload.get("returnProtectionOrders") is False, "reconcile payload")
        broker_positions = {}
        for item in payload["position"]:
            need(isinstance(item, dict) and uint(item.get("positionId")),
                 "reconcile position")
            need(item["positionId"] not in broker_positions,
                 "duplicate reconcile position")
            broker_positions[item["positionId"]] = item
        broker_orders = {}
        for item in payload["order"]:
            need(isinstance(item, dict), "reconcile order")
            order_id = item.get("orderId")
            client_id = item.get("clientOrderId")
            if uint(order_id):
                need(order_id not in broker_orders, "duplicate reconcile order")
                broker_orders[order_id] = item
            if isinstance(client_id, str) and client_id in self.client_order_map:
                key = ("client", client_id)
                need(key not in broker_orders, "duplicate reconcile order")
                broker_orders[key] = item
        matched = True
        if len(broker_positions) != len(self.positions):
            matched = False
        for position_id, local in self.positions.items():
            observed = broker_positions.get(position_id)
            if not isinstance(observed, dict):
                matched = False
                continue
            contract = self.transport.contract(local["symbol"])
            trade = observed.get("tradeData")
            expected_side = (TRADE_SIDE_BUY if local["side"] == "LONG" else TRADE_SIDE_SELL)
            trade_volume = trade.get("volume") if isinstance(trade, dict) else None
            if (not isinstance(trade, dict) or
                    trade.get("symbolId") != contract.symbol_id or
                    type(trade_volume) is not int or isinstance(trade_volume, bool) or
                    trade_volume != local["volume"] or
                    trade.get("tradeSide") != expected_side):
                matched = False
                continue
            if observed.get("positionStatus") != POSITION_STATUS_OPEN:
                matched = False
                continue
            broker_sl = _optional_price(contract, observed.get("stopLoss"))
            broker_tp = _optional_price(contract, observed.get("takeProfit"))
            if local["protected"]:
                if (broker_sl is None or broker_tp is None or
                        not _within(broker_sl, local["sl"]) or
                        not _within(broker_tp, local["tp"])):
                    matched = False
            elif local["protection_pending"]:
                if (broker_sl is None or broker_tp is None or
                        local["target_sl"] is None or local["target_tp"] is None or
                        not _within(broker_sl, local["target_sl"]) or
                        not _within(broker_tp, local["target_tp"])):
                    matched = False
                else:
                    self._append("PROTECTION_CHANGE", {
                        "position_id": position_id, "sl": str(broker_sl),
                        "tp": str(broker_tp)})
            else:
                if broker_sl is None and broker_tp is None:
                    pass
                elif (broker_sl is not None and broker_tp is not None and
                      local["target_sl"] is not None and local["target_tp"] is not None and
                      _within(broker_sl, local["target_sl"]) and
                      _within(broker_tp, local["target_tp"])):
                    self._append("PROTECTION_CHANGE", {
                        "position_id": position_id, "sl": str(broker_sl),
                        "tp": str(broker_tp)})
                else:
                    matched = False
        for order in self.orders.values():
            if order["state"] not in UNRESOLVED_ORDER_STATES:
                continue
            observed = None
            if order["broker_order_id"] is not None:
                observed = broker_orders.get(order["broker_order_id"])
            if observed is None:
                observed = broker_orders.get(("client", order["client_order_id"]))
            if not isinstance(observed, dict):
                matched = False
                continue
            contract = self.transport.contract(order["symbol"])
            trade = observed.get("tradeData")
            expected_side = (TRADE_SIDE_BUY if order["side"] == "BUY" else TRADE_SIDE_SELL)
            trade_volume = trade.get("volume") if isinstance(trade, dict) else None
            if (not isinstance(trade, dict) or
                    trade.get("symbolId") != contract.symbol_id or
                    type(trade_volume) is not int or isinstance(trade_volume, bool) or
                    trade_volume != order["volume"] or
                    trade.get("tradeSide") != expected_side):
                matched = False
                continue
            observed_broker_id = observed.get("orderId")
            if order["broker_order_id"] is not None and \
                    observed_broker_id != order["broker_order_id"]:
                matched = False
                continue
            observed_client_id = observed.get("clientOrderId")
            if observed_client_id is not None and \
                    observed_client_id != order["client_order_id"]:
                matched = False
                continue
            broker_status = observed.get("orderStatus")
            executed = observed.get("executedVolume", 0)
            if (type(executed) is not int or isinstance(executed, bool) or
                    executed != order["filled_volume"]):
                matched = False
                continue
            if order["state"] in {"PENDING", "UNKNOWN"} and broker_status == ORDER_STATUS_ACCEPTED:
                broker_id = observed.get("orderId")
                if uint(broker_id):
                    self._append("ACK_ACCEPT", {"order_seq": order["order_seq"],
                                                 "broker_order_id": broker_id})
                else:
                    matched = False
            elif broker_status != ORDER_STATUS_ACCEPTED:
                matched = False
        broker_active = []
        for item in payload["order"]:
            executed = item.get("executedVolume", 0)
            trade = item.get("tradeData")
            volume = trade.get("volume") if isinstance(trade, dict) else None
            if (type(executed) is int and not isinstance(executed, bool) and
                    type(volume) is int and not isinstance(volume, bool) and
                    executed < volume and
                    item.get("orderStatus") == ORDER_STATUS_ACCEPTED):
                broker_active.append(item)
        local_active = [order for order in self.orders.values()
                        if order["state"] in UNRESOLVED_ORDER_STATES]
        if len(broker_active) != len(local_active):
            matched = False
        if not matched:
            self.last_reconcile_status = "RECONCILIATION_MISMATCH"
            if "RECONCILIATION_MISMATCH" not in self.freeze_reasons:
                self._append("FREEZE", {"reason": "RECONCILIATION_MISMATCH", "detail": ""})
            return self._result("RECONCILIATION_MISMATCH")
        for reason in ("BROKER_STATE_UNEXPLAINED", "RECONCILIATION_MISMATCH", "BROKER_DISCONNECTED"):
            if reason in self.freeze_reasons:
                self._remove_freeze(reason)
        if all(position["protected"] and not position["protection_pending"]
               for position in self.positions.values()):
            for reason in ("PROTECTION_PENDING", "PROTECTION_REQUIRED"):
                if reason in self.freeze_reasons:
                    self._remove_freeze(reason)
        elif any(position["protection_pending"] for position in self.positions.values()):
            self._add_freeze("PROTECTION_PENDING", "reconcile left protection pending")
        else:
            self._add_freeze("PROTECTION_REQUIRED", "reconcile found unprotected position")
        self.restart_reconcile_required = False
        self.last_reconcile_status = "RECONCILED"
        return self._result("RECONCILED")

    def _process_message(self, message):
        try:
            need(isinstance(message, dict) and type(message.get("payloadType")) is int and
                 isinstance(message.get("payload"), dict), "server message envelope")
            kind = message["payloadType"]
            payload = message["payload"]
            if kind == HEARTBEAT:
                return self._result("HEARTBEAT")
            if kind in (COMMON_ERROR, OA_ERROR_RES):
                client_id = message.get("clientMsgId")
                if isinstance(client_id, str) and client_id.startswith("demo-order-"):
                    order_id = client_id[len("demo-order-"):]
                    if order_id in self.client_order_map:
                        seq = self.client_order_map[order_id]
                        if self.orders[seq]["state"] in {"PENDING", "UNKNOWN"}:
                            self._append("ACK_UNKNOWN", {"order_seq": seq,
                                                         "reason": payload.get("errorCode", "PROTOCOL_ERROR")})
                raise CTraderDemoProtocolError("cTrader protocol error")
            need(payload.get("ctidTraderAccountId") == self.transport.account_id,
                 "broker account identity mismatch")
            if kind == RECONCILE_RES:
                return self._process_reconcile(payload)
            need(kind == EXECUTION_EVENT, "unsupported demo server message")
            execution_type = payload.get("executionType")
            need(execution_type in {EXEC_ORDER_ACCEPTED, EXEC_ORDER_FILLED,
                                    EXEC_ORDER_PARTIAL_FILL,
                                    EXEC_ORDER_REPLACED, EXEC_ORDER_CANCELLED,
                                    EXEC_ORDER_EXPIRED, EXEC_ORDER_REJECTED,
                                    EXEC_ORDER_CANCEL_REJECTED}, "execution type")
            if execution_type == EXEC_ORDER_REPLACED and isinstance(payload.get("position"), dict) \
                    and not isinstance(payload.get("order"), dict):
                return self._process_protection(payload["position"])
            if execution_type == EXEC_ORDER_FILLED and isinstance(payload.get("deal"), dict) \
                    and "closePositionDetail" in payload["deal"]:
                return self._process_close(payload["deal"])
            seq = self._resolve_order(payload)
            order = self.orders[seq]
            self._validate_order_match(order, payload)
            if execution_type == EXEC_ORDER_ACCEPTED:
                order_payload = payload.get("order")
                need(isinstance(order_payload, dict), "accepted order payload")
                broker_id = order_payload.get("orderId")
                need(uint(broker_id), "accepted order id")
                if order["state"] == "ACCEPTED" and order["broker_order_id"] == broker_id:
                    return self._result("DUPLICATE_IGNORED", order_seq=seq)
                need(order["state"] in {"PENDING", "UNKNOWN", "ACCEPTED"},
                     "order cannot accept acceptance")
                self._append("ACK_ACCEPT", {"order_seq": seq, "broker_order_id": broker_id})
                return self._result("ACCEPTED", order_seq=seq, broker_order_id=broker_id)
            if execution_type == EXEC_ORDER_REJECTED:
                reason = _reason_text(payload.get("errorCode") or payload.get("description"),
                                      "ORDER_REJECTED")
                if order["state"] == "REJECTED":
                    return self._result("DUPLICATE_IGNORED", order_seq=seq)
                self._append("ACK_REJECT", {"order_seq": seq, "reason": reason})
                return self._result("REJECTED", order_seq=seq, reason=reason)
            if execution_type in {EXEC_ORDER_FILLED, EXEC_ORDER_PARTIAL_FILL}:
                return self._process_fill(order, payload, execution_type)
            if execution_type == EXEC_ORDER_CANCELLED:
                if order["state"] == "CANCELLED":
                    return self._result("DUPLICATE_IGNORED", order_seq=seq)
                if order["state"] == "PENDING":
                    broker_id = (payload.get("order") or {}).get("orderId")
                    if uint(broker_id):
                        self._append("ACK_ACCEPT", {"order_seq": seq,
                                                     "broker_order_id": broker_id})
                self._append("CANCEL_CONFIRMED", {"order_seq": seq})
                return self._result("CANCELLED", order_seq=seq)
            if execution_type == EXEC_ORDER_CANCEL_REJECTED:
                return self._result("CANCEL_REJECTED", order_seq=seq)
            if execution_type == EXEC_ORDER_EXPIRED:
                if order["state"] == "REJECTED":
                    return self._result("DUPLICATE_IGNORED", order_seq=seq)
                need(order["state"] in {"PENDING", "ACCEPTED", "UNKNOWN"} and
                     order["filled_volume"] == 0, "order cannot expire")
                self._append("ACK_REJECT", {"order_seq": seq, "reason": "ORDER_EXPIRED"})
                return self._result("REJECTED", order_seq=seq, reason="ORDER_EXPIRED")
            raise CTraderDemoProtocolError("unsupported execution transition")
        except (ValueError, CTraderDemoProtocolError, DecimalException):
            raise
        except Exception as exc:
            raise CTraderDemoProtocolError(str(exc)) from None

    def receive(self, max_messages=32):
        need(type(max_messages) is int and not isinstance(max_messages, bool) and
             0 < max_messages <= 256, "receive bound")
        results = []
        while len(results) < max_messages:
            try:
                message = self.transport.poll()
            except ConnectionError:
                self.last_reconcile_status = "DISCONNECTED"
                self._add_freeze("BROKER_DISCONNECTED", "poll failed")
                results.append(self._result("DISCONNECTED", reason="BROKER_DISCONNECTED"))
                break
            if message is None:
                break
            try:
                results.append(self._process_message(message))
            except (CTraderDemoProtocolError, ValueError, DecimalException) as exc:
                detail = _reason_text(exc, "PROTOCOL_ERROR")
                self._add_freeze("BROKER_STATE_UNEXPLAINED", detail)
                results.append(self._result("PROTOCOL_ERROR", reason=detail))
                break
        return results

    def request_reconcile(self, now_ms):
        auth_ok, auth_reason, _ = self._base_auth(now_ms)
        if not auth_ok:
            return self._result(auth_reason, auth_reason=auth_reason)
        if self.transport.disconnected:
            return self._result("DISCONNECTED", reason="TRANSPORT_DISCONNECTED")
        message = {"clientMsgId": "demo-reconcile", "payloadType": RECONCILE_REQ,
                   "payload": {"ctidTraderAccountId": self.transport.account_id,
                               "returnProtectionOrders": False}}
        try:
            self.transport.send(message)
        except (ConnectionError, OSError):
            self._add_freeze("BROKER_DISCONNECTED", "reconcile send failed")
            return self._result("DISCONNECTED", reason="BROKER_DISCONNECTED")
        return self._result("SENT_RECONCILE")

    def cancel_order(self, client_order_id, now_ms):
        auth_ok, auth_reason, valid = self._base_auth(now_ms)
        if not auth_ok:
            return self._result(auth_reason, auth_reason=auth_reason)
        if client_order_id not in self.client_order_map:
            return self._result("REJECTED", reason="UNKNOWN_ORDER")
        order = self.orders[self.client_order_map[client_order_id]]
        allowed, reason = gate(valid, "ORDER_CANCEL", order["symbol"], 0.0, 0.0, 0.0, now_ms)
        if not allowed:
            return self._result("REJECTED", reason=reason, auth_reason=reason)
        if order["state"] != "ACCEPTED" or order["filled_volume"] != 0:
            return self._result("REJECTED", reason="ORDER_NOT_CANCELLABLE")
        if not uint(order["broker_order_id"]):
            return self._result("REJECTED", reason="BROKER_ORDER_ID_MISSING")
        message = {"clientMsgId": f"demo-cancel-{client_order_id}",
                   "payloadType": CANCEL_ORDER_REQ,
                   "payload": {"ctidTraderAccountId": self.transport.account_id,
                               "orderId": order["broker_order_id"]}}
        try:
            self.transport.send(message)
        except (ConnectionError, OSError):
            self._add_freeze("BROKER_DISCONNECTED", "cancel send failed")
            return self._result("DISCONNECTED", reason="BROKER_DISCONNECTED")
        return self._result("SENT_CANCEL")

    def amend_protection(self, position_id, sl, tp, now_ms):
        auth_ok, auth_reason, valid = self._base_auth(now_ms)
        if not auth_ok:
            return self._result(auth_reason, auth_reason=auth_reason)
        if position_id not in self.positions:
            return self._result("REJECTED", reason="UNKNOWN_POSITION")
        position = self.positions[position_id]
        contract = self.transport.contract(position["symbol"])
        current_risk = (None if position["sl"] is None else
                        abs(position["entry_price"] - position["sl"]))
        new_sl, new_tp = self._validate_protection(
            contract, position["side"], position["entry_price"], sl, tp,
            current_sl=current_risk)
        if position["protection_pending"] and \
                (new_sl != position["target_sl"] or new_tp != position["target_tp"]):
            return self._result("REJECTED", reason="PROTECTION_TARGET_MISMATCH")
        quantity = contract.quantity(position["volume"])
        exposure = contract.exposure(position["volume"], position["entry_price"])
        margin = exposure / Decimal(position["leverage"])
        allowed, reason = gate(valid, "PROTECTION_MODIFY", position["symbol"],
                               float(exposure), float(margin), float(quantity), now_ms)
        if not allowed:
            return self._result("REJECTED", reason=reason, auth_reason=reason)
        message = {"clientMsgId": f"demo-amend-{position_id}",
                   "payloadType": AMEND_POSITION_SLTP_REQ,
                   "payload": {"ctidTraderAccountId": self.transport.account_id,
                               "positionId": position_id,
                               "stopLoss": float(new_sl), "takeProfit": float(new_tp)}}
        try:
            self.transport.send(message)
        except (ConnectionError, OSError):
            self._add_freeze("BROKER_DISCONNECTED", "protection amend send failed")
            if not position["protected"]:
                self._add_freeze("PROTECTION_REQUIRED", "protection amend send failed")
            return self._result("DISCONNECTED", reason="BROKER_DISCONNECTED")
        except ValueError as exc:
            reason = _reason_text(exc, "PROTECTION_REQUEST_REJECTED")
            if not position["protected"]:
                self._add_freeze("PROTECTION_REQUIRED", reason)
            return self._result("REJECTED", reason=reason)
        return self._result("SENT_PROTECTION_AMEND")

    def close_position(self, position_id, volume, now_ms):
        auth_ok, auth_reason, valid = self._base_auth(now_ms)
        if not auth_ok:
            return self._result(auth_reason, auth_reason=auth_reason)
        if position_id not in self.positions:
            return self._result("REJECTED", reason="UNKNOWN_POSITION")
        position = self.positions[position_id]
        contract = self.transport.contract(position["symbol"])
        need(type(volume) is int and not isinstance(volume, bool) and
             0 < volume <= position["volume"] and volume % contract.volume_step == 0,
             "close volume")
        operation = "FLATTEN" if volume == position["volume"] else "REDUCE_ONLY"
        quantity = contract.quantity(position["volume"])
        exposure = contract.exposure(position["volume"], position["entry_price"])
        margin = exposure / Decimal(position["leverage"])
        allowed, reason = gate(valid, operation, position["symbol"],
                               float(exposure), float(margin), float(quantity), now_ms)
        if not allowed:
            return self._result("REJECTED", reason=reason, auth_reason=reason)
        message = {"clientMsgId": f"demo-close-{position_id}-{volume}",
                   "payloadType": CLOSE_POSITION_REQ,
                   "payload": {"ctidTraderAccountId": self.transport.account_id,
                               "positionId": position_id, "volume": volume}}
        try:
            self.transport.send(message)
        except (ConnectionError, OSError):
            self._add_freeze("BROKER_DISCONNECTED", "close send failed")
            return self._result("DISCONNECTED", reason="BROKER_DISCONNECTED")
        return self._result("SENT_CLOSE")

    def kill_switch(self, reason="OPERATOR_KILL_SWITCH"):
        need(type(reason) is str and reason.strip(), "kill switch reason")
        self._add_freeze("KILL_SWITCH", reason)
        return self._result("KILL_SWITCH_ENGAGED", frozen=self.frozen)

    def resume_after_operator_review(self, confirmation, now_ms):
        auth_ok, auth_reason, _ = self._base_auth(now_ms)
        if not auth_ok:
            return self._result(auth_reason, auth_reason=auth_reason)
        need(type(confirmation) is str and confirmation.strip(), "operator confirmation")
        if not self.freeze_reasons:
            return self._result("NOT_FROZEN")
        if self.transport.disconnected:
            return self._result("DISCONNECTED", reason="BROKER_DISCONNECTED")
        if any(order["state"] in UNRESOLVED_ORDER_STATES for order in self.orders.values()):
            return self._result("FROZEN", reason="UNRESOLVED_ORDER")
        if self.last_reconcile_status != "RECONCILED":
            return self._result("FROZEN", reason="RECONCILIATION_REQUIRED")
        if any(not position["protected"] or position["protection_pending"] or
               position["sl"] is None or position["tp"] is None
               for position in self.positions.values()):
            return self._result("FROZEN", reason="PROTECTION_REQUIRED")
        removed = list(self.freeze_reasons)
        self._append("OPERATOR_REVIEW", {
            "confirmation_sha256": pin({"confirmation": confirmation}),
            "removed_freezes": removed,
        })
        for reason in list(self.freeze_reasons):
            self._remove_freeze(reason)
        return self._result("RESUMED_AFTER_OPERATOR_REVIEW")

    def report(self, now_ms=None):
        return {
            "schema": "TBCTRADERDEMOADAPTER01",
            "environment": "MOCK_CTRADER_DEMO",
            "broker": self.transport.broker,
            "account_alias": self.transport.account_alias,
            "network_access": False,
            "order_authorized": False,
            "execution_qualified": False,
            "source_authenticated": False,
            "production_qualified": False,
            "authorization": None if now_ms is None else authorization_status(self._authorization, now_ms),
            "frozen": self.frozen,
            "freeze_reasons": list(self.freeze_reasons),
            "consecutive_losses": self.consecutive_losses,
            "restart_reconcile_required": self.restart_reconcile_required,
            "last_reconcile_status": self.last_reconcile_status,
            "orders": [
                {"order_seq": order["order_seq"], "client_order_id": order["client_order_id"],
                 "symbol": order["symbol"], "side": order["side"],
                 "volume": order["volume"], "filled_volume": order["filled_volume"],
                 "state": order["state"], "broker_order_id": order["broker_order_id"],
                 "position_id": order["position_id"],
                 "sl": _price_text(self.transport.contract(order["symbol"]), order["sl"]),
                 "tp": _price_text(self.transport.contract(order["symbol"]), order["tp"]),
                 "rejection_reason": order["rejection_reason"]}
                for order in sorted(self.orders.values(), key=lambda item: item["order_seq"])
            ],
            "positions": [
                {"position_id": position["position_id"], "symbol": position["symbol"],
                 "side": position["side"], "volume": position["volume"],
                 "entry_price": _price_text(self.transport.contract(position["symbol"]),
                                            position["entry_price"]),
                 "sl": (None if position["sl"] is None else
                        _price_text(self.transport.contract(position["symbol"]), position["sl"])),
                 "tp": (None if position["tp"] is None else
                        _price_text(self.transport.contract(position["symbol"]), position["tp"])),
                 "protected": position["protected"],
                 "protection_pending": position["protection_pending"]}
                for position in sorted(self.positions.values(), key=lambda item: item["position_id"])
            ],
            "settlements": [dict(item) for item in self.settlements],
            "journal": {"records": len(self.log.records), "head": self.log.head},
        }
