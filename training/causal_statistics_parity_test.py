"""Native/Python parity for M02.8 causal correlation and cointegration."""
from __future__ import annotations

import math
import subprocess
import sys
import unittest
from pathlib import Path

try:
    from .causal_statistics_reference import (
        cointegration_evaluate, correlation_evaluate,
    )
except ImportError:  # Direct script invocation used by CTest.
    from causal_statistics_reference import cointegration_evaluate, correlation_evaluate

MASK64 = (1 << 64) - 1


def next_uniform(state):
    state = (state * 6364136223846793005 + 1442695040888963407) & MASK64
    return state, (state >> 11) / 9007199254740992.0 - 0.5


def make_correlated(n=60):
    at = [(i + 1) * 5 for i in range(n)]
    rx, ry, rn = [], [], []
    for i in range(n - 1):
        common = .004 * math.sin(i * .73) + .002 * math.cos(i * .19)
        noise = .001 * math.sin(i * 1.17)
        rx.append(common)
        ry.append(.8 * common + noise)
        rn.append(-.7 * common + noise)
    x, y, negative = [100.0], [100.0], [100.0]
    for value in rx:
        x.append(x[-1] * math.exp(value))
    for value in ry:
        y.append(y[-1] * math.exp(value))
    for value in rn:
        negative.append(negative[-1] * math.exp(value))
    return at, x, y, negative


def make_pair(n, mode, step=15):
    state = 123456789
    walk_x = walk_y = residual = 0.0
    at, x, y = [], [], []
    for i in range(n):
        state, u = next_uniform(state)
        state, v = next_uniform(state)
        state, w = next_uniform(state)
        walk_x += .004 * u
        walk_y += .004 * v
        residual = .55 * residual + .0015 * w
        if mode == "stationary":
            log_x = 4.6 + .03 * math.sin(i * .6) + .01 * math.cos(i * .17)
            log_y = 4.4 + .02 * math.sin(i * .8) + .015 * math.cos(i * .23)
        else:
            log_x = 4.6 + walk_x
            log_y = (.3 + .8 * walk_x + residual if mode == "cointegrated"
                     else .3 + .8 * walk_x + walk_y)
        at.append((i + 1) * step)
        x.append(math.exp(log_x))
        y.append(math.exp(log_y))
    return at, x, y


def emit_correlation(commands, expected, at, x, y, asof, step, critical_z):
    commands.append(f"C {asof} {step} {critical_z!r} {len(at)}")
    commands.extend(f"{at[i]} {x[i]!r} {y[i]!r}" for i in range(len(at)))
    result = correlation_evaluate(at, x, y, asof, step, critical_z)
    if result is None:
        expected.append("C 0 0 0 0 0 0 0 0 0")
    else:
        expected.append(
            f"C 1 {result['available']} {result['samples']} {result['reason']} "
            f"{result['correlation']!r} {result['interval_low']!r} "
            f"{result['interval_high']!r} {result['mean_x_return']!r} "
            f"{result['mean_y_return']!r}"
        )


def emit_cointegration(commands, expected, at, x, y, asof, step, lags, critical_t):
    commands.append(f"G {asof} {step} {lags} {critical_t!r} {len(at)}")
    commands.extend(f"{at[i]} {x[i]!r} {y[i]!r}" for i in range(len(at)))
    result = cointegration_evaluate(at, x, y, asof, step, lags, critical_t)
    if result is None:
        expected.append("G 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0")
    else:
        expected.append(
            f"G 1 {result['available']} {result['cointegrated']} "
            f"{result['samples']} {result['lags']} {result['reason']} "
            f"{result['alpha']!r} {result['beta']!r} {result['r2']!r} "
            f"{result['residual_sd']!r} {result['spread_last']!r} "
            f"{result['spread_z']!r} {result['adf_x']!r} {result['adf_y']!r} "
            f"{result['adf_residual']!r}"
        )


def build_case():
    commands, expected = [], []
    at, x, y, negative = make_correlated()
    z95 = 1.959963984540054
    emit_correlation(commands, expected, at, x, y, at[-1], 5, z95)
    emit_correlation(commands, expected, at, x, negative, at[-1], 5, z95)
    constant = [100.0] * len(at)
    emit_correlation(commands, expected, at, constant, y, at[-1], 5, z95)
    emit_correlation(commands, expected, at, x, y, at[-1], 5, 0.0)
    emit_correlation(commands, expected, at[:19], x[:19], y[:19], at[18], 5, z95)
    gap = list(at)
    gap[20] += 5
    emit_correlation(commands, expected, gap, x, y, gap[-1], 5, z95)
    emit_correlation(commands, expected, at, x, y, at[-1] - 1, 5, z95)

    coint_at, coint_x, coint_y = make_pair(120, "cointegrated", 15)
    for lags in (0, 1, 2):
        emit_cointegration(commands, expected, coint_at, coint_x, coint_y,
                           coint_at[-1], 15, lags, -3.0)
    emit_cointegration(commands, expected, coint_at, coint_x, coint_y,
                       coint_at[-1], 15, 0, -7.0)
    non_at, non_x, non_y = make_pair(120, "noncointegrated", 15)
    emit_cointegration(commands, expected, non_at, non_x, non_y,
                       non_at[-1], 15, 1, -3.0)
    stationary_at, stationary_x, stationary_y = make_pair(120, "stationary", 60)
    emit_cointegration(commands, expected, stationary_at, stationary_x, stationary_y,
                       stationary_at[-1], 60, 0, -3.0)
    constant_x = [100.0] * len(coint_at)
    emit_cointegration(commands, expected, coint_at, constant_x, coint_y,
                       coint_at[-1], 15, 0, -3.0)
    emit_cointegration(commands, expected, coint_at[:39], coint_x[:39], coint_y[:39],
                       coint_at[38], 15, 0, -3.0)
    emit_cointegration(commands, expected, coint_at, coint_x, coint_y,
                       coint_at[-1], 15, 3, -3.0)
    emit_cointegration(commands, expected, coint_at, coint_x, coint_y,
                       coint_at[-1], 15, 0, 0.0)
    coint_gap = list(coint_at)
    coint_gap[70] += 15
    emit_cointegration(commands, expected, coint_gap, coint_x, coint_y,
                       coint_gap[-1], 15, 0, -3.0)
    emit_cointegration(commands, expected, coint_at, coint_x, coint_y,
                       coint_at[-1] - 1, 15, 0, -3.0)
    return commands, expected


def tokens_equal(want, got):
    try:
        return math.isclose(float(want), float(got), rel_tol=1e-9, abs_tol=1e-11)
    except ValueError:
        return want == got


class CausalStatisticsParityTest(unittest.TestCase):
    executable: Path

    @classmethod
    def setUpClass(cls):
        cls.commands, cls.expected = build_case()
        cls.text = "\n".join(cls.commands) + "\n"
        cls.actual = cls.run_native(cls.text)

    @classmethod
    def run_native(cls, text):
        result = subprocess.run([str(cls.executable)], input=text, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        if result.returncode or result.stderr:
            raise RuntimeError(f"native dump failed: {result.returncode}: {result.stderr}")
        return result.stdout.splitlines()

    def test_complete_native_reference_parity(self):
        self.assertEqual(self.run_native(self.text), self.actual)
        self.assertEqual(len(self.actual), len(self.expected))
        for index, (want, got) in enumerate(zip(self.expected, self.actual)):
            want_tokens, got_tokens = want.split(), got.split()
            self.assertEqual(len(want_tokens), len(got_tokens), (index, want, got))
            for column, (a, b) in enumerate(zip(want_tokens, got_tokens)):
                self.assertTrue(tokens_equal(a, b), (index, column, want, got))

    def test_correlation_and_cointegration_identities(self):
        at, x, y, negative = make_correlated()
        positive = correlation_evaluate(at, x, y, at[-1], 5, 1.959963984540054)
        inverse = correlation_evaluate(at, x, negative, at[-1], 5, 1.959963984540054)
        self.assertGreater(positive["correlation"], .9)
        self.assertLess(inverse["correlation"], -.9)
        self.assertGreater(positive["interval_low"], 0)
        self.assertLess(inverse["interval_high"], 0)

        coint_at, coint_x, coint_y = make_pair(120, "cointegrated", 15)
        coint = cointegration_evaluate(coint_at, coint_x, coint_y,
                                        coint_at[-1], 15, 1, -3.0)
        self.assertEqual(coint["cointegrated"], 1)
        self.assertAlmostEqual(coint["beta"], .8, delta=.05)
        self.assertLess(coint["adf_residual"], -3.0)
        self.assertGreater(coint["adf_x"], -3.0)
        non_at, non_x, non_y = make_pair(120, "noncointegrated", 15)
        non = cointegration_evaluate(non_at, non_x, non_y,
                                      non_at[-1], 15, 1, -3.0)
        self.assertEqual(non["cointegrated"], 0)
        self.assertGreaterEqual(non["adf_residual"], -3.0)

    def test_degenerate_and_invalid_inputs(self):
        at, x, y, _ = make_correlated()
        constant = [100.0] * len(at)
        result = correlation_evaluate(at, constant, y, at[-1], 5, 1.96)
        self.assertEqual(result["available"], 0)
        gap = list(at)
        gap[20] += 5
        self.assertIsNone(correlation_evaluate(gap, x, y, gap[-1], 5, 1.96))
        self.assertIsNone(correlation_evaluate(at[:19], x[:19], y[:19], at[18], 5, 1.96))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} CAUSAL_STATISTICS_DUMP")
    CausalStatisticsParityTest.executable = Path(argv[1]).resolve()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CausalStatisticsParityTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
