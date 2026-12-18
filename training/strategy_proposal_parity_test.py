"""Native/Python parity for M02.11 strategy proposal integration."""
from __future__ import annotations

import math
import re
import subprocess
import sys
import unittest
from pathlib import Path

try:
    from .strategy_ontology_reference import (
        TB_SO_VOL_HIGH, TB_SO_VOL_LOW, TB_SO_VOL_NORMAL,
        cross_deduplicate, cross_equivalent, cross_from_cointegration,
        cross_from_correlation, cross_from_ratio, cross_identity,
        cross_validate, from_volatility, identity,
    )
    from .strategy_proposal_reference import (
        EVIDENCE_CONTRADICTION, EVIDENCE_CONTRADICTION_UNKNOWN,
        SIZE_MAX, UINT_MAX, candidate_from_cointegration,
        candidate_from_correlation, candidate_from_ratio,
        candidate_from_volatility, cross_candidate, evaluate,
        orchestrator_support, single_candidate,
    )
except ImportError:  # Direct script invocation used by CTest.
    from strategy_ontology_reference import (
        TB_SO_VOL_HIGH, TB_SO_VOL_LOW, TB_SO_VOL_NORMAL,
        cross_deduplicate, cross_equivalent, cross_from_cointegration,
        cross_from_correlation, cross_from_ratio, cross_identity,
        cross_validate, from_volatility, identity,
    )
    from strategy_proposal_reference import (
        EVIDENCE_CONTRADICTION, EVIDENCE_CONTRADICTION_UNKNOWN,
        SIZE_MAX, UINT_MAX, candidate_from_cointegration,
        candidate_from_correlation, candidate_from_ratio,
        candidate_from_volatility, cross_candidate, evaluate,
        orchestrator_support, single_candidate,
    )

HEX16 = re.compile(r"^[0-9a-f]{16}$")


def fmt(value):
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, float):
        return repr(value)
    return str(value)


def encode_single(desc):
    params = list(desc["parameter"])[:8]
    params += [0.0] * (8 - len(params))
    return " ".join(fmt(value) for value in (
        desc["broker_id"], desc["instrument_id"], desc["family"],
        desc["variant_mask"], desc["timeframe_minutes"], desc["polarity"],
        desc["parameter_count"], *params, desc["valid_from"],
        desc["valid_until"], desc["evidence_id"]))


def output_single(desc):
    identity_value = identity(desc)
    if identity_value is None:
        id0 = id1 = "0000000000000000"
    else:
        id0, id1 = f"{identity_value[0]:016x}", f"{identity_value[1]:016x}"
    params = list(desc["parameter"])[:8]
    params += [0.0] * (8 - len(params))
    return " ".join(["O"] + [fmt(value) for value in (
        desc["broker_id"], desc["instrument_id"], desc["family"],
        desc["variant_mask"], desc["timeframe_minutes"], desc["polarity"],
        desc["parameter_count"], desc["valid_from"], desc["valid_until"],
        desc["evidence_id"])] + [fmt(p) for p in params] + [id0, id1])


def encode_cross(desc):
    params = list(desc["parameter"])[:6]
    params += [0.0] * (6 - len(params))
    return " ".join(fmt(value) for value in (
        desc["broker_id"], desc["instrument_a"], desc["instrument_b"],
        desc["family"], desc["variant_mask"], desc["timeframe_minutes"],
        desc["polarity"], desc["parameter_count"], *params,
        desc["valid_from"], desc["valid_until"], desc["evidence_id"]))


def output_cross(desc):
    ident = cross_identity(desc)
    if ident is None:
        id0 = id1 = "0000000000000000"
    else:
        id0, id1 = f"{ident[0]:016x}", f"{ident[1]:016x}"
    params = list(desc["parameter"])[:6]
    params += [0.0] * (6 - len(params))
    return " ".join(["P"] + [fmt(value) for value in (
        desc["broker_id"], desc["instrument_a"], desc["instrument_b"],
        desc["family"], desc["variant_mask"], desc["timeframe_minutes"],
        desc["polarity"], desc["parameter_count"], desc["valid_from"],
        desc["valid_until"], desc["evidence_id"])] +
        [fmt(p) for p in params] + [id0, id1])


def encode_pattern(pattern):
    feature = list(pattern["feature"])
    feature += [0.0] * (16 - len(feature))
    return " ".join(fmt(value) for value in (
        pattern["regime"], pattern["feature_count"], pattern["valid_from"],
        pattern["valid_until"], *feature[:16]))


def output_candidate(candidate):
    lines = ["CAND " + " ".join(fmt(candidate[key]) for key in (
        "scope", "observed_at", "expected_net_bps", "uncertainty_bps",
        "cost_bps", "confidence", "evidence_flags"))]
    if candidate["scope"] == 1:
        lines.append(output_single(candidate["single"]))
    elif candidate["scope"] == 2:
        lines.append(output_cross(candidate["cross"]))
    return lines


def encode_candidate(candidate):
    lines = [" ".join(fmt(candidate.get(key, 0)) for key in (
        "scope", "observed_at", "expected_net_bps", "uncertainty_bps",
        "cost_bps", "confidence", "evidence_flags"))]
    if candidate.get("scope") == 1:
        lines.append(encode_single(candidate["single"]))
    elif candidate.get("scope") == 2:
        lines.append(encode_cross(candidate["cross"]))
    return lines


def output_evaluation(result):
    if result is None:
        return ["E 0"]
    lines = ["E 1 %d %d %d %d" % (
        result["available"], result["candidate_count"],
        result["group_count"], result["ranked_count"])]
    lines.append(" ".join(["R", str(result["ranked_count"])] +
                         [str(i) for i in result["ranked_index"]]))
    for a in result["candidate"]:
        id0, id1 = a["strategy_id"]
        lines.append(" ".join(["C"] + [fmt(value) for value in (
            a["scope"], f"{id0:016x}", f"{id1:016x}", a["broker_id"],
            a["instrument_a"], a["instrument_b"], a["timeframe_minutes"],
            a["family"], a["variant_mask"], a["polarity"],
            a["valid_from"], a["valid_until"], a["observed_at"],
            a["evidence_id"], a["expected_net_bps"], a["uncertainty_bps"],
            a["cost_bps"], a["confidence"], a["lower_bound_bps"],
            a["eligible"], a["reason"], a["duplicate_of"], a["rank"])]))
    for group in result["group"]:
        lines.append(" ".join(["G"] + [fmt(value) for value in (
            group["scope"], group["broker_id"], group["instrument_a"],
            group["instrument_b"], group["bull_mask"], group["bear_mask"],
            group["conflict_mask"], group["anchor_polarity"],
            group["aligned"], group["cross_timeframe_conflict"],
            group["aligned_frames"], group["opposite_frames"],
            group["locally_eligible"], group["finally_eligible"],
            group["best_candidate"])]))
    for reference in result["reference"]:
        id0, id1 = reference["strategy_id"]
        lines.append(" ".join(["F"] + [fmt(value) for value in (
            reference["available"], reference["scope"], reference["family"],
            reference["variant_mask"], reference["timeframe_minutes"],
            reference["polarity"], reference["broker_id"],
            reference["instrument_a"], reference["instrument_b"],
            reference["asof"], reference["valid_from"],
            reference["valid_until"], reference["evidence_id"],
            f"{id0:016x}", f"{id1:016x}", reference["expected_net_bps"],
            reference["uncertainty_bps"], reference["cost_bps"],
            reference["lower_bound_bps"], reference["confidence"])]))
    return lines


def encode_cross_result(kind, result, evidence):
    corr = result.get("correlation") or {}
    coint = result.get("cointegration") or {}
    return " ".join(fmt(value) for value in (
        kind, result.get("broker_id", 0), result.get("instrument_a", 0),
        result.get("instrument_b", 0), result.get("timeframe_minutes", 0),
        result.get("valid_from", 0), result.get("valid_until", 0),
        result.get("available", 0), corr.get("available", 0),
        corr.get("correlation", 0.0), corr.get("interval_low", 0.0),
        corr.get("interval_high", 0.0), coint.get("available", 0),
        coint.get("cointegrated", 0), coint.get("beta", 0.0),
        coint.get("spread_z", 0.0), coint.get("r2", 0.0),
        coint.get("adf_residual", 0.0), result.get("mean_reversion_available", 0),
        result.get("mean_reversion_z", 0.0), result.get("divergence_available", 0),
        result.get("momentum_available", 0),
        result.get("log_normalized_price_ratio", 0.0),
        result.get("ratio_sd", 0.0),
        result.get("volatility_scaled_divergence", 0.0),
        result.get("relative_momentum", 0.0),
        result.get("contradiction_available", 0),
        result.get("contradiction", 0), evidence))


def cross_result_fixture(**overrides):
    result = {
        "available": 1, "broker_id": 7, "instrument_a": 101,
        "instrument_b": 102, "timeframe_minutes": 15,
        "origin": 5000, "valid_from": 5000, "valid_until": 10000,
        "correlation": {"available": 1, "samples": 119, "reason": 0,
                        "correlation": 0.82, "interval_low": 0.71,
                        "interval_high": 0.89},
        "cointegration": {"available": 1, "cointegrated": 1, "samples": 120,
                          "lags": 1, "reason": 0, "beta": 0.8,
                          "spread_z": -1.25, "r2": 0.96,
                          "adf_residual": -4.2},
        "mean_reversion_available": 1, "mean_reversion_z": 1.25,
        "divergence_available": 1, "momentum_available": 1,
        "log_normalized_price_ratio": 0.05, "ratio_sd": 0.02,
        "volatility_scaled_divergence": 1.5, "relative_momentum": 0.42,
        "contradiction_available": 1, "contradiction": 0,
    }
    result.update(overrides)
    return result


def vol_pattern(regime=1, count=3, feature=0.5, valid_from=25,
                valid_until=100):
    values = [feature, -0.25, 1.25] + [0.0] * 13
    return {"regime": regime, "feature_count": count, "feature": values,
            "valid_from": valid_from, "valid_until": valid_until}


def vol_single(timeframe=15, polarity=1, instrument=101, feature=0.5,
               valid_from=300, valid_until=10000, evidence=500):
    pattern = vol_pattern(1, 3, feature, valid_from, valid_until)
    return from_volatility(pattern, 7, instrument, timeframe, polarity, evidence)


def fib_single():
    return {
        "broker_id": 7, "instrument_id": 101, "family": 1,
        "variant_mask": 1, "timeframe_minutes": 15, "polarity": 1,
        "parameter_count": 1, "parameter": [0.618] + [0.0] * 7,
        "valid_from": 200, "valid_until": 10000, "evidence_id": 100,
    }


def harmonic_single():
    return {
        "broker_id": 7, "instrument_id": 101, "family": 2,
        "variant_mask": 1, "timeframe_minutes": 240, "polarity": 1,
        "parameter_count": 4,
        "parameter": [0.618, 0.5, 1.272, 0.786] + [0.0] * 4,
        "valid_from": 1040, "valid_until": 10000, "evidence_id": 103,
    }


def elliott_single():
    return {
        "broker_id": 7, "instrument_id": 101, "family": 3,
        "variant_mask": 1, "timeframe_minutes": 60, "polarity": 1,
        "parameter_count": 4, "parameter": [0.2, 1.6, 0.2, 1.2] + [0.0] * 4,
        "valid_from": 1055, "valid_until": 10000, "evidence_id": 104,
    }


def raw_single(desc, expected=12.0, uncertainty=2.0, cost=1.0,
               confidence=0.8, observed_at=None, flags=0):
    return {
        "scope": 1, "single": dict(desc), "cross": None,
        "observed_at": desc["valid_from"] if observed_at is None else observed_at,
        "expected_net_bps": expected, "uncertainty_bps": uncertainty,
        "cost_bps": cost, "confidence": confidence, "evidence_flags": flags,
    }


def policy(**overrides):
    value = {
        "asof": 5000, "anchor_timeframe_minutes": 60,
        "parameter_tolerance": 0.01, "critical_z": 1.96,
        "min_confidence": 0.6, "min_expected_net_bps": 2.0,
        "max_uncertainty_bps": 5.0, "require_anchor_alignment": 1,
    }
    value.update(overrides)
    return value


def emit_eval(commands, expected, state, candidates, eval_policy):
    commands.append("E " + " ".join([
        fmt(eval_policy[key]) for key in (
            "asof", "anchor_timeframe_minutes", "parameter_tolerance",
            "critical_z", "min_confidence", "min_expected_net_bps",
            "max_uncertainty_bps", "require_anchor_alignment")] +
        [str(len(candidates))]))
    for candidate in candidates:
        commands.extend(encode_candidate(candidate))
    result = evaluate(candidates, eval_policy)
    expected.extend(output_evaluation(result))
    if result is not None:
        state["last"] = result


def emit_q(commands, expected, state, broker, instrument, action):
    commands.append(f"Q {broker} {instrument} {action}")
    if state["last"] is None:
        expected.append("Q 0 4294967295 0")
        return
    group, reference = orchestrator_support(
        state["last"], broker, instrument, action)
    if group is None:
        expected.append("Q 0 4294967295 0")
    else:
        expected.append(f"Q 1 {group} {fmt(reference['lower_bound_bps'])}")


def emit_l(commands, expected, broker, instrument, timeframe, evidence,
           polarity, pattern):
    commands.append("L " + " ".join([fmt(broker), fmt(instrument),
                                      fmt(timeframe), fmt(evidence),
                                      fmt(polarity), encode_pattern(pattern)]))
    desc = from_volatility(pattern, broker, instrument, timeframe, polarity,
                           evidence)
    expected.append(f"L {1 if desc else 0}")
    if desc:
        expected.append(output_single(desc))


def emit_v(commands, expected, broker, instrument, timeframe, evidence,
           polarity, pattern, observed, expected_net, uncertainty, cost,
           confidence):
    commands.append("V " + " ".join([
        fmt(broker), fmt(instrument), fmt(timeframe), fmt(evidence),
        fmt(polarity), fmt(observed), fmt(expected_net), fmt(uncertainty),
        fmt(cost), fmt(confidence), encode_pattern(pattern)]))
    candidate = candidate_from_volatility(
        pattern, polarity, broker, instrument, timeframe, evidence,
        expected_net, uncertainty, cost, confidence, observed)
    expected.append(f"V {1 if candidate else 0}")
    if candidate:
        expected.extend(output_candidate(candidate))


def emit_g(commands, expected, kind, result, evidence):
    commands.append("G " + encode_cross_result(kind, result, evidence))
    if kind == "c":
        desc = cross_from_correlation(result, evidence)
    elif kind == "g":
        desc = cross_from_cointegration(result, evidence)
    else:
        desc = cross_from_ratio(result, evidence)
    expected.append(f"G {1 if desc else 0}")
    if desc:
        expected.append(output_cross(desc))


def emit_a(commands, expected, kind, result, evidence, expected_net,
           uncertainty, cost, confidence, observed):
    commands.append("A " + encode_cross_result(kind, result, evidence) + " " +
                    " ".join(fmt(value) for value in (
                        expected_net, uncertainty, cost, confidence, observed)))
    if kind == "c":
        candidate = candidate_from_correlation(
            result, evidence, expected_net, uncertainty, cost, confidence,
            observed)
    elif kind == "g":
        candidate = candidate_from_cointegration(
            result, evidence, expected_net, uncertainty, cost, confidence,
            observed)
    else:
        candidate = candidate_from_ratio(
            result, evidence, expected_net, uncertainty, cost, confidence,
            observed)
    expected.append(f"A {1 if candidate else 0}")
    if candidate:
        expected.extend(output_candidate(candidate))


def build_case():
    commands, expected = [], []
    state = {"last": None}
    emit_q(commands, expected, state, 7, 101, 1)

    normal = vol_pattern(1, 3, 0.5)
    emit_l(commands, expected, 7, 101, 15, 500, 1, normal)
    emit_l(commands, expected, 7, 101, 15, 501, 1, vol_pattern(0, 3, 0.5))
    emit_l(commands, expected, 7, 101, 15, 502, 1, vol_pattern(2, 3, 0.5))
    emit_l(commands, expected, 7, 101, 15, 503, 1, vol_pattern(1, 9, 0.5))
    emit_l(commands, expected, 7, 101, 15, 504, 1, vol_pattern(3, 3, 0.5))
    emit_l(commands, expected, 7, 101, 15, 505, 2, normal)
    emit_l(commands, expected, 0, 101, 15, 506, 1, normal)

    emit_v(commands, expected, 7, 101, 5, 510, 1, normal, 25,
           11.0, 2.0, 1.0, 0.75)
    emit_v(commands, expected, 7, 101, 5, 511, 1, normal, 24,
           11.0, 2.0, 1.0, 0.75)
    emit_v(commands, expected, 7, 101, 5, 512, 1, normal, 25,
           float("nan"), 2.0, 1.0, 0.75)
    emit_v(commands, expected, 7, 101, 5, 513, 0, normal, 25,
           11.0, 2.0, 1.0, 0.75)

    fixture = cross_result_fixture()
    corr = cross_from_correlation(fixture, 900)
    coint = cross_from_cointegration(fixture, 901)
    ratio = cross_from_ratio(fixture, 902)
    for desc in (corr, coint, ratio):
        commands.append("Y " + encode_cross(desc))
        expected.append(f"Y {int(cross_validate(desc))}")
        ident = cross_identity(desc)
        commands.append("K " + encode_cross(desc))
        expected.append(f"K 1 {ident[0]:016x} {ident[1]:016x}" if ident else
                        "K 0 0000000000000000 0000000000000000")
    bad_variant = dict(corr, variant_mask=2)
    commands.append("Y " + encode_cross(bad_variant))
    expected.append("Y 0")
    commands.append("K " + encode_cross(bad_variant))
    expected.append("K 0 0000000000000000 0000000000000000")
    same_pair = dict(corr, instrument_b=corr["instrument_a"])
    commands.append("Y " + encode_cross(same_pair))
    expected.append("Y 0")

    corr_dup = dict(corr, valid_from=5100, valid_until=12000, evidence_id=910)
    corr_pert = dict(corr)
    corr_pert["parameter"] = [0.83, 0.71, 0.89, 0.0, 0.0, 0.0]
    corr_other = dict(corr, instrument_b=103)
    for a, b, tolerance in ((corr, corr_dup, 0.0), (corr, corr_pert, 0.005),
                            (corr, corr_pert, 0.02), (corr, corr_other, 0.25),
                            (corr, corr_dup, -0.01), (corr, corr_dup, 0.30)):
        commands.append(f"M {fmt(tolerance)} {encode_cross(a)} {encode_cross(b)}")
        expected.append(f"M {int(cross_equivalent(a, b, tolerance))}")
    coint_other = dict(coint, evidence_id=911, valid_from=5200)
    commands.append(f"M 0.0 {encode_cross(coint)} {encode_cross(coint_other)}")
    expected.append(f"M {int(cross_equivalent(coint, coint_other, 0.0))}")

    other_broker = dict(corr, broker_id=8)
    sequence = [corr, corr_dup, corr_other, coint, ratio, other_broker]
    for asof, tolerance, cap, items in (
            (2000, 0.01, 4, sequence), (2000, 0.01, 6, sequence),
            (5000, 0.01, 6, sequence), (2000, 0.30, 6, sequence)):
        commands.append(f"W {asof} {fmt(tolerance)} {cap} {len(items)}")
        commands.extend(encode_cross(item) for item in items)
        ok, required, output = cross_deduplicate(items, asof, tolerance, cap)
        expected.append(f"W {int(ok)} {required}")
        if ok:
            expected.extend(output_cross(item) for item in output)

    emit_g(commands, expected, "c", fixture, 900)
    emit_g(commands, expected, "g", fixture, 901)
    emit_g(commands, expected, "r", fixture, 902)
    emit_g(commands, expected, "c", cross_result_fixture(
        correlation={"available": 0, "correlation": 0.0,
                     "interval_low": 0.0, "interval_high": 0.0}), 903)
    emit_g(commands, expected, "g", cross_result_fixture(
        cointegration={"available": 1, "cointegrated": 0, "beta": 0.8,
                       "spread_z": 0.0, "r2": 0.5, "adf_residual": -1.0}), 904)
    emit_g(commands, expected, "r", cross_result_fixture(
        divergence_available=0), 905)

    emit_a(commands, expected, "c", fixture, 920, 20.0, 2.0, 1.0, 0.9, 5000)
    emit_a(commands, expected, "c", cross_result_fixture(contradiction=1),
           921, 20.0, 2.0, 1.0, 0.9, 5000)
    emit_a(commands, expected, "c", cross_result_fixture(
        contradiction_available=0), 922, 20.0, 2.0, 1.0, 0.9, 5000)
    emit_a(commands, expected, "g", fixture, 923, 18.0, 2.0, 1.0, 0.85, 5000)
    emit_a(commands, expected, "r", fixture, 924, 12.0, 2.0, 1.0, 0.8, 5000)
    emit_a(commands, expected, "c", cross_result_fixture(
        contradiction_available=0), 925, 20.0, 2.0, 1.0, 0.9, 5000)
    emit_a(commands, expected, "c", cross_result_fixture(
        correlation={"available": 0, "correlation": 0.0,
                     "interval_low": 0.0, "interval_high": 0.0}),
        926, 20.0, 2.0, 1.0, 0.9, 5000)

    fib = fib_single()
    vol5 = vol_single(5, 1, 101, 0.45, 300, 10000, 102)
    vol15 = vol_single(15, 1, 101, 0.50, 300, 10000, 101)
    harmonic = harmonic_single()
    elliott = elliott_single()
    mixed = [
        single_candidate(fib, 10.0, 2.0, 1.0, 0.80, fib["valid_from"]),
        single_candidate(vol15, 14.0, 2.0, 1.5, 0.85, vol15["valid_from"]),
        single_candidate(vol5, 18.0, 2.0, 1.0, 0.90, vol5["valid_from"]),
        single_candidate(harmonic, 11.0, 1.0, 1.0, 0.80,
                         harmonic["valid_from"]),
        single_candidate(elliott, 20.0, 3.0, 1.0, 0.90, elliott["valid_from"]),
    ]
    emit_eval(commands, expected, state, mixed, policy())
    emit_q(commands, expected, state, 7, 101, 1)
    emit_q(commands, expected, state, 7, 101, -1)
    emit_q(commands, expected, state, 7, 999, 1)
    emit_q(commands, expected, state, 7, 101, 0)

    tie_h1 = vol_single(60, 1, 101, 0.50, 300, 10000, 111)
    tie_m15 = vol_single(15, 1, 101, 0.50, 300, 10000, 110)
    ties = [
        single_candidate(tie_h1, 12.0, 2.0, 1.0, 0.85, tie_h1["valid_from"]),
        single_candidate(tie_m15, 12.0, 2.0, 1.0, 0.85,
                         tie_m15["valid_from"]),
    ]
    emit_eval(commands, expected, state, ties, policy())

    base = vol_single(15, 1, 101, 0.50, 300, 10000, 120)
    dup = vol_single(15, 1, 101, 0.50, 350, 9000, 121)
    different = vol_single(15, 1, 101, 0.70, 300, 10000, 122)
    dedup_candidates = [
        single_candidate(base, 10.0, 2.0, 1.0, 0.80, base["valid_from"]),
        single_candidate(different, 11.0, 2.0, 1.0, 0.80,
                         different["valid_from"]),
        single_candidate(dup, 16.0, 2.0, 1.0, 0.90, dup["valid_from"]),
    ]
    emit_eval(commands, expected, state, dedup_candidates,
              policy(require_anchor_alignment=0))
    emit_eval(commands, expected, state,
              [dedup_candidates[2], dedup_candidates[1], dedup_candidates[0]],
              policy(require_anchor_alignment=0))

    m15_bull = vol_single(15, 1, 101, 0.50, 300, 10000, 130)
    m15_bear = vol_single(15, -1, 101, 0.50, 300, 10000, 132)
    h1_bull = vol_single(60, 1, 101, 0.50, 300, 10000, 131)
    h1_bear = vol_single(60, -1, 101, 0.50, 300, 10000, 133)
    push = lambda desc, expected_net=14.0, unc=2.0: single_candidate(
        desc, expected_net, unc, 1.0, 0.85, desc["valid_from"])
    emit_eval(commands, expected, state,
              [push(m15_bear), push(h1_bull, 16.0)], policy())
    same_frame = [push(m15_bull), push(m15_bear), push(h1_bull, 16.0)]
    emit_eval(commands, expected, state, same_frame, policy())
    emit_eval(commands, expected, state, same_frame,
              policy(require_anchor_alignment=0))
    emit_eval(commands, expected, state, [push(m15_bull)], policy())
    emit_eval(commands, expected, state, [push(m15_bull)],
              policy(require_anchor_alignment=0))
    emit_eval(commands, expected, state,
              [push(m15_bull), push(h1_bull, 16.0), push(h1_bear, 16.0)],
              policy())

    expired = vol_single(15, 1, 101, 0.50, 300, 4000, 142)
    neutral = vol_single(15, 0, 101, 0.50, 300, 10000, 141)
    rejects = [
        single_candidate(base, 0.5, 2.0, 1.0, 0.90, base["valid_from"]),
        single_candidate(base, 10.0, 2.0, 1.0, 0.50, base["valid_from"]),
        single_candidate(base, 10.0, 5.5, 1.0, 0.90, base["valid_from"]),
        raw_single(base, 10.0, 2.0, 1.0, 0.90, base["valid_from"],
                   EVIDENCE_CONTRADICTION),
        raw_single(base, 10.0, 2.0, 1.0, 0.90, base["valid_from"],
                   EVIDENCE_CONTRADICTION_UNKNOWN),
        raw_single(base, 10.0, 2.0, 1.0, 0.90, 6000),
        raw_single(base, 10.0, 2.0, 1.0, 0.90, 0),
        raw_single(base, float("nan"), 2.0, 1.0, 0.90, base["valid_from"]),
        raw_single(base, 10.0, 2.0, 1.0, 0.90, base["valid_from"], 4),
        single_candidate(neutral, 10.0, 2.0, 1.0, 0.90, neutral["valid_from"]),
        single_candidate(expired, 10.0, 2.0, 1.0, 0.90, expired["valid_from"]),
        raw_single(dict(base, family=0), 10.0, 2.0, 1.0, 0.90, 300),
        {"scope": 3, "single": None, "cross": None, "observed_at": 300,
         "expected_net_bps": 10.0, "uncertainty_bps": 2.0, "cost_bps": 1.0,
         "confidence": 0.9, "evidence_flags": 0},
    ]
    emit_eval(commands, expected, state, rejects,
              policy(require_anchor_alignment=0))

    cross_candidate = candidate_from_correlation(
        fixture, 930, 20.0, 2.0, 1.0, 0.9, 5000)
    emit_eval(commands, expected, state, [cross_candidate],
              policy(asof=6000, anchor_timeframe_minutes=15))
    emit_q(commands, expected, state, 7, 101, 1)
    contradicted = candidate_from_correlation(
        cross_result_fixture(contradiction=1), 931, 20.0, 2.0, 1.0, 0.9, 5000)
    emit_eval(commands, expected, state, [contradicted],
              policy(asof=6000, anchor_timeframe_minutes=15))

    # Invalid policy and empty input.
    emit_eval(commands, expected, state, [mixed[0]], policy(parameter_tolerance=0.30))
    emit_eval(commands, expected, state, [], policy())

    # More than 16 distinct groups fails closed.
    many = []
    for i in range(17):
        strategy = vol_single(60, 1, 200 + i, 0.50, 300, 10000, 800 + i)
        many.append(single_candidate(strategy, 12.0, 2.0, 1.0, 0.85,
                                     strategy["valid_from"]))
    emit_eval(commands, expected, state, many,
              policy(require_anchor_alignment=0))
    return commands, expected


def tokens_equal(want, got):
    if want == got:
        return True
    if HEX16.match(want) and HEX16.match(got):
        return False
    if want.isdigit() and got.isdigit() and (len(want) > 15 or len(got) > 15):
        return False
    try:
        return math.isclose(float(want), float(got), rel_tol=1e-12, abs_tol=1e-12)
    except ValueError:
        return False


class StrategyProposalParityTest(unittest.TestCase):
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
            self.assertEqual(len(want_tokens), len(got_tokens),
                             (index, want, got))
            for column, (a, b) in enumerate(zip(want_tokens, got_tokens)):
                self.assertTrue(tokens_equal(a, b),
                                (index, column, want, got))

    def test_ontology_and_proposal_identities(self):
        fixture = cross_result_fixture()
        corr = cross_from_correlation(fixture, 900)
        dup = dict(corr, valid_from=5100, valid_until=12000, evidence_id=910)
        self.assertEqual(cross_identity(corr), cross_identity(dup))
        self.assertTrue(cross_equivalent(corr, dup, 0.0))
        other = dict(corr, instrument_b=103)
        self.assertNotEqual(cross_identity(corr), cross_identity(other))
        mixed = [
            single_candidate(fib_single(), 10.0, 2.0, 1.0, 0.8, 200),
            single_candidate(elliott_single(), 20.0, 3.0, 1.0, 0.9, 1055),
        ]
        result = evaluate(mixed, policy())
        self.assertEqual(result["ranked_count"], 2)
        self.assertEqual(result["ranked_index"][0], 1)
        group, reference = orchestrator_support(result, 7, 101, 1)
        self.assertEqual(group, 0)
        self.assertEqual(reference["family"], 3)

    def test_cross_timeframe_contradiction_and_deduplication(self):
        base = vol_single(15, 1, 101, 0.50, 300, 10000, 120)
        dup = vol_single(15, 1, 101, 0.50, 350, 9000, 121)
        candidates = [
            single_candidate(base, 10.0, 2.0, 1.0, 0.8, 300),
            single_candidate(dup, 16.0, 2.0, 1.0, 0.9, 350),
        ]
        result = evaluate(candidates, policy(require_anchor_alignment=0))
        self.assertEqual(result["candidate"][0]["eligible"], 0)
        self.assertTrue(result["candidate"][0]["reason"] & (1 << 9))
        self.assertEqual(result["candidate"][0]["duplicate_of"], 1)
        self.assertEqual(result["ranked_index"], [1])

        bear = vol_single(15, -1, 101, 0.50, 300, 10000, 132)
        bull = vol_single(60, 1, 101, 0.50, 300, 10000, 131)
        conflict = evaluate([
            single_candidate(bear, 14.0, 2.0, 1.0, 0.85, 300),
            single_candidate(bull, 16.0, 2.0, 1.0, 0.9, 300),
        ], policy())
        self.assertEqual(conflict["group"][0]["cross_timeframe_conflict"], 1)
        self.assertEqual(conflict["ranked_count"], 0)
        self.assertEqual(conflict["reference"][0]["available"], 0)
        self.assertEqual(conflict["group"][0]["best_candidate"], SIZE_MAX)
        self.assertTrue(conflict["candidate"][0]["reason"] & (1 << 10))

    def test_unknown_cross_contradiction_blocks_admission(self):
        result = candidate_from_correlation(
            cross_result_fixture(contradiction_available=0), 922,
            20.0, 2.0, 1.0, 0.9, 5000)
        evaluation = evaluate([result], policy(asof=6000, anchor_timeframe_minutes=15))
        self.assertEqual(evaluation["candidate"][0]["eligible"], 0)
        self.assertTrue(evaluation["candidate"][0]["reason"] & (1 << 8))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} STRATEGY_PROPOSAL_DUMP")
    StrategyProposalParityTest.executable = Path(argv[1]).resolve()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        StrategyProposalParityTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
