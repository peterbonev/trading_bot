"""Offline canonical TBQSEQ01 -> shadow replay component CLI tests."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "training"))
import shadow_journal_reference as reference


def quote_price(minute: int) -> float:
    mid = (100.0 + 0.0006 * minute +
           0.8 * math.sin(2.0 * math.pi * minute / 240.0) +
           0.2 * math.sin(2.0 * math.pi * minute / 45.0))
    return round(mid, 5)


def write_stream(path: Path, start: int, end: int, skip=()) -> None:
    skipped = set(skip)
    sequence = 0
    with path.open("wb") as handle:
        handle.write(b"TBQSEQ01")
        for minute in range(start, end + 1):
            if minute in skipped:
                continue
            sequence += 1
            mid = quote_price(minute)
            handle.write(struct.pack(
                "<QQdd", sequence, minute * 60000 + 1000,
                round(mid - 0.01, 5), round(mid + 0.01, 5)))


def write_plan(path: Path, stream: Path, start: int, end: int,
               *, expected_sha=None, drop=None) -> None:
    stream_sha = expected_sha or hashlib.sha256(stream.read_bytes()).hexdigest()
    values = [
        "TBSHPLAN1",
        f"start={start}",
        f"end={end}",
        "bar_basis=mid",
        "provider_id=0",
        "feed_id=0",
        "instrument_id=0",
        "market_type_id=0",
        "key_instrument=0",
        "key_regime=2",
        "key_side=0",
        "key_horizon=5",
        "key_action=1",
        "min_contiguous=20",
        "max_quote_age_ms=1000",
        "evidence_ttl_min=20",
        "multiplier=1",
        "leverage=20",
        "min_qty=1",
        "step=1",
        "fee_bps=0.5",
        "slip_bps=0.5",
        f"data_manifest_sha256={stream_sha}",
        "session=0 20000",
    ]
    if drop:
        values = [line for line in values if not line.startswith(drop + "=")]
    path.write_text("\n".join(values) + "\n", encoding="utf-8")


class ShadowReplayCliTest(unittest.TestCase):
    executable: str

    def run_cli(self, *args):
        return subprocess.run([self.executable, *args], text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=30)

    def test_canonical_tbq_replay_journal_and_idempotency(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stream = root / "quotes.tbq"
            plan = root / "replay.plan"
            journal = root / "shadow.journal"
            write_stream(stream, 0, 15360)
            write_plan(plan, stream, 0, 15360)

            first = self.run_cli(
                "--shadow-only", "--replay-plan", str(plan),
                str(stream), str(journal))
            self.assertEqual(first.returncode, 0, first.stderr)
            result = json.loads(first.stdout)
            self.assertEqual(result["schema"], "TBM10SHADOWREPLAY01")
            self.assertEqual(result["status"], "COMPLETE")
            self.assertEqual(result["bars"], 15360)
            self.assertEqual(result["completed_origin"], 15360)
            self.assertGreaterEqual(result["eligible_origins"], 1)
            self.assertEqual(result["decisions"], result["eligible_origins"])
            self.assertEqual(result["allowed"] + result["rejected"] + result["frozen"],
                             result["decisions"])
            self.assertGreater(result["outcomes"], 0)
            self.assertGreaterEqual(result["pending_outcomes"], 1)
            self.assertEqual(result["journal_sequence"],
                             result["decisions"] + result["outcomes"])
            self.assertFalse(result["order_submitted_any"])
            self.assertFalse(result["broker_access"])
            self.assertFalse(result["model_qualified"])
            self.assertFalse(result["authentic_market_data"])
            self.assertFalse(result["campaign_qualified"])
            self.assertTrue(result["shadow_only"])
            self.assertEqual(result["data_provenance"],
                             "canonical_tbqseq01_component_fixture")
            self.assertEqual(result["stream_sha256"],
                             hashlib.sha256(stream.read_bytes()).hexdigest())
            for field in ("journal_head", "plan_sha256", "stream_sha256",
                          "model_sha256", "policy_sha256", "config_sha256",
                          "session_scope_sha256"):
                self.assertEqual(len(result[field]), 64, field)

            verified = self.run_cli(
                "--shadow-only", "--verify-journal", str(journal))
            self.assertEqual(verified.returncode, 0, verified.stderr)
            summary = json.loads(verified.stdout)
            self.assertEqual(summary["status"], "VALID")
            self.assertEqual(summary["records"], result["journal_sequence"])
            self.assertEqual(summary["decisions"], result["decisions"])
            self.assertEqual(summary["allowed"], result["allowed"])
            self.assertEqual(summary["rejected"], result["rejected"])
            self.assertEqual(summary["frozen"], result["frozen"])
            self.assertEqual(summary["outcomes"], result["outcomes"])
            self.assertFalse(summary["order_submitted_any"])
            self.assertFalse(summary["model_qualified_any"])
            self.assertFalse(summary["authentic_market_data_any"])
            self.assertTrue(summary["shadow_only"])
            self.assertFalse(summary["broker_access"])
            independent = reference.verify(journal)
            self.assertEqual(independent["status"], "VALID")
            for field in ("records", "decisions", "allowed", "rejected",
                          "frozen", "outcomes", "last_sequence", "head_hash",
                          "model_qualified_any", "authentic_market_data_any",
                          "order_submitted_any"):
                self.assertEqual(independent[field], summary[field], field)

            second = self.run_cli(
                "--shadow-only", "--replay-plan", str(plan),
                str(stream), str(journal))
            self.assertEqual(second.returncode, 0, second.stderr)
            duplicate = json.loads(second.stdout)
            self.assertEqual(duplicate["status"], "COMPLETE")
            self.assertEqual(duplicate["journal_sequence"],
                             result["journal_sequence"])
            self.assertEqual(duplicate["decisions"], result["decisions"])
            self.assertEqual(duplicate["outcomes"], result["outcomes"])
            verified_again = self.run_cli(
                "--shadow-only", "--verify-journal", str(journal))
            self.assertEqual(verified_again.returncode, 0, verified_again.stderr)
            self.assertEqual(json.loads(verified_again.stdout)["records"],
                             result["journal_sequence"])

    def test_tampered_stream_and_invalid_plan_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stream = root / "quotes.tbq"
            plan = root / "replay.plan"
            journal = root / "shadow.journal"
            write_stream(stream, 0, 15360)
            write_plan(plan, stream, 0, 15360)

            raw = bytearray(stream.read_bytes())
            raw[-1] ^= 1
            stream.write_bytes(raw)
            tampered = self.run_cli(
                "--shadow-only", "--replay-plan", str(plan),
                str(stream), str(journal))
            self.assertNotEqual(tampered.returncode, 0)
            self.assertEqual(json.loads(tampered.stdout)["status"], "INVALID")
            self.assertFalse(journal.exists())

            write_stream(stream, 0, 15360)
            bad_plan = root / "bad.plan"
            write_plan(bad_plan, stream, 0, 15360, drop="max_quote_age_ms")
            invalid_plan = self.run_cli(
                "--shadow-only", "--replay-plan", str(bad_plan),
                str(stream), str(journal))
            self.assertNotEqual(invalid_plan.returncode, 0)
            self.assertEqual(json.loads(invalid_plan.stdout)["status"], "INVALID")
            self.assertFalse(journal.exists())

            missing_journal_parent = root / "missing" / "shadow.journal"
            failed_journal = self.run_cli(
                "--shadow-only", "--replay-plan", str(plan),
                str(stream), str(missing_journal_parent))
            self.assertNotEqual(failed_journal.returncode, 0)
            self.assertEqual(json.loads(failed_journal.stdout)["status"], "INVALID")
            self.assertFalse(missing_journal_parent.exists())

    def test_missing_minute_is_incomplete_without_fabricated_bar(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stream = root / "gap.tbq"
            plan = root / "gap.plan"
            journal = root / "gap.journal"
            write_stream(stream, 0, 15360, skip=(15359,))
            write_plan(plan, stream, 0, 15360)
            result = self.run_cli(
                "--shadow-only", "--replay-plan", str(plan),
                str(stream), str(journal))
            self.assertEqual(result.returncode, 1, result.stderr)
            summary = json.loads(result.stdout)
            self.assertEqual(summary["status"], "INCOMPLETE")
            self.assertEqual(summary["completed_origin"], 15359)
            self.assertEqual(summary["bars"], 15359)
            self.assertFalse(summary["order_submitted_any"])
            verified = self.run_cli(
                "--shadow-only", "--verify-journal", str(journal))
            self.assertEqual(verified.returncode, 0, verified.stderr)
            self.assertEqual(json.loads(verified.stdout)["status"], "VALID")
            independent = reference.verify(journal)
            self.assertEqual(independent["status"], "VALID")

    def test_malformed_plans_and_unsafe_inputs_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stream = root / "quotes.tbq"
            plan = root / "replay.plan"
            write_stream(stream, 0, 15360)
            write_plan(plan, stream, 0, 15360)
            base_lines = plan.read_text(encoding="utf-8").splitlines()

            def variant(name, lines, *, raw_suffix=b""):
                target = root / f"{name}.plan"
                target.write_bytes(("\n".join(lines) + "\n").encode("utf-8") + raw_suffix)
                journal = root / f"{name}.journal"
                result = self.run_cli(
                    "--shadow-only", "--replay-plan", str(target),
                    str(stream), str(journal))
                self.assertNotEqual(result.returncode, 0, name)
                self.assertEqual(json.loads(result.stdout)["status"], "INVALID", name)
                self.assertFalse(journal.exists(), name)

            variant("duplicate", base_lines + ["start=0"])
            variant("unknown", base_lines + ["unexpected=1"])
            overlapping = [line for line in base_lines if line != "session=0 20000"]
            overlapping += ["session=0 100", "session=50 20000"]
            variant("overlap", overlapping)
            variant("leverage", [line.replace("leverage=20", "leverage=21")
                                 for line in base_lines])
            variant("fee", [line.replace("fee_bps=0.5", "fee_bps=-0.1")
                            for line in base_lines])
            variant("nan", [line.replace("fee_bps=0.5", "fee_bps=nan")
                            for line in base_lines])
            variant("nul", base_lines, raw_suffix=b"\x00extra=1")

            wrong_window = root / "window.plan"
            write_plan(wrong_window, stream, 10, 15360)
            journal = root / "window.journal"
            result = self.run_cli(
                "--shadow-only", "--replay-plan", str(wrong_window),
                str(stream), str(journal))
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)["status"], "INVALID")

            link = root / "link.tbq"
            link.symlink_to(stream)
            symlink_journal = root / "link.journal"
            result = self.run_cli(
                "--shadow-only", "--replay-plan", str(plan),
                str(link), str(symlink_journal))
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)["status"], "INVALID")
            self.assertFalse(symlink_journal.exists())

    def test_fresh_replay_parity_excludes_only_measured_latency(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stream = root / "quotes.tbq"
            plan = root / "replay.plan"
            write_stream(stream, 0, 15360)
            write_plan(plan, stream, 0, 15360)
            summaries = []
            journals = []
            for name in ("first.journal", "second.journal"):
                journal = root / name
                result = self.run_cli(
                    "--shadow-only", "--replay-plan", str(plan),
                    str(stream), str(journal))
                self.assertEqual(result.returncode, 0, result.stderr)
                summaries.append(json.loads(result.stdout))
                journals.append(journal)
            first, second = summaries
            for field in ("bars", "eligible_origins", "warmup_skips",
                          "decisions", "allowed", "rejected", "frozen",
                          "outcomes", "pending_outcomes", "first_origin",
                          "last_origin", "completed_origin", "journal_sequence",
                          "stream_sha256", "model_sha256", "policy_sha256",
                          "config_sha256", "session_scope_sha256"):
                self.assertEqual(first[field], second[field], field)
            raw_first = journals[0].read_bytes()
            raw_second = journals[1].read_bytes()
            self.assertEqual(len(raw_first), len(raw_second))
            self.assertEqual(raw_first[:16], raw_second[:16])
            self.assertEqual((len(raw_first) - 16) % 544, 0)
            for offset in range(16, len(raw_first), 544):
                a = raw_first[offset:offset + 544]
                b = raw_second[offset:offset + 544]
                self.assertEqual(a[8:12], b[8:12])
                if int.from_bytes(a[8:12], "little") == 1:
                    # Decisions may differ only in measured latency (168..176);
                    # chain position and record hashes are verified separately.
                    self.assertEqual(a[:168], b[:168])
                    self.assertEqual(a[176:448], b[176:448])
                else:
                    # Outcome links bind the exact immutable decision record
                    # hash, which changes with measured latency.
                    self.assertEqual(a[:448], b[:448])
            for journal in journals:
                verified = self.run_cli(
                    "--shadow-only", "--verify-journal", str(journal))
                self.assertEqual(verified.returncode, 0, verified.stderr)
                self.assertEqual(reference.verify(journal)["status"], "VALID")


def main(argv):
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} TRADING_BOT_SHADOW")
    ShadowReplayCliTest.executable = argv[1]
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ShadowReplayCliTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
