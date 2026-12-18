"""M10 shadow executable boundary tests; synthetic component only."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest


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


def main(argv):
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} TRADING_BOT_SHADOW")
    ShadowServiceCliTest.executable = argv[1]
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ShadowServiceCliTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
