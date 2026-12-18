"""Adversarial unit tests for the independent qualification verifier."""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

from tests.qualification_fixture import build_release_fixture

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "qualification_verifier.py"
spec = importlib.util.spec_from_file_location("qualification_verifier", SCRIPT)
qv = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = qv
spec.loader.exec_module(qv)


def write_json(path: Path, value) -> str:
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


class QualificationVerifierTest(unittest.TestCase):
    def setUp(self):
        self.ctx = tempfile.TemporaryDirectory()
        self.repo = Path(self.ctx.name)
        (self.repo / ".agent-loop").mkdir()
        self.source = "a" * 40
        self.now = dt.datetime(2026, 12, 18, 12, 0, tzinfo=dt.timezone.utc)
        self.manifest_path, self.manifest = build_release_fixture(
            self.repo, self.source, now=self.now, verifier_module=qv)

    def tearDown(self):
        self.ctx.cleanup()

    def verify(self, *, manifest_path=None, source=None):
        return qv.verify_release_candidate(
            manifest_path or self.manifest_path, repo=self.repo,
            source_sha=source or self.source, remote_dev=source or self.source,
            remote_main="b" * 40, now=self.now,
        )

    def test_complete_matrix_is_ready_without_production_authority(self):
        result = self.verify()
        self.assertTrue(result["ready_for_operator_review"], result["errors"])
        self.assertEqual(result["status"], "READY_FOR_OPERATOR_REVIEW")
        self.assertTrue(result["production_hold"])
        self.assertFalse(result["production_activation"])
        self.assertFalse(result["main_promotion"])
        self.assertFalse(result["broker_order_authority"])
        self.assertEqual(len(result["gates"]), 13)

    def test_missing_gate_is_refused(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["gates"] = [gate for gate in manifest["gates"] if gate["id"] != "M11"]
        write_json(self.manifest_path, manifest)
        result = self.verify()
        self.assertFalse(result["ready_for_operator_review"])
        self.assertTrue(any("missing mandatory gates: M11" in error for error in result["errors"]))

    def test_changed_model_invalidates_all_downstream_gate_evidence(self):
        manifest = copy.deepcopy(self.manifest)
        model = next(item for item in manifest["artifacts"] if item["kind"] == "model")
        changed_path = self.repo / model["path"]
        changed_path.write_bytes(b"changed model bytes\n")
        model["sha256"] = hashlib.sha256(changed_path.read_bytes()).hexdigest()
        write_json(self.manifest_path, manifest)
        result = self.verify()
        self.assertFalse(result["ready_for_operator_review"])
        stale = [error for error in result["errors"] if "hash is stale or mismatched" in error]
        self.assertTrue(any("M05" in error for error in stale), result["errors"])
        self.assertTrue(any("M06" in error for error in stale), result["errors"])
        self.assertTrue(any("M07" in error for error in stale), result["errors"])
        self.assertTrue(any("M12" in error for error in stale), result["errors"])

    def test_changed_risk_policy_invalidates_risk_and_release_gates(self):
        manifest = copy.deepcopy(self.manifest)
        policy = next(item for item in manifest["artifacts"] if item["kind"] == "risk_policy")
        changed_path = self.repo / policy["path"]
        changed_path.write_bytes(b"changed policy bytes\n")
        policy["sha256"] = hashlib.sha256(changed_path.read_bytes()).hexdigest()
        write_json(self.manifest_path, manifest)
        result = self.verify()
        self.assertFalse(result["ready_for_operator_review"])
        stale = [error for error in result["errors"] if "hash is stale or mismatched" in error]
        self.assertTrue(any("M07" in error for error in stale), result["errors"])
        self.assertTrue(any("M08" in error for error in stale), result["errors"])
        self.assertTrue(any("M12" in error for error in stale), result["errors"])

    def test_failed_dependency_blocks_dependent_gate(self):
        manifest = copy.deepcopy(self.manifest)
        m00 = next(gate for gate in manifest["gates"] if gate["id"] == "M00")
        m00["status"] = "HOLD"
        write_json(self.manifest_path, manifest)
        result = self.verify()
        self.assertFalse(result["ready_for_operator_review"])
        self.assertTrue(any("M01: dependency M00 has not passed" in error for error in result["errors"]))

    def test_self_authored_gate_verification_is_refused(self):
        manifest = copy.deepcopy(self.manifest)
        gate = manifest["gates"][0]
        gate["verifier_id"] = manifest["author_id"]
        evidence_path = self.repo / gate["evidence_path"]
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        evidence["verifier_id"] = manifest["author_id"]
        gate["evidence_sha256"] = write_json(evidence_path, evidence)
        write_json(self.manifest_path, manifest)
        result = self.verify()
        self.assertFalse(result["ready_for_operator_review"])
        self.assertTrue(any("verifier must be independent" in error for error in result["errors"]))

    def test_quantitative_thresholds_cannot_be_weakened(self):
        manifest = copy.deepcopy(self.manifest)
        gate = next(item for item in manifest["gates"] if item["id"] == "M06")
        evidence_path = self.repo / gate["evidence_path"]
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        evidence["requirements"]["normal_coverage_min"] = 0.94
        evidence["requirements"]["xauusd_directional_accuracy_min"] = 0.84
        gate["evidence_sha256"] = write_json(evidence_path, evidence)
        write_json(self.manifest_path, manifest)
        result = self.verify()
        self.assertFalse(result["ready_for_operator_review"])
        self.assertTrue(any("normal_coverage_min must be >= 0.95" in error for error in result["errors"]))
        self.assertTrue(any("xauusd_directional_accuracy_min must be >= 0.85" in error for error in result["errors"]))

    def test_missing_evidence_file_is_refused(self):
        manifest = copy.deepcopy(self.manifest)
        gate = manifest["gates"][0]
        gate["evidence_path"] = ".agent-loop/does-not-exist.json"
        write_json(self.manifest_path, manifest)
        with self.assertRaises(qv.QualificationError):
            self.verify()

    def test_stale_manifest_is_refused(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["generated_at"] = (self.now - dt.timedelta(days=31)).isoformat()
        write_json(self.manifest_path, manifest)
        with self.assertRaises(qv.QualificationError) as ctx:
            self.verify()
        self.assertIn("stale", str(ctx.exception))

    def test_source_sha_mismatch_is_refused(self):
        result = self.verify(source="c" * 40)
        self.assertFalse(result["ready_for_operator_review"])
        self.assertTrue(any("source SHA differs" in error for error in result["errors"]))

    def test_artifact_hash_change_reports_downstream_invalidation(self):
        previous = {
            "model-xauusd": {
                "path": ".agent-loop/release-fixture/artifacts/xauusd.model",
                "sha256": "1" * 64, "kind": "model", "cycle": 1,
            }
        }
        current = [{
            "id": "model-xauusd",
            "path": ".agent-loop/release-fixture/artifacts/xauusd.model",
            "sha256": "2" * 64,
            "kind": "model",
        }]
        lineage, invalidations = qv.update_artifact_lineage(previous, current, cycle=2)
        self.assertEqual(lineage["model-xauusd"]["sha256"], "2" * 64)
        self.assertEqual(len(invalidations), 1)
        self.assertIn("M06", invalidations[0]["invalidated_gates"])
        self.assertIn("M12", invalidations[0]["invalidated_gates"])
        self.assertNotIn("M00", invalidations[0]["invalidated_gates"])


if __name__ == "__main__":
    unittest.main()
