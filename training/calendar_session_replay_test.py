"""Independent session oracle for native TBRATIO2 multi-session replay."""
from __future__ import annotations

import hashlib
import io
import math
import subprocess
import sys
import unittest
from pathlib import Path

try:
    from .calendar_ratio_v2 import SCHEMA, audit_stream, parse_packet
except ImportError:  # Direct script invocation used by CTest.
    from calendar_ratio_v2 import SCHEMA, audit_stream, parse_packet

SESSIONS = ((0, 12000), (13000, 30000), (31000, 50000))
MISSING_OPEN = {13442}
SAMPLES = (12000, 13440, 13441, 25680, 25681, 31440, 31441)
FRAME_MINUTES = (1, 5, 15, 30, 60, 240)


def bar_close(t: int) -> float:
    return 100.0 + 0.001 * t + 0.05 * math.sin(0.13 * t)


def bar_open(t: int) -> float:
    return bar_close(t) - 0.004


class FrameCounter:
    """Independent completed-frame counter for one timeframe."""

    def __init__(self, step: int):
        self.step = step
        self.consecutive = 0
        self.bucket = None
        self.completed: list[int] = []

    def bar(self, t: int, *, reset: bool, gap: bool) -> None:
        if reset:
            self.consecutive = 0
            self.bucket = None
            self.completed.clear()
        elif gap:
            self.bucket = None

        if self.step == 1:
            self.consecutive += 1
            self.completed = (self.completed + [t])[-2:]
            return

        end = ((t + self.step - 1) // self.step) * self.step
        if self.bucket is None or self.bucket[0] != end:
            self.bucket = [end, 1, t, True, t]  # end, count, first, contiguous, last
        else:
            bucket = self.bucket
            bucket[1] += 1
            bucket[3] = bucket[3] and t == bucket[4] + 1
            bucket[4] = t
        if t == end:
            end, count, first, contiguous, _ = self.bucket
            if contiguous and count == self.step and first == end - self.step + 1:
                self.consecutive += 1
                self.completed = (self.completed + [end])[-2:]
            self.bucket = None

    def elapsed(self) -> int:
        if len(self.completed) < 2:
            return 0
        return self.completed[-1] - self.completed[-2]


def expected_sessions() -> dict[int, dict]:
    frames = [FrameCounter(step) for step in FRAME_MINUTES]
    expected: dict[int, dict] = {}
    last_t = None
    last_session = None
    dependency_start = 0
    run_minutes = 0
    closures = 0
    resets = 0
    reopened = 0
    closed_minutes = 0
    jump = 0.0

    for session_index, (start, end) in enumerate(SESSIONS):
        for t in range(start + 1, end + 1):
            if t in MISSING_OPEN:
                continue
            reset = gap = False
            if last_t is None:
                dependency_start = t - 1
                run_minutes = 1
                reset = True
            elif session_index == last_session:
                if t == last_t + 1:
                    run_minutes += 1
                else:
                    resets += 1
                    dependency_start = t - 1
                    run_minutes = 1
                    reopened = closed_minutes = 0
                    jump = 0.0
                    reset = True
            else:
                closures += 1
                reopened = t
                closed_minutes = t - last_t - 1
                jump = 10000.0 * (math.log(bar_open(t)) - math.log(bar_close(last_t)))
                run_minutes = 1
                gap = True

            for frame in frames:
                frame.bar(t, reset=reset, gap=gap)
            last_t, last_session = t, session_index

            if t in SAMPLES:
                expected[t] = {
                    "origin": t,
                    "calendar_id": 31,
                    "dependency_start": dependency_start,
                    "run_minutes": run_minutes,
                    "closures": closures,
                    "resets": resets,
                    "reopened": reopened,
                    "closed_minutes": closed_minutes,
                    "closure_jump_bps": jump,
                    "counts": tuple(frame.consecutive for frame in frames),
                    "elapsed": tuple(frame.elapsed() for frame in frames),
                }
    return expected


class NativeCalendarSessionReplayTest(unittest.TestCase):
    executable: Path

    @classmethod
    def setUpClass(cls):
        cls.raw = subprocess.run(
            [str(cls.executable)], check=True, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE).stdout

    def test_replay_is_deterministic_and_auditable(self):
        again = subprocess.run(
            [str(self.executable)], check=True, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE).stdout
        self.assertEqual(self.raw, again)
        result = audit_stream(io.BytesIO(self.raw))
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["packets"], len(SAMPLES))
        self.assertEqual(result["first_origin"], SAMPLES[0])
        self.assertEqual(result["last_origin"], SAMPLES[-1])
        self.assertEqual(result["calendar_id"], 31)
        self.assertEqual(result["sha256"], hashlib.sha256(self.raw).hexdigest())
        self.assertEqual(result["provenance"], "STRUCTURAL_ONLY_NOT_AUTHENTICATED")

    def test_independent_session_oracle_matches_every_packet(self):
        expected = expected_sessions()
        self.assertEqual(tuple(sorted(expected)), SAMPLES)
        packet_size = 18112
        self.assertEqual(len(self.raw), len(SAMPLES) * packet_size)
        for index, origin in enumerate(SAMPLES):
            packet = parse_packet(self.raw[index * packet_size:(index + 1) * packet_size])
            want = expected[origin]
            self.assertEqual(packet.origin, origin)
            for key in ("calendar_id", "dependency_start", "run_minutes", "closures",
                        "resets", "reopened", "closed_minutes", "counts", "elapsed"):
                self.assertEqual(getattr(packet, key), want[key], f"{origin}: {key}")
            self.assertTrue(math.isclose(
                packet.closure_jump_bps, want["closure_jump_bps"], rel_tol=1e-12, abs_tol=1e-12),
                f"{origin}: closure_jump_bps")
            for frame, step in zip(packet.frames, FRAME_MINUTES):
                self.assertEqual(frame.values[0], (origin % step) / step)
                self.assertTrue(math.isfinite(frame.values[0]))
            self.assertEqual(len(packet.trailing), 1902)

    def test_known_gap_and_reset_transitions(self):
        expected = expected_sessions()
        self.assertEqual(expected[12000]["closures"], 0)
        self.assertEqual(expected[13440]["reopened"], 13001)
        self.assertEqual(expected[13440]["elapsed"][5], 1440)
        self.assertEqual(expected[13441]["run_minutes"], 441)
        self.assertEqual(expected[25680]["resets"], 1)
        self.assertEqual(expected[25680]["dependency_start"], 13442)
        self.assertEqual(expected[25680]["counts"][5], 50)
        self.assertEqual(expected[25680]["elapsed"][5], 240)
        self.assertEqual(expected[31440]["closures"], 2)
        self.assertEqual(expected[31440]["reopened"], 31001)
        self.assertEqual(expected[31440]["elapsed"][5], 1440)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} NATIVE_SESSION_REPLAY_DUMP")
    NativeCalendarSessionReplayTest.executable = Path(argv[1]).resolve()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        NativeCalendarSessionReplayTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
