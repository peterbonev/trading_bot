"""Mock-only M11 lifecycle fault tests; no real broker or order authority."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from demo_authorization import gate, status, validate
from demo_execution_journal import replay
from m11_mock_lifecycle import Lifecycle, MockBroker


def auth(now_ms=1000, **overrides):
    value = dict(
        schema="TBDEMOAUTH01", environment="demo", broker="fixture-demo",
        account_alias="DEMO-1", credentials_real_money_access=False,
        instruments=["EURUSD"], max_exposure=10000.0, max_margin=1000.0,
        max_position_quantity=10.0, allowed_operations=["ORDER_SUBMIT", "REDUCE_ONLY"],
        expires_ms=now_ms + 5000, emergency_stop=True,
        credential_scope="order-and-read-demo-only", granted_by="fixture-operator",
        evidence_sha256="a" * 64)
    value.update(overrides)
    return value


def intent(**overrides):
    value = dict(order_id=1, symbol="EURUSD", side="LONG", quantity="2",
                 reference_price="100", sl="99", tp="102")
    value.update(overrides)
    return value


class M11MockLifecycleTest(unittest.TestCase):
    def test_full_partial_duplicate_and_settlement(self):
        lifecycle = Lifecycle()
        result = lifecycle.reserve_and_submit(intent(), 1000)
        self.assertEqual(result["status"], "ACCEPTED")
        self.assertFalse(result["order_authorized"])
        self.assertEqual(result["auth_reason"], "AUTHORIZATION_REQUIRED")
        self.assertEqual(lifecycle.apply_fill(1, 1, "1", "100")["status"], "PARTIAL")
        self.assertEqual(lifecycle.apply_fill(1, 2, "1", "100.5")["status"], "FILLED")
        self.assertEqual(lifecycle.apply_fill(1, 2, "1", "100.5")["status"], "DUPLICATE_IGNORED")
        self.assertIn(1, lifecycle.positions)
        self.assertEqual(lifecycle.positions[1]["sl"], "99")
        self.assertEqual(lifecycle.positions[1]["tp"], "102")
        closed = lifecycle.close_position(1, 3, "2", "101.5")
        self.assertEqual(closed["status"], "CLOSED")
        self.assertEqual(closed["realized_gross"], "3.0")
        self.assertEqual(closed["order_authorized"], False)
        report = lifecycle.report(1000)
        self.assertFalse(report["order_authorized"])
        self.assertFalse(report["execution_qualified"])
        self.assertEqual(report["authorization"]["status"], "AUTHORIZATION REQUIRED")

    def test_reject_unknown_reconcile_disconnect_and_restart(self):
        lifecycle = Lifecycle()
        self.assertEqual(lifecycle.reserve_and_submit(intent(order_id=1), 1000, "REJECT")["status"],
                         "REJECTED")
        self.assertEqual(lifecycle.reserve_and_submit(intent(order_id=2), 1000, "UNKNOWN")["status"],
                         "UNKNOWN")
        blocked = lifecycle.reserve_and_submit(intent(order_id=3), 1000)
        self.assertEqual(blocked["status"], "FROZEN")
        self.assertEqual(blocked["reason"], "BROKER_STATE_UNEXPLAINED")
        self.assertEqual(lifecycle.reconcile(2)["status"], "RECONCILED")
        self.assertIsNone(lifecycle.frozen)
        lifecycle.disconnect()
        self.assertEqual(lifecycle.reserve_and_submit(intent(order_id=4), 1000)["status"], "FROZEN")
        lifecycle.reconnect()
        self.assertIsNone(lifecycle.frozen)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "journal.jsonl"
            path.write_bytes(b"")
            # Exercise journal replay by copying the in-memory chain into a file.
            from demo_execution_journal import append, GENESIS
            append(path, GENESIS, dict(seq=1, order_id=1, kind="INTENT",
                                       symbol="EURUSD", side="LONG", quantity="2"))
            import json
            last = json.loads(path.read_text().splitlines()[-1])
            replayed = replay(path, last["hash"])
            self.assertEqual(replayed.seq, 1)

    def test_missing_protection_and_invalid_auth_are_refused(self):
        broker = MockBroker()
        with self.assertRaises(ValueError):
            broker.submit(1, intent(sl=None), "ACCEPT")
        valid = auth(1000)
        self.assertTrue(validate(valid, 1000)["pin"])
        self.assertEqual(gate(valid, "ORDER_SUBMIT", "EURUSD", 100, 10, 2, 1000),
                         (True, "DEMO_METADATA_ALLOWED"))
        self.assertEqual(gate(None, "ORDER_SUBMIT", "EURUSD", 100, 10, 2, 1000),
                         (False, "AUTHORIZATION_REQUIRED"))
        self.assertEqual(gate(valid, "ORDER_SUBMIT", "EURUSD", 100, 10, 2, 7000)[0], False)
        bad = auth(1000, credentials_real_money_access=True)
        self.assertEqual(gate(bad, "ORDER_SUBMIT", "EURUSD", 100, 10, 2, 1000),
                         (False, "AUTHORIZATION_INVALID"))
        self.assertFalse(status(valid, 1000)["order_authorized"])
        self.assertFalse(status(None, 1000)["demo_authorized"])


if __name__ == "__main__":
    unittest.main()
