"""Compare native TBRATIO2 codec witnesses with the isolated offline reader."""
from __future__ import annotations

import hashlib
import io
import struct
import subprocess
import sys
import unittest
from pathlib import Path

try:
    from .calendar_ratio_v2 import CalendarRatioError, SCHEMA, audit_stream, parse_packet
except ImportError:  # Direct script invocation used by CTest.
    from calendar_ratio_v2 import CalendarRatioError, SCHEMA, audit_stream, parse_packet

# Frozen wire specification kept local to this independent witness builder.
SPEC_MAGIC = b"TBRATIO2"
SPEC_FRAME_MINUTES = (1, 5, 15, 30, 60, 240)
SPEC_FRAMES = 6
SPEC_FRAME_WIDTH = 55
SPEC_TRAILING_WIDTH = 1902
SPEC_BASE_BYTES = 17952
SPEC_PACKET_BYTES = 18112
SPEC_SCHEMA = "TBRATIO2-CALENDAR-RAW-V1"
SIGN_ZERO = 1 << 63


def expected_semantics(origin: int, reopened: bool, dense: bool = False) -> dict:
    """Build every expected field without reusing reader parsing or layout code."""
    tag = 2.0 if reopened else 0.0
    masks, frames = [], []
    for f, step in enumerate(SPEC_FRAME_MINUTES):
        mask = (1 << SPEC_FRAME_WIDTH) - 1 if dense else (1 << 0) | (1 << 1) | (1 << 54)
        values = [0.0] * SPEC_FRAME_WIDTH
        values[0] = (origin % step) / step
        if dense:
            for i in range(1, SPEC_FRAME_WIDTH):
                values[i] = 100.0 * (f + 1) + i + 0.125
            values[54] = 0.0  # Native canonicalizes supplied negative zero.
        else:
            values[1] = 12.25 + f + (3.5 if reopened else 0.0)
            values[54] = 0.75 + f + (2.0 if reopened else 0.0)
        masks.append(mask)
        frames.append(tuple(values))

    trailing = []
    for i in range(SPEC_TRAILING_WIDTH):
        if i == 1:
            value = 0.0  # Native canonicalizes the supplied negative zero.
        elif i % 6 < 2:
            value = -1.0 - (i % 17) / 4.0 - tag
        else:
            value = 1.0 + (i % 29) / 8.0 + tag
        trailing.append(value)

    if reopened:
        reopened_at = 60010
        closed_minutes = 6
        run_minutes = origin - reopened_at + 1
        # 60,002 observed bars through origin 60,003, then this reopened run.
        counts = (60002 + run_minutes, 50, 50, 50, 50, 50)
        metadata = (17, 1, run_minutes, 1, 0, reopened_at, closed_minutes,
                    -12.5, *counts, *SPEC_FRAME_MINUTES)
    else:
        reopened_at = closed_minutes = 0
        run_minutes = origin - 1
        counts = (run_minutes, 50, 50, 50, 50, 50)
        metadata = (17, 1, run_minutes, 0, 0, 0, 0, 0.0,
                    *counts, *SPEC_FRAME_MINUTES)
    return {
        "origin": origin,
        "masks": tuple(masks),
        "frames": tuple(frames),
        "snapshot": tuple(value for frame in frames for value in frame),
        "validity": tuple((mask >> bit) & 1 for mask in masks for bit in range(SPEC_FRAME_WIDTH)),
        "trailing": tuple(trailing),
        "calendar_id": 17,
        "dependency_start": 1,
        "run_minutes": run_minutes,
        "closures": 1 if reopened else 0,
        "resets": 0,
        "reopened": reopened_at,
        "closed_minutes": closed_minutes,
        "closure_jump_bps": -12.5 if reopened else 0.0,
        "counts": counts,
        "elapsed": SPEC_FRAME_MINUTES,
        "metadata": metadata,
    }


def expected_packet(origin: int, reopened: bool, dense: bool = False) -> bytes:
    """Independently assemble the exact canonical bytes for one witness."""
    expected = expected_semantics(origin, reopened, dense)
    out = bytearray(SPEC_MAGIC + struct.pack("<5Q", origin, 2, 6, 55, 1902))
    for mask, values in zip(expected["masks"], expected["frames"]):
        out.extend(struct.pack("<Q55d", mask, *values))
    out.extend(struct.pack("<1902d", *expected["trailing"]))
    assert len(out) == SPEC_BASE_BYTES
    out.extend(struct.pack("<7Qd12Q", *expected["metadata"]))
    assert len(out) == SPEC_PACKET_BYTES
    return bytes(out)


def pack_u64(value: int) -> bytes:
    return struct.pack("<Q", value)


class NativeCalendarRatioV2WitnessTest(unittest.TestCase):
    executable: Path

    @classmethod
    def setUpClass(cls):
        # The native witness rejects ten wire and six pack cases before emitting.
        cls.raw = subprocess.run(
            [str(cls.executable)], check=True, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE).stdout

    def test_native_bytes_match_independent_canonical_witness(self):
        expected = (expected_packet(60002, False) +
                    expected_packet(60003, False, True) +
                    expected_packet(60250, True))
        self.assertEqual(len(self.raw), 3 * SPEC_PACKET_BYTES)
        self.assertEqual(self.raw, expected)
        trailing = 48 + SPEC_FRAMES * (8 + 8 * SPEC_FRAME_WIDTH)
        for index in range(3):
            self.assertEqual(struct.unpack_from(
                "<Q", self.raw, index * SPEC_PACKET_BYTES + trailing + 8)[0], 0)
        self.assertEqual(struct.unpack_from(
            "<Q", self.raw, SPEC_PACKET_BYTES + 56 + 54 * 8)[0], 0)

    def test_offline_reader_preserves_complete_witness_semantics(self):
        cases = ((60002, False, False), (60003, False, True),
                 (60250, True, False))
        self.assertEqual(SCHEMA, SPEC_SCHEMA)
        for index, (origin, reopened, dense) in enumerate(cases):
            expected = expected_semantics(origin, reopened, dense)
            packet_bytes = self.raw[index * SPEC_PACKET_BYTES:(index + 1) * SPEC_PACKET_BYTES]
            parsed = parse_packet(packet_bytes)
            for key in ("origin", "calendar_id", "dependency_start", "run_minutes",
                        "closures", "resets", "reopened", "closed_minutes",
                        "closure_jump_bps", "counts", "elapsed"):
                self.assertEqual(getattr(parsed, key), expected[key], key)
            self.assertEqual(tuple(frame.mask for frame in parsed.frames), expected["masks"])
            self.assertEqual(tuple(value for frame in parsed.frames for value in frame.values),
                             expected["snapshot"])
            self.assertEqual(tuple(bit for frame in parsed.frames for bit in frame.validity),
                             expected["validity"])
            self.assertEqual(parsed.trailing, expected["trailing"])
            row = parsed.training_input()
            self.assertEqual(row["schema"], SPEC_SCHEMA)
            self.assertEqual(row["snapshot"], expected["snapshot"])
            self.assertEqual(row["validity"], expected["validity"])
            self.assertEqual(row["trailing"], expected["trailing"])
            self.assertEqual(row["calendar"], {
                "calendar_id": expected["calendar_id"],
                "dependency_start": expected["dependency_start"],
                "run_minutes": expected["run_minutes"],
                "closures": expected["closures"],
                "resets": expected["resets"],
                "reopened": expected["reopened"],
                "closed_minutes": expected["closed_minutes"],
                "closure_jump_bps": expected["closure_jump_bps"],
                "counts": expected["counts"],
                "elapsed": expected["elapsed"],
            })
            self.assertEqual(sum(row["validity"]), 330 if dense else 18)

    def test_native_and_python_reject_matching_wire_mutations(self):
        sparse = bytearray(self.raw[:SPEC_PACKET_BYTES])
        trailing = 48 + SPEC_FRAMES * (8 + 8 * SPEC_FRAME_WIDTH)
        mutations = [
            (0, bytes([sparse[0] ^ 1])),
            (16, pack_u64(1)),
            (48, pack_u64(struct.unpack_from("<Q", sparse, 48)[0] | (1 << 55))),
            (56, struct.pack("<d", 0.5)),
            (56 + 16, struct.pack("<d", 1.0)),
            (56 + 54 * 8, pack_u64(SIGN_ZERO)),
            (trailing + 16, struct.pack("<d", -1.0)),
            (trailing, pack_u64(SIGN_ZERO)),
            (SPEC_BASE_BYTES, pack_u64(0)),
            (SPEC_BASE_BYTES + 56, pack_u64(SIGN_ZERO)),
        ]
        for offset, replacement in mutations:
            bad = bytearray(sparse)
            bad[offset:offset + len(replacement)] = replacement
            # The native witness verifies the identical rejection before emitting.
            with self.subTest(offset=offset), self.assertRaises(CalendarRatioError):
                parse_packet(bytes(bad))

    def test_whole_stream_audit_and_digest(self):
        result = audit_stream(io.BytesIO(self.raw))
        self.assertEqual(result["packets"], 3)
        self.assertEqual(result["first_origin"], 60002)
        self.assertEqual(result["last_origin"], 60250)
        self.assertEqual(result["calendar_id"], 17)
        self.assertEqual(result["sha256"], hashlib.sha256(self.raw).hexdigest())
        self.assertEqual(result["provenance"], "STRUCTURAL_ONLY_NOT_AUTHENTICATED")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} NATIVE_WITNESS_DUMP")
    NativeCalendarRatioV2WitnessTest.executable = Path(argv[1]).resolve()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        NativeCalendarRatioV2WitnessTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
