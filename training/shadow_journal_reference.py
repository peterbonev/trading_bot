"""Independent read-only Python reference for TBSHJ001 shadow journals.

This module is offline verification tooling only. It never contacts a broker,
reads credentials, submits orders or grants execution authority.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
import struct

MAGIC = b"TBSHJ001"
VERSION = 1
RECORD_BYTES = 544
HEADER_BYTES = 16
UINT64_MAX = (1 << 64) - 1

FLAG_SHADOW_ONLY = 1
FLAG_HYPOTHETICAL_OUTCOME = 2
FLAG_MODEL_QUALIFIED = 4
FLAG_AUTHENTIC_DATA = 8

KIND_DECISION = 1
KIND_OUTCOME = 2
OUTCOME_HYPOTHETICAL = 1
DECISION_REJECTED = 0
DECISION_ALLOWED = 1
DECISION_FROZEN = 2

_U32 = struct.Struct("<I")
_U64 = struct.Struct("<Q")
_F64 = struct.Struct("<d")


def _need(condition, message):
    if not condition:
        raise ValueError(message)


def _u32(buf, offset):
    return _U32.unpack_from(buf, offset)[0]


def _u64(buf, offset):
    return _U64.unpack_from(buf, offset)[0]


def _f64(buf, offset):
    return _F64.unpack_from(buf, offset)[0]


def _nonzero(h):
    return any(h)


def _decode(raw):
    _need(len(raw) == RECORD_BYTES, "record length")
    _need(_u32(raw, 0) == RECORD_BYTES and _u32(raw, 4) == VERSION,
          "record header")
    record = {
        "record_size": _u32(raw, 0),
        "version": _u32(raw, 4),
        "kind": _u32(raw, 8),
        "flags": _u32(raw, 12),
        "sequence": _u64(raw, 16),
        "origin": _u64(raw, 24),
        "quote_ms": _u64(raw, 32),
        "decision_sequence": _u64(raw, 40),
        "provider_id": _u32(raw, 48),
        "feed_id": _u32(raw, 52),
        "instrument_id": _u32(raw, 56),
        "market_type_id": _u32(raw, 60),
        "quote_sequence": _u64(raw, 64),
        "decision": _u32(raw, 72),
        "allowed": _u32(raw, 76),
        "frozen": _u32(raw, 80),
        "order_submitted": _u32(raw, 84),
        "feature_abi": _u32(raw, 88),
        "reason_code": _u32(raw, 92),
        "hypothetical_outcome_recorded": _u32(raw, 96),
        "fingerprint_valid": _u32(raw, 100),
        "generation": _u64(raw, 104),
        "deadline_ms": _u64(raw, 112),
        "outcome_ms": _u64(raw, 120),
        "bid": _f64(raw, 128),
        "ask": _f64(raw, 136),
        "spread_bps": _f64(raw, 144),
        "fee_bps": _f64(raw, 152),
        "slip_bps": _f64(raw, 160),
        "decision_latency_us": _f64(raw, 168),
        "proposed_qty": _f64(raw, 176),
        "entry": _f64(raw, 184),
        "sl": _f64(raw, 192),
        "tp": _f64(raw, 200),
        "outcome_price": _f64(raw, 208),
        "outcome_net_bps": _f64(raw, 216),
        "key_instrument": _u32(raw, 224),
        "key_regime": _u32(raw, 228),
        "key_side": _u32(raw, 232),
        "key_horizon": _u32(raw, 236),
        "key_action": _u32(raw, 240),
        "outcome_kind": _u32(raw, 244),
        "reserved32a": _u32(raw, 248),
        "reserved32b": _u32(raw, 252),
        "data_manifest_sha256": raw[256:288],
        "model_sha256": raw[288:320],
        "policy_sha256": raw[320:352],
        "config_sha256": raw[352:384],
        "session_scope_sha256": raw[384:416],
        "fingerprint": raw[416:448],
        "decision_record_hash": raw[448:480],
        "prev_hash": raw[480:512],
        "record_hash": raw[512:544],
        "raw": raw,
    }
    return record


def _key_ok(r):
    return (r["key_instrument"] < 4 and r["key_regime"] < 3 and
            r["key_side"] < 2 and r["key_horizon"] in (5, 15, 30, 60) and
            1 <= r["key_action"] < 64)


def _provenance_ok(r):
    return all(_nonzero(r[name]) for name in (
        "data_manifest_sha256", "model_sha256", "policy_sha256",
        "config_sha256", "session_scope_sha256"))


def _validate_decision(r):
    _need(r["kind"] == KIND_DECISION, "decision kind")
    _need((r["flags"] & FLAG_SHADOW_ONLY) and
          not (r["flags"] & FLAG_HYPOTHETICAL_OUTCOME) and
          not (r["flags"] & ~(FLAG_SHADOW_ONLY | FLAG_MODEL_QUALIFIED |
                              FLAG_AUTHENTIC_DATA)), "decision flags")
    _need(r["order_submitted"] == 0 and
          r["hypothetical_outcome_recorded"] == 0 and
          r["feature_abi"] == 1 and r["decision_sequence"] == 0 and
          r["outcome_ms"] == 0 and r["outcome_price"] == 0 and
          r["outcome_net_bps"] == 0 and r["outcome_kind"] == 0 and
          not _nonzero(r["decision_record_hash"]) and
          r["reserved32a"] == 0 and r["reserved32b"] == 0,
          "decision identity fields")
    _need(r["decision"] <= DECISION_FROZEN and
          r["reason_code"] == r["decision"] and
          r["allowed"] == (1 if r["decision"] == DECISION_ALLOWED else 0) and
          r["frozen"] == (1 if r["decision"] == DECISION_FROZEN else 0),
          "decision status")
    _need(r["sequence"] > 0 and r["origin"] > 0 and r["generation"] > 0 and
          r["quote_ms"] > 0 and r["quote_sequence"] > 0 and
          r["quote_ms"] // 60000 <= r["origin"] and _key_ok(r) and
          _provenance_ok(r), "decision causal fields")
    for name in ("bid", "ask", "spread_bps", "fee_bps", "slip_bps",
                 "decision_latency_us"):
        _need(math.isfinite(r[name]) and r[name] >= 0, f"decision {name}")
    _need(r["fingerprint_valid"] in (0, 1), "fingerprint_valid")
    if r["fingerprint_valid"]:
        _need(_nonzero(r["fingerprint"]), "valid fingerprint")
    else:
        _need(not _nonzero(r["fingerprint"]), "invalid fingerprint bytes")
    if r["decision"] == DECISION_ALLOWED:
        _need(r["fingerprint_valid"] == 1, "allowed fingerprint")
        for name in ("proposed_qty", "entry", "sl", "tp"):
            _need(math.isfinite(r[name]) and r[name] > 0, f"allowed {name}")
        if r["key_side"] == 0:
            _need(r["sl"] < r["entry"] < r["tp"], "long protection geometry")
        else:
            _need(r["tp"] < r["entry"] < r["sl"], "short protection geometry")
        _need(r["bid"] > 0 and r["ask"] > 0 and r["ask"] >= r["bid"],
              "allowed quote")
        _need(r["origin"] <= UINT64_MAX // 60000 - 60, "origin overflow")
        _need(r["deadline_ms"] ==
              (r["origin"] + r["key_horizon"]) * 60000, "allowed deadline")
    else:
        _need(all(r[name] == 0 for name in (
            "proposed_qty", "entry", "sl", "tp", "deadline_ms")),
            "non-allowed proposal fields")


def _validate_outcome(r):
    _need(r["kind"] == KIND_OUTCOME and
          r["flags"] == (FLAG_SHADOW_ONLY | FLAG_HYPOTHETICAL_OUTCOME) and
          r["order_submitted"] == 0 and
          r["hypothetical_outcome_recorded"] == 1 and
          r["outcome_kind"] == OUTCOME_HYPOTHETICAL and
          r["decision"] == 0 and r["allowed"] == 0 and r["frozen"] == 0 and
          r["feature_abi"] == 0 and r["reason_code"] == 0 and
          r["fingerprint_valid"] == 0 and r["deadline_ms"] == 0 and
          r["bid"] == 0 and r["ask"] == 0 and r["spread_bps"] == 0 and
          r["fee_bps"] == 0 and r["slip_bps"] == 0 and
          r["decision_latency_us"] == 0 and r["proposed_qty"] == 0 and
          r["entry"] == 0 and r["sl"] == 0 and r["tp"] == 0 and
          not _nonzero(r["fingerprint"]) and
          r["reserved32a"] == 0 and r["reserved32b"] == 0 and
          _provenance_ok(r), "outcome shape")
    _need(r["sequence"] > 0 and r["decision_sequence"] > 0 and
          r["outcome_ms"] > 0 and r["quote_ms"] == r["outcome_ms"] and
          r["origin"] == r["outcome_ms"] // 60000 and
          r["quote_sequence"] > 0, "outcome causal fields")
    _need(math.isfinite(r["outcome_price"]) and r["outcome_price"] > 0 and
          math.isfinite(r["outcome_net_bps"]), "outcome values")


def _same_decision_identity(d, r):
    return (d["provider_id"] == r["provider_id"] and
            d["feed_id"] == r["feed_id"] and
            d["instrument_id"] == r["instrument_id"] and
            d["market_type_id"] == r["market_type_id"] and
            d["origin"] == r["origin"] and
            d["generation"] == r["generation"] and
            d["key_instrument"] == r["key_instrument"] and
            d["key_regime"] == r["key_regime"] and
            d["key_side"] == r["key_side"] and
            d["key_horizon"] == r["key_horizon"] and
            d["key_action"] == r["key_action"] and
            d["config_sha256"] == r["config_sha256"] and
            d["session_scope_sha256"] == r["session_scope_sha256"])


def verify(path):
    """Return a verified summary or raise ValueError on any invalid state."""
    path = Path(path)
    _need(path.is_file() and not path.is_symlink(), "journal path")
    raw = path.read_bytes()
    _need(len(raw) >= HEADER_BYTES, "journal header")
    _need(raw[:8] == MAGIC and _u32(raw, 8) == VERSION and
          _u32(raw, 12) == RECORD_BYTES, "journal header fields")
    _need((len(raw) - HEADER_BYTES) % RECORD_BYTES == 0, "journal record size")
    head = b"\x00" * 32
    decisions = []
    outcomes = []
    by_sequence = {}
    by_outcome = set()
    allowed = rejected = frozen = 0
    model_qualified = False
    authentic = False
    count = (len(raw) - HEADER_BYTES) // RECORD_BYTES
    for index in range(count):
        offset = HEADER_BYTES + index * RECORD_BYTES
        block = raw[offset:offset + RECORD_BYTES]
        digest = hashlib.sha256(block[:512]).digest()
        _need(digest == block[512:544], "journal record hash")
        r = _decode(block)
        _need(r["sequence"] == index + 1, "journal sequence")
        _need(r["prev_hash"] == head, "journal predecessor")
        if r["kind"] == KIND_DECISION:
            _validate_decision(r)
            if decisions and r["origin"] < decisions[-1]["origin"]:
                raise ValueError("decision origin order")
            if any(_same_decision_identity(old, r) for old in decisions
                   if old["origin"] == r["origin"]):
                raise ValueError("duplicate decision identity")
            decisions.append(r)
            by_sequence[r["sequence"]] = r
            if r["decision"] == DECISION_ALLOWED:
                allowed += 1
            elif r["decision"] == DECISION_FROZEN:
                frozen += 1
            else:
                rejected += 1
            model_qualified |= bool(r["flags"] & FLAG_MODEL_QUALIFIED)
            authentic |= bool(r["flags"] & FLAG_AUTHENTIC_DATA)
        elif r["kind"] == KIND_OUTCOME:
            _validate_outcome(r)
            d = by_sequence.get(r["decision_sequence"])
            _need(d is not None, "outcome decision link")
            _need(r["sequence"] > d["sequence"], "outcome sequence")
            _need(r["outcome_ms"] > d["quote_ms"], "outcome causation")
            _need(r["origin"] >= d["origin"], "outcome origin")
            if d["allowed"]:
                _need(r["outcome_ms"] >= d["deadline_ms"], "outcome deadline")
            _need(r["quote_sequence"] > d["quote_sequence"], "outcome quote order")
            _need(d["sequence"] not in by_outcome, "duplicate outcome")
            _need(r["generation"] == d["generation"] and
                  r["provider_id"] == d["provider_id"] and
                  r["feed_id"] == d["feed_id"] and
                  r["instrument_id"] == d["instrument_id"] and
                  r["market_type_id"] == d["market_type_id"] and
                  r["key_instrument"] == d["key_instrument"] and
                  r["key_regime"] == d["key_regime"] and
                  r["key_side"] == d["key_side"] and
                  r["key_horizon"] == d["key_horizon"] and
                  r["key_action"] == d["key_action"] and
                  r["data_manifest_sha256"] == d["data_manifest_sha256"] and
                  r["model_sha256"] == d["model_sha256"] and
                  r["policy_sha256"] == d["policy_sha256"] and
                  r["config_sha256"] == d["config_sha256"] and
                  r["session_scope_sha256"] == d["session_scope_sha256"] and
                  r["decision_record_hash"] == d["record_hash"],
                  "outcome decision binding")
            by_outcome.add(d["sequence"])
            outcomes.append(r)
        else:
            raise ValueError("journal record kind")
        head = r["record_hash"]
    return {
        "schema": "TBM10SHADOWJOURNALREF01",
        "status": "VALID",
        "records": count,
        "decisions": len(decisions),
        "allowed": allowed,
        "rejected": rejected,
        "frozen": frozen,
        "outcomes": len(outcomes),
        "last_sequence": count,
        "head_hash": head.hex(),
        "model_qualified_any": model_qualified,
        "authentic_market_data_any": authentic,
        "order_submitted_any": False,
    }
