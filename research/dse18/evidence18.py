"""Offline Python mirror of the C11 DSE.18 causal evidence ABI.

This module is research/training code only. It consumes completed same-origin
calendar packets and never uses labels, future returns or account authority.
"""
from math import exp, fabs, isfinite, log, sqrt, tanh

EVIDENCE_ABI = 1
HISTORY = 60
SHORT_WINDOW = 5
LONG_WINDOW = 30
RECOVERY_RUNS = 3
FEATURE_COUNT = 48
ESSENTIAL_FRAMES = (1 << 0) | (1 << 2) | (1 << 4) | (1 << 5)
COLLAPSE_THRESHOLD = 0.55
CORROBORATION_THRESHOLD = 0.55
CONTRADICTION_LIMIT = 0.45
CALM_THRESHOLD = 0.35

# ratios.h field order; kept numeric to mirror the frozen C++/C wire layout.
R_AGE = 0
R_ATR = 2
R_MACD = 7
R_RSI = 8
R_ROC = 9
R_ADX = 10
R_REGIME = 11
R_DI = 12
R_VELOCITY = 52
R_ACCEL = 53
R_VOL_CHANGE = 54
CORE_MASK = sum(1 << i for i in (R_ATR, R_MACD, R_RSI, R_ROC, R_ADX, R_REGIME, R_DI, R_VELOCITY, R_ACCEL, R_VOL_CHANGE))

UNKNOWN = 0
CLEAR = 1
TRANSIENT_STATE = 2
PERSISTENT_STATE = 3
RECOVERING = 4
UNKNOWN_FRAME = 1 << 0
UNKNOWN_ESSENTIAL = 1 << 1
UNKNOWN_STALE = 1 << 2
UNKNOWN_CONTRADICTION = 1 << 3
UNKNOWN_CLOSURE = 1 << 4
UNKNOWN_MISSING_OPEN = 1 << 5
UNKNOWN_CONTINUITY = 1 << 6

FRAME_WEIGHTS = (1, 1, 1, 1, 2, 2)
TOTAL_WEIGHT = 8


def _unit(x):
    return max(0.0, min(1.0, x))


def _frame_state(frame):
    mask = int(frame["mask"])
    if (mask & CORE_MASK) != CORE_MASK:
        return None
    v = frame["v"]
    atr, macd, rsi, roc, adx = v[R_ATR], v[R_MACD], v[R_RSI], v[R_ROC], v[R_ADX]
    regime, di, velocity, accel, vol_change, age = v[R_REGIME], v[R_DI], v[R_VELOCITY], v[R_ACCEL], v[R_VOL_CHANGE], v[R_AGE]
    if not all(isfinite(x) for x in (atr, macd, rsi, roc, adx, regime, di, velocity, accel, vol_change, age)):
        return None
    if atr <= 0 or vol_change <= 0 or not 0 <= age < 1:
        return None
    if not -1 <= rsi <= 1 or not 0 <= adx <= 1 or not -1 <= regime <= 1 or not -1 <= di <= 1:
        return None
    m, r = tanh(4.0 * macd), tanh(20.0 * roc)
    directed = m + r + di + regime + rsi
    magnitude = fabs(m) + fabs(r) + fabs(di) + fabs(regime) + fabs(rsi)
    presence = 1.0 - exp(-magnitude)
    consensus = fabs(directed) / magnitude if magnitude > 1e-12 else 0.0
    agreement = consensus * presence
    coherence = _unit(0.35 * adx + 0.65 * agreement)
    collapse = 1.0 - coherence
    direction = max(-1.0, min(1.0, directed / 5.0))
    shock = tanh((fabs(velocity) + fabs(accel)) / (atr + 1e-12))
    expansion = tanh(log(vol_change)) if vol_change > 1.0 else 0.0
    instability = _unit(0.5 * (shock + expansion))
    return collapse, coherence, direction, instability


class EvidenceTracker:
    """Stateful causal feature extractor matching tb_dse18_tracker_update."""

    def __init__(self):
        self.initialized = False
        self.last_origin = 0
        self.last_closures = 0
        self.last_resets = 0
        self.last_calendar_id = 0
        self.last_dependency_start = 0
        self.samples = []
        self.risk_streak = 0
        self.calm_streak = 0
        self.episode_active = False

    def _clear_ring(self):
        self.samples.clear()
        self.risk_streak = 0
        self.calm_streak = 0

    def _window_mean(self, window):
        values = self.samples[-min(window, len(self.samples)):]
        return sum(values) / len(values) if values else 0.0

    def update(self, packet, asof):
        origin = int(packet["origin"])
        if origin > asof or (self.initialized and origin <= self.last_origin):
            return None
        if self.initialized:
            if packet["calendar_id"] != self.last_calendar_id or packet["closures"] < self.last_closures or packet["resets"] < self.last_resets or packet["dependency_start"] < self.last_dependency_start:
                return None
            if packet["dependency_start"] != self.last_dependency_start and packet["resets"] == self.last_resets:
                return None
            if packet["closures"] != self.last_closures and origin == self.last_origin + 1:
                return None
        out = {"origin": origin, "asof": asof, "v": [0.0] * FEATURE_COUNT, "feature_mask": 0}

        def feature(i, value):
            if 0 <= i < FEATURE_COUNT and isfinite(value):
                out["v"][i] = 0.0 if value == 0 else float(value)
                out["feature_mask"] |= 1 << i

        states = [_frame_state(frame) for frame in packet["frames"]]
        collapse = [0.0] * 6
        direction = [0.0] * 6
        valid_mask = 0
        min_collapse, max_collapse = 1.0, 0.0
        weighted_collapse = weighted_direction = weighted_abs_direction = 0.0
        for f, state in enumerate(states):
            if state is None:
                continue
            collapse[f], coherence, direction[f], instability = state
            valid_mask |= 1 << f
            feature(0 + f, collapse[f])
            feature(6 + f, coherence)
            feature(12 + f, direction[f])
            feature(18 + f, instability)
            w = FRAME_WEIGHTS[f]
            weighted_collapse += w * collapse[f]
            weighted_direction += w * direction[f]
            weighted_abs_direction += w * fabs(direction[f])
            min_collapse, max_collapse = min(min_collapse, collapse[f]), max(max_collapse, collapse[f])
        out["frame_valid_mask"] = valid_mask
        out["frame_missing_mask"] = 0x3F & ~valid_mask
        out["essential_missing"] = (valid_mask & ESSENTIAL_FRAMES) != ESSENTIAL_FRAMES
        age_minutes = asof - origin
        out["stale"] = age_minutes >= 2
        feature(41, _unit(age_minutes / float(HISTORY)))
        feature(43, float(out["essential_missing"]))
        feature(44, float(out["stale"]))

        valid_weight = sum(FRAME_WEIGHTS[f] for f in range(6) if valid_mask & (1 << f))
        feature(40, valid_weight / float(TOTAL_WEIGHT) if valid_weight else 0.0)
        mean = dispersion = 0.0
        contradiction = 1.0
        corroboration = 0.0
        if valid_weight:
            mean = weighted_collapse / valid_weight
            variance = sum(FRAME_WEIGHTS[f] * (collapse[f] - mean) ** 2 for f in range(6) if valid_mask & (1 << f))
            dispersion = sqrt(variance / valid_weight)
            risk_contradiction = _unit(2.0 * dispersion)
            alignment = fabs(weighted_direction) / weighted_abs_direction if weighted_abs_direction > 1e-12 else 0.0
            direction_strength = _unit(weighted_abs_direction / valid_weight * 2.0)
            direction_contradiction = _unit((1.0 - alignment) * direction_strength)
            contradiction = max(risk_contradiction, direction_contradiction)
            corroboration = 0.0 if out["essential_missing"] or valid_mask != 0x3F else _unit(mean * (1.0 - contradiction))
            feature(24, mean)
            feature(25, min_collapse)
            feature(26, max_collapse)
            feature(27, dispersion)
            feature(30, corroboration)
            feature(31, contradiction)
            if valid_mask & 1:
                feature(29, collapse[0])
            if (valid_mask & ((1 << 4) | (1 << 5))) == ((1 << 4) | (1 << 5)):
                feature(28, 0.5 * (collapse[4] + collapse[5]))
        uncertainty = max(1.0 - valid_weight / float(TOTAL_WEIGHT), contradiction) if valid_weight else 1.0
        if out["stale"] or out["essential_missing"]:
            uncertainty = 1.0
        feature(42, _unit(uncertainty))

        out["missing_open_reset"] = self.initialized and (packet["resets"] != self.last_resets or packet["dependency_start"] != self.last_dependency_start)
        continuity = self.initialized and origin != self.last_origin + 1
        out["closure_break"] = self.initialized and packet["closures"] != self.last_closures
        discontinuity = continuity or out["missing_open_reset"] or out["closure_break"]
        out["evidence_ready"] = valid_mask == 0x3F and not out["stale"] and not discontinuity
        unknown = 0
        if out["frame_missing_mask"]:
            unknown |= UNKNOWN_FRAME
        if out["essential_missing"]:
            unknown |= UNKNOWN_ESSENTIAL
        if out["stale"]:
            unknown |= UNKNOWN_STALE
        if valid_weight and contradiction > CONTRADICTION_LIMIT:
            unknown |= UNKNOWN_CONTRADICTION
        if out["closure_break"]:
            unknown |= UNKNOWN_CLOSURE
        if out["missing_open_reset"]:
            unknown |= UNKNOWN_MISSING_OPEN
        if continuity and not out["closure_break"] and not out["missing_open_reset"]:
            unknown |= UNKNOWN_CONTINUITY
        out["unknown_reason"] = unknown
        confirmed_evidence = out["evidence_ready"] and not unknown
        if not confirmed_evidence or discontinuity:
            self._clear_ring()
        else:
            self.samples.append(mean)
            self.samples = self.samples[-HISTORY:]

        risk_hit = confirmed_evidence and mean >= COLLAPSE_THRESHOLD and corroboration >= CORROBORATION_THRESHOLD and contradiction <= CONTRADICTION_LIMIT
        self.risk_streak = min(HISTORY, self.risk_streak + 1) if risk_hit else 0
        if self.risk_streak >= RECOVERY_RUNS:
            self.episode_active = True
        calm_hit = self.episode_active and confirmed_evidence and mean <= CALM_THRESHOLD and corroboration <= CALM_THRESHOLD and contradiction <= CALM_THRESHOLD and uncertainty <= CALM_THRESHOLD
        self.calm_streak = self.calm_streak + 1 if calm_hit else 0
        recovery_confirmed = False
        if self.episode_active and self.calm_streak >= RECOVERY_RUNS:
            self.episode_active = False
            self.calm_streak = 0
            recovery_confirmed = True
        out["transient"] = risk_hit and not self.episode_active
        out["persistent"] = self.episode_active
        out["recovery_confirmed"] = recovery_confirmed
        out["risk_streak"] = self.risk_streak
        out["calm_streak"] = RECOVERY_RUNS if recovery_confirmed else self.calm_streak
        if unknown:
            out["state"] = UNKNOWN
        elif recovery_confirmed:
            out["state"] = CLEAR
        elif self.episode_active:
            out["state"] = RECOVERING if self.calm_streak else PERSISTENT_STATE
        elif out["transient"]:
            out["state"] = TRANSIENT_STATE
        else:
            out["state"] = CLEAR

        feature(37, self.risk_streak / float(HISTORY))
        feature(38, out["calm_streak"] / float(RECOVERY_RUNS))
        progress = 1.0 if recovery_confirmed else (self.calm_streak / float(RECOVERY_RUNS) if self.episode_active else 0.0)
        feature(39, progress)
        feature(45, float(recovery_confirmed))
        feature(46, float(out["closure_break"]))
        feature(47, float(out["missing_open_reset"]))
        if self.samples:
            short_mean, long_mean = self._window_mean(SHORT_WINDOW), self._window_mean(LONG_WINDOW)
            feature(32, short_mean)
            feature(33, long_mean)
            feature(34, min(short_mean, long_mean))
            feature(35, max(0.0, short_mean - long_mean))
            feature(36, max(-1.0, min(1.0, long_mean - short_mean)))
        self.initialized = True
        self.last_origin = origin
        self.last_closures = packet["closures"]
        self.last_resets = packet["resets"]
        self.last_calendar_id = packet["calendar_id"]
        self.last_dependency_start = packet["dependency_start"]
        return out


def panel_evaluate(risk, valid):
    if len(risk) != len(valid) or not risk or len(risk) > 16:
        return None
    chosen = []
    for r, ok in zip(risk, valid):
        if ok not in (0, 1):
            return None
        if ok:
            if not isfinite(r) or not 0 <= r <= 1:
                return None
            chosen.append(float(r))
    if not chosen:
        return None
    mean = sum(chosen) / len(chosen)
    var = sum((x - mean) ** 2 for x in chosen) / len(chosen)
    dispersion = sqrt(var)
    contradiction = _unit(2.0 * dispersion)
    missing = (len(risk) - len(chosen)) / float(len(risk))
    uncertainty = max(missing, contradiction)
    corroboration = _unit(mean * (1.0 - contradiction) * (1.0 - missing))
    return {"available": len(chosen), "n": len(risk), "mean": mean, "maximum": max(chosen), "dispersion": dispersion, "corroboration": corroboration, "contradiction": contradiction, "uncertainty": uncertainty}
