"""Independent Python reference for M02.11 strategy proposal evaluation."""
from __future__ import annotations

import math

try:
    from .strategy_ontology_reference import (
        active, cross_active, cross_equivalent, cross_from_correlation,
        cross_from_cointegration, cross_from_ratio, cross_identity,
        cross_validate, frame_index, from_volatility, identity, validate,
        equivalent,
    )
except ImportError:  # Direct script invocation.
    from strategy_ontology_reference import (
        active, cross_active, cross_equivalent, cross_from_correlation,
        cross_from_cointegration, cross_from_ratio, cross_identity,
        cross_validate, frame_index, from_volatility, identity, validate,
        equivalent,
    )

TB_STRATEGY_PROPOSAL_ABI = 1
TB_SP_MAX_CANDIDATES = 64
TB_SP_MAX_GROUPS = 16
UINT_MAX = 0xFFFFFFFF
SIZE_MAX = 0xFFFFFFFFFFFFFFFF

SCOPE_SINGLE = 1
SCOPE_CROSS = 2

EVIDENCE_CONTRADICTION = 1 << 0
EVIDENCE_CONTRADICTION_UNKNOWN = 1 << 1

REASON_NONE = 0
REASON_INVALID = 1 << 0
REASON_INACTIVE = 1 << 1
REASON_CAUSALITY = 1 << 2
REASON_NEUTRAL = 1 << 3
REASON_LOW_ECONOMICS = 1 << 4
REASON_LOW_CONFIDENCE = 1 << 5
REASON_HIGH_UNCERTAINTY = 1 << 6
REASON_CONTRADICTION = 1 << 7
REASON_CONTRADICTION_UNKNOWN = 1 << 8
REASON_DUPLICATE = 1 << 9
REASON_CROSS_TIMEFRAME_CONFLICT = 1 << 10
REASON_ANCHOR_MISSING = 1 << 11
REASON_ANCHOR_CONFLICT = 1 << 12

KNOWN_EVIDENCE_FLAGS = EVIDENCE_CONTRADICTION | EVIDENCE_CONTRADICTION_UNKNOWN


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _uint(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def policy_valid(policy):
    if not isinstance(policy, dict):
        return False
    asof = policy.get("asof")
    if not (_uint(asof) and asof > 0):
        return False
    if frame_index(policy.get("anchor_timeframe_minutes")) is None:
        return False
    tol = policy.get("parameter_tolerance")
    z = policy.get("critical_z")
    min_conf = policy.get("min_confidence")
    min_exp = policy.get("min_expected_net_bps")
    max_unc = policy.get("max_uncertainty_bps")
    require_anchor = policy.get("require_anchor_alignment")
    if not (_finite(tol) and 0.0 <= tol <= 0.25):
        return False
    if not (_finite(z) and 0.0 < z <= 10.0):
        return False
    if not (_finite(min_conf) and 0.0 <= min_conf <= 1.0):
        return False
    if not (_finite(min_exp) and min_exp >= 0.0):
        return False
    if not (_finite(max_unc) and max_unc >= 0.0):
        return False
    return _uint(require_anchor) and require_anchor <= 1


def _economics_ok(expected, uncertainty, cost, confidence, flags):
    return (_finite(expected) and _finite(uncertainty) and uncertainty >= 0.0 and
            _finite(cost) and cost >= 0.0 and
            _finite(confidence) and 0.0 <= confidence <= 1.0 and
            isinstance(flags, int) and not isinstance(flags, bool) and
            not (flags & ~KNOWN_EVIDENCE_FLAGS))


def single_candidate(strategy, expected_net_bps, uncertainty_bps, cost_bps,
                     confidence, observed_at, evidence_flags=0):
    if (not isinstance(strategy, dict) or not validate(strategy) or
            not _uint(observed_at) or observed_at == 0 or
            observed_at < strategy["valid_from"] or
            not _economics_ok(expected_net_bps, uncertainty_bps, cost_bps,
                              confidence, evidence_flags)):
        return None
    return {
        "scope": SCOPE_SINGLE, "single": dict(strategy), "cross": None,
        "observed_at": observed_at, "expected_net_bps": expected_net_bps,
        "uncertainty_bps": uncertainty_bps, "cost_bps": cost_bps,
        "confidence": confidence, "evidence_flags": evidence_flags,
    }


def cross_candidate(strategy, expected_net_bps, uncertainty_bps, cost_bps,
                    confidence, observed_at, evidence_flags=0):
    if (not isinstance(strategy, dict) or not cross_validate(strategy) or
            not _uint(observed_at) or observed_at == 0 or
            observed_at < strategy["valid_from"] or
            not _economics_ok(expected_net_bps, uncertainty_bps, cost_bps,
                              confidence, evidence_flags)):
        return None
    return {
        "scope": SCOPE_CROSS, "single": None, "cross": dict(strategy),
        "observed_at": observed_at, "expected_net_bps": expected_net_bps,
        "uncertainty_bps": uncertainty_bps, "cost_bps": cost_bps,
        "confidence": confidence, "evidence_flags": evidence_flags,
    }


def _contradiction_flags(result):
    if not result.get("contradiction_available"):
        return EVIDENCE_CONTRADICTION_UNKNOWN
    if result.get("contradiction"):
        return EVIDENCE_CONTRADICTION
    return 0


def candidate_from_correlation(result, evidence_id, expected_net_bps,
                               uncertainty_bps, cost_bps, confidence,
                               observed_at):
    strategy = cross_from_correlation(result, evidence_id)
    if strategy is None:
        return None
    return cross_candidate(strategy, expected_net_bps, uncertainty_bps,
                           cost_bps, confidence, observed_at,
                           _contradiction_flags(result))


def candidate_from_cointegration(result, evidence_id, expected_net_bps,
                                 uncertainty_bps, cost_bps, confidence,
                                 observed_at):
    strategy = cross_from_cointegration(result, evidence_id)
    if strategy is None:
        return None
    return cross_candidate(strategy, expected_net_bps, uncertainty_bps,
                           cost_bps, confidence, observed_at,
                           _contradiction_flags(result))


def candidate_from_ratio(result, evidence_id, expected_net_bps,
                         uncertainty_bps, cost_bps, confidence, observed_at):
    strategy = cross_from_ratio(result, evidence_id)
    if strategy is None:
        return None
    return cross_candidate(strategy, expected_net_bps, uncertainty_bps,
                           cost_bps, confidence, observed_at,
                           _contradiction_flags(result))


def candidate_from_volatility(pattern, polarity, broker_id, instrument_id,
                              timeframe_minutes, evidence_id, expected_net_bps,
                              uncertainty_bps, cost_bps, confidence,
                              observed_at):
    strategy = from_volatility(pattern, broker_id, instrument_id,
                               timeframe_minutes, polarity, evidence_id)
    if strategy is None:
        return None
    return single_candidate(strategy, expected_net_bps, uncertainty_bps,
                            cost_bps, confidence, observed_at, 0)


def _assessment_default():
    return {
        "scope": 0, "strategy_id": (0, 0), "broker_id": 0,
        "instrument_a": 0, "instrument_b": 0, "timeframe_minutes": 0,
        "family": 0, "variant_mask": 0, "polarity": 0,
        "valid_from": 0, "valid_until": 0, "observed_at": 0,
        "evidence_id": 0, "expected_net_bps": 0.0,
        "uncertainty_bps": 0.0, "cost_bps": 0.0, "confidence": 0.0,
        "lower_bound_bps": 0.0, "eligible": 0, "reason": 0,
        "duplicate_of": UINT_MAX, "rank": 0,
    }


def _describe(candidate, assessment):
    scope = candidate.get("scope")
    if scope == SCOPE_SINGLE:
        strategy = candidate.get("single")
        if not isinstance(strategy, dict) or not validate(strategy):
            return False
        assessment.update(
            broker_id=strategy["broker_id"],
            instrument_a=strategy["instrument_id"], instrument_b=0,
            timeframe_minutes=strategy["timeframe_minutes"],
            family=strategy["family"], variant_mask=strategy["variant_mask"],
            polarity=strategy["polarity"], valid_from=strategy["valid_from"],
            valid_until=strategy["valid_until"],
            evidence_id=strategy["evidence_id"])
        ident = identity(strategy)
        if ident is None:
            return False
        assessment["strategy_id"] = ident
        return True
    if scope == SCOPE_CROSS:
        strategy = candidate.get("cross")
        if not isinstance(strategy, dict) or not cross_validate(strategy):
            return False
        assessment.update(
            broker_id=strategy["broker_id"],
            instrument_a=strategy["instrument_a"],
            instrument_b=strategy["instrument_b"],
            timeframe_minutes=strategy["timeframe_minutes"],
            family=strategy["family"], variant_mask=strategy["variant_mask"],
            polarity=strategy["polarity"], valid_from=strategy["valid_from"],
            valid_until=strategy["valid_until"],
            evidence_id=strategy["evidence_id"])
        ident = cross_identity(strategy)
        if ident is None:
            return False
        assessment["strategy_id"] = ident
        return True
    return False


def _is_active(candidate, asof):
    if candidate.get("scope") == SCOPE_SINGLE:
        return active(candidate["single"], asof)
    if candidate.get("scope") == SCOPE_CROSS:
        return cross_active(candidate["cross"], asof)
    return False


def _keys(candidate, assessment):
    return (assessment["scope"], assessment["broker_id"],
            assessment["instrument_a"], assessment["instrument_b"])


def _equivalent_inputs(candidates, a, b, tolerance):
    if candidates[a].get("scope") != candidates[b].get("scope"):
        return False
    if candidates[a].get("scope") == SCOPE_SINGLE:
        return equivalent(candidates[a]["single"], candidates[b]["single"], tolerance)
    if candidates[a].get("scope") == SCOPE_CROSS:
        return cross_equivalent(candidates[a]["cross"], candidates[b]["cross"], tolerance)
    return False


def _zero_reference():
    return {
        "available": 0, "scope": 0, "family": 0, "variant_mask": 0,
        "timeframe_minutes": 0, "polarity": 0, "broker_id": 0,
        "instrument_a": 0, "instrument_b": 0, "asof": 0,
        "valid_from": 0, "valid_until": 0, "evidence_id": 0,
        "strategy_id": (0, 0), "expected_net_bps": 0.0,
        "uncertainty_bps": 0.0, "cost_bps": 0.0,
        "lower_bound_bps": 0.0, "confidence": 0.0,
    }


def evaluate(candidates, policy):
    if not policy_valid(policy) or len(candidates) > TB_SP_MAX_CANDIDATES:
        return None
    if not candidates:
        return {"available": 0, "candidate_count": 0, "group_count": 0,
                "ranked_count": 0, "ranked_index": [], "candidate": [],
                "group": [], "reference": []}

    assessments = [_assessment_default() for _ in candidates]
    comparable = [False] * len(candidates)
    available = 0

    for i, candidate in enumerate(candidates):
        a = assessments[i]
        a["scope"] = candidate.get("scope", 0)
        a["duplicate_of"] = UINT_MAX
        a["observed_at"] = candidate.get("observed_at", 0)
        for key in ("expected_net_bps", "uncertainty_bps", "cost_bps", "confidence"):
            value = candidate.get(key, 0.0)
            a[key] = value if _finite(value) else 0.0

        if not _describe(candidate, a):
            a["reason"] |= REASON_INVALID
            continue
        active_now = _is_active(candidate, policy["asof"])
        if active_now:
            available = 1
        else:
            a["reason"] |= REASON_INACTIVE

        expected = candidate.get("expected_net_bps", 0.0)
        uncertainty = candidate.get("uncertainty_bps", 0.0)
        cost = candidate.get("cost_bps", 0.0)
        confidence = candidate.get("confidence", 0.0)
        flags = candidate.get("evidence_flags", 0)
        if not _economics_ok(expected, uncertainty, cost, confidence, flags):
            a["reason"] |= REASON_INVALID
            continue
        lower = expected - policy["critical_z"] * uncertainty
        if not math.isfinite(lower):
            a["reason"] |= REASON_INVALID
            continue
        a["lower_bound_bps"] = lower

        observed_at = candidate.get("observed_at", 0)
        if (not _uint(observed_at) or observed_at == 0 or
                observed_at < a["valid_from"] or
                observed_at > policy["asof"]):
            a["reason"] |= REASON_CAUSALITY
        if a["polarity"] == 0:
            a["reason"] |= REASON_NEUTRAL
        if expected < policy["min_expected_net_bps"] or not lower > 0.0:
            a["reason"] |= REASON_LOW_ECONOMICS
        if confidence < policy["min_confidence"]:
            a["reason"] |= REASON_LOW_CONFIDENCE
        if uncertainty > policy["max_uncertainty_bps"]:
            a["reason"] |= REASON_HIGH_UNCERTAINTY
        if flags & EVIDENCE_CONTRADICTION:
            a["reason"] |= REASON_CONTRADICTION
        if flags & EVIDENCE_CONTRADICTION_UNKNOWN:
            a["reason"] |= REASON_CONTRADICTION_UNKNOWN
        a["eligible"] = 1 if a["reason"] == REASON_NONE else 0
        if not (a["reason"] & (REASON_INVALID | REASON_INACTIVE | REASON_CAUSALITY)):
            comparable[i] = True

    # Deterministic deduplication.
    dedup_indices = [i for i in range(len(candidates)) if comparable[i]]
    dedup_indices.sort(key=lambda i: (
        0 if assessments[i]["eligible"] else 1,
        -assessments[i]["lower_bound_bps"],
        assessments[i]["uncertainty_bps"],
        -assessments[i]["expected_net_bps"],
        assessments[i]["cost_bps"],
        -assessments[i]["confidence"],
        assessments[i]["evidence_id"], i))
    representatives = []
    for index in dedup_indices:
        duplicate = False
        for rep in representatives:
            if _equivalent_inputs(candidates, index, rep,
                                  policy["parameter_tolerance"]):
                assessments[index]["duplicate_of"] = rep
                assessments[index]["reason"] |= REASON_DUPLICATE
                assessments[index]["eligible"] = 0
                duplicate = True
                break
        if not duplicate:
            representatives.append(index)

    # Group keys from unique locally eligible candidates.
    keys = []
    for i in range(len(candidates)):
        if assessments[i]["eligible"]:
            key = _keys(candidates[i], assessments[i])
            if key not in keys:
                if len(keys) >= TB_SP_MAX_GROUPS:
                    return None
                keys.append(key)
    keys.sort()
    group_count = len(keys)
    groups = []
    for key in keys:
        groups.append({
            "scope": key[0], "broker_id": key[1],
            "instrument_a": key[2], "instrument_b": key[3],
            "bull_mask": 0, "bear_mask": 0, "conflict_mask": 0,
            "anchor_polarity": 0, "aligned": 0,
            "cross_timeframe_conflict": 0, "aligned_frames": 0,
            "opposite_frames": 0, "locally_eligible": 0,
            "finally_eligible": 0, "best_candidate": SIZE_MAX,
        })

    for i in range(len(candidates)):
        if not assessments[i]["eligible"]:
            continue
        key = _keys(candidates[i], assessments[i])
        g = keys.index(key)
        group = groups[g]
        frame = frame_index(assessments[i]["timeframe_minutes"])
        if frame is None:
            return None
        bit = 1 << frame
        if assessments[i]["polarity"] > 0:
            if group["bear_mask"] & bit:
                group["conflict_mask"] |= bit
            group["bull_mask"] |= bit
        else:
            if group["bull_mask"] & bit:
                group["conflict_mask"] |= bit
            group["bear_mask"] |= bit
        group["locally_eligible"] += 1

    anchor_bit = 1 << frame_index(policy["anchor_timeframe_minutes"])
    for group in groups:
        clean_bull = group["bull_mask"] & ~group["conflict_mask"]
        clean_bear = group["bear_mask"] & ~group["conflict_mask"]
        group["cross_timeframe_conflict"] = int(bool(clean_bull and clean_bear))
        if group["conflict_mask"] & anchor_bit:
            group["anchor_polarity"] = 0
        elif group["bull_mask"] & anchor_bit:
            group["anchor_polarity"] = 1
        elif group["bear_mask"] & anchor_bit:
            group["anchor_polarity"] = -1
        else:
            group["anchor_polarity"] = 0
        group["aligned"] = int(group["anchor_polarity"] != 0 and
                               group["conflict_mask"] == 0 and
                               not group["cross_timeframe_conflict"])
        if group["anchor_polarity"] != 0:
            source = clean_bull if group["anchor_polarity"] > 0 else clean_bear
            opposite = clean_bear if group["anchor_polarity"] > 0 else clean_bull
            group["aligned_frames"] = bin(source).count("1")
            group["opposite_frames"] = bin(opposite).count("1")

    for i in range(len(candidates)):
        if not assessments[i]["eligible"]:
            continue
        key = _keys(candidates[i], assessments[i])
        group = groups[keys.index(key)]
        frame = frame_index(assessments[i]["timeframe_minutes"])
        bit = 1 << frame
        extra = 0
        if (group["conflict_mask"] & bit) or group["cross_timeframe_conflict"]:
            extra |= REASON_CROSS_TIMEFRAME_CONFLICT
        if not extra and policy["require_anchor_alignment"]:
            if group["anchor_polarity"] == 0:
                if ((group["bull_mask"] | group["bear_mask"] |
                     group["conflict_mask"]) & anchor_bit):
                    extra |= REASON_ANCHOR_CONFLICT
                else:
                    extra |= REASON_ANCHOR_MISSING
            elif assessments[i]["polarity"] != group["anchor_polarity"]:
                extra |= REASON_ANCHOR_CONFLICT
            elif not group["aligned"]:
                extra |= REASON_ANCHOR_CONFLICT
        if extra:
            assessments[i]["eligible"] = 0
            assessments[i]["reason"] |= extra
        else:
            group["finally_eligible"] += 1

    rank_indices = [i for i in range(len(candidates))
                    if assessments[i]["eligible"]]
    rank_indices.sort(key=lambda i: (
        -assessments[i]["lower_bound_bps"],
        -assessments[i]["expected_net_bps"],
        assessments[i]["uncertainty_bps"],
        assessments[i]["cost_bps"],
        -assessments[i]["confidence"],
        assessments[i]["broker_id"],
        assessments[i]["instrument_a"],
        assessments[i]["instrument_b"],
        frame_index(assessments[i]["timeframe_minutes"]),
        assessments[i]["family"],
        assessments[i]["variant_mask"],
        assessments[i]["polarity"],
        assessments[i]["strategy_id"][0],
        assessments[i]["strategy_id"][1],
        assessments[i]["evidence_id"], i))
    for rank, index in enumerate(rank_indices, 1):
        assessments[index]["rank"] = rank

    references = [_zero_reference() for _ in groups]
    for index in rank_indices:
        a = assessments[index]
        key = _keys(candidates[index], a)
        g = keys.index(key)
        if groups[g]["best_candidate"] != SIZE_MAX:
            continue
        groups[g]["best_candidate"] = index
        references[g] = {
            "available": 1, "scope": a["scope"], "family": a["family"],
            "variant_mask": a["variant_mask"],
            "timeframe_minutes": a["timeframe_minutes"],
            "polarity": a["polarity"], "broker_id": a["broker_id"],
            "instrument_a": a["instrument_a"],
            "instrument_b": a["instrument_b"], "asof": policy["asof"],
            "valid_from": a["valid_from"], "valid_until": a["valid_until"],
            "evidence_id": a["evidence_id"],
            "strategy_id": a["strategy_id"],
            "expected_net_bps": a["expected_net_bps"],
            "uncertainty_bps": a["uncertainty_bps"],
            "cost_bps": a["cost_bps"],
            "lower_bound_bps": a["lower_bound_bps"],
            "confidence": a["confidence"],
        }
    return {
        "available": available, "candidate_count": len(candidates),
        "group_count": group_count, "ranked_count": len(rank_indices),
        "ranked_index": rank_indices, "candidate": assessments,
        "group": groups, "reference": references,
    }


def orchestrator_support(evaluation, broker_id, instrument_id, action):
    if (not isinstance(evaluation, dict) or not broker_id or not instrument_id or
            action not in (-1, 1)):
        return None, None
    best = None
    for g, reference in enumerate(evaluation.get("reference", [])):
        if (not reference.get("available") or
                reference.get("scope") != SCOPE_SINGLE or
                reference.get("broker_id") != broker_id or
                reference.get("instrument_a") != instrument_id or
                reference.get("polarity") != action):
            continue
        if best is None or reference["lower_bound_bps"] > evaluation["reference"][best]["lower_bound_bps"]:
            best = g
    if best is None:
        return None, None
    return best, dict(evaluation["reference"][best])
