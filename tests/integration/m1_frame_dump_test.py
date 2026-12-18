"""Native M1-to-M5/M15/M30/H1/H4 aggregation wrapper parity."""
from __future__ import annotations

import math
import subprocess
import sys
import unittest


class M1FrameDumpTest(unittest.TestCase):
    binary = ""

    def test_complete_utc_frames_and_ohlc(self):
        rows = []
        lines = []
        for t in range(1, 241):
            close = 100.0 + t * .01
            open_ = close - .01
            high = close + .5
            low = close - .5
            rows.append((t, open_, high, low, close))
            lines.append(f"{t} {open_} {high} {low} {close}")
        result = subprocess.run([self.binary], input="\n".join(lines) + "\n",
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        parsed = {}
        for line in result.stdout.splitlines():
            parts = line.split()
            self.assertEqual(len(parts), 8)
            t, frame = int(parts[0]), int(parts[1])
            parsed.setdefault(frame, []).append(
                (t, float(parts[2]), float(parts[3]), float(parts[4]), float(parts[5]),
                 int(parts[6]), int(parts[7])))
        expected_counts = {0: 240, 1: 48, 2: 16, 3: 8, 4: 4, 5: 1}
        self.assertEqual({k: len(v) for k, v in parsed.items()}, expected_counts)
        for frame, step in ((0, 1), (1, 5), (2, 15), (3, 30), (4, 60), (5, 240)):
            t, o, h, l, c, count, consecutive = parsed[frame][-1]
            group = rows[-step:]
            self.assertEqual(t, 240)
            self.assertAlmostEqual(o, group[0][1], places=12)
            self.assertAlmostEqual(h, max(x[2] for x in group), places=12)
            self.assertAlmostEqual(l, min(x[3] for x in group), places=12)
            self.assertAlmostEqual(c, group[-1][4], places=12)
            self.assertEqual(count, 240 // step)
            self.assertEqual(consecutive, 240 // step)


def main(argv):
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} M1_FRAME_DUMP")
    M1FrameDumpTest.binary = argv[1]
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(M1FrameDumpTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
