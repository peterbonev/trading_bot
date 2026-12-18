"""Deterministic release evidence fixtures for controller/verifier tests only."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, value) -> str:
    payload = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    path.write_bytes(payload)
    return _sha(payload)


def build_release_fixture(repo: Path, source_sha: str, *, now: dt.datetime | None = None,
                          verifier_module=None):
    """Create a structurally complete synthetic M00-M12 matrix under .agent-loop."""
    if verifier_module is None:
        import importlib.util
        script = repo / "scripts" / "qualification_verifier.py"
        if not script.exists():
            script = Path(__file__).resolve().parents[1] / "scripts" / "qualification_verifier.py"
        spec = importlib.util.spec_from_file_location("qf_verifier", script)
        verifier_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(verifier_module)
    qv = verifier_module
    stamp = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc).isoformat()
    root = repo / ".agent-loop" / "release-fixture"
    root.mkdir(parents=True, exist_ok=True)

    artifact_specs = [
        ("model-xauusd", "model", "xauusd.model", b"fixture model weights\n"),
        ("normalizer-xauusd", "normalizer", "xauusd.normalizer", b"fixture normalizer\n"),
        ("corpus-eurusd-xauusd", "corpus", "market.corpus", b"fixture corpus manifest\n"),
        ("calibration-xauusd", "calibration", "xauusd.calibration", b"fixture calibration\n"),
        ("risk-policy-v1", "risk_policy", "risk.policy", b"fixture risk policy\n"),
        ("feature-abi-v1", "feature_abi", "feature.abi", b"fixture feature abi\n"),
        ("native-binary", "binary", "trading_bot", b"fixture executable identity\n"),
    ]
    artifacts = []
    artifact_by_id = {}
    for artifact_id, kind, filename, payload in artifact_specs:
        path = root / "artifacts" / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        rel = path.relative_to(repo).as_posix()
        record = {"id": artifact_id, "kind": kind, "path": rel, "sha256": _sha(payload)}
        artifacts.append(record)
        artifact_by_id[artifact_id] = record

    gates = []
    for gate in qv.GATE_IDS:
        input_records = [
            {"id": artifact["id"], "kind": artifact["kind"], "sha256": artifact["sha256"]}
            for artifact in artifacts
            if artifact["kind"] in qv.GATE_INPUT_KINDS[gate]
        ]
        log_path = root / "logs" / f"{gate}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(f"synthetic fixture qualification log for {gate}\n", encoding="utf-8")
        requirements = {key: True for key in qv.REQUIRED_GATE_BOOLEANS[gate]}
        if gate == "M01":
            requirements.update(normal_coverage_min=0.97, collapse_admissions=10,
                                collapse_admission_limit=10)
        if gate == "M06":
            requirements.update(normal_coverage_min=0.97,
                                xauusd_directional_accuracy_min=0.88,
                                evaluation_environments=["EUR/USD", "XAU/USD"])
        if gate == "M09":
            requirements["physical_hardware_or_storage_virtualized"] = False
        if gate == "M10":
            requirements["order_authority"] = False
        if gate == "M11":
            requirements.update(authorization_scope="ACCOUNT_SPECIFIC_DEMO",
                                production_credentials_used=False)
        if gate == "M12":
            requirements.update(production_activation=False, main_promotion=False)
        evidence = {
            "schema": qv.GATE_EVIDENCE_SCHEMA,
            "gate": gate,
            "status": "PASS",
            "source_sha": source_sha,
            "generated_at": stamp,
            "verifier_id": "independent-verifier",
            "inputs": input_records,
            "checks": [{
                "name": "fixture-contract-check",
                "command": ["python3", "-m", "unittest"],
                "exit_code": 0,
                "source_sha": source_sha,
                "log_path": log_path.relative_to(repo).as_posix(),
                "log_sha256": _sha(log_path.read_bytes()),
            }],
            "requirements": requirements,
        }
        evidence_path = root / "gates" / f"{gate}.json"
        evidence_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_hash = _write_json(evidence_path, evidence)
        gates.append({
            "id": gate,
            "status": "PASS",
            "author_id": "coding-agent",
            "verifier_id": "independent-verifier",
            "evidence_path": evidence_path.relative_to(repo).as_posix(),
            "evidence_sha256": evidence_hash,
        })

    manifest = {
        "schema": qv.RELEASE_MANIFEST_SCHEMA,
        "release_id": "fixture-rc-1",
        "author_id": "coding-agent",
        "source_sha": source_sha,
        "generated_at": stamp,
        "artifacts": artifacts,
        "gates": gates,
        "approval": {
            "production_activation": False,
            "main_promotion": False,
            "broker_order_authority": False,
            "operator_review_required": True,
        },
    }
    manifest_path = repo / ".agent-loop" / "release-candidate.json"
    _write_json(manifest_path, manifest)
    return manifest_path, manifest
