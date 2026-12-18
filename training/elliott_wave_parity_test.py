"""Native/Python parity for M02.5 causal Elliott wave kernels."""
from __future__ import annotations

import math
import subprocess
import sys
import unittest
from pathlib import Path

try:
    from .elliott_wave_reference import impulse_decompose, impulse_evaluate
except ImportError:  # Direct script invocation used by CTest.
    from elliott_wave_reference import impulse_decompose, impulse_evaluate

BASE_PRICES = (200., 210., 208., 224., 220.8, 232.8)


def canonical(direction=1, scale=1.0, shift=0.0):
    points = []
    for i, price in enumerate(BASE_PRICES):
        raw = price if direction > 0 else 400. - price
        points.append((raw * scale + shift, 1000 + 10 * i, 1005 + 10 * i,
                       direction * (1 if i & 1 else -1)))
    return tuple(points)


def tokens(points):
    out = []
    for price, at, confirmed, polarity in points:
        out.extend((repr(float(price)), str(at), str(confirmed), str(polarity)))
    return out


def build_cases():
    cases = []
    up, down, scaled = canonical(), canonical(-1), canonical(1, 2.5, 1000.)
    cases.extend([
        ("up", "E", up, (1100, 1200)),
        ("down", "E", down, (1100, 1200)),
        ("scaled", "E", scaled, (1100, 1200)),
    ])
    invalid = list(up)
    invalid[1] = (invalid[1][0], invalid[0][1], invalid[1][2], invalid[1][3])
    cases.append(("bad-time", "E", tuple(invalid), (1100, 1200)))
    invalid = list(up); invalid[1] = (invalid[1][0], invalid[1][1], invalid[1][1] - 1, invalid[1][3])
    cases.append(("bad-confirm", "E", tuple(invalid), (1100, 1200)))
    invalid = list(up); invalid[5] = (invalid[5][0], invalid[5][1], 1201, invalid[5][3])
    cases.append(("future-confirm", "E", tuple(invalid), (1100, 1200)))
    invalid = list(up); invalid[0] = (0., *invalid[0][1:])
    cases.append(("bad-price", "E", tuple(invalid), (1100, 1200)))
    invalid = list(up); invalid[0] = (invalid[0][0], invalid[0][1], invalid[0][2], 1)
    cases.append(("bad-polarity", "E", tuple(invalid), (1100, 1200)))
    invalid = list(up); invalid[1] = (invalid[0][0], *invalid[1][1:])
    cases.append(("zero-direction", "E", tuple(invalid), (1100, 1200)))
    invalid = list(up)
    for i, price in enumerate((200., 210., 208., 215., 212., 227.)):
        invalid[i] = (price, *invalid[i][1:])
    cases.append(("short-wave3", "E", tuple(invalid), (1100, 1200)))
    cases.append(("expired", "E", up, (1100, 1100)))

    noise = tuple((190., 195., 200., 210., 208., 224., 220.8, 232.8)[i:i + 1] +
                  (1000 + 10 * i, 1005 + 10 * i, 1 if i & 1 else -1)
                  for i in range(8))
    duplicate = tuple((200., 195., 200., 210., 208., 224., 220.8, 232.8)[i:i + 1] +
                      (1000 + 10 * i, 1005 + 10 * i, 1 if i & 1 else -1)
                      for i in range(8))
    long_history = (
        tuple((100. + (i & 1), 1000 + i, 1001 + i, 1 if i & 1 else -1) for i in range(49)) +
        tuple(((200., 195., 200., 210., 208., 224., 220.8, 232.8)[i],
               2000 + 10 * i, 2005 + 10 * i, 1 if i & 1 else -1) for i in range(8)) +
        tuple((100. + (i & 1), 3000 + 10 * i, 3005 + 10 * i, 1 if i & 1 else -1) for i in range(8))
    )
    no_match = list(up); no_match[3] = (205., *no_match[3][1:])
    cases.extend([
        ("wave6", "D", up, (1100, 1200, 0, 1e-12)),
        ("noise8-skip2", "D", noise, (1200, 1300, 2, 1e-12)),
        ("noise8-skip0", "D", noise, (1200, 1300, 0, 1e-12)),
        ("duplicate-dedup", "D", duplicate, (1200, 1300, 2, 1e-12)),
        ("long-history-65", "D", long_history, (4000, 5000, 2, 1e-12)),
        ("no-match", "D", tuple(no_match), (1100, 1200, 0, 1e-12)),
        ("bad-skip", "D", noise, (1200, 1300, 3, 1e-12)),
        ("bad-tol-neg", "D", noise, (1200, 1300, 2, -.01)),
        ("bad-tol-high", "D", noise, (1200, 1300, 2, .251)),
        ("bad-window", "D", noise, (1300, 1300, 2, 1e-12)),
    ])
    return cases


def encode(spec):
    label, kind, points = spec[:3]
    if kind == "E":
        asof, until = spec[3]
        return "E " + " ".join(tokens(points) + [str(asof), str(until)])
    asof, until, max_skip, tolerance = spec[3]
    return (f"D {len(points)} {max_skip} {repr(float(tolerance))} {asof} {until} " +
            " ".join(tokens(points)))


class ElliottWaveParityTest(unittest.TestCase):
    executable: Path

    @classmethod
    def setUpClass(cls):
        cls.cases = build_cases()
        cls.text = "\n".join(encode(case) for case in cls.cases) + "\n"
        cls.lines = cls.run_native(cls.text)

    @classmethod
    def run_native(cls, text):
        result = subprocess.run([str(cls.executable)], input=text, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        if result.returncode or result.stderr:
            raise RuntimeError(f"native dump failed: {result.returncode}: {result.stderr}")
        return result.stdout.splitlines()

    @staticmethod
    def close(want, got):
        return math.isclose(want, got, rel_tol=1e-12, abs_tol=1e-12)

    def check_geometry(self, expected, tokens, label):
        direction, valid_from, valid_until = map(int, tokens[:3])
        ratios = tuple(map(float, tokens[3:7]))
        self.assertEqual((direction, valid_from, valid_until),
                         (expected["direction"], expected["valid_from"], expected["valid_until"]), label)
        for want, got in zip(expected["ratios"], ratios):
            self.assertTrue(self.close(want, got), (label, want, got))

    def test_complete_native_reference_parity(self):
        self.assertEqual(self.run_native(self.text), self.lines)
        at = 0
        for spec in self.cases:
            label, kind = spec[0], spec[1]
            if kind == "E":
                expected = impulse_evaluate(spec[2], *spec[3])
                row = self.lines[at].split(); at += 1
                self.assertEqual(len(row), 9, label)
                self.assertEqual(row[0], "E")
                if expected is None:
                    self.assertEqual(row[1], "0", label)
                    self.assertEqual(list(map(float, row[2:])), [0.] * 7, label)
                else:
                    self.assertEqual(row[1], "1", label)
                    self.check_geometry(expected, row[2:], label)
            else:
                asof, until, max_skip, tolerance = spec[3]
                expected = impulse_decompose(spec[2], asof, until, max_skip, tolerance) or []
                row = self.lines[at].split(); at += 1
                self.assertEqual(row[:3], ["D", "1" if expected else "0", str(len(expected))], label)
                for hypothesis in expected:
                    item = self.lines[at].split(); at += 1
                    self.assertEqual(len(item), 14, label)
                    self.assertEqual(item[0], "W")
                    self.check_geometry(hypothesis["geometry"], item[1:], label)
                    self.assertEqual(tuple(map(int, item[8:])), hypothesis["indices"], label)
        self.assertEqual(at, len(self.lines))

    def test_known_impulse_identities(self):
        up = impulse_evaluate(canonical(), 1100, 1200)
        down = impulse_evaluate(canonical(-1), 1100, 1200)
        scaled = impulse_evaluate(canonical(1, 2.5, 1000.), 1100, 1200)
        self.assertEqual((up["direction"], down["direction"]), (1, -1))
        self.assertTrue(all(self.close(a, b) for a, b in zip(up["ratios"], down["ratios"])))
        self.assertTrue(all(self.close(a, b) for a, b in zip(up["ratios"], scaled["ratios"])))
        self.assertEqual(up["valid_from"], 1055)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} ELLIOTT_WAVE_DUMP")
    ElliottWaveParityTest.executable = Path(argv[1]).resolve()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ElliottWaveParityTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
