"""Native/Python parity for M02.4 Fibonacci and harmonic geometry kernels."""
from __future__ import annotations

import math
import subprocess
import sys
import unittest
from pathlib import Path

try:
    from .strategy_geometry_reference import (
        fib_extension, fib_retracement, harmonic_equivalent, harmonic_evaluate,
    )
except ImportError:  # Direct script invocation used by CTest.
    from strategy_geometry_reference import (
        fib_extension, fib_retracement, harmonic_equivalent, harmonic_evaluate,
    )

CANONICAL = (
    (200., 300., 238.2, 287.64, 221.4),
    (200., 300., 255., 288.75, 211.4),
    (200., 300., 221.4, 271.704, 173.),
    (200., 300., 238.2, 292.9548, 138.2),
    (200., 300., 211.4, 282.28, 138.2),
    (200., 300., 261.8, 292.36, 187.),
)


def harmonic_line(points, tolerance, valid_until):
    values = []
    for price, at in points:
        values.extend((repr(float(price)), str(int(at))))
    values.extend((repr(float(tolerance)), str(int(valid_until))))
    return "H " + " ".join(values)


def fib_line(kind, origin, terminus, ratio, valid_until):
    return " ".join((kind, repr(float(origin[0])), str(int(origin[1])),
                     repr(float(terminus[0])), str(int(terminus[1])),
                     repr(float(ratio)), str(int(valid_until))))


def cases():
    out = []
    for index, prices in enumerate(CANONICAL):
        times = tuple(1000 + 10 * i for i in range(5))
        up = tuple(zip(prices, times))
        down = tuple((500. - price, at) for price, at in up)
        scaled = tuple((price * 2.5 + 1000., at) for price, at in up)
        for label, points in (("up", up), ("down", down), ("scaled", scaled)):
            out.append((f"pattern-{index}-{label}", "H", points, .01, 2000))
    good = tuple(zip(CANONICAL[0], (1000, 1010, 1020, 1030, 1040)))

    def invalid(points, tolerance=.01, valid_until=2000):
        return ("invalid", "H", points, tolerance, valid_until)

    out.extend([
        invalid((good[0], good[1], (good[2][0], good[1][1]), good[3], good[4])),
        invalid((good[0], good[1], (0., good[2][1]), good[3], good[4])),
        invalid(good, -.01),
        invalid(good, .251),
        invalid(good, float("nan")),
        invalid(good, valid_until=1040),
        invalid((good[0], good[1], (220., good[2][1]), good[3], good[4])),
        invalid((good[0], good[1], good[2], (310., good[3][1]), good[4])),
        invalid((good[0], good[1], good[2], good[3], (240., good[4][1]))),
        invalid((good[0], good[1], good[2], good[3], (200., good[4][1]))),
    ])

    up_origin, up_terminus = (100., 100), (120., 200)
    down_origin, down_terminus = (120., 100), (100., 200)
    for ratio in (0., .236, .5, .618, 1.):
        out.append((f"ret-{ratio}", "R", up_origin, up_terminus, ratio, 300))
    for ratio, complement in ((.618, .382), (.236, .764), (.786, .214)):
        out.append((f"ret-reverse-{ratio}", "R", up_terminus, down_origin, complement, 400))
    out.append(("ret-down", "R", down_origin, down_terminus, .618, 300))
    for ratio in (1., 1.272, 1.618, 2.618):
        out.append((f"ext-{ratio}", "E", up_origin, up_terminus, ratio, 300))
    out.append(("ext-down", "E", down_origin, down_terminus, 1.618, 300))
    out.extend([
        ("bad-time", "R", (100., 200), (120., 200), .5, 300),
        ("bad-until", "R", up_origin, up_terminus, .5, 200),
        ("bad-price", "R", (0., 100), up_terminus, .5, 300),
        ("bad-r-lo", "R", up_origin, up_terminus, -.01, 300),
        ("bad-r-hi", "R", up_origin, up_terminus, 1.01, 300),
        ("bad-r-nan", "R", up_origin, up_terminus, float("nan"), 300),
        ("bad-e-lo", "E", up_origin, up_terminus, .99, 300),
        ("bad-e-over", "E", up_origin, up_terminus, 1e308, 300),
        ("bad-e-level", "E", (200., 100), (100., 200), 3., 300),
    ])
    return out


class StrategyGeometryParityTest(unittest.TestCase):
    executable: Path

    @classmethod
    def setUpClass(cls):
        cls.test_cases = cases()
        cls.input = "\n".join(
            (harmonic_line(c[2], c[3], c[4]) if c[1] == "H" else
             fib_line(c[1], c[2], c[3], c[4], c[5]))
            for c in cls.test_cases
        ) + "\n"
        cls.raw = cls.run_native(cls.input)

    @classmethod
    def run_native(cls, text):
        result = subprocess.run(
            [str(cls.executable)], input=text, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        if result.returncode != 0 or result.stderr:
            raise RuntimeError(f"native dump failed: {result.returncode}: {result.stderr}")
        return result.stdout.splitlines()

    @staticmethod
    def assert_close(want, got, field):
        if want is None:
            assert got == 0.0, field
        else:
            assert math.isclose(got, want, rel_tol=1e-12, abs_tol=1e-12), (field, want, got)

    def test_deterministic_full_reference_parity(self):
        self.assertEqual(self.run_native(self.input), self.raw)
        self.assertEqual(len(self.raw), len(self.test_cases))
        seen = set()
        for spec, line in zip(self.test_cases, self.raw):
            label, kind = spec[0], spec[1]
            tokens = line.split()
            if kind == "H":
                self.assertEqual(len(tokens), 10, label)
                status, mask, direction, valid_from, valid_until = map(int, tokens[1:6])
                ratios = tuple(map(float, tokens[6:]))
                expected = None if spec[2] is None else harmonic_evaluate(spec[2], spec[3], spec[4])
                if expected is None:
                    self.assertEqual(status, 0, label)
                    self.assertEqual((mask, direction, valid_from, valid_until, ratios), (0, 0, 0, 0, (0., 0., 0., 0.)), label)
                else:
                    self.assertEqual((status, mask, direction, valid_from, valid_until),
                                     (1, expected["mask"], expected["direction"], expected["valid_from"], expected["valid_until"]), label)
                    for i, (want, got) in enumerate(zip(expected["ratios"], ratios)):
                        self.assert_close(want, got, f"{label}:ratio{i}")
                    seen.add(mask)
            else:
                self.assertEqual(len(tokens), 7, label)
                self.assertEqual(tokens[0], kind)
                status, direction = map(int, tokens[1:3])
                level, ratio = map(float, tokens[3:5])
                valid_from, valid_until = map(int, tokens[5:7])
                expected = None if (spec[2] is None or spec[3] is None) else (
                    fib_retracement(spec[2], spec[3], spec[4], spec[5]) if kind == "R" else
                    fib_extension(spec[2], spec[3], spec[4], spec[5]))
                if expected is None:
                    self.assertEqual(status, 0, label)
                    self.assertEqual((direction, level, ratio, valid_from, valid_until), (0, 0., 0., 0, 0), label)
                else:
                    self.assertEqual((status, direction, valid_from, valid_until),
                                     (1, expected["direction"], expected["valid_from"], expected["valid_until"]), label)
                    self.assert_close(expected["ratio"], ratio, f"{label}:ratio")
                    self.assert_close(expected["level"], level, f"{label}:level")
        self.assertEqual(seen, {1 << i for i in range(6)})

    def test_fibonacci_complement_and_equivalence_identities(self):
        for ratio in (.236, .382, .5, .618, .786):
            direct = fib_retracement((100., 100), (120., 200), ratio, 300)
            reverse = fib_retracement((120., 200), (100., 300), 1. - ratio, 400)
            self.assertAlmostEqual(direct["level"], reverse["level"], places=12)
        left = harmonic_evaluate(tuple(zip(CANONICAL[0], (1000, 1010, 1020, 1030, 1040))), .02, 2000)
        right = harmonic_evaluate(tuple((price * 7. + 50., at) for price, at in zip(CANONICAL[0], (1000, 1010, 1020, 1030, 1040))), .02, 2000)
        self.assertTrue(harmonic_equivalent(left, right, 1e-12))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} STRATEGY_GEOMETRY_DUMP")
    StrategyGeometryParityTest.executable = Path(argv[1]).resolve()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(StrategyGeometryParityTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
