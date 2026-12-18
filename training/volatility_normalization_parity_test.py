"""Native/Python parity for M02.9 volatility normalization and proximity."""
from __future__ import annotations

import math
import subprocess
import sys
import unittest
from pathlib import Path

try:
    from .volatility_normalization_reference import (
        REASON_INSUFFICIENT_WARMUP, REASON_LOW_VOLATILITY, REGIME_HIGH,
        REGIME_NORMAL, context_active, normalize_atr_distance,
        normalize_ewma_momentum, normalize_trend, pattern_equivalent,
        pattern_validate, policy_valid, structural_proximity,
        volatility_context_evaluate,
    )
except ImportError:  # Direct script invocation used by CTest.
    from volatility_normalization_reference import (
        REASON_INSUFFICIENT_WARMUP, REASON_LOW_VOLATILITY, REGIME_HIGH,
        REGIME_NORMAL, context_active, normalize_atr_distance,
        normalize_ewma_momentum, normalize_trend, pattern_equivalent,
        pattern_validate, policy_valid, structural_proximity,
        volatility_context_evaluate,
    )


def policy(**overrides):
    result = {
        "atr_period": 3, "min_ewma_returns": 4, "ewma_decay": 0.5,
        "critical_z": 1.0, "regime_cut_low": 0.01, "regime_cut_high": 0.05,
    }
    result.update(overrides)
    return result


def bars(scale=1.0):
    raw = [
        (5, 100, 101, 99, 100),
        (10, 100, 103, 99, 102),
        (15, 102, 104, 100, 103),
        (20, 103, 105, 102, 104),
        (25, 104, 106, 103, 105),
    ]
    return [(t, o * scale, h * scale, l * scale, c * scale)
            for t, o, h, l, c in raw]


def request(series=None, **overrides):
    series = bars() if series is None else series
    result = {
        "bars": series, "n": len(series), "asof": 30, "step": 5,
        "max_staleness": 5, "valid_until": 100, "policy": policy(),
    }
    result.update(overrides)
    return result


def fmt(value):
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, float):
        return repr(value)
    return str(value)


def request_tokens(req):
    p = req["policy"]
    return [fmt(req["asof"]), fmt(req["step"]), fmt(req["max_staleness"]),
            fmt(req["valid_until"]), fmt(p["atr_period"]),
            fmt(p["min_ewma_returns"]), fmt(p["ewma_decay"]),
            fmt(p["critical_z"]), fmt(p["regime_cut_low"]),
            fmt(p["regime_cut_high"]), fmt(req["n"])]


def bar_tokens(series):
    return [" ".join([fmt(t), fmt(o), fmt(h), fmt(l), fmt(c)])
            for t, o, h, l, c in series]


def context_expected(result):
    if result is None:
        return "V 0 " + " ".join(["0"] * 16)
    fields = [
        result["available"], result["reason"], result["regime"],
        result["valid_from"], result["valid_until"], result["at"],
        result["step"], result["max_staleness"], result["critical_z"],
        result["atr"], result["atr_relative"], result["ewma_variance"],
        result["ewma_volatility"], result["atr_relative_se"],
        result["ewma_relative_se"], result["ewma_effective_returns"],
    ]
    return "V 1 " + " ".join(fmt(value) for value in fields)


def value_expected(command, value):
    if value is None:
        return f"{command} 0 0 0 0 0"
    fields = [value["value"], value["interval_low"],
              value["interval_high"], value["relative_half_width"]]
    return f"{command} 1 " + " ".join(fmt(item) for item in fields)


def emit_context(commands, expected, req):
    commands.append("V " + " ".join(request_tokens(req)))
    commands.extend(bar_tokens(req["bars"]))
    expected.append(context_expected(volatility_context_evaluate(req)))


def emit_atr_distance(commands, expected, req, close, level):
    commands.append("A " + " ".join(request_tokens(req)))
    commands.extend(bar_tokens(req["bars"]))
    commands.append(f"{fmt(close)} {fmt(level)}")
    context = volatility_context_evaluate(req)
    expected.append(value_expected(
        "A", normalize_atr_distance(context, close, level)))


def emit_ewma_momentum(commands, expected, req, past_close, past_at,
                       current_close, elapsed):
    commands.append("M " + " ".join(request_tokens(req)))
    commands.extend(bar_tokens(req["bars"]))
    commands.append(" ".join(fmt(x) for x in
                             (past_close, past_at, current_close, elapsed)))
    context = volatility_context_evaluate(req)
    expected.append(value_expected(
        "M", normalize_ewma_momentum(context, past_close, past_at,
                                     current_close, elapsed)))


def emit_trend(commands, expected, req, current_ma, prior_ma):
    commands.append("T " + " ".join(request_tokens(req)))
    commands.extend(bar_tokens(req["bars"]))
    commands.append(f"{fmt(current_ma)} {fmt(prior_ma)}")
    context = volatility_context_evaluate(req)
    expected.append(value_expected(
        "T", normalize_trend(context, current_ma, prior_ma)))


def emit_proximity(commands, expected, candidate, reference, weights,
                   rms_radius, axis_limit):
    commands.append(f"P {len(candidate)} {fmt(rms_radius)} {fmt(axis_limit)}")
    commands.extend(" ".join(fmt(x) for x in triple)
                    for triple in zip(candidate, reference, weights))
    result = structural_proximity(candidate, reference, weights,
                                  rms_radius, axis_limit)
    if result is None:
        expected.append("P 0 0 0 0")
    else:
        expected.append(f"P 1 {fmt(result['rms'])} {fmt(result['axis_max'])} "
                        f"{fmt(result['within'])}")


def pattern(regime=REGIME_NORMAL, feature=None, count=3,
            valid_from=25, valid_until=100):
    values = ([0.5, -0.25, 1.25] if feature is None else feature)[:]
    values += [0.0] * (16 - len(values))
    return {"regime": regime, "feature_count": count, "feature": values,
            "valid_from": valid_from, "valid_until": valid_until}


def emit_equivalence(commands, expected, a, b, tolerance):
    commands.append("E " + " ".join(fmt(x) for x in (
        a["regime"], a["feature_count"], a["valid_from"], a["valid_until"],
        b["regime"], b["feature_count"], b["valid_from"], b["valid_until"],
        tolerance)))
    commands.append(" ".join(fmt(x) for x in a["feature"]))
    commands.append(" ".join(fmt(x) for x in b["feature"]))
    va = int(pattern_validate(a))
    vb = int(pattern_validate(b))
    eq = int(pattern_equivalent(a, b, tolerance))
    expected.append(f"E 1 {va} {vb} {eq}")


def build_case():
    commands, expected = [], []

    base = request()
    emit_context(commands, expected, base)
    emit_context(commands, expected, request(policy=policy(regime_cut_low=0.1,
                                                          regime_cut_high=0.2)))
    emit_context(commands, expected, request(policy=policy(regime_cut_low=0.001,
                                                          regime_cut_high=0.002)))
    emit_context(commands, expected, request(series=bars(1000.0)))
    emit_context(commands, expected, request(series=bars()[:4], n=4, asof=25))
    emit_context(commands, expected,
                 request(series=[(t, 100, 100, 100, 100)
                                 for t in (5, 10, 15, 20, 25)]))
    emit_context(commands, expected,
                 request(series=[(t, 100, 102, 98, 100)
                                 for t in (5, 10, 15, 20, 25)]))
    emit_context(commands, expected, request(asof=31))
    emit_context(commands, expected, request(asof=24))
    gap = bars(); gap[2] = (16, 102, 104, 100, 103)
    emit_context(commands, expected, request(series=gap))
    duplicate = bars(); duplicate[2] = (10, 102, 104, 100, 103)
    emit_context(commands, expected, request(series=duplicate))
    bad_high = bars(); bad_high[2] = (15, 102, 102.5, 100, 103)
    emit_context(commands, expected, request(series=bad_high))
    bad_low = bars(); bad_low[2] = (15, 102, 104, 0, 103)
    emit_context(commands, expected, request(series=bad_low))
    bad_nan = bars(); bad_nan[2] = (15, 102, 104, 100, float("nan"))
    emit_context(commands, expected, request(series=bad_nan))
    emit_context(commands, expected, request(policy=policy(atr_period=2,
                                                          critical_z=1.5)))
    emit_context(commands, expected, request(asof=25, max_staleness=0))
    emit_context(commands, expected, request(series=[], n=0))
    emit_context(commands, expected, request(step=0))
    emit_context(commands, expected, request(valid_until=30))
    zero_t = bars(); zero_t[0] = (0, 100, 101, 99, 100)
    emit_context(commands, expected, request(series=zero_t))

    for close, level in ((105.0, 100.0), (100.0, 105.0), (105.0, 105.0)):
        emit_atr_distance(commands, expected, base, close, level)
    emit_atr_distance(commands, expected, request(series=bars(1000.0)),
                      105000.0, 100000.0)
    emit_atr_distance(commands, expected,
                      request(series=[(t, 100, 100, 100, 100)
                                      for t in (5, 10, 15, 20, 25)]),
                      105.0, 100.0)
    emit_atr_distance(commands, expected, base, 0.0, 100.0)

    for past_close, past_at, current_close, elapsed in (
            (100.0, 5, 105.0, 4), (105.0, 5, 100.0, 4),
            (100.0, 10, 105.0, 4), (100.0, 5, 105.0, 3),
            (100.0, 25, 105.0, 1), (100.0, 5, 105.0, 0),
            (0.0, 5, 105.0, 4)):
        emit_ewma_momentum(commands, expected, base, past_close, past_at,
                           current_close, elapsed)
    emit_ewma_momentum(commands, expected, request(series=bars(1000.0)),
                       100000.0, 5, 105000.0, 4)

    for current_ma, prior_ma in ((105.0, 100.0), (100.0, 105.0),
                                 (105.0, 105.0)):
        emit_trend(commands, expected, base, current_ma, prior_ma)
    emit_trend(commands, expected, request(series=bars(1000.0)),
               105000.0, 100000.0)
    emit_trend(commands, expected, base, 0.0, 100.0)

    a = [1.0, -0.5, 2.0]
    b = [1.2, -0.25, 1.0]
    w = [1.0, 2.0, 4.0]
    emit_proximity(commands, expected, a, b, w, 0.8, 1.0)
    emit_proximity(commands, expected, a, b, w, 0.8, 0.99)
    emit_proximity(commands, expected, a, b, w, 0.7, 2.0)
    emit_proximity(commands, expected, a, a, w, 0.0, 0.0)
    emit_proximity(commands, expected, b, a, w, 0.8, 1.0)
    emit_proximity(commands, expected, a, b, [1.0, 0.0, 1.0], 1.0, 1.0)
    emit_proximity(commands, expected, a, b, [1.0, -1.0, 1.0], 1.0, 1.0)
    emit_proximity(commands, expected, [1.0, float("nan"), 2.0], b, w, 1.0, 1.0)
    emit_proximity(commands, expected, [], [], [], 1.0, 1.0)
    emit_proximity(commands, expected, [0.0] * 17, [0.0] * 17, [1.0] * 17,
                   1.0, 1.0)
    emit_proximity(commands, expected, [1e308], [-1e308], [1.0], 1.0, 1.0)
    emit_proximity(commands, expected, a, b, w, -0.1, 1.0)
    emit_proximity(commands, expected, a, b, [1.0, 1e101, 1.0], 1.0, 1.0)

    p1 = pattern()
    p2 = pattern(valid_from=30, valid_until=200)
    emit_equivalence(commands, expected, p1, p2, 0.0)
    p2["feature"][0] = 0.51
    emit_equivalence(commands, expected, p1, p2, 0.005)
    emit_equivalence(commands, expected, p1, p2, 0.011)
    emit_equivalence(commands, expected, p1, pattern(regime=REGIME_HIGH), 1.0)
    bad_unused = pattern(); bad_unused["feature"][3] = 0.001
    emit_equivalence(commands, expected, p1, bad_unused, 1.0)
    bad_nan_pattern = pattern(); bad_nan_pattern["feature"][0] = float("nan")
    emit_equivalence(commands, expected, p1, bad_nan_pattern, 1.0)
    emit_equivalence(commands, expected, p1, pattern(regime=3), 1.0)
    emit_equivalence(commands, expected, p1, pattern(), -0.1)
    emit_equivalence(commands, expected, p1, pattern(), float("nan"))
    emit_equivalence(commands, expected, p1, pattern(count=0), 1.0)
    emit_equivalence(commands, expected, p1, pattern(count=17), 1.0)
    emit_equivalence(commands, expected, p1, pattern(valid_from=0), 1.0)
    emit_equivalence(commands, expected, p1,
                     pattern(valid_from=100, valid_until=100), 1.0)
    return commands, expected


def tokens_equal(want, got):
    try:
        return math.isclose(float(want), float(got), rel_tol=1e-9, abs_tol=1e-11)
    except ValueError:
        return want == got


class VolatilityNormalizationParityTest(unittest.TestCase):
    executable: Path

    @classmethod
    def setUpClass(cls):
        cls.commands, cls.expected = build_case()
        cls.text = "\n".join(cls.commands) + "\n"
        cls.actual = cls.run_native(cls.text)

    @classmethod
    def run_native(cls, text):
        result = subprocess.run([str(cls.executable)], input=text, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=30)
        if result.returncode or result.stderr:
            raise RuntimeError(f"native dump failed: {result.returncode}: {result.stderr}")
        return result.stdout.splitlines()

    def test_complete_native_reference_parity(self):
        self.assertEqual(self.run_native(self.text), self.actual)
        self.assertEqual(len(self.actual), len(self.expected))
        for index, (want, got) in enumerate(zip(self.expected, self.actual)):
            want_tokens, got_tokens = want.split(), got.split()
            self.assertEqual(len(want_tokens), len(got_tokens),
                             (index, want, got))
            for column, (a, b) in enumerate(zip(want_tokens, got_tokens)):
                self.assertTrue(tokens_equal(a, b),
                                (index, column, want, got))

    def test_volatility_and_regime_identities(self):
        base = request()
        result = volatility_context_evaluate(base)
        self.assertEqual(result["available"], 1)
        self.assertEqual(result["regime"], REGIME_NORMAL)
        self.assertAlmostEqual(result["atr"], 31.0 / 9.0, places=12)
        self.assertTrue(context_active(result, 25))
        self.assertTrue(context_active(result, 30))
        self.assertFalse(context_active(result, 31))
        self.assertFalse(context_active(result, 100))

        scaled = volatility_context_evaluate(request(series=bars(1000.0)))
        self.assertEqual(scaled["regime"], result["regime"])
        self.assertAlmostEqual(scaled["atr"] / result["atr"], 1000.0, places=12)
        self.assertAlmostEqual(scaled["atr_relative"], result["atr_relative"], places=15)
        self.assertAlmostEqual(scaled["ewma_volatility"], result["ewma_volatility"], places=15)
        d1 = normalize_atr_distance(result, 105.0, 100.0)
        d2 = normalize_atr_distance(scaled, 105000.0, 100000.0)
        self.assertAlmostEqual(d1["value"], d2["value"], places=12)
        m1 = normalize_ewma_momentum(result, 100.0, 5, 105.0, 4)
        m2 = normalize_ewma_momentum(scaled, 100000.0, 5, 105000.0, 4)
        self.assertAlmostEqual(m1["value"], m2["value"], places=12)

    def test_rejections_and_explicit_unavailable_states(self):
        warmup = volatility_context_evaluate(request(series=bars()[:4], n=4, asof=25))
        self.assertEqual(warmup["available"], 0)
        self.assertEqual(warmup["reason"], REASON_INSUFFICIENT_WARMUP)
        flat = volatility_context_evaluate(
            request(series=[(t, 100, 100, 100, 100) for t in (5, 10, 15, 20, 25)]))
        self.assertEqual(flat["available"], 0)
        self.assertEqual(flat["reason"], REASON_LOW_VOLATILITY)
        self.assertIsNone(volatility_context_evaluate(request(asof=31)))
        gap = bars(); gap[2] = (16, 102, 104, 100, 103)
        self.assertIsNone(volatility_context_evaluate(request(series=gap)))
        bad = bars(); bad[2] = (15, 102, 102.5, 100, 103)
        self.assertIsNone(volatility_context_evaluate(request(series=bad)))
        self.assertFalse(policy_valid(policy(atr_period=2, critical_z=1.5)))

    def test_structural_proximity_and_pattern_equivalence(self):
        a = [1.0, -0.5, 2.0]
        b = [1.2, -0.25, 1.0]
        w = [1.0, 2.0, 4.0]
        result = structural_proximity(a, b, w, 0.8, 1.0)
        reverse = structural_proximity(b, a, w, 0.8, 1.0)
        self.assertEqual(result["within"], 1)
        self.assertAlmostEqual(result["rms"], math.sqrt(4.165 / 7.0), places=12)
        self.assertEqual(result["axis_max"], 1.0)
        self.assertEqual(result["rms"], reverse["rms"])
        self.assertEqual(result["axis_max"], reverse["axis_max"])
        self.assertIsNone(structural_proximity(a, b, [1.0, 0.0, 1.0], 1.0, 1.0))

        p1 = pattern()
        p2 = pattern(valid_from=30, valid_until=200)
        self.assertTrue(pattern_validate(p1))
        self.assertTrue(pattern_equivalent(p1, p2, 0.0))
        p2["feature"][0] = 0.51
        self.assertFalse(pattern_equivalent(p1, p2, 0.005))
        self.assertTrue(pattern_equivalent(p1, p2, 0.011))
        self.assertFalse(pattern_equivalent(p1, pattern(regime=REGIME_HIGH), 1.0))
        bad = pattern(); bad["feature"][3] = 0.001
        self.assertFalse(pattern_validate(bad))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} VOLATILITY_NORMALIZATION_DUMP")
    VolatilityNormalizationParityTest.executable = Path(argv[1]).resolve()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(VolatilityNormalizationParityTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
