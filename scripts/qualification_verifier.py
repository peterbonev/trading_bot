#!/usr/bin/env python3
"""Independent verification for development-loop checkpoints and release evidence.

This module is intentionally separate from the coding-agent controller. It does
not trust an agent's status string or readiness flag by itself: checkpoints must
bind evidence files and artifact hashes to an exact source revision, and final
operator-review readiness requires a structurally complete M00-M12 gate matrix
whose files, checks, dependencies and thresholds verify independently.

It never promotes main, submits orders, or activates a broker connection.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any, Iterable

CHECKPOINT_SCHEMA = 1
RELEASE_MANIFEST_SCHEMA = "TBRC-MANIFEST-1"
GATE_EVIDENCE_SCHEMA = "TBGATE-EVIDENCE-1"
VERIFICATION_SCHEMA = "TB-VERIFY-1"
SHA256_RE = re.compile(r"[0-9a-f]{64}")
COMMIT_RE = re.compile(r"[0-9a-f]{40}")
STATES = frozenset({"PASS", "COMPONENT PASS", "FAIL", "HOLD", "BLOCKED", "UNVERIFIED", "NOT EXECUTED"})
PASS_STATES = frozenset({"PASS", "COMPONENT PASS"})
GATE_IDS = tuple(f"M{i:02d}" for i in range(13))

# A gate may be worked on early, but final release acceptance requires every
# dependency to pass on the exact frozen candidate.
GATE_DEPENDENCIES = {
    "M00": (),
    "M01": ("M00",),
    "M02": ("M00",),
    "M03": ("M02",),
    "M04": ("M00",),
    "M05": ("M01", "M02", "M04"),
    "M06": ("M03", "M05"),
    "M07": ("M02", "M03", "M06"),
    "M08": ("M03", "M07"),
    "M09": ("M06", "M07", "M08"),
    "M10": ("M06", "M09"),
    "M11": ("M10",),
    "M12": ("M09", "M10", "M11"),
}

ARTIFACT_KINDS = frozenset({
    "model", "normalizer", "corpus", "calibration", "risk_policy",
    "feature_abi", "binary", "configuration", "evidence", "documentation",
})
TRACKED_LINEAGE_KINDS = frozenset({"model", "normalizer", "corpus", "calibration", "risk_policy"})
REQUIRED_RELEASE_KINDS = frozenset({
    "model", "normalizer", "corpus", "calibration", "risk_policy",
    "feature_abi", "binary",
})

# Gate evidence must bind every artifact family that can invalidate that gate.
# Changing a model, corpus, calibration or risk policy therefore invalidates
# every downstream gate that uses it instead of silently reusing old proof.
GATE_INPUT_KINDS = {
    "M00": frozenset(),
    "M01": frozenset({"model", "corpus", "calibration"}),
    "M02": frozenset({"feature_abi", "normalizer"}),
    "M03": frozenset({"model", "feature_abi"}),
    "M04": frozenset({"corpus"}),
    "M05": frozenset({"model", "normalizer", "corpus", "calibration"}),
    "M06": frozenset({"model", "normalizer", "corpus", "calibration", "risk_policy"}),
    "M07": frozenset({"model", "normalizer", "calibration", "risk_policy"}),
    "M08": frozenset({"model", "risk_policy"}),
    "M09": frozenset({"model", "normalizer", "corpus", "calibration", "risk_policy", "binary"}),
    "M10": frozenset({"model", "corpus", "calibration", "risk_policy"}),
    "M11": frozenset({"model", "normalizer", "calibration", "risk_policy"}),
    "M12": frozenset({"model", "normalizer", "corpus", "calibration", "risk_policy", "feature_abi", "binary"}),
}

REQUIRED_GATE_BOOLEANS = {
    "M00": ("baseline_reproduced", "artifact_manifest_verified", "predecessor_preserved"),
    "M01": ("all_ten_experts_verified", "joint_gate_pass", "zero_new_entries_confirmed_danger",
            "zero_new_entries_invalid_evidence", "normal_utility_ge_reference"),
    "M02": ("native_reference_parity_pass", "calendar_gap_tests_pass", "warmup_tests_pass",
            "out_of_order_tests_pass", "strategy_ontology_complete"),
    "M03": ("native_hyperroot_integration", "settlement_idempotent", "recovery_pass",
            "no_mock_counted_as_integration"),
    "M04": ("authentic_provider_corpus_pass", "licensing_verified", "bid_ask_integrity",
            "chronological_purge_embargo", "untouched_holdout"),
    "M05": ("broker_specific_banks", "symmetric_capacity_verified", "multiple_seeds",
            "untouched_test_after_freeze", "predecessor_retained"),
    "M06": ("authentic_market_data", "net_utility_positive", "non_regression",
            "disaster_safety", "execution_safety_zero_new_entries",
            "normal_utility_ge_reference"),
    "M07": ("signed_model_policy", "mandatory_sl_tp", "three_consecutive_loss_stop",
            "kill_switch", "fail_closed_restart", "privilege_separation"),
    "M08": ("reservation_fill_identity", "partial_fill_reject_cancel", "reconciliation",
            "durable_recovery", "idempotent_settlement", "privilege_separation"),
    "M09": ("release_ctest_pass", "asan_ubsan_pass", "stable_only_pass",
            "offline_tests_pass", "target_cpu_pass", "physical_storage_pass"),
    "M10": ("read_only_shadow_pass", "genuine_observations", "drift_and_economics_reviewed"),
    "M11": ("authorized_demo_pass", "account_specific_authorization", "demo_only",
            "broker_reconciliation_pass", "restart_and_freeze_pass"),
    "M12": ("reproduction_verified", "rollback_verified", "monitoring_ready",
            "operator_runbook_ready", "deployment_rehearsed"),
}


class QualificationError(RuntimeError):
    """Raised when an artifact, checkpoint or manifest is structurally invalid."""


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_json_file(path: Path, *, max_bytes: int = 64 * 1024 * 1024) -> Any:
    try:
        stat = path.stat()
    except OSError as exc:
        raise QualificationError(f"missing file: {path}") from exc
    if not path.is_file() or stat.st_size > max_bytes:
        raise QualificationError(f"not a regular bounded file: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise QualificationError(f"invalid JSON: {path}") from exc


def safe_file(repo: Path, raw_path: Any, allowed_roots: Iterable[Path] = ()) -> Path:
    if not isinstance(raw_path, str) or not raw_path.strip() or "\x00" in raw_path:
        raise QualificationError("evidence path must be a non-empty string")
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = repo / candidate
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise QualificationError(f"evidence path does not exist: {raw_path}") from exc
    roots = [repo.resolve(), *(root.resolve() for root in allowed_roots)]
    if not any(resolved == root or root in resolved.parents for root in roots):
        raise QualificationError(f"evidence path escapes allowed roots: {raw_path}")
    if not resolved.is_file():
        raise QualificationError(f"evidence path is not a regular file: {raw_path}")
    return resolved


def safe_relative_path(raw_path: Any, *, field: str) -> str:
    if not isinstance(raw_path, str) or not raw_path.strip() or "\x00" in raw_path:
        raise QualificationError(f"{field} needs a non-empty repository-relative path")
    path = Path(raw_path)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise QualificationError(f"unsafe {field}: {raw_path}")
    if path.parts[0] in (".git", ".agent-loop"):
        raise QualificationError(f"{field} may not point into {path.parts[0]}")
    return path.as_posix()


def is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def require_nonempty_str(value: Any, field: str, *, limit: int = 8192) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise QualificationError(f"{field} must be a non-empty bounded string")
    return value


def require_sha256(value: Any, field: str) -> str:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise QualificationError(f"{field} must be a lowercase SHA-256")
    return value


def require_commit(value: Any, field: str) -> str:
    if not isinstance(value, str) or not COMMIT_RE.fullmatch(value):
        raise QualificationError(f"{field} must be a full lowercase commit SHA")
    return value


def parse_timestamp(value: Any, field: str) -> dt.datetime:
    require_nonempty_str(value, field, limit=128)
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise QualificationError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise QualificationError(f"{field} must include a timezone")
    return parsed.astimezone(dt.timezone.utc)


def check_freshness(value: Any, *, now: dt.datetime, max_age_seconds: int,
                   max_future_seconds: int = 300) -> dt.datetime:
    stamp = parse_timestamp(value, "generated_at")
    current = now.astimezone(dt.timezone.utc)
    if stamp - current > dt.timedelta(seconds=max_future_seconds):
        raise QualificationError("evidence timestamp is in the future")
    if current - stamp > dt.timedelta(seconds=max_age_seconds):
        raise QualificationError("evidence timestamp is stale")
    return stamp


def _validate_blocked_gates(raw: Any) -> list[dict[str, str]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise QualificationError("blocked_gates must be an array")
    result: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise QualificationError(f"blocked_gates[{index}] must be an object")
        gate = item.get("gate")
        if gate not in GATE_IDS or gate in seen:
            raise QualificationError(f"invalid or duplicate blocked gate: {gate!r}")
        seen.add(gate)
        result.append({"gate": gate, "reason": require_nonempty_str(
            item.get("reason"), f"blocked_gates[{index}].reason", limit=2048)})
    return result


def _validate_artifact_hashes(raw: Any, repo: Path, allowed_roots: Iterable[Path],
                              *, source_sha: str) -> tuple[list[dict[str, str]], dict[Path, str]]:
    if not isinstance(raw, list):
        raise QualificationError("artifact_hashes must be an array")
    records: list[dict[str, str]] = []
    by_path: dict[Path, str] = {}
    seen_ids: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise QualificationError(f"artifact_hashes[{index}] must be an object")
        expected = require_sha256(item.get("sha256"), f"artifact_hashes[{index}].sha256")
        path = safe_file(repo, item.get("path"), allowed_roots)
        actual = sha256_file(path)
        if actual != expected:
            raise QualificationError(f"artifact hash mismatch: {item.get('path')}")
        if path in by_path and by_path[path] != expected:
            raise QualificationError(f"conflicting artifact hashes: {item.get('path')}")
        by_path[path] = expected
        entry = {"path": item["path"], "sha256": expected}
        if "id" in item:
            artifact_id = require_nonempty_str(item["id"], f"artifact_hashes[{index}].id", limit=256)
            if artifact_id in seen_ids:
                raise QualificationError(f"duplicate artifact id: {artifact_id}")
            seen_ids.add(artifact_id)
            entry["id"] = artifact_id
        if "kind" in item:
            kind = item["kind"]
            if kind not in ARTIFACT_KINDS:
                raise QualificationError(f"invalid artifact kind: {kind!r}")
            entry["kind"] = kind
        if "source_sha" in item and item["source_sha"] != source_sha:
            raise QualificationError(f"artifact source SHA mismatch: {item.get('path')}")
        records.append(entry)
    return records, by_path


def validate_checkpoint(
    record: Any,
    *,
    repo: Path,
    expected_cycle: int,
    now: dt.datetime | None = None,
    max_age_seconds: int = 6 * 3600,
    allowed_roots: Iterable[Path] = (),
    actual_head: str | None = None,
    remote_dev: str | None = None,
    before_head: str | None = None,
    committed_files: Iterable[str] | None = None,
    new_dirty_files: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Validate one agent checkpoint and bind it to actual source/evidence.

    The returned object is canonical and safe for journal/state publication.
    Any malformed, stale, missing or contradictory declaration raises
    QualificationError and must not replace the prior accepted checkpoint.
    """
    if not isinstance(record, dict):
        raise QualificationError("checkpoint must be a JSON object")
    required = {
        "schema", "cycle", "status", "source_sha", "next_task", "summary",
        "generated_at", "evidence", "artifact_hashes", "test_results",
        "modified_files", "ready_for_operator_review",
    }
    missing = sorted(required - record.keys())
    if missing:
        raise QualificationError("checkpoint missing fields: " + ", ".join(missing))
    if not is_int(record["schema"]) or record["schema"] != CHECKPOINT_SCHEMA:
        raise QualificationError("checkpoint schema must be 1")
    if not is_int(record["cycle"]) or record["cycle"] != expected_cycle or expected_cycle < 1:
        raise QualificationError("checkpoint cycle mismatch")
    status = record["status"]
    if status not in STATES:
        raise QualificationError("checkpoint has invalid qualification status")
    next_task = require_nonempty_str(record["next_task"], "next_task", limit=4096)
    summary = require_nonempty_str(record["summary"], "summary", limit=8192)
    source_sha = require_commit(record["source_sha"], "source_sha")
    if actual_head is not None and source_sha != actual_head:
        raise QualificationError("checkpoint source_sha does not match actual HEAD")
    if remote_dev is not None and source_sha != remote_dev:
        raise QualificationError("checkpoint source is not published at remote dev")
    check_freshness(record["generated_at"], now=now or dt.datetime.now(dt.timezone.utc),
                    max_age_seconds=max_age_seconds)

    commit_sha = record.get("commit_sha")
    if commit_sha is not None:
        commit_sha = require_commit(commit_sha, "commit_sha")
        if commit_sha != source_sha:
            raise QualificationError("commit_sha must identify the checkpoint source_sha")
    if status in PASS_STATES:
        if commit_sha != source_sha:
            raise QualificationError(f"{status} requires commit_sha bound to source_sha")
        if new_dirty_files is not None and set(new_dirty_files):
            raise QualificationError("passing checkpoint has uncommitted worktree changes")

    evidence_raw = record["evidence"]
    if not isinstance(evidence_raw, list) or not all(isinstance(x, str) for x in evidence_raw):
        raise QualificationError("evidence must be an array of repository paths")
    if status not in ("NOT EXECUTED", "UNVERIFIED") and not evidence_raw:
        raise QualificationError(f"{status} requires at least one evidence location")
    artifacts, by_path = _validate_artifact_hashes(
        record["artifact_hashes"], repo, allowed_roots, source_sha=source_sha)
    evidence_paths: list[Path] = []
    for raw_path in evidence_raw:
        path = safe_file(repo, raw_path, allowed_roots)
        if path not in by_path:
            raise QualificationError(f"evidence is missing from artifact_hashes: {raw_path}")
        evidence_paths.append(path)

    test_raw = record["test_results"]
    if not isinstance(test_raw, list):
        raise QualificationError("test_results must be an array")
    tests: list[dict[str, Any]] = []
    for index, item in enumerate(test_raw):
        if not isinstance(item, dict):
            raise QualificationError(f"test_results[{index}] must be an object")
        command = item.get("command")
        if (not isinstance(command, list) or not command or
                not all(isinstance(part, str) and part for part in command)):
            raise QualificationError(f"test_results[{index}].command must be an argument array")
        exit_code = item.get("exit_code")
        if not is_int(exit_code):
            raise QualificationError(f"test_results[{index}].exit_code must be an integer")
        test_source = require_commit(item.get("source_sha"), f"test_results[{index}].source_sha")
        if test_source != source_sha:
            raise QualificationError(f"test_results[{index}] is bound to another source SHA")
        evidence_path = safe_file(repo, item.get("evidence"), allowed_roots)
        if evidence_path not in by_path:
            raise QualificationError(f"test_results[{index}].evidence is not hash-bound")
        tests.append({
            "name": require_nonempty_str(item.get("name", f"test-{index + 1}"),
                                         f"test_results[{index}].name", limit=256),
            "command": list(command),
            "exit_code": exit_code,
            "source_sha": test_source,
            "evidence": item["evidence"],
        })
    if status in PASS_STATES:
        if not tests:
            raise QualificationError(f"{status} requires executed test_results")
        failed = [test["name"] for test in tests if test["exit_code"] != 0]
        if failed:
            raise QualificationError("passing checkpoint contains failed commands: " + ", ".join(failed))
    if status == "FAIL" and not any(test["exit_code"] != 0 for test in tests):
        raise QualificationError("FAIL checkpoint must preserve a nonzero test exit code")

    modified_raw = record["modified_files"]
    if not isinstance(modified_raw, list):
        raise QualificationError("modified_files must be an array")
    modified = [safe_relative_path(path, field="modified_files") for path in modified_raw]
    if len(modified) != len(set(modified)):
        raise QualificationError("modified_files contains duplicates")
    if committed_files is not None and status in PASS_STATES:
        committed = set(committed_files)
        if set(modified) != committed:
            raise QualificationError("modified_files does not match the committed source diff")

    ready_requested = record["ready_for_operator_review"]
    if not isinstance(ready_requested, bool):
        raise QualificationError("ready_for_operator_review must be boolean")
    blocked = _validate_blocked_gates(record.get("blocked_gates"))
    failure_reason = record.get("failure_reason")
    if failure_reason is not None:
        failure_reason = require_nonempty_str(failure_reason, "failure_reason", limit=4096)
    if status in ("FAIL", "HOLD", "BLOCKED"):
        if not blocked and failure_reason is None:
            raise QualificationError(f"{status} checkpoint needs failure_reason or blocked_gates")
    if ready_requested:
        if status != "PASS" or blocked:
            raise QualificationError("readiness request requires PASS with no blocked gates")
        require_nonempty_str(record.get("release_manifest"), "release_manifest", limit=4096)

    normalized = {
        "schema": CHECKPOINT_SCHEMA,
        "cycle": expected_cycle,
        "status": status,
        "source_sha": source_sha,
        "commit_sha": commit_sha,
        "next_task": next_task,
        "summary": summary,
        "generated_at": record["generated_at"],
        "evidence": list(evidence_raw),
        "artifact_hashes": artifacts,
        "test_results": tests,
        "modified_files": modified,
        "blocked_gates": blocked,
        "ready_for_operator_review": ready_requested,
    }
    if failure_reason is not None:
        normalized["failure_reason"] = failure_reason
    if ready_requested:
        normalized["release_manifest"] = record["release_manifest"]
    if before_head is not None:
        normalized["before_head"] = before_head
    return {"checkpoint": normalized, "fingerprint": sha256_bytes(canonical_json(normalized))}


def _gate_requirements(gate: str, requirements: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for key in REQUIRED_GATE_BOOLEANS[gate]:
        if requirements.get(key) is not True:
            errors.append(f"{gate}: requirement {key} is not true")
    if gate == "M01":
        coverage = requirements.get("normal_coverage_min")
        if not isinstance(coverage, (int, float)) or isinstance(coverage, bool) or coverage < 0.95:
            errors.append("M01: normal_coverage_min must be >= 0.95")
        admissions = requirements.get("collapse_admissions")
        limit = requirements.get("collapse_admission_limit")
        if not is_int(admissions) or not is_int(limit) or admissions > limit:
            errors.append("M01: collapse admissions exceed the locked predecessor limit")
    if gate == "M06":
        for key, minimum in (
            ("normal_coverage_min", 0.95),
            ("xauusd_directional_accuracy_min", 0.85),
        ):
            value = requirements.get(key)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or value < minimum:
                errors.append(f"M06: {key} must be >= {minimum}")
        environments = requirements.get("evaluation_environments")
        if not isinstance(environments, list) or not environments or not all(
                isinstance(item, str) and item for item in environments):
            errors.append("M06: evaluation_environments must be a non-empty string array")
    if gate == "M09":
        if requirements.get("physical_hardware_or_storage_virtualized") is not False:
            errors.append("M09: virtualized hardware cannot satisfy physical qualification")
    if gate == "M10" and requirements.get("order_authority") is not False:
        errors.append("M10: shadow qualification must have no order authority")
    if gate == "M11":
        if requirements.get("authorization_scope") != "ACCOUNT_SPECIFIC_DEMO":
            errors.append("M11: account-specific demo authorization is required")
        if requirements.get("production_credentials_used") is not False:
            errors.append("M11: production credentials must not be used")
    if gate == "M12":
        if requirements.get("production_activation") is not False:
            errors.append("M12: release candidate must keep production activation disabled")
        if requirements.get("main_promotion") is not False:
            errors.append("M12: release candidate cannot approve main promotion")
    return errors


def _validate_gate_evidence(
    gate_record: dict[str, Any],
    *,
    repo: Path,
    allowed_roots: Iterable[Path],
    manifest_source: str,
    manifest_author: str,
    artifacts_by_id: dict[str, dict[str, str]],
    now: dt.datetime,
    max_age_seconds: int,
) -> tuple[dict[str, Any], list[str]]:
    gate = gate_record["id"]
    errors: list[str] = []
    if gate_record.get("status") != "PASS":
        errors.append(f"{gate}: status is {gate_record.get('status')!r}, not PASS")
    verifier_id = require_nonempty_str(gate_record.get("verifier_id"), f"{gate}.verifier_id", limit=256)
    gate_author = require_nonempty_str(gate_record.get("author_id"), f"{gate}.author_id", limit=256)
    if verifier_id.casefold() in (manifest_author.casefold(), gate_author.casefold()):
        errors.append(f"{gate}: verifier must be independent of the manifest/gate author")
    evidence_path = safe_file(repo, gate_record.get("evidence_path"), allowed_roots)
    expected_hash = require_sha256(gate_record.get("evidence_sha256"), f"{gate}.evidence_sha256")
    if sha256_file(evidence_path) != expected_hash:
        errors.append(f"{gate}: evidence file hash mismatch")
    evidence = load_json_file(evidence_path)
    if not isinstance(evidence, dict) or evidence.get("schema") != GATE_EVIDENCE_SCHEMA:
        raise QualificationError(f"{gate}: invalid gate evidence schema")
    if evidence.get("gate") != gate or evidence.get("status") != "PASS":
        errors.append(f"{gate}: evidence identity/status does not authorize PASS")
    if evidence.get("source_sha") != manifest_source:
        errors.append(f"{gate}: evidence source SHA differs from candidate")
    check_freshness(evidence.get("generated_at"), now=now, max_age_seconds=max_age_seconds)
    if evidence.get("verifier_id") != verifier_id:
        errors.append(f"{gate}: evidence verifier identity mismatch")

    input_raw = evidence.get("inputs")
    if not isinstance(input_raw, list):
        raise QualificationError(f"{gate}: inputs must be an array")
    bound_ids: set[str] = set()
    for index, item in enumerate(input_raw):
        if not isinstance(item, dict):
            raise QualificationError(f"{gate}: inputs[{index}] must be an object")
        artifact_id = require_nonempty_str(item.get("id"), f"{gate}.inputs[{index}].id", limit=256)
        if artifact_id in bound_ids:
            raise QualificationError(f"{gate}: duplicate input {artifact_id}")
        bound_ids.add(artifact_id)
        artifact = artifacts_by_id.get(artifact_id)
        if artifact is None:
            errors.append(f"{gate}: input {artifact_id} is absent from the release manifest")
            continue
        if item.get("kind") != artifact["kind"]:
            errors.append(f"{gate}: input {artifact_id} kind mismatch")
        if item.get("sha256") != artifact["sha256"]:
            errors.append(f"{gate}: input {artifact_id} hash is stale or mismatched")
    required_kinds = GATE_INPUT_KINDS[gate]
    expected_ids = {artifact_id for artifact_id, artifact in artifacts_by_id.items()
                    if artifact["kind"] in required_kinds}
    missing_inputs = sorted(expected_ids - bound_ids)
    if missing_inputs:
        errors.append(f"{gate}: missing artifact bindings: {', '.join(missing_inputs)}")

    checks = evidence.get("checks")
    if not isinstance(checks, list) or not checks:
        raise QualificationError(f"{gate}: evidence checks must be a non-empty array")
    for index, check in enumerate(checks):
        if not isinstance(check, dict):
            raise QualificationError(f"{gate}: checks[{index}] must be an object")
        require_nonempty_str(check.get("name"), f"{gate}.checks[{index}].name", limit=256)
        command = check.get("command")
        if (not isinstance(command, list) or not command or
                not all(isinstance(part, str) and part for part in command)):
            errors.append(f"{gate}: checks[{index}] command is not an argument array")
        if check.get("exit_code") != 0:
            errors.append(f"{gate}: checks[{index}] did not exit zero")
        if check.get("source_sha") != manifest_source:
            errors.append(f"{gate}: checks[{index}] source SHA mismatch")
        log_path = safe_file(repo, check.get("log_path"), allowed_roots)
        log_hash = require_sha256(check.get("log_sha256"), f"{gate}.checks[{index}].log_sha256")
        if sha256_file(log_path) != log_hash:
            errors.append(f"{gate}: checks[{index}] log hash mismatch")

    requirements = evidence.get("requirements")
    if not isinstance(requirements, dict):
        raise QualificationError(f"{gate}: requirements must be an object")
    errors.extend(_gate_requirements(gate, requirements))
    return {
        "id": gate,
        "status": gate_record.get("status"),
        "evidence_path": gate_record["evidence_path"],
        "evidence_sha256": expected_hash,
        "input_count": len(bound_ids),
    }, errors


def verify_release_candidate(
    manifest_path: Path,
    *,
    repo: Path,
    source_sha: str,
    remote_dev: str,
    remote_main: str,
    allowed_roots: Iterable[Path] = (),
    now: dt.datetime | None = None,
    max_age_seconds: int = 30 * 24 * 3600,
) -> dict[str, Any]:
    """Independently validate a release-candidate manifest and M00-M12 matrix."""
    repo = repo.resolve()
    roots = tuple(Path(root).resolve() for root in allowed_roots)
    manifest_file = safe_file(repo, str(manifest_path), roots)
    manifest_hash = sha256_file(manifest_file)
    manifest = load_json_file(manifest_file)
    errors: list[str] = []
    if not isinstance(manifest, dict):
        raise QualificationError("release manifest must be an object")
    if manifest.get("schema") != RELEASE_MANIFEST_SCHEMA:
        raise QualificationError("invalid release manifest schema")
    require_nonempty_str(manifest.get("release_id"), "release_id", limit=256)
    author = require_nonempty_str(manifest.get("author_id"), "author_id", limit=256)
    manifest_source = require_commit(manifest.get("source_sha"), "manifest.source_sha")
    if manifest_source != source_sha:
        errors.append("release manifest source SHA differs from checkout HEAD")
    if source_sha != remote_dev:
        errors.append("candidate source SHA is not the verified remote dev commit")
    check_freshness(manifest.get("generated_at"), now=now or dt.datetime.now(dt.timezone.utc),
                    max_age_seconds=max_age_seconds)

    approval = manifest.get("approval")
    if not isinstance(approval, dict):
        raise QualificationError("release manifest approval must be an object")
    for key in ("production_activation", "main_promotion", "broker_order_authority"):
        if approval.get(key) is not False:
            errors.append(f"approval.{key} must be false; engineering verification cannot authorize it")
    if approval.get("operator_review_required") is not True:
        errors.append("approval.operator_review_required must be true")

    artifact_raw = manifest.get("artifacts")
    if not isinstance(artifact_raw, list) or not artifact_raw:
        raise QualificationError("release manifest artifacts must be a non-empty array")
    artifacts_by_id: dict[str, dict[str, str]] = {}
    artifact_paths: set[Path] = set()
    for index, item in enumerate(artifact_raw):
        if not isinstance(item, dict):
            raise QualificationError(f"artifacts[{index}] must be an object")
        artifact_id = require_nonempty_str(item.get("id"), f"artifacts[{index}].id", limit=256)
        if artifact_id in artifacts_by_id:
            raise QualificationError(f"duplicate release artifact id: {artifact_id}")
        kind = item.get("kind")
        if kind not in ARTIFACT_KINDS:
            raise QualificationError(f"artifacts[{index}] has invalid kind")
        path = safe_file(repo, item.get("path"), roots)
        if path in artifact_paths:
            raise QualificationError(f"duplicate released artifact path: {item.get('path')}")
        artifact_paths.add(path)
        expected = require_sha256(item.get("sha256"), f"artifacts[{index}].sha256")
        if sha256_file(path) != expected:
            errors.append(f"artifact hash changed or mismatched: {artifact_id}")
        artifacts_by_id[artifact_id] = {"id": artifact_id, "kind": kind, "path": item["path"], "sha256": expected}
    present_kinds = {item["kind"] for item in artifacts_by_id.values()}
    missing_kinds = sorted(REQUIRED_RELEASE_KINDS - present_kinds)
    if missing_kinds:
        errors.append("release manifest missing required artifact kinds: " + ", ".join(missing_kinds))

    gates_raw = manifest.get("gates")
    if not isinstance(gates_raw, list):
        raise QualificationError("release manifest gates must be an array")
    gates_by_id: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(gates_raw):
        if not isinstance(item, dict):
            raise QualificationError(f"gates[{index}] must be an object")
        gate = item.get("id")
        if gate not in GATE_IDS or gate in gates_by_id:
            raise QualificationError(f"invalid or duplicate gate id: {gate!r}")
        gates_by_id[gate] = item
    missing_gates = [gate for gate in GATE_IDS if gate not in gates_by_id]
    if missing_gates:
        errors.append("missing mandatory gates: " + ", ".join(missing_gates))

    gate_summaries: list[dict[str, Any]] = []
    for gate in GATE_IDS:
        record = gates_by_id.get(gate)
        if record is None:
            continue
        summary, gate_errors = _validate_gate_evidence(
            record, repo=repo, allowed_roots=roots, manifest_source=manifest_source,
            manifest_author=author, artifacts_by_id=artifacts_by_id,
            now=now or dt.datetime.now(dt.timezone.utc), max_age_seconds=max_age_seconds)
        gate_summaries.append(summary)
        errors.extend(gate_errors)
        for dependency in GATE_DEPENDENCIES[gate]:
            dep_record = gates_by_id.get(dependency)
            if dep_record is None or dep_record.get("status") != "PASS":
                errors.append(f"{gate}: dependency {dependency} has not passed")

    ready = not errors and set(gates_by_id) == set(GATE_IDS)
    return {
        "schema": VERIFICATION_SCHEMA,
        "ready_for_operator_review": ready,
        "status": "READY_FOR_OPERATOR_REVIEW" if ready else "HOLD",
        "production_hold": True,
        "production_activation": False,
        "main_promotion": False,
        "broker_order_authority": False,
        "source_sha": source_sha,
        "remote_dev": remote_dev,
        "remote_main": remote_main,
        "manifest_path": str(manifest_file),
        "manifest_sha256": manifest_hash,
        "verified_at_utc": (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc).isoformat(),
        "artifacts": list(artifacts_by_id.values()),
        "gates": gate_summaries,
        "errors": sorted(set(errors)),
    }


def invalidated_gates_for_change(kind: str) -> list[str]:
    if kind not in TRACKED_LINEAGE_KINDS:
        return []
    return [gate for gate in GATE_IDS if kind in GATE_INPUT_KINDS[gate]]


def update_artifact_lineage(previous: dict[str, Any] | None, artifacts: list[dict[str, Any]],
                            *, cycle: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Track artifact hashes and report downstream gates invalidated by changes."""
    prior = dict(previous or {})
    current = dict(prior)
    invalidations: list[dict[str, Any]] = []
    for item in artifacts:
        artifact_id = item.get("id") or item["path"]
        previous_record = prior.get(artifact_id)
        kind = item.get("kind") or (previous_record or {}).get("kind", "evidence")
        current[artifact_id] = {
            "path": item["path"],
            "sha256": item["sha256"],
            "kind": kind,
            "cycle": cycle,
        }
        if previous_record and previous_record.get("sha256") != item["sha256"]:
            affected = invalidated_gates_for_change(kind)
            if affected:
                invalidations.append({
                    "artifact_id": artifact_id,
                    "kind": kind,
                    "old_sha256": previous_record.get("sha256"),
                    "new_sha256": item["sha256"],
                    "cycle": cycle,
                    "invalidated_gates": affected,
                })
    return current, invalidations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--remote-dev", required=True)
    parser.add_argument("--remote-main", required=True)
    parser.add_argument("--artifact-root", action="append", type=Path, default=[])
    args = parser.parse_args(argv)
    try:
        result = verify_release_candidate(
            args.manifest, repo=args.repo, source_sha=args.source_sha,
            remote_dev=args.remote_dev, remote_main=args.remote_main,
            allowed_roots=args.artifact_root)
    except (OSError, QualificationError, ValueError) as exc:
        print(f"QUALIFICATION_VERIFY ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ready_for_operator_review"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
