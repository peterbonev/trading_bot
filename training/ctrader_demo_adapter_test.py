"""Offline tests for the isolated cTrader demo lifecycle adapter."""
from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from ctrader_demo_adapter import (
    AMEND_POSITION_SLTP_REQ, CANCEL_ORDER_REQ, CLOSE_POSITION_REQ,
    COMMON_ERROR, EXECUTION_EVENT, HEARTBEAT, NEW_ORDER_REQ, OA_ERROR_RES,
    RECONCILE_REQ, RECONCILE_RES, CTraderDemoAdapter, DemoContract,
    DurableLifecycleLog, MockCTraderDemoTransport,
)


def auth(now_ms=1000, **overrides):
    value = {
        "schema": "TBDEMOAUTH01", "environment": "demo",
        "broker": "mock-ctrader-demo", "account_alias": "DEMO-1",
        "credentials_real_money_access": False,
        "instruments": ["EURUSD", "XAUUSD", "GBPUSD"],
        "max_exposure": 100000.0, "max_margin": 10000.0,
        "max_position_quantity": 100.0,
        "allowed_operations": ["ORDER_SUBMIT", "ORDER_CANCEL", "PROTECTION_MODIFY",
                               "REDUCE_ONLY", "FLATTEN"],
        "expires_ms": now_ms + 10000, "emergency_stop": True,
        "credential_scope": "mock-demo-only", "granted_by": "fixture-operator",
        "evidence_sha256": "a" * 64,
    }
    value.update(overrides)
    return value


def contracts():
    return {
        "EURUSD": DemoContract(
            symbol="EURUSD", symbol_id=7, digits=5, tick_size=".00001",
            min_volume=1000, max_volume=100000, volume_step=1000,
            base_units_per_lot="1000", max_leverage=30,
            min_stop_distance=".00050"),
        "XAUUSD": DemoContract(
            symbol="XAUUSD", symbol_id=8, digits=2, tick_size=".01",
            min_volume=100, max_volume=10000, volume_step=100,
            base_units_per_lot="1", max_leverage=20,
            min_stop_distance=".50"),
    }


def transport(*, account_id=12345, broker="mock-ctrader-demo", account_alias="DEMO-1",
              contract_map=None):
    return MockCTraderDemoTransport(
        account_id=account_id, broker=broker, account_alias=account_alias,
        contracts=contracts() if contract_map is None else contract_map,
        fill_prices={"EURUSD": "1.08510", "XAUUSD": "2000.50"})


def intent(client_order_id="order-1", **overrides):
    value = {
        "client_order_id": client_order_id, "symbol": "EURUSD", "side": "BUY",
        "volume": 2000, "reference_price": "1.08500", "sl": "1.08000",
        "tp": "1.09500", "leverage": 30,
    }
    value.update(overrides)
    return value


class NetworkishTransport(MockCTraderDemoTransport):
    network_access = True


class LiveishTransport(MockCTraderDemoTransport):
    is_live = True


class CTraderDemoAdapterTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.now = 1000
        self.transport = transport()
        self.adapter = CTraderDemoAdapter(self.transport, auth(self.now))

    def fill(self, client_order_id="order-1", **overrides):
        sent = self.adapter.submit_order(intent(client_order_id, **overrides), self.now)
        self.assertEqual(sent["status"], "SENT_PENDING_ACK")
        events = self.adapter.receive()
        self.assertEqual([item["status"] for item in events],
                         ["ACCEPTED", "FILLED", "PROTECTION_UPDATED"])
        return int(next(item["position_id"] for item in events if item["status"] == "FILLED"))

    def test_authority_boundary_and_offline_message_contract(self):
        with self.assertRaisesRegex(ValueError, "mock-only"):
            CTraderDemoAdapter(NetworkishTransport(
                account_id=1, broker="mock-ctrader-demo", account_alias="DEMO-1",
                contracts=contracts(), fill_prices={"EURUSD": "1.08510", "XAUUSD": "2000.50"}),
                auth(self.now))
        with self.assertRaisesRegex(ValueError, "mock-only"):
            CTraderDemoAdapter(LiveishTransport(
                account_id=1, broker="mock-ctrader-demo", account_alias="DEMO-1",
                contracts=contracts(), fill_prices={"EURUSD": "1.08510", "XAUUSD": "2000.50"}),
                auth(self.now))

        missing = CTraderDemoAdapter(transport(), None)
        result = missing.submit_order(intent("no-auth"), self.now)
        self.assertEqual(result["status"], "AUTHORIZATION_REQUIRED")
        self.assertEqual(missing.transport.sent, [])
        self.assertEqual(
            CTraderDemoAdapter(transport(), auth(self.now, instruments=["XAGUSD"]))
            .report(self.now)["authorization"]["status"],
            "DEMO_METADATA_VALID")

        bad_auth = CTraderDemoAdapter(
            transport(), auth(self.now, credentials_real_money_access=True))
        self.assertEqual(bad_auth.submit_order(intent("bad-auth"), self.now)["status"],
                         "AUTHORIZATION_INVALID")
        self.assertEqual(bad_auth.transport.sent, [])
        self.assertEqual(bad_auth.report(self.now)["authorization"]["order_authorized"], False)

        expired = CTraderDemoAdapter(transport(), auth(self.now))
        self.assertEqual(expired.submit_order(intent("expired"), 12000)["status"],
                         "AUTHORIZATION_INVALID")
        self.assertEqual(expired.transport.sent, [])

        wrong_broker = CTraderDemoAdapter(transport(), auth(self.now, broker="other"))
        self.assertEqual(wrong_broker.submit_order(intent("broker"), self.now)["status"],
                         "AUTHORIZATION_INVALID")
        self.assertEqual(wrong_broker.transport.sent, [])

        no_submit = CTraderDemoAdapter(
            transport(), auth(self.now, allowed_operations=["ORDER_CANCEL"]))
        self.assertEqual(no_submit.submit_order(intent("no-submit"), self.now)["status"],
                         "REJECTED")
        self.assertEqual(no_submit.transport.sent, [])
        self.assertEqual(no_submit.submit_order(intent("no-submit"), self.now)["reason"],
                         "OPERATION_NOT_AUTHORIZED")

        unlimited = CTraderDemoAdapter(transport(), auth(self.now, max_exposure=100.0))
        self.assertEqual(unlimited.submit_order(intent("limit"), self.now)["reason"],
                         "EXPOSURE_LIMIT")
        self.assertEqual(unlimited.transport.sent, [])

        mutable = auth(self.now, max_exposure=100.0)
        immutable = CTraderDemoAdapter(transport(), mutable)
        mutable["max_exposure"] = 1e9
        self.assertEqual(immutable.submit_order(intent("copied"), self.now)["reason"],
                         "EXPOSURE_LIMIT")
        view = immutable.authorization
        view["max_exposure"] = 1e9
        self.assertEqual(immutable.submit_order(intent("view"), self.now)["reason"],
                         "EXPOSURE_LIMIT")
        immutable._authorization["max_exposure"] = 1e9
        self.assertEqual(immutable.submit_order(intent("tampered"), self.now)["status"],
                         "AUTHORIZATION_INVALID")

        result = self.adapter.submit_order(intent("official"), self.now)
        self.assertEqual(result["status"], "SENT_PENDING_ACK")
        self.assertFalse(result["order_authorized"])
        message = self.transport.sent[-1]
        self.assertEqual(message["payloadType"], NEW_ORDER_REQ)
        self.assertEqual(message["payload"]["ctidTraderAccountId"], 12345)
        self.assertEqual(message["payload"]["symbolId"], 7)
        self.assertEqual(message["payload"]["orderType"], 1)
        self.assertEqual(message["payload"]["tradeSide"], 1)
        self.assertEqual(message["payload"]["clientOrderId"], "official")
        self.assertNotIn("stopLoss", message["payload"])
        self.assertNotIn("takeProfit", message["payload"])
        events = self.adapter.receive()
        self.assertEqual([item["status"] for item in events],
                         ["ACCEPTED", "FILLED", "PROTECTION_UPDATED"])
        protection = self.transport.sent[-1]
        self.assertEqual(protection["payloadType"], AMEND_POSITION_SLTP_REQ)
        self.assertEqual(protection["payload"]["positionId"], int(events[1]["position_id"]))
        self.assertAlmostEqual(protection["payload"]["stopLoss"], 1.08)
        self.assertAlmostEqual(protection["payload"]["takeProfit"], 1.095)

    def test_contract_and_protection_validation(self):
        cases = [
            intent("bad-step", volume=1500),
            intent("bad-min", volume=500),
            intent("bad-tick", reference_price="1.085001"),
            intent("bad-geometry", sl="1.08600"),
            intent("bad-distance", sl="1.08480"),
            intent("bad-leverage", leverage=31),
            intent("bad-side", side="LONG"),
        ]
        for value in cases:
            with self.assertRaises(ValueError):
                self.adapter.submit_order(value, self.now)
        self.assertEqual(self.transport.sent, [])
        with self.assertRaises(ValueError):
            self.adapter.submit_order(intent("short", side="SELL", sl="1.08000", tp="1.09000"), self.now)
        self.assertEqual(self.transport.sent, [])

        position_id = self.fill()
        self.assertEqual(self.adapter.report(self.now)["positions"][0]["protected"], True)
        with self.assertRaisesRegex(ValueError, "risk widening"):
            self.adapter.amend_protection(position_id, "1.07900", "1.09600", self.now)
        self.assertEqual(self.adapter.amend_protection(position_id, "1.08100", "1.09600", self.now)["status"],
                         "SENT_PROTECTION_AMEND")
        self.assertEqual(self.transport.sent[-1]["payloadType"], AMEND_POSITION_SLTP_REQ)
        events = self.adapter.receive()
        self.assertEqual(events[0]["status"], "PROTECTION_UPDATED")
        position = self.adapter.report(self.now)["positions"][0]
        self.assertEqual(position["sl"], "1.08100")
        self.assertEqual(position["tp"], "1.09600")

    def test_market_entry_requires_separate_protection_confirmation(self):
        self.transport.queue_behavior("protect-flow", "accept_fill")
        self.assertEqual(self.adapter.submit_order(intent("protect-flow"), self.now)["status"],
                         "SENT_PENDING_ACK")
        order_message = self.transport.sent[-1]
        self.assertEqual(order_message["payloadType"], NEW_ORDER_REQ)
        self.assertNotIn("stopLoss", order_message["payload"])
        self.assertNotIn("takeProfit", order_message["payload"])
        raw_transport = transport()
        with self.assertRaisesRegex(ValueError, "must not carry absolute SL/TP"):
            raw_transport.send({
                "clientMsgId": "bad-market", "payloadType": NEW_ORDER_REQ,
                "payload": {"ctidTraderAccountId": 12345, "symbolId": 7,
                            "orderType": 1, "tradeSide": 1, "volume": 2000,
                            "clientOrderId": "bad-market", "stopLoss": 1.08,
                            "takeProfit": 1.095}})

        self.assertEqual(self.adapter.receive(1)[0]["status"], "ACCEPTED")
        filled = self.adapter.receive(1)[0]
        self.assertEqual(filled["status"], "FILLED")
        self.assertTrue(filled["protection_pending"])
        position_id = int(filled["position_id"])
        self.assertFalse(self.adapter.positions[position_id]["protected"])
        self.assertIsNone(self.adapter.positions[position_id]["sl"])
        self.assertIsNone(self.adapter.positions[position_id]["tp"])
        blocked = self.adapter.submit_order(intent("blocked-by-protection"), self.now)
        self.assertEqual(blocked["status"], "FROZEN")
        self.assertEqual(blocked["reason"], "PROTECTION_PENDING")

        amend = self.transport.sent[-1]
        self.assertEqual(amend["payloadType"], AMEND_POSITION_SLTP_REQ)
        self.assertEqual(amend["payload"]["positionId"], position_id)
        self.assertAlmostEqual(amend["payload"]["stopLoss"], 1.08)
        self.assertAlmostEqual(amend["payload"]["takeProfit"], 1.095)
        ack = self.adapter.receive(1)[0]
        self.assertEqual(ack["status"], "PROTECTION_UPDATED")
        self.assertTrue(self.adapter.positions[position_id]["protected"])
        self.assertFalse(self.adapter.positions[position_id]["protection_pending"])
        self.assertEqual(self.adapter.positions[position_id]["sl"], Decimal("1.08000"))
        self.assertIsNone(self.adapter.frozen)
        self.assertEqual(
            self.adapter.submit_order(intent("next-entry", volume=1000), self.now)["status"],
            "SENT_PENDING_ACK")

    def test_reordered_protection_ack_after_fill_is_accepted(self):
        self.transport.queue_behavior("reordered", "accept_partial")
        self.assertEqual(self.adapter.submit_order(intent("reordered"), self.now)["status"],
                         "SENT_PENDING_ACK")
        self.assertEqual(self.adapter.receive(1)[0]["status"], "ACCEPTED")
        self.assertEqual(self.adapter.receive(1)[0]["status"], "PARTIAL")
        self.transport.fill_remaining("reordered")
        queued = list(self.transport.incoming)
        self.assertEqual(len(queued), 2)
        self.transport.incoming.clear()
        self.transport.incoming.extend([queued[1], queued[0]])
        events = self.adapter.receive()
        self.assertEqual([item["status"] for item in events], ["FILLED", "PROTECTION_UPDATED"])
        position_id = int(self.adapter.orders[1]["position_id"])
        self.assertTrue(self.adapter.positions[position_id]["protected"])
        self.assertFalse(self.adapter.positions[position_id]["protection_pending"])
        self.assertEqual(self.adapter.positions[position_id]["volume"], 2000)
        self.assertIsNone(self.adapter.frozen)

    def test_protection_ack_mismatch_keeps_entries_blocked(self):
        self.transport.queue_behavior("mismatch", "accept_fill")
        self.assertEqual(self.adapter.submit_order(intent("mismatch"), self.now)["status"],
                         "SENT_PENDING_ACK")
        self.assertEqual(self.adapter.receive(1)[0]["status"], "ACCEPTED")
        self.assertEqual(self.adapter.receive(1)[0]["status"], "FILLED")
        position_id = int(self.adapter.orders[1]["position_id"])
        self.assertTrue(self.adapter.positions[position_id]["protection_pending"])
        queued = list(self.transport.incoming)
        self.assertEqual(len(queued), 1)
        bad = copy.deepcopy(queued[0])
        bad["payload"]["position"]["stopLoss"] = 1.07900
        self.transport.incoming.clear()
        self.transport.inject(bad["payloadType"], bad["payload"])
        self.assertEqual(self.adapter.receive()[0]["status"], "PROTOCOL_ERROR")
        self.assertFalse(self.adapter.positions[position_id]["protected"])
        self.assertTrue(self.adapter.positions[position_id]["protection_pending"])
        self.assertEqual(self.adapter.submit_order(intent("blocked"), self.now)["status"],
                         "FROZEN")

    def test_protection_disconnect_restart_and_recovery_blocks_entries(self):
        journal = Path(self.temp.name) / "pending-protection.jsonl"
        self.adapter = CTraderDemoAdapter(self.transport, auth(self.now), journal_path=journal)
        self.transport.set_disconnect_on_amend(True)
        self.assertEqual(self.adapter.submit_order(intent("offline-protect"), self.now)["status"],
                         "SENT_PENDING_ACK")
        results = self.adapter.receive()
        self.assertEqual([item["status"] for item in results],
                         ["ACCEPTED", "FILLED", "DISCONNECTED"])
        self.assertEqual(self.adapter.frozen, "PROTECTION_PENDING")
        position_id = int(self.adapter.orders[1]["position_id"])
        self.assertFalse(self.adapter.positions[position_id]["protected"])
        self.assertTrue(self.adapter.positions[position_id]["protection_pending"])
        self.assertEqual(self.adapter.submit_order(intent("blocked"), self.now)["status"],
                         "FROZEN")

        restarted = CTraderDemoAdapter(self.transport, auth(self.now), journal_path=journal)
        self.assertEqual(restarted.frozen, "PROTECTION_PENDING")
        self.assertFalse(restarted.positions[position_id]["protected"])
        self.assertTrue(restarted.positions[position_id]["protection_pending"])
        self.assertEqual(restarted.submit_order(intent("restart-blocked"), self.now)["status"],
                         "FROZEN")
        self.assertIsNone(restarted.positions[position_id]["sl"])

        self.transport.reconnect()
        self.assertEqual(restarted.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(restarted.receive()[0]["status"], "RECONCILIATION_MISMATCH")
        self.assertEqual(
            restarted.amend_protection(position_id, "1.08000", "1.09500", self.now)["status"],
            "SENT_PROTECTION_AMEND")
        self.assertEqual(restarted.receive()[0]["status"], "PROTECTION_UPDATED")
        self.assertTrue(restarted.positions[position_id]["protected"])
        self.assertFalse(restarted.positions[position_id]["protection_pending"])
        self.assertEqual(restarted.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(restarted.receive()[0]["status"], "RECONCILED")
        self.assertIsNone(restarted.frozen)
        self.assertEqual(
            restarted.submit_order(intent("resumed-entry", volume=1000), self.now)["status"],
            "SENT_PENDING_ACK")

    def test_partial_fills_duplicate_events_cancel_and_settlement(self):
        self.transport.queue_behavior("partial", "accept_partial")
        sent = self.adapter.submit_order(intent("partial"), self.now)
        self.assertEqual(sent["status"], "SENT_PENDING_ACK")
        self.assertEqual(self.adapter.submit_order(intent("blocked"), self.now)["reason"],
                         "UNRESOLVED_ORDER")
        events = self.adapter.receive()
        self.assertEqual([item["status"] for item in events],
                         ["ACCEPTED", "PARTIAL", "PROTECTION_UPDATED"])
        self.assertEqual(self.adapter.orders[1]["state"], "PARTIAL")
        self.assertEqual(self.adapter.orders[1]["filled_volume"], 1000)
        self.assertEqual(self.adapter.report(self.now)["positions"][0]["volume"], 1000)
        # Finish remaining volume and reject duplicate exact delivery.
        self.transport.fill_remaining("partial")
        fill_event = list(self.transport.incoming)[0]
        self.assertEqual(self.adapter.receive()[0]["status"], "FILLED")
        position_id = self.adapter.orders[1]["position_id"]
        self.transport.inject(fill_event["payloadType"], fill_event["payload"])
        self.assertEqual(self.adapter.receive()[0]["status"], "DUPLICATE_IGNORED")
        self.assertEqual(self.adapter.report(self.now)["positions"][0]["volume"], 2000)

        self.transport.queue_behavior("cancel-me", "accept_only")
        self.assertEqual(self.adapter.submit_order(intent("cancel-me"), self.now)["status"],
                         "SENT_PENDING_ACK")
        self.assertEqual(self.adapter.receive()[0]["status"], "ACCEPTED")
        self.assertEqual(self.adapter.cancel_order("cancel-me", self.now)["status"],
                         "SENT_CANCEL")
        self.assertEqual(self.transport.sent[-1]["payloadType"], CANCEL_ORDER_REQ)
        self.assertEqual(self.adapter.receive()[0]["status"], "CANCELLED")
        self.assertEqual(self.adapter.orders[2]["state"], "CANCELLED")

        self.transport.set_close_price("EURUSD", "1.08400")
        self.assertEqual(self.adapter.close_position(position_id, 2000, self.now)["status"],
                         "SENT_CLOSE")
        self.assertEqual(self.transport.sent[-1]["payloadType"], CLOSE_POSITION_REQ)
        close_event = copy.deepcopy(list(self.transport.incoming)[0])
        self.assertEqual(self.adapter.receive()[0]["status"], "CLOSED")
        report = self.adapter.report(self.now)
        self.assertEqual(report["positions"], [])
        self.assertEqual(len(report["settlements"]), 1)
        self.assertEqual(report["consecutive_losses"], 1)
        self.assertEqual(Decimal(report["settlements"][0]["net"]), Decimal("-22.0"))

        self.transport.inject(close_event["payloadType"], close_event["payload"])
        self.assertEqual(self.adapter.receive()[0]["status"], "DUPLICATE_IGNORED")
        self.assertEqual(len(self.adapter.settlements), 1)
        conflicting = copy.deepcopy(close_event)
        conflicting["payload"]["deal"]["executionPrice"] = 1.08410
        self.transport.inject(conflicting["payloadType"], conflicting["payload"])
        self.assertEqual(self.adapter.receive()[0]["status"], "PROTOCOL_ERROR")
        self.assertEqual(len(self.adapter.settlements), 1)

    def test_reject_disconnect_reconnect_and_reconciliation(self):
        self.transport.queue_behavior("rejected", "reject")
        self.assertEqual(self.adapter.submit_order(intent("rejected"), self.now)["status"],
                         "SENT_PENDING_ACK")
        self.assertEqual(self.adapter.receive()[0]["status"], "REJECTED")
        self.assertEqual(self.adapter.orders[1]["state"], "REJECTED")

        self.transport.queue_behavior("offline", "disconnect")
        unknown = self.adapter.submit_order(intent("offline"), self.now)
        self.assertEqual(unknown["status"], "UNKNOWN")
        self.assertEqual(self.adapter.frozen, "BROKER_STATE_UNEXPLAINED")
        self.assertEqual(self.adapter.submit_order(intent("blocked"), self.now)["status"],
                         "FROZEN")
        self.assertEqual(self.adapter.receive()[0]["status"], "DISCONNECTED")
        self.transport.reconnect()
        self.assertEqual(self.adapter.request_reconcile(self.now)["status"],
                         "SENT_RECONCILE")
        self.assertEqual(self.transport.sent[-1]["payloadType"], RECONCILE_REQ)
        result = self.adapter.receive()
        self.assertEqual(result[0]["status"], "RECONCILED")
        self.assertEqual(self.adapter.orders[2]["state"], "ACCEPTED")
        self.assertIsNone(self.adapter.frozen)

        self.transport.fill_remaining("offline")
        self.assertEqual(self.adapter.receive()[0]["status"], "FILLED")
        position_id = self.adapter.orders[2]["position_id"]
        self.transport.positions[position_id]["stopLoss"] = 1.07900
        self.assertEqual(self.adapter.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(self.adapter.receive()[0]["status"], "RECONCILIATION_MISMATCH")
        self.assertIn("RECONCILIATION_MISMATCH", self.adapter.freeze_reasons)
        self.transport.positions[position_id]["stopLoss"] = 1.08000
        self.assertEqual(self.adapter.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(self.adapter.receive()[0]["status"], "RECONCILED")
        self.assertIsNone(self.adapter.frozen)

    def test_fill_while_unknown_keeps_freeze_until_reconcile(self):
        self.transport.queue_behavior("offline", "disconnect")
        self.assertEqual(self.adapter.submit_order(intent("offline"), self.now)["status"],
                         "UNKNOWN")
        self.transport.reconnect()
        self.transport.fill_remaining("offline")
        self.assertEqual(self.adapter.receive()[0]["status"], "FILLED")
        self.assertEqual(self.adapter.orders[1]["state"], "FILLED")
        self.assertEqual(self.adapter.orders[1]["broker_order_id"], 1000)
        self.assertIn("BROKER_STATE_UNEXPLAINED", self.adapter.freeze_reasons)
        self.assertEqual(self.adapter.submit_order(intent("blocked"), self.now)["status"],
                         "FROZEN")
        self.assertEqual(self.adapter.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(self.adapter.receive()[0]["status"], "RECONCILED")
        self.assertIsNone(self.adapter.frozen)
        self.assertEqual(self.adapter.positions[7000]["volume"], 2000)

    def test_kill_switch_reducing_only_and_operator_review(self):
        position_id = self.fill()
        self.assertEqual(self.adapter.kill_switch("manual test")["status"], "KILL_SWITCH_ENGAGED")
        blocked = self.adapter.submit_order(intent("blocked"), self.now)
        self.assertEqual(blocked["status"], "FROZEN")
        sent_count = len(self.transport.sent)
        # Independently authorized risk-reducing protection remains available.
        self.assertEqual(self.adapter.amend_protection(position_id, "1.08100", "1.09600", self.now)["status"],
                         "SENT_PROTECTION_AMEND")
        self.adapter.receive()
        self.transport.set_close_price("EURUSD", "1.08600")
        self.assertEqual(self.adapter.close_position(position_id, 2000, self.now)["status"],
                         "SENT_CLOSE")
        self.adapter.receive()
        self.assertEqual(len(self.transport.sent), sent_count + 2)
        before = self.adapter.resume_after_operator_review("reviewed", self.now)
        self.assertEqual(before["reason"], "RECONCILIATION_REQUIRED")
        self.assertEqual(self.adapter.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(self.adapter.receive()[0]["status"], "RECONCILED")
        with self.assertRaises(ValueError):
            self.adapter.resume_after_operator_review("", self.now)
        resumed = self.adapter.resume_after_operator_review("operator reviewed", self.now)
        self.assertEqual(resumed["status"], "RESUMED_AFTER_OPERATOR_REVIEW")
        self.assertIsNone(self.adapter.frozen)

    def test_three_consecutive_losses_freeze_entries(self):
        journal = Path(self.temp.name) / "losses.jsonl"
        self.adapter = CTraderDemoAdapter(self.transport, auth(self.now), journal_path=journal)
        for index in range(3):
            self.transport.set_close_price("EURUSD", "1.08000")
            position_id = self.fill(f"loss-{index}")
            self.assertEqual(self.adapter.close_position(position_id, 2000, self.now)["status"],
                             "SENT_CLOSE")
            self.adapter.receive()
        report = self.adapter.report(self.now)
        self.assertEqual(report["consecutive_losses"], 3)
        self.assertEqual(report["frozen"], "THREE_CONSECUTIVE_LOSSES")
        self.assertEqual(self.adapter.submit_order(intent("after-losses"), self.now)["status"],
                         "FROZEN")
        restarted = CTraderDemoAdapter(self.transport, auth(self.now), journal_path=journal)
        self.assertEqual(restarted.report(self.now), report)
        self.assertEqual(restarted.consecutive_losses, 3)
        self.assertEqual(restarted.frozen, "THREE_CONSECUTIVE_LOSSES")

    def test_silent_order_heartbeat_rate_limit_and_reconcile_recovery(self):
        self.transport.queue_behavior("silent", "silent")
        self.assertEqual(self.adapter.submit_order(intent("silent"), self.now)["status"],
                         "SENT_PENDING_ACK")
        self.assertEqual(self.adapter.receive(), [])
        self.assertEqual(self.adapter.orders[1]["state"], "PENDING")

        self.transport.inject(HEARTBEAT, {})
        self.assertEqual(self.adapter.receive(1)[0]["status"], "HEARTBEAT")
        self.assertEqual(self.adapter.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(self.transport.sent[-1]["payloadType"], RECONCILE_REQ)
        self.assertEqual(self.adapter.receive()[0]["status"], "RECONCILED")
        self.assertEqual(self.adapter.orders[1]["state"], "ACCEPTED")
        self.assertIsNone(self.adapter.frozen)
        self.transport.fill_remaining("silent")
        self.assertEqual(self.adapter.receive()[0]["status"], "FILLED")

        self.transport.queue_behavior("rate-limited", "silent")
        self.assertEqual(self.adapter.submit_order(intent("rate-limited"), self.now)["status"],
                         "SENT_PENDING_ACK")
        self.transport.inject(
            OA_ERROR_RES,
            {"ctidTraderAccountId": 12345, "errorCode": "CH_RL_LIMIT"},
            client_msg_id="demo-order-rate-limited")
        self.assertEqual(self.adapter.receive()[0]["status"], "PROTOCOL_ERROR")
        self.assertEqual(self.adapter.orders[2]["state"], "UNKNOWN")
        self.assertEqual(self.adapter.frozen, "BROKER_STATE_UNEXPLAINED")
        self.assertEqual(self.adapter.submit_order(intent("blocked"), self.now)["status"],
                         "FROZEN")
        self.assertEqual(self.adapter.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(self.adapter.receive()[0]["status"], "RECONCILED")
        self.assertEqual(self.adapter.orders[2]["state"], "ACCEPTED")
        self.assertIsNone(self.adapter.frozen)

        bounded_transport = transport()
        bounded = CTraderDemoAdapter(bounded_transport, auth(self.now))
        bounded.submit_order(intent("bounded"), self.now)
        self.assertEqual([item["status"] for item in bounded.receive(1)], ["ACCEPTED"])
        self.assertEqual([item["status"] for item in bounded.receive(1)], ["FILLED"])

    def test_malformed_and_conflicting_broker_messages_fail_closed(self):
        self.transport.queue_behavior("conflict", "accept_partial")
        self.assertEqual(self.adapter.submit_order(intent("conflict"), self.now)["status"],
                         "SENT_PENDING_ACK")
        partial_event = copy.deepcopy(list(self.transport.incoming)[1])
        events = self.adapter.receive()
        self.assertEqual([item["status"] for item in events],
                         ["ACCEPTED", "PARTIAL", "PROTECTION_UPDATED"])
        position_id = self.adapter.orders[1]["position_id"]

        bad = copy.deepcopy(partial_event)
        bad["payload"]["deal"]["executionPrice"] = 1.08520
        self.transport.inject(bad["payloadType"], bad["payload"])
        self.assertEqual(self.adapter.receive()[0]["status"], "PROTOCOL_ERROR")
        self.assertIn("BROKER_STATE_UNEXPLAINED", self.adapter.freeze_reasons)
        self.assertEqual(self.adapter.orders[1]["state"], "PARTIAL")
        self.assertEqual(self.adapter.positions[position_id]["volume"], 1000)

        wrong_account = copy.deepcopy(partial_event)
        wrong_account["payload"]["ctidTraderAccountId"] = 99999
        self.transport.inject(wrong_account["payloadType"], wrong_account["payload"])
        self.assertEqual(self.adapter.receive()[0]["status"], "PROTOCOL_ERROR")

        self.transport.inject(COMMON_ERROR, {"errorCode": "UNMATCHED"},
                              client_msg_id="demo-order-missing")
        self.assertEqual(self.adapter.receive()[0]["status"], "PROTOCOL_ERROR")
        self.transport.inject(EXECUTION_EVENT, {
            "ctidTraderAccountId": 12345, "executionType": 7, "errorCode": "X",
            "order": {"orderId": 9999, "clientOrderId": "missing"}})
        self.assertEqual(self.adapter.receive()[0]["status"], "PROTOCOL_ERROR")
        self.assertEqual(self.adapter.positions[position_id]["volume"], 1000)

    def test_short_xau_limits_and_client_order_idempotency(self):
        short = self.adapter.submit_order(
            intent("short", side="SELL", sl="1.09000", tp="1.08000"), self.now)
        self.assertEqual(short["status"], "SENT_PENDING_ACK")
        events = self.adapter.receive()
        self.assertEqual([item["status"] for item in events],
                         ["ACCEPTED", "FILLED", "PROTECTION_UPDATED"])
        position_id = int(next(item["position_id"] for item in events
                               if item["status"] == "FILLED"))
        position = self.adapter.report(self.now)["positions"][0]
        self.assertEqual(position["side"], "SHORT")
        self.assertEqual(position["sl"], "1.09000")
        self.assertEqual(position["tp"], "1.08000")

        sent_count = len(self.transport.sent)
        duplicate = self.adapter.submit_order(
            intent("short", side="SELL", sl="1.09000", tp="1.08000"), self.now)
        self.assertEqual(duplicate["status"], "DUPLICATE_IGNORED")
        self.assertEqual(len(self.transport.sent), sent_count)
        conflict = self.adapter.submit_order(
            intent("short", side="SELL", sl="1.09000", tp="1.08000", leverage=20), self.now)
        self.assertEqual(conflict["status"], "REJECTED")
        self.assertEqual(conflict["reason"], "CLIENT_ORDER_ID_CONFLICT")
        self.assertEqual(len(self.transport.sent), sent_count)
        self.assertEqual(
            self.adapter.amend_protection(position_id, "1.08800", "1.08000", self.now)["status"],
            "SENT_PROTECTION_AMEND")
        self.assertEqual(self.adapter.receive()[0]["status"], "PROTECTION_UPDATED")

        unauthorized = CTraderDemoAdapter(
            transport(), auth(self.now, instruments=["EURUSD"]))
        with self.assertRaisesRegex(ValueError, "authorized instrument"):
            unauthorized.submit_order(intent(
                "xau", symbol="XAUUSD", volume=100, reference_price="2000.50",
                sl="1999.50", tp="2002.00", leverage=20), self.now)
        self.assertEqual(unauthorized.transport.sent, [])
        margin = CTraderDemoAdapter(transport(), auth(self.now, max_margin=1.0))
        self.assertEqual(margin.submit_order(intent("margin"), self.now)["reason"],
                         "MARGIN_LIMIT")
        quantity = CTraderDemoAdapter(
            transport(), auth(self.now, max_position_quantity=1.0))
        self.assertEqual(quantity.submit_order(intent("quantity"), self.now)["reason"],
                         "POSITION_LIMIT")

        xau = CTraderDemoAdapter(transport(), auth(self.now))
        self.assertEqual(xau.submit_order(intent(
            "xau-ok", symbol="XAUUSD", volume=100, reference_price="2000.50",
            sl="1999.50", tp="2002.00", leverage=20), self.now)["status"],
            "SENT_PENDING_ACK")
        self.assertEqual([item["status"] for item in xau.receive()],
                         ["ACCEPTED", "FILLED", "PROTECTION_UPDATED"])
        xau_position = xau.report(self.now)["positions"][0]
        self.assertEqual(xau_position["entry_price"], "2000.50")
        self.assertEqual(xau_position["sl"], "1999.50")

    def test_reconciliation_mismatch_duplicates_and_disconnected_resume(self):
        self.fill()
        self.assertEqual(self.adapter.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(self.adapter.receive()[0]["status"], "RECONCILED")
        self.assertEqual(self.adapter.last_reconcile_status, "RECONCILED")

        self.transport.inject(RECONCILE_RES, {
            "ctidTraderAccountId": 12345, "returnProtectionOrders": False,
            "position": [], "order": []})
        self.assertEqual(self.adapter.receive()[0]["status"], "RECONCILIATION_MISMATCH")
        self.assertIn("RECONCILIATION_MISMATCH", self.adapter.freeze_reasons)

        snapshot = copy.deepcopy(next(iter(self.transport.positions.values())))
        self.transport.inject(RECONCILE_RES, {
            "ctidTraderAccountId": 12345, "returnProtectionOrders": False,
            "position": [snapshot, copy.deepcopy(snapshot)], "order": []})
        self.assertEqual(self.adapter.receive()[0]["status"], "PROTOCOL_ERROR")

        self.assertEqual(self.adapter.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(self.adapter.receive()[0]["status"], "RECONCILED")
        self.assertIsNone(self.adapter.frozen)

        self.transport.set_disconnected(True)
        self.assertEqual(self.adapter.receive()[0]["status"], "DISCONNECTED")
        self.assertEqual(self.adapter.last_reconcile_status, "DISCONNECTED")
        self.assertEqual(
            self.adapter.resume_after_operator_review("review", self.now)["status"],
            "DISCONNECTED")
        self.transport.reconnect()
        self.assertEqual(self.adapter.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(self.adapter.receive()[0]["status"], "RECONCILED")
        self.assertEqual(self.adapter.kill_switch("test")["status"], "KILL_SWITCH_ENGAGED")
        self.assertEqual(
            self.adapter.resume_after_operator_review("operator reviewed", self.now)["status"],
            "RESUMED_AFTER_OPERATOR_REVIEW")
        self.assertIsNone(self.adapter.frozen)

    def test_journal_scope_concurrency_and_secret_absence(self):
        journal = Path(self.temp.name) / "scope.jsonl"
        first_transport = transport()
        first = CTraderDemoAdapter(first_transport, auth(self.now), journal_path=journal)
        self.assertEqual(first.submit_order(intent("scoped"), self.now)["status"],
                         "SENT_PENDING_ACK")
        self.assertEqual([item["status"] for item in first.receive()],
                         ["ACCEPTED", "FILLED", "PROTECTION_UPDATED"])
        raw = journal.read_bytes()
        for marker in (b"credential_scope", b"fixture-operator",
                       b"evidence_sha256", b"network_access"):
            self.assertNotIn(marker, raw)
        header = json.loads(raw.splitlines()[0])
        self.assertEqual(header["kind"], "SCOPE")
        self.assertNotIn("account_id", header["payload"])

        changed = contracts()
        changed["EURUSD"] = DemoContract(
            symbol="EURUSD", symbol_id=7, digits=5, tick_size=".00001",
            min_volume=1000, max_volume=100000, volume_step=1000,
            base_units_per_lot="1000", max_leverage=30,
            min_stop_distance=".00020")
        for other in (transport(account_id=54321), transport(account_alias="DEMO-2"),
                      transport(contract_map=changed)):
            with self.assertRaisesRegex(ValueError, "journal scope mismatch"):
                CTraderDemoAdapter(other, auth(self.now), journal_path=journal)

        stale_transport = transport()
        stale = CTraderDemoAdapter(stale_transport, auth(self.now), journal_path=journal)
        self.assertEqual(first.submit_order(intent("second"), self.now)["status"],
                         "SENT_PENDING_ACK")
        with self.assertRaisesRegex(ValueError, "concurrent journal modification"):
            stale.kill_switch("stale writer")
        self.assertEqual(stale_transport.sent, [])

        tampered = Path(self.temp.name) / "tampered.jsonl"
        tampered.write_bytes(raw.replace(b"scoped", b"tamper"))
        with self.assertRaises(ValueError):
            CTraderDemoAdapter(transport(), auth(self.now), journal_path=tampered)

    def test_journal_write_failure_is_fail_closed_and_recoverable(self):
        journal = Path(self.temp.name) / "write-fault.jsonl"
        self.adapter = CTraderDemoAdapter(self.transport, auth(self.now), journal_path=journal)
        original = DurableLifecycleLog.append

        def fail_on(kind):
            def wrapper(log_self, record_kind, payload):
                if record_kind == kind:
                    raise OSError(28, "No space left on device")
                return original(log_self, record_kind, payload)
            return wrapper

        with mock.patch.object(DurableLifecycleLog, "append", autospec=True,
                               side_effect=fail_on("INTENT")):
            with self.assertRaises(OSError):
                self.adapter.submit_order(intent("no-space"), self.now)
        self.assertEqual(self.transport.sent, [])
        self.assertEqual(self.adapter.orders, {})

        self.transport.queue_behavior("disk-fault", "accept_fill")
        self.assertEqual(self.adapter.submit_order(intent("disk-fault"), self.now)["status"],
                         "SENT_PENDING_ACK")
        self.assertEqual(self.adapter.receive(1)[0]["status"], "ACCEPTED")
        with mock.patch.object(DurableLifecycleLog, "append", autospec=True,
                               side_effect=fail_on("PROTECTION_INTENT")):
            result = self.adapter.receive(1)[0]
        self.assertEqual(result["status"], "PROTOCOL_ERROR")
        position_id = int(self.adapter.orders[1]["position_id"])
        self.assertEqual(self.adapter.orders[1]["state"], "FILLED")
        self.assertFalse(self.adapter.positions[position_id]["protected"])
        self.assertFalse(self.adapter.positions[position_id]["protection_pending"])
        self.assertIn("BROKER_STATE_UNEXPLAINED", self.adapter.freeze_reasons)
        self.assertEqual(self.adapter.submit_order(intent("blocked"), self.now)["status"],
                         "FROZEN")

        restarted = CTraderDemoAdapter(self.transport, auth(self.now), journal_path=journal)
        self.assertEqual(restarted.orders[1]["state"], "FILLED")
        self.assertFalse(restarted.positions[position_id]["protected"])
        self.assertIn("PROTECTION_REQUIRED", restarted.freeze_reasons)
        self.assertEqual(restarted.submit_order(intent("restart-blocked"), self.now)["status"],
                         "FROZEN")
        self.assertEqual(restarted.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(restarted.receive()[0]["status"], "RECONCILED")
        self.assertIn("PROTECTION_REQUIRED", restarted.freeze_reasons)
        self.assertEqual(
            restarted.amend_protection(position_id, "1.08000", "1.09500", self.now)["status"],
            "SENT_PROTECTION_AMEND")
        self.assertEqual(restarted.receive()[0]["status"], "PROTECTION_UPDATED")
        self.assertEqual(restarted.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(restarted.receive()[0]["status"], "RECONCILED")
        self.assertIsNone(restarted.frozen)
        self.assertEqual(
            restarted.submit_order(intent("after-disk-fault", volume=1000), self.now)["status"],
            "SENT_PENDING_ACK")

    def test_restart_replays_durable_journal_and_rejects_corruption(self):
        journal = Path(self.temp.name) / "demo-lifecycle.jsonl"
        adapter = CTraderDemoAdapter(self.transport, auth(self.now), journal_path=journal)
        sent = adapter.submit_order(intent("restart"), self.now)
        self.assertEqual(sent["status"], "SENT_PENDING_ACK")
        events = adapter.receive()
        self.assertEqual([item["status"] for item in events],
                         ["ACCEPTED", "FILLED", "PROTECTION_UPDATED"])
        position_id = int(next(item["position_id"] for item in events
                               if item["status"] == "FILLED"))
        self.transport.set_close_price("EURUSD", "1.08600")
        self.assertEqual(adapter.close_position(position_id, 1000, self.now)["status"],
                         "SENT_CLOSE")
        self.assertEqual(adapter.receive()[0]["status"], "PARTIAL_CLOSE")
        before = adapter.report(self.now)

        restarted = CTraderDemoAdapter(self.transport, auth(self.now), journal_path=journal)
        self.assertTrue(restarted.restart_reconcile_required)
        self.assertFalse(before["restart_reconcile_required"])
        self.assertEqual(restarted.positions[position_id]["volume"], 1000)
        self.assertEqual(len(restarted.settlements), 1)
        self.assertEqual(restarted.submit_order(
            intent("blocked-after-restart", volume=1000), self.now)["status"], "FROZEN")
        restored = restarted.report(self.now)
        self.assertEqual(restored["orders"], before["orders"])
        self.assertEqual(restored["positions"], before["positions"])
        self.assertEqual(restored["settlements"], before["settlements"])
        self.assertEqual(restarted.request_reconcile(self.now)["status"], "SENT_RECONCILE")
        self.assertEqual(restarted.receive()[0]["status"], "RECONCILED")
        self.assertFalse(restarted.restart_reconcile_required)
        self.assertIsNone(restarted.frozen)

        corrupt = Path(self.temp.name) / "corrupt.jsonl"
        corrupt.write_bytes(journal.read_bytes() + b'{"seq":99}\n')
        with self.assertRaises(ValueError):
            CTraderDemoAdapter(self.transport, auth(self.now), journal_path=corrupt)
        torn = Path(self.temp.name) / "torn.jsonl"
        torn.write_bytes(journal.read_bytes()[:-5])
        with self.assertRaises(ValueError):
            CTraderDemoAdapter(self.transport, auth(self.now), journal_path=torn)


if __name__ == "__main__":
    unittest.main()
