"""M10 shadow executable boundary tests; synthetic component only."""
from __future__ import annotations

import json
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "training"))
import shadow_journal_reference as reference


class ShadowServiceCliTest(unittest.TestCase):
    executable: str

    def run_cli(self, *args):
        return subprocess.run([self.executable, *args], text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)

    def test_status_and_self_test_are_read_only(self):
        status = self.run_cli("--status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("SHADOW_ONLY", status.stdout)
        self.assertIn("orders_authorized=false", status.stdout)
        self.assertIn("broker_access=false", status.stdout)

        result = self.run_cli("--shadow-only", "--self-test")
        self.assertEqual(result.returncode, 0, result.stderr)
        record = json.loads(result.stdout)
        self.assertEqual(record["schema"], "TBM10SHADOW01")
        self.assertEqual(record["mode"], "SHADOW_ONLY")
        self.assertEqual(record["decision"], "ALLOWED")
        self.assertTrue(record["allowed"])
        self.assertFalse(record["order_submitted"])
        self.assertFalse(record["broker_access"])
        self.assertTrue(record["shadow_only"])
        self.assertGreater(record["proposed_qty"], 0)
        self.assertLess(record["sl"], record["entry"])
        self.assertLess(record["entry"], record["tp"])
        self.assertEqual(len(record["fingerprint"]), 64)

    def test_live_or_unscoped_modes_are_refused(self):
        for args in (("--live",), (), ("--shadow-only",), ("--shadow-only", "--live")):
            result = self.run_cli(*args)
            self.assertNotEqual(result.returncode, 0, args)
            self.assertIn("SHADOW_ONLY", result.stderr)

    def test_rehashed_semantic_violation_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            journal = root / "valid.journal"
            created = self.run_cli(
                "--shadow-only", "--self-test", "--journal", str(journal))
            self.assertEqual(created.returncode, 0, created.stderr)
            raw = bytearray(journal.read_bytes())
            raw[84:88] = (1).to_bytes(4, "little")  # order_submitted = 1
            raw[512:544] = hashlib.sha256(raw[:512]).digest()
            semantic = root / "semantic.journal"
            semantic.write_bytes(raw)
            native = self.run_cli(
                "--shadow-only", "--verify-journal", str(semantic))
            self.assertNotEqual(native.returncode, 0)
            self.assertEqual(json.loads(native.stdout)["status"], "INVALID")
            with self.assertRaises(ValueError):
                reference.verify(semantic)

    def test_shadow_journal_append_deduplicate_and_verify(self):
        with tempfile.TemporaryDirectory() as directory:
            journal = Path(directory) / "shadow.journal"
            first = self.run_cli("--shadow-only", "--self-test", "--journal", str(journal))
            self.assertEqual(first.returncode, 0, first.stderr)
            record = json.loads(first.stdout)
            self.assertTrue(record["journal_appended"])
            self.assertFalse(record["journal_duplicate"])
            self.assertEqual(record["journal_sequence"], 1)
            self.assertEqual(record["journal_records"], 1)
            first_latency = record["decision_latency_us"]
            self.assertEqual(len(record["journal_head"]), 64)
            self.assertFalse(record["order_submitted"])
            self.assertFalse(record["model_qualified"])
            self.assertFalse(record["authentic_market_data"])
            self.assertEqual(journal.stat().st_size, 16 + 544)

            second = self.run_cli("--shadow-only", "--self-test", "--journal", str(journal))
            self.assertEqual(second.returncode, 0, second.stderr)
            duplicate = json.loads(second.stdout)
            self.assertFalse(duplicate["journal_appended"])
            self.assertTrue(duplicate["journal_duplicate"])
            self.assertEqual(duplicate["journal_sequence"], 1)
            self.assertEqual(duplicate["journal_records"], 1)
            self.assertEqual(duplicate["decision_latency_us"], first_latency)
            self.assertEqual(journal.stat().st_size, 16 + 544)

            verified = self.run_cli("--shadow-only", "--verify-journal", str(journal))
            self.assertEqual(verified.returncode, 0, verified.stderr)
            summary = json.loads(verified.stdout)
            self.assertEqual(summary["status"], "VALID")
            self.assertEqual(summary["records"], 1)
            self.assertEqual(summary["decisions"], 1)
            self.assertEqual(summary["allowed"], 1)
            self.assertEqual(summary["outcomes"], 0)
            self.assertFalse(summary["order_submitted_any"])
            self.assertFalse(summary["model_qualified_any"])
            self.assertFalse(summary["authentic_market_data_any"])
            self.assertTrue(summary["shadow_only"])
            self.assertFalse(summary["broker_access"])
            independent = reference.verify(journal)
            self.assertEqual(independent["status"], "VALID")
            self.assertEqual(independent["head_hash"], summary["head_hash"])

            raw = bytearray(journal.read_bytes())
            raw[16 + 128] ^= 1
            journal.write_bytes(raw)
            corrupt = self.run_cli("--shadow-only", "--verify-journal", str(journal))
            self.assertNotEqual(corrupt.returncode, 0)
            invalid = json.loads(corrupt.stdout)
            self.assertEqual(invalid["status"], "INVALID")
            self.assertFalse(invalid["order_submitted_any"])
            with self.assertRaises(ValueError):
                reference.verify(journal)

            missing = Path(directory) / "missing.journal"
            absent = self.run_cli("--shadow-only", "--verify-journal", str(missing))
            self.assertNotEqual(absent.returncode, 0)
            self.assertEqual(json.loads(absent.stdout)["status"], "INVALID")

            unwritable = Path(directory) / "missing-dir" / "shadow.journal"
            failed = self.run_cli("--shadow-only", "--self-test", "--journal", str(unwritable))
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse(unwritable.exists())


def main(argv):
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} TRADING_BOT_SHADOW")
    ShadowServiceCliTest.executable = argv[1]
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ShadowServiceCliTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
