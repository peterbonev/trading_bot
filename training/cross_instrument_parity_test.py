"""Native/Python parity for M02.10 cross-instrument mathematics."""
from __future__ import annotations

import math
import subprocess
import sys
import unittest
from pathlib import Path

try:
    from .cross_instrument_reference import (
        REASON_NO_COMMON_TIMESTAMPS, TB_CROSS_PRICE_BID, TB_CROSS_PRICE_MID,
        pair_evaluate,
    )
    from .volatility_normalization_reference import volatility_context_evaluate
except ImportError:  # Direct script invocation used by CTest.
    from cross_instrument_reference import (
        REASON_NO_COMMON_TIMESTAMPS, TB_CROSS_PRICE_BID, TB_CROSS_PRICE_MID,
        pair_evaluate,
    )
    from volatility_normalization_reference import volatility_context_evaluate


def fmt(value):
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, float):
        return repr(value)
    return str(value)


def norm_policy(atr_period=3, min_returns=4, decay=0.5, z=1.0,
                cut_low=0.01, cut_high=0.05):
    return {
        "atr_period": atr_period, "min_ewma_returns": min_returns,
        "ewma_decay": decay, "critical_z": z,
        "regime_cut_low": cut_low, "regime_cut_high": cut_high,
    }


def make_context(bars, asof, step, max_staleness, valid_until, policy=None):
    request = {
        "bars": bars, "n": len(bars), "asof": asof, "step": step,
        "max_staleness": max_staleness, "valid_until": valid_until,
        "policy": policy or norm_policy(),
    }
    result = volatility_context_evaluate(request)
    if result is None or result["available"] != 1:
        raise RuntimeError("valid fixture volatility context required")
    return result


def make_bars(at, closes, band=0.001):
    bars = []
    for i, (timestamp, close) in enumerate(zip(at, closes)):
        open_price = closes[i - 1] if i else close
        high = max(open_price, close) * (1.0 + band)
        low = min(open_price, close) * (1.0 - band)
        bars.append((timestamp, open_price, high, low, close))
    return bars


def make_series(bars, volatility, broker=7, instrument=101,
                timeframe=5, kind=TB_CROSS_PRICE_MID, reference=100.0):
    return {
        "broker_id": broker, "instrument_id": instrument,
        "timeframe_minutes": timeframe, "price_kind": kind,
        "reference_price": reference,
        "at": [bar[0] for bar in bars],
        "price": [bar[4] for bar in bars],
        "n": len(bars), "volatility": volatility,
    }


def small_fixture(scale_a=1.0, ref_a=100.0):
    raw_a = [
        (5, 100, 101, 99, 100), (10, 100, 103, 99, 102),
        (15, 102, 104, 100, 103), (20, 103, 105, 102, 104),
        (25, 104, 106, 103, 105),
    ]
    a_bars = [(t, o * scale_a, h * scale_a, l * scale_a, c * scale_a)
              for t, o, h, l, c in raw_a]
    b_bars = [
        (5, 50, 50.8, 49.5, 50), (10, 50, 51.2, 50, 51),
        (15, 51, 52.1, 50.8, 52), (20, 52, 53.1, 51.8, 53),
        (25, 53, 54.2, 52.9, 54),
    ]
    a_vol = make_context(a_bars, 25, 5, 5, 100)
    b_vol = make_context(b_bars, 25, 5, 5, 100)
    a = make_series(a_bars, a_vol, instrument=101, reference=ref_a)
    b = make_series(b_bars, b_vol, instrument=102, reference=50.0)
    return a, b


def make_small_policy():
    return {
        "asof": 25, "max_staleness": 5, "valid_until": 100, "step": 5,
        "lookback_bars": 4, "cointegration_lags": 0,
        "critical_z": 1.959963984540054, "critical_t": -3.0,
        "contradiction_limit": 0.5,
    }


def next_uniform(state):
    state = (state * 6364136223846793005 + 1442695040888963407) & ((1 << 64) - 1)
    return state, (state >> 11) / 9007199254740992.0 - 0.5


def make_stat_pair(cointegrated=True):
    state = 123456789
    walk_x = walk_y = residual = 0.0
    at, x, y = [], [], []
    for i in range(120):
        state, u = next_uniform(state)
        state, v = next_uniform(state)
        state, w = next_uniform(state)
        walk_x += 0.004 * u
        walk_y += 0.004 * v
        residual = 0.55 * residual + 0.0015 * w
        log_x = 4.6 + walk_x
        log_y = (0.3 + 0.8 * walk_x + residual if cointegrated
                 else 0.3 + 0.8 * walk_x + walk_y)
        at.append((i + 1) * 15)
        x.append(math.exp(log_x))
        y.append(math.exp(log_y))
    x_bars = make_bars(at, x, 0.001)
    y_bars = make_bars(at, y, 0.001)
    np = norm_policy(14, 20, 0.94, 1.959963984540054, 0.001, 0.005)
    a_vol = make_context(x_bars, at[-1], 15, 15, 4000, np)
    b_vol = make_context(y_bars, at[-1], 15, 15, 4000, np)
    a = make_series(x_bars, a_vol, instrument=101, timeframe=15, reference=100.0)
    b = make_series(y_bars, b_vol, instrument=102, timeframe=15, reference=100.0)
    policy = {
        "asof": at[-1], "max_staleness": 15, "valid_until": 5000, "step": 15,
        "lookback_bars": 10, "cointegration_lags": 1,
        "critical_z": 1.959963984540054, "critical_t": -3.0,
        "contradiction_limit": 0.5,
    }
    return a, b, policy, x_bars, y_bars, np


def contradiction_fixture():
    n = 30
    at = [(i + 1) * 15 for i in range(n)]
    ax = [100.0 + (-0.2 if i & 1 else 0.2) for i in range(n)]
    bx = [100.0] * n
    cx = [100.0] * n
    ax[-1] = ax[-2] * math.exp(0.05)
    bx[-1] = bx[-2] * math.exp(0.05)
    cx[-1] = cx[-2] * math.exp(-0.05)
    np = norm_policy(14, 20, 0.94, 1.959963984540054, 0.001, 0.005)
    bars_a = make_bars(at, ax, 0.001)
    bars_b = make_bars(at, bx, 0.001)
    bars_c = make_bars(at, cx, 0.001)
    a = make_series(bars_a, make_context(bars_a, at[-1], 15, 15, 4000, np),
                    instrument=101, timeframe=15)
    b_same = make_series(bars_b, make_context(bars_b, at[-1], 15, 15, 4000, np),
                         instrument=102, timeframe=15)
    b_opposite = make_series(bars_c, make_context(bars_c, at[-1], 15, 15, 4000, np),
                             instrument=102, timeframe=15)
    policy = {
        "asof": at[-1], "max_staleness": 15, "valid_until": 5000, "step": 15,
        "lookback_bars": 5, "cointegration_lags": 0,
        "critical_z": 1.959963984540054, "critical_t": -3.0,
        "contradiction_limit": 0.5,
    }
    return a, b_same, b_opposite, policy


def series_tokens(series):
    vol = series["volatility"]
    lines = [" ".join(fmt(x) for x in (
        series["broker_id"], series["instrument_id"],
        series["timeframe_minutes"], series["price_kind"],
        series["reference_price"], series["n"]))]
    lines.extend(f"{fmt(t)} {fmt(p)}" for t, p in zip(series["at"], series["price"]))
    lines.append(" ".join(fmt(vol[key]) for key in (
        "available", "reason", "regime", "valid_from", "valid_until", "at",
        "step", "max_staleness", "critical_z", "atr", "atr_relative",
        "ewma_variance", "ewma_volatility", "atr_relative_se",
        "ewma_relative_se", "ewma_effective_returns")))
    return lines


def policy_tokens(policy):
    return [fmt(policy[key]) for key in (
        "asof", "max_staleness", "valid_until", "step", "lookback_bars",
        "cointegration_lags", "critical_z", "critical_t", "contradiction_limit")]


def flatten(result):
    if result is None:
        return ["X", "0"] + ["0"] * 62
    top = [
        result["available"], result["reason"], result["broker_id"],
        result["instrument_a"], result["instrument_b"],
        result["timeframe_minutes"], result["price_kind"], result["origin"],
        result["valid_from"], result["valid_until"],
        result["matched_observations"], result["unmatched_a"],
        result["unmatched_b"], result["aligned_consecutive"],
        result["synchronized_latest"], result["volatility_regime_a"],
        result["volatility_regime_b"], result["returns_available"],
        result["momentum_available"], result["divergence_available"],
        result["mean_reversion_available"], result["contradiction_available"],
        result["contradiction"], result["normalized_price_a"],
        result["normalized_price_b"], result["normalized_price_ratio"],
        result["log_normalized_price_ratio"], result["raw_price_ratio"],
        result["return_a"], result["return_b"], result["normalized_return_a"],
        result["normalized_return_b"], result["momentum_a"],
        result["momentum_b"], result["relative_momentum"], result["ratio_mean"],
        result["ratio_sd"], result["volatility_scaled_divergence"],
        result["mean_reversion_z"], result["contradiction_score"],
    ]
    corr = result["correlation"]
    corr_fields = [
        corr["available"], corr["samples"], corr["reason"],
        corr["correlation"], corr["interval_low"], corr["interval_high"],
        corr["mean_x_return"], corr["mean_y_return"],
    ]
    coint = result["cointegration"]
    coint_fields = [
        coint["available"], coint["cointegrated"], coint["samples"],
        coint["lags"], coint["reason"], coint["alpha"], coint["beta"],
        coint["r2"], coint["residual_sd"], coint["spread_last"],
        coint["spread_z"], coint["adf_x"], coint["adf_y"], coint["adf_residual"],
    ]
    return ["X", "1"] + [fmt(value) for value in top + corr_fields + coint_fields]


def emit_case(commands, expected, a, b, policy):
    commands.append("X")
    commands.append(" ".join(policy_tokens(policy)))
    commands.extend(series_tokens(a))
    commands.extend(series_tokens(b))
    expected.append(" ".join(flatten(pair_evaluate(a, b, policy))))


def build_case():
    commands, expected = [], []
    a, b = small_fixture()
    policy = make_small_policy()
    emit_case(commands, expected, a, b, policy)

    scaled_a, _ = small_fixture(scale_a=1000.0, ref_a=100000.0)
    emit_case(commands, expected, scaled_a, b, policy)
    rebased_a = dict(a, reference_price=200.0)
    emit_case(commands, expected, rebased_a, b, policy)

    a, b, policy, x_bars, y_bars, np = make_stat_pair(True)
    emit_case(commands, expected, a, b, policy)
    for lags in (0, 2):
        emit_case(commands, expected, a, b, dict(policy, cointegration_lags=lags))
    emit_case(commands, expected, a, b, dict(policy, critical_t=-7.0))
    emit_case(commands, expected, dict(a, reference_price=200.0), b, policy)

    a_non, b_non, non_policy, _, _, _ = make_stat_pair(False)
    emit_case(commands, expected, a_non, b_non, non_policy)

    gapped_b = dict(b)
    gapped_b["at"] = [t for t in b["at"] if t != b["at"][58]]
    gapped_b["price"] = [p for i, p in enumerate(b["price"]) if i != 58]
    gapped_b["n"] = len(gapped_b["at"])
    emit_case(commands, expected, a, gapped_b, policy)

    short_bars_x = x_bars[:-1]
    short_bars_y = y_bars[:-1]
    short_at = a["at"][:-1]
    short_x = a["price"][:-1]
    short_y = b["price"][:-1]
    long_a = dict(a, volatility=make_context(short_bars_x, short_at[-1], 15, 15, 4000, np))
    short_b = dict(b, at=short_at, price=short_y, n=len(short_at),
                   volatility=make_context(short_bars_y, short_at[-1], 15, 15, 4000, np))
    emit_case(commands, expected, long_a, short_b,
              dict(policy, asof=short_at[-1] + 15, max_staleness=15))

    offset_a = dict(a, at=[5, 10, 15], price=[100.0, 101.0, 102.0], n=3)
    offset_b = dict(b, at=[6, 11, 16], price=[50.0, 51.0, 52.0], n=3)
    emit_case(commands, expected, offset_a, offset_b, policy)

    ca, cb_same, cb_opposite, cpolicy = contradiction_fixture()
    emit_case(commands, expected, ca, cb_same, cpolicy)
    emit_case(commands, expected, ca, cb_opposite, cpolicy)

    base_a, base_b = small_fixture()
    base_policy = make_small_policy()
    emit_case(commands, expected, base_a, dict(base_b, broker_id=8), base_policy)
    emit_case(commands, expected, base_a, dict(base_b, instrument_id=101), base_policy)
    emit_case(commands, expected, base_a, dict(base_b, timeframe_minutes=15), base_policy)
    emit_case(commands, expected, base_a, dict(base_b, price_kind=TB_CROSS_PRICE_BID), base_policy)
    emit_case(commands, expected, base_a, dict(base_b, price=base_b["price"][:4] + [float("nan")]), base_policy)
    emit_case(commands, expected, base_a, dict(base_b, at=[5, 10, 10, 20, 25]), base_policy)
    emit_case(commands, expected, base_a, base_b, dict(base_policy, asof=26, max_staleness=0))
    emit_case(commands, expected, base_a, base_b, dict(base_policy, critical_z=0.0))
    emit_case(commands, expected, base_a, base_b, dict(base_policy, step=10))
    emit_case(commands, expected, base_a, dict(base_b, volatility=dict(base_b["volatility"], available=0)), base_policy)
    emit_case(commands, expected, base_a, dict(base_b, volatility=dict(base_b["volatility"], valid_until=25)), base_policy)
    empty = dict(base_a, n=0, at=[], price=[])
    emit_case(commands, expected, empty, base_b, base_policy)
    return commands, expected


def tokens_equal(want, got):
    try:
        return math.isclose(float(want), float(got), rel_tol=1e-9, abs_tol=1e-11)
    except ValueError:
        return want == got


class CrossInstrumentParityTest(unittest.TestCase):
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
                                timeout=60)
        if result.returncode or result.stderr:
            raise RuntimeError(f"native dump failed: {result.returncode}: {result.stderr}")
        return result.stdout.splitlines()

    def test_complete_native_reference_parity(self):
        self.assertEqual(self.run_native(self.text), self.actual)
        self.assertEqual(len(self.actual), len(self.expected))
        for index, (want, got) in enumerate(zip(self.expected, self.actual)):
            want_tokens, got_tokens = want.split(), got.split()
            self.assertEqual(len(want_tokens), 64, (index, want))
            self.assertEqual(len(got_tokens), 64, (index, got))
            for column, (a, b) in enumerate(zip(want_tokens, got_tokens)):
                self.assertTrue(tokens_equal(a, b),
                                (index, column, want, got))

    def test_exact_timestamp_and_broker_contracts(self):
        a, b, policy, _, _, _ = make_stat_pair(True)
        self.assertEqual(pair_evaluate(dict(a, broker_id=8), b, policy), None)
        self.assertIsNone(pair_evaluate(dict(a, instrument_id=b["instrument_id"]), b, policy))

        gapped_b = dict(b, at=b["at"][:-1], price=b["price"][:-1], n=119)
        # Context remains at the final full-series origin, so a non-common end
        # must fail closed instead of shifting or inventing synchronization.
        self.assertIsNone(pair_evaluate(a, gapped_b, policy))

        gapped_b = dict(b)
        gapped_b["at"] = [t for t in b["at"] if t != b["at"][58]]
        gapped_b["price"] = [p for i, p in enumerate(b["price"]) if i != 58]
        gapped_b["n"] = len(gapped_b["at"])
        result = pair_evaluate(a, gapped_b, policy)
        self.assertEqual(result["available"], 1)
        self.assertEqual(result["unmatched_a"], 1)
        self.assertEqual(result["unmatched_b"], 0)
        self.assertEqual(result["aligned_consecutive"], 0)
        self.assertEqual(result["correlation"]["available"], 0)
        self.assertEqual(result["cointegration"]["available"], 0)
        self.assertEqual(result["divergence_available"], 0)
        self.assertTrue(result["reason"] & 1 << 6)

        left = dict(a, at=[5, 10, 15], price=[100.0, 101.0, 102.0], n=3)
        right = dict(b, at=[6, 11, 16], price=[50.0, 51.0, 52.0], n=3)
        no_common = pair_evaluate(left, right, policy)
        self.assertEqual(no_common["available"], 0)
        self.assertEqual(no_common["matched_observations"], 0)
        self.assertEqual(no_common["reason"], REASON_NO_COMMON_TIMESTAMPS)

    def test_scale_reference_and_contradiction_identities(self):
        a, b, policy, _, _, _ = make_stat_pair(True)
        base = pair_evaluate(a, b, policy)
        self.assertEqual(base["cointegration"]["cointegrated"], 1)
        self.assertEqual(base["mean_reversion_available"], 1)
        self.assertAlmostEqual(base["mean_reversion_z"], -base["cointegration"]["spread_z"], places=15)
        rebased = pair_evaluate(dict(a, reference_price=200.0), b, policy)
        self.assertAlmostEqual(rebased["normalized_price_ratio"],
                               base["normalized_price_ratio"] / 2.0, places=12)
        self.assertAlmostEqual(rebased["volatility_scaled_divergence"],
                               base["volatility_scaled_divergence"], places=15)
        self.assertAlmostEqual(rebased["cointegration"]["beta"],
                               base["cointegration"]["beta"], places=15)

        ca, cb_same, cb_opposite, cpolicy = contradiction_fixture()
        calm = pair_evaluate(ca, cb_same, cpolicy)
        conflict = pair_evaluate(ca, cb_opposite, cpolicy)
        self.assertEqual(calm["contradiction_available"], 1)
        self.assertEqual(calm["contradiction"], 0)
        self.assertEqual(conflict["contradiction_available"], 1)
        self.assertEqual(conflict["contradiction"], 1)
        self.assertGreaterEqual(conflict["contradiction_score"],
                                cpolicy["contradiction_limit"])


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} CROSS_INSTRUMENT_DUMP")
    CrossInstrumentParityTest.executable = Path(argv[1]).resolve()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CrossInstrumentParityTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
