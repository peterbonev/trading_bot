"""Mock-only M11 lifecycle. It has no network, credentials or order authority."""
from __future__ import annotations

from decimal import Decimal, localcontext

from demo_authorization import gate, status
from demo_execution_journal import Ledger
from demo_position_reconciliation import need, price, uint


class MockBroker:
    """Deterministic broker double; never contacts or represents a real account."""
    environment = "MOCK"
    real_money_access = False

    def __init__(self):
        self.orders = {}
        self.fills = {}
        self.positions = {}
        self.sequences = 0
        self.disconnected = False
        self.unknown = set()

    def submit(self, order_id, intent, mode="ACCEPT"):
        need(type(intent) is dict and intent.get("symbol") in ("EURUSD", "XAUUSD", "GBPUSD"),
             "mock intent")
        need(intent.get("side") in ("LONG", "SHORT"), "mock side")
        need(mode in ("ACCEPT", "REJECT", "UNKNOWN"), "mock mode")
        qty = price(intent["quantity"])
        sl, tp = intent.get("sl"), intent.get("tp")
        need(sl is not None and tp is not None, "mandatory SL/TP")
        sl, tp = price(sl), price(tp)
        entry = price(intent.get("reference_price", "1"))
        if intent["side"] == "LONG":
            need(sl < entry < tp, "long protection geometry")
        else:
            need(tp < entry < sl, "short protection geometry")
        need(uint(order_id) and order_id not in self.orders, "mock order identity")
        if mode == "REJECT":
            self.orders[order_id] = dict(state="REJECTED", intent=intent)
            return dict(state="REJECTED", order_id=order_id)
        if mode == "UNKNOWN" or self.disconnected:
            self.orders[order_id] = dict(state="UNKNOWN", intent=intent)
            self.unknown.add(order_id)
            return dict(state="UNKNOWN", order_id=order_id)
        self.orders[order_id] = dict(state="ACCEPTED", intent=intent, filled=Decimal(0))
        return dict(state="ACCEPTED", order_id=order_id)

    def reconcile_unknown(self, order_id):
        need(order_id in self.unknown, "unknown order")
        self.unknown.remove(order_id)
        self.orders[order_id]["state"] = "ACCEPTED"
        return dict(state="ACCEPTED", order_id=order_id)

    def fill(self, order_id, fill_id, quantity, fill_price):
        need(uint(fill_id) and order_id in self.orders, "mock fill identity")
        order = self.orders[order_id]
        if fill_id in self.fills:
            prior = self.fills[fill_id]
            need(prior["order_id"] == order_id and prior["quantity"] == price(quantity) and
                 prior["price"] == price(fill_price), "conflicting duplicate fill")
            return dict(state="DUPLICATE_IGNORED", fill_id=fill_id)
        need(order["state"] in ("ACCEPTED", "PARTIAL"), "mock order not accepted")
        q, p = price(quantity), price(fill_price)
        with localcontext() as ctx:
            ctx.prec = 160
            new_filled = order["filled"] + q
        need(new_filled <= price(order["intent"]["quantity"]), "overfill")
        self.fills[fill_id] = dict(order_id=order_id, quantity=q, price=p)
        order["filled"] = new_filled
        order["state"] = "FILLED" if new_filled == price(order["intent"]["quantity"]) else "PARTIAL"
        return dict(state=order["state"], fill_id=fill_id)

    def snapshot(self):
        return dict(environment=self.environment, connected=not self.disconnected,
                    orders={str(k): dict(state=v["state"], filled=str(v.get("filled", "0")))
                            for k, v in sorted(self.orders.items())},
                    positions={str(k): dict(v) for k, v in sorted(self.positions.items())})


class Lifecycle:
    def __init__(self, broker=None, authorization=None, journal=None):
        need(broker is None or isinstance(broker, MockBroker), "mock broker only")
        self.broker = broker or MockBroker()
        self.authorization = authorization
        self.ledger = journal or Ledger()
        self.positions = {}
        self.frozen = None
        self.settlements = {}

    def _event(self, **event):
        event["seq"] = self.ledger.seq + 1
        self.ledger.apply(event)
        return event["seq"]

    def reserve_and_submit(self, intent, now_ms, mode="ACCEPT"):
        if self.frozen:
            return dict(status="FROZEN", reason=self.frozen, order_authorized=False,
                        execution_qualified=False)
        if self.ledger.result()["unresolved"]:
            self.frozen = "UNRESOLVED_ORDER"
            return dict(status="FROZEN", reason=self.frozen, order_authorized=False,
                        execution_qualified=False)
        qty = price(intent["quantity"])
        instrument = intent["symbol"]
        need(instrument in ("EURUSD", "XAUUSD"), "mock instrument")
        auth_ok, auth_reason = gate(self.authorization, "ORDER_SUBMIT", instrument,
                                    float(qty), 0.0, float(qty), now_ms)
        # A real demo adapter would require auth_ok. Mock qualification proceeds only
        # under explicit MOCK_ONLY while always reporting no order authorization.
        if self.authorization is None:
            auth_reason = "AUTHORIZATION_REQUIRED"
        order_id = intent.get("order_id", 1)
        self._event(order_id=order_id, kind="INTENT", symbol=instrument,
                    side=intent["side"], quantity=intent["quantity"])
        response = self.broker.submit(order_id, intent, mode)
        state = response["state"]
        self._event(order_id=order_id, kind={
            "ACCEPTED": "ACK_ACCEPT", "REJECTED": "ACK_REJECT", "UNKNOWN": "ACK_UNKNOWN"
        }[state])
        if state == "UNKNOWN":
            self.frozen = "BROKER_STATE_UNEXPLAINED"
        return dict(status=state, order_id=order_id, auth_ok=auth_ok,
                    auth_reason=auth_reason, order_authorized=False,
                    execution_qualified=False, source_authenticated=False)

    def apply_fill(self, order_id, fill_id, quantity, fill_price):
        response = self.broker.fill(order_id, fill_id, quantity, fill_price)
        if response["state"] == "DUPLICATE_IGNORED":
            return dict(status="DUPLICATE_IGNORED", order_authorized=False)
        self._event(order_id=order_id, kind="FILL", fill_id=fill_id,
                    quantity=quantity, price=fill_price)
        order = self.broker.orders[order_id]
        intent = order["intent"]
        if order["state"] == "FILLED":
            pos_id = order_id
            self.positions[pos_id] = dict(
                position_id=pos_id, symbol=intent["symbol"], side=intent["side"],
                quantity=intent["quantity"], entry=intent["reference_price"],
                sl=intent["sl"], tp=intent["tp"])
            self.broker.positions[pos_id] = dict(self.positions[pos_id])
        return dict(status=order["state"], fill_id=fill_id, order_authorized=False)

    def reconcile(self, order_id):
        if order_id not in self.broker.unknown:
            return dict(status="NO_UNKNOWN_STATE", frozen=self.frozen)
        self.broker.reconcile_unknown(order_id)
        self._event(order_id=order_id, kind="ACK_ACCEPT")
        self.frozen = None
        return dict(status="RECONCILED", frozen=None)

    def disconnect(self):
        self.broker.disconnected = True
        self.frozen = "BROKER_DISCONNECTED"
        return dict(status="DISCONNECTED", order_authorized=False)

    def reconnect(self):
        self.broker.disconnected = False
        if self.broker.unknown:
            self.frozen = "BROKER_STATE_UNEXPLAINED"
        else:
            self.frozen = None
        return dict(status="RECONNECTED", frozen=self.frozen)

    def close_position(self, position_id, fill_id, quantity, fill_price):
        need(position_id in self.positions, "position identity")
        need(position_id not in self.settlements, "already settled")
        q, p = price(quantity), price(fill_price)
        need(q == price(self.positions[position_id]["quantity"]), "close quantity")
        position = self.positions[position_id]
        direction = 1 if position["side"] == "LONG" else -1
        realized = (p - price(position["entry"])) * q * direction
        self.settlements[position_id] = dict(fill_id=fill_id, quantity=q,
                                             price=p, realized_gross=realized)
        self.broker.positions.pop(position_id, None)
        self.positions.pop(position_id, None)
        return dict(status="CLOSED", position_id=position_id,
                    realized_gross=str(realized),
                    order_authorized=False, execution_qualified=False)

    def report(self, now_ms):
        return dict(schema="TBM11MOCKREPORT01", environment="MOCK",
                    authorization=status(self.authorization, now_ms),
                    ledger=self.ledger.result(), positions=sorted(self.positions),
                    frozen=self.frozen, order_authorized=False,
                    execution_qualified=False, source_authenticated=False,
                    production_qualified=False)
