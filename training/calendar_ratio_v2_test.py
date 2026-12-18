"""Independent Python offline-reader contract tests; synthetic wire fixtures."""
import io
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from training.calendar_ratio_v2 import (
    BASE_BYTES, FRAME_MINUTES, FRAME_WIDTH, PACKET_BYTES, SCHEMA,
    CalendarRatioError, audit_stream, parse_packet,
)


def fixture(*, origin=60001, dep=1, calendar=17, reopened=0, closed=0,
            closures=0, run=None, jump=0.0, count0=None, counts=None):
    if run is None:
        run = origin - reopened + 1 if reopened else origin - dep
    header = b"TBRATIO2" + struct.pack("<5Q", origin, 2, 6, 55, 1902)
    assert len(header) == 48
    out = bytearray(header)
    for step in FRAME_MINUTES:
        out.extend(struct.pack("<Q", 1))
        out.extend(struct.pack("<55d", (origin % step) / step, *([0.0] * 54)))
    out.extend(struct.pack("<1902d", *([0.0] * 1902)))
    assert len(out) == BASE_BYTES
    if counts is None:
        counts = (max(run, 241) if count0 is None else count0, 50, 50, 50, 50, 50)
    elapsed = FRAME_MINUTES
    out.extend(struct.pack("<7Qd12Q", calendar, dep, run, closures, 0,
                           reopened, closed, jump, *counts, *elapsed))
    assert len(out) == PACKET_BYTES
    return bytes(out)


def mutate(data, off, fmt, value):
    out = bytearray(data)
    struct.pack_into(fmt, out, off, value)
    return bytes(out)


class CalendarRatioV2ReaderTest(unittest.TestCase):
    def test_constants_and_canonical_raw_features(self):
        self.assertEqual((BASE_BYTES, PACKET_BYTES), (17952, 18112))
        data = fixture()
        p = parse_packet(data)
        self.assertEqual(p.origin, 60001)
        self.assertEqual(p.calendar_id, 17)
        self.assertEqual(p.frames[5].values[0], 1 / 240)
        row = p.training_input()
        self.assertEqual(row["schema"], SCHEMA)
        self.assertEqual(len(row["snapshot"]), 330)
        self.assertEqual(len(row["validity"]), 330)
        self.assertEqual(len(row["trailing"]), 1902)
        self.assertEqual(row["validity"].count(1), 6)
        self.assertNotIn("profit", row)
        self.assertNotIn("side", row)

    def test_closure_and_stream_audit(self):
        first = fixture()
        second = fixture(origin=60002)
        data = first + second
        result = audit_stream(io.BytesIO(data))
        self.assertEqual(result["packets"], 2)
        self.assertEqual(result["last_origin"], 60002)
        self.assertEqual(result["provenance"], "STRUCTURAL_ONLY_NOT_AUTHENTICATED")
        reopened = fixture(reopened=55000, closed=2880, closures=1, jump=8.5)
        p = parse_packet(reopened)
        self.assertEqual(p.run_minutes, 5002)
        self.assertEqual(p.closure_jump_bps, 8.5)
        with self.assertRaises(CalendarRatioError):
            audit_stream(io.BytesIO(second + first))
        with self.assertRaises(CalendarRatioError):
            audit_stream(io.BytesIO(first + fixture(calendar=18, origin=60002)))
        with self.assertRaises(CalendarRatioError):
            audit_stream(io.BytesIO(b""))

    def test_stream_session_transitions_must_be_causal_and_ordered(self):
        first = fixture(origin=60001, count0=60000)
        normal = fixture(origin=60002, count0=60001)
        valid_closure = fixture(origin=60250, reopened=60010, closed=6,
                                closures=1, run=241, count0=60242)
        result = audit_stream(io.BytesIO(first + normal + valid_closure))
        self.assertEqual(result["packets"], 3)
        self.assertEqual(result["last_origin"], 60250)

        bad_cases = {
            "closure_before_prior_packet": first + fixture(
                origin=60250, reopened=55000, closed=2880, closures=1,
                run=5251, count0=60242),
            "dependency_changed_without_reset": first + fixture(
                origin=60002, dep=2, count0=60000),
            "counts_decreased_without_reset": fixture(
                origin=60001, counts=(60000, 100, 50, 50, 50, 50)) + fixture(
                origin=60002, counts=(60001, 50, 50, 50, 50, 50)),
        }
        for name, data in bad_cases.items():
            with self.subTest(case=name), self.assertRaises(CalendarRatioError):
                audit_stream(io.BytesIO(data))

    def test_invalid_versions_lengths_masks_and_ages(self):
        b = fixture()
        bad = [b[:-1], b + b"\x00", b"TBRATIO1" + b[8:],
               mutate(b, 16, "<Q", 1), mutate(b, 24, "<Q", 7),
               mutate(b, 32, "<Q", 54), mutate(b, 40, "<Q", 1901),
               mutate(b, 8, "<Q", 0), mutate(b, 48, "<Q", 0),
               mutate(b, 48, "<Q", 1 << 55),
               mutate(b, 56, "<d", 0.1),
               mutate(b, 56, "<Q", 1 << 63),
               mutate(b, 64, "<d", 0.1),
               mutate(b, 64, "<d", float("nan")),
               mutate(b, BASE_BYTES - 8, "<d", -1),
               mutate(b, BASE_BYTES - 8, "<d", float("inf")),
               mutate(b, BASE_BYTES - 8, "<Q", 1 << 63)]
        for index, item in enumerate(bad):
            with self.subTest(index=index), self.assertRaises(CalendarRatioError):
                parse_packet(item)

    def test_invalid_calendar_metadata(self):
        b = fixture()
        bad = [mutate(b, BASE_BYTES, "<Q", 0),
               mutate(b, BASE_BYTES + 8, "<Q", 60001),
               mutate(b, BASE_BYTES + 16, "<Q", 240),
               mutate(b, BASE_BYTES + 16, "<Q", 60002),
               mutate(b, BASE_BYTES + 40, "<Q", 50000),
               mutate(b, BASE_BYTES + 48, "<Q", 200),
               mutate(b, BASE_BYTES + 56, "<d", 0.1),
               mutate(b, BASE_BYTES + 56, "<Q", 1 << 63),
               mutate(b, BASE_BYTES + 56, "<d", float("nan")),
               mutate(b, BASE_BYTES + 64, "<Q", 20),
               mutate(b, BASE_BYTES + 64 + 5*8, "<Q", 999999),
               mutate(b, BASE_BYTES + 112, "<Q", 2),
               mutate(b, BASE_BYTES + 112 + 5*8, "<Q", 241)]
        for index, item in enumerate(bad):
            with self.subTest(index=index), self.assertRaises(CalendarRatioError):
                parse_packet(item)
        b = fixture(reopened=55000, closed=2880, closures=1, jump=8.5)
        for offset, value in [(BASE_BYTES+24,0),(BASE_BYTES+48,0),
                              (BASE_BYTES+16,1234),(BASE_BYTES+40,0)]:
            with self.subTest(offset=offset), self.assertRaises(CalendarRatioError):
                parse_packet(mutate(b, offset, "<Q", value))

    def test_cli_and_truncated_stream(self):
        b = fixture()
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "packet.bin"
            path.write_bytes(b)
            r = subprocess.run([sys.executable, "-m", "training.calendar_ratio_v2", str(path)],
                               capture_output=True, text=True, cwd=Path(__file__).parent.parent)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout)["schema"], SCHEMA)
            path.write_bytes(b + b[:17])
            r = subprocess.run([sys.executable, "-m", "training.calendar_ratio_v2", str(path)],
                               capture_output=True, text=True, cwd=Path(__file__).parent.parent)
            self.assertEqual(r.returncode, 1)


if __name__ == "__main__":
    unittest.main()
