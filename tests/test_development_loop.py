"""Integration tests for the fail-closed, resumable development controller."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.qualification_fixture import build_release_fixture

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "development_loop.py"
spec = importlib.util.spec_from_file_location("devloop", SCRIPT)
loop = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = loop
spec.loader.exec_module(loop)


AGENT_PRELUDE = r'''
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import time

prompt = sys.stdin.read()
cycle = int(re.search(r"Cycle (\d+), attempt", prompt).group(1))
attempt = int(re.search(r"attempt (\d+):", prompt).group(1))
candidate = pathlib.Path(re.search(r"checkpoint atomically to (\S+)\. The controller", prompt).group(1))
repo = pathlib.Path.cwd()

def run(*args, check=False):
    p = subprocess.run(args, cwd=repo, text=True, capture_output=True)
    if check and p.returncode:
        raise SystemExit("command failed: " + " ".join(args) + "\n" + p.stdout + p.stderr)
    return p

def head():
    return run("git", "rev-parse", "HEAD", check=True).stdout.strip()

def sha_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write_evidence(name, text="fixture evidence\n"):
    path = repo / ".agent-loop" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + f"cycle={cycle} attempt={attempt}\n", encoding="utf-8")
    return path.relative_to(repo).as_posix(), sha_file(path)

def write_checkpoint(status="COMPONENT PASS", *, exit_code=0, ready=False,
                     manifest=None, modified=None, blocked=None, failure_reason=None,
                     source=None, commit_sha="auto", extra_artifacts=None,
                     test_commands=None, evidence_name=None):
    source = source or head()
    ev_name = evidence_name or f"evidence-{cycle}.txt"
    ev_rel, ev_hash = write_evidence(ev_name)
    artifacts = [{"path": ev_rel, "sha256": ev_hash}]
    if extra_artifacts:
        artifacts.extend(extra_artifacts)
    tests = []
    if status not in ("HOLD", "BLOCKED", "NOT EXECUTED", "UNVERIFIED"):
        commands = test_commands or [["python3", "-c", "pass"]]
        for index, command in enumerate(commands):
            tests.append({
                "name": f"fixture-{index + 1}",
                "command": command,
                "exit_code": exit_code,
                "source_sha": source,
                "evidence": ev_rel,
            })
    if commit_sha == "auto":
        commit_sha = source
    record = {
        "schema": 1,
        "cycle": cycle,
        "status": status,
        "source_sha": source,
        "commit_sha": commit_sha,
        "next_task": "M02.2 native multi-timeframe strategy integration",
        "summary": "fixture controller cycle",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "evidence": [ev_rel],
        "artifact_hashes": artifacts,
        "test_results": tests,
        "modified_files": modified or [],
        "ready_for_operator_review": bool(ready),
    }
    if blocked:
        record["blocked_gates"] = blocked
    if failure_reason:
        record["failure_reason"] = failure_reason
    if manifest:
        record["release_manifest"] = manifest
    temporary = candidate.with_suffix(".tmp")
    temporary.write_text(json.dumps(record, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(temporary, candidate)
'''


def run_checked(cwd: Path, *args: str, env=None) -> str:
    process = subprocess.run(args, cwd=cwd, text=True, capture_output=True, env=env)
    if process.returncode:
        raise AssertionError((args, process.returncode, process.stdout, process.stderr))
    return process.stdout


class DevelopmentLoopTest(unittest.TestCase):
    def setUp(self):
        self.ctx = tempfile.TemporaryDirectory()
        self.root = Path(self.ctx.name)
        self.remote = self.root / "origin.git"
        self.repo = self.root / "repo"
        run_checked(self.root, "git", "init", "--bare", "-q", str(self.remote))
        run_checked(self.root, "git", "init", "-q", "-b", "dev", str(self.repo))
        run_checked(self.repo, "git", "config", "user.email", "agent-test@example.invalid")
        run_checked(self.repo, "git", "config", "user.name", "Agent Test")
        for name in loop.REQUIRED:
            (self.repo / name).write_text(name + "\n", encoding="utf-8")
        (self.repo / ".gitignore").write_text(".agent-loop/\n", encoding="utf-8")
        run_checked(self.repo, "git", "add", ".gitignore", *loop.REQUIRED)
        run_checked(self.repo, "git", "commit", "-qm", "baseline")
        run_checked(self.repo, "git", "remote", "add", "origin", str(self.remote))
        run_checked(self.repo, "git", "push", "-q", "-u", "origin", "dev")
        run_checked(self.repo, "git", "branch", "main")
        run_checked(self.repo, "git", "push", "-q", "origin", "main")
        run_checked(self.repo, "git", "fetch", "-q", "origin")
        # Preserve a staged unrelated change throughout every test.
        (self.repo / "unrelated.txt").write_text("owner work\n", encoding="utf-8")
        run_checked(self.repo, "git", "add", "unrelated.txt")
        self.agent = self.root / "fake_agent.py"
        self.write_agent("write_checkpoint()")

    def tearDown(self):
        self.ctx.cleanup()

    def write_agent(self, body: str):
        self.agent.write_text(AGENT_PRELUDE + "\n" + body + "\n", encoding="utf-8")

    def call(self, *args: str, env=None):
        command_env = dict(os.environ)
        if env:
            command_env.update(env)
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--repo", str(self.repo),
             "--agent-cmd", f"{sys.executable} {self.agent}", *args],
            cwd=self.root, env=command_env, text=True, capture_output=True,
        )

    def state_dir(self) -> Path:
        return self.repo / ".agent-loop"

    def remote_head(self, branch: str) -> str:
        output = run_checked(self.repo, "git", "ls-remote", "origin", f"refs/heads/{branch}")
        return output.split()[0]

    def test_push_publication_and_preexisting_staged_change_preserved(self):
        self.write_agent(r'''
(repo / "feature.py").write_text("value = 1\n", encoding="utf-8")
run("git", "add", "feature.py", check=True)
run("git", "commit", "-q", "--only", "-m", "cycle feature", "--", "feature.py", check=True)
run("git", "push", "-q", "origin", "dev", check=True)
write_checkpoint(modified=["feature.py"])
''')
        result = self.call("--max-cycles", "1")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        head = run_checked(self.repo, "git", "rev-parse", "HEAD").strip()
        self.assertEqual(self.remote_head("dev"), head)
        self.assertTrue((self.repo / "feature.py").is_file())
        self.assertIn("A  unrelated.txt", run_checked(
            self.repo, "git", "status", "--porcelain"))
        checkpoint = json.loads((self.state_dir() / "checkpoint.json").read_text())
        self.assertEqual(checkpoint["cycle"], 1)
        self.assertEqual(checkpoint["status"], "COMPONENT PASS")
        self.assertEqual(checkpoint["modified_files"], ["feature.py"])
        journal = (self.state_dir() / "journal.jsonl").read_text().splitlines()
        self.assertEqual(len(journal), 1)

    def test_unpublished_local_commit_is_rejected(self):
        self.write_agent(r'''
(repo / "feature.py").write_text("value = 1\n", encoding="utf-8")
run("git", "add", "feature.py", check=True)
run("git", "commit", "-q", "--only", "-m", "local only", "--", "feature.py", check=True)
write_checkpoint(modified=["feature.py"])
''')
        result = self.call("--max-cycles", "1", "--max-attempts", "1")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertFalse((self.state_dir() / "checkpoint.json").exists())
        self.assertFalse((self.state_dir() / "journal.jsonl").exists())
        escalation = json.loads((self.state_dir() / "escalation.json").read_text())
        self.assertIn("remote dev", escalation["reason"])

    def test_remote_main_change_during_cycle_is_detected(self):
        peer = self.root / "peer"
        run_checked(self.root, "git", "clone", "-q", str(self.remote), str(peer))
        run_checked(peer, "git", "config", "user.email", "peer@example.invalid")
        run_checked(peer, "git", "config", "user.name", "Peer")
        self.write_agent(rf'''
run("git", "-C", {str(peer)!r}, "checkout", "-q", "-B", "main", "origin/main", check=True)
pathlib.Path({str(peer)!r}, "peer.txt").write_text("race\n")
run("git", "-C", {str(peer)!r}, "add", "peer.txt", check=True)
run("git", "-C", {str(peer)!r}, "commit", "-qm", "race main", check=True)
run("git", "-C", {str(peer)!r}, "push", "-q", "origin", "main", check=True)
write_checkpoint()
''')
        result = self.call("--max-cycles", "1", "--max-attempts", "1")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("remote main changed during cycle", result.stderr)
        self.assertFalse((self.state_dir() / "checkpoint.json").exists())

    def test_local_main_change_is_detected(self):
        self.write_agent(r'''
base = run("git", "rev-parse", "main", check=True).stdout.strip()
tree = run("git", "rev-parse", "HEAD^{tree}", check=True).stdout.strip()
moved = run("git", "commit-tree", tree, "-p", base, "-m", "moved main", check=True).stdout.strip()
run("git", "branch", "-f", "main", moved, check=True)
write_checkpoint()
''')
        result = self.call("--max-cycles", "1", "--max-attempts", "1")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("local main changed during cycle", result.stderr)

    def test_remote_dev_unexpected_change_is_detected(self):
        peer = self.root / "peer-dev"
        run_checked(self.root, "git", "clone", "-q", str(self.remote), str(peer))
        run_checked(peer, "git", "config", "user.email", "peer@example.invalid")
        run_checked(peer, "git", "config", "user.name", "Peer")
        self.write_agent(rf'''
run("git", "-C", {str(peer)!r}, "checkout", "-q", "origin/dev", check=True)
pathlib.Path({str(peer)!r}, "peer-dev.txt").write_text("race\n")
run("git", "-C", {str(peer)!r}, "add", "peer-dev.txt", check=True)
run("git", "-C", {str(peer)!r}, "commit", "-qm", "race dev", check=True)
run("git", "-C", {str(peer)!r}, "push", "-q", "origin", "HEAD:dev", check=True)
write_checkpoint()
''')
        result = self.call("--max-cycles", "1", "--max-attempts", "1")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("remote dev changed to an unexpected commit", result.stderr)

    def test_artifact_hash_mismatch_in_checkpoint_is_rejected(self):
        self.write_agent(r'''
write_checkpoint(status="COMPONENT PASS", exit_code=0)
record = json.loads(candidate.read_text())
record["artifact_hashes"][0]["sha256"] = "0" * 64
candidate.write_text(json.dumps(record))
''')
        result = self.call("--max-cycles", "1", "--max-attempts", "1")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertFalse((self.state_dir() / "checkpoint.json").exists())
        failure = json.loads((self.state_dir() / "failure-0001-01.json").read_text())
        self.assertIn("artifact hash mismatch", failure["reason"])

    def test_modified_preexisting_worktree_file_is_detected(self):
        self.write_agent(r'''
(repo / "unrelated.txt").write_text("agent overwrote owner work\n", encoding="utf-8")
write_checkpoint()
''')
        result = self.call("--max-cycles", "1", "--max-attempts", "1")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("pre-existing worktree change was modified", result.stderr)

    def test_lock_prevents_concurrent_and_recursive_launches(self):
        state_dir = self.state_dir()
        state_dir.mkdir(mode=0o700)
        with loop.WorktreeLock(state_dir, self.repo):
            concurrent = self.call("--max-cycles", "1")
            self.assertEqual(concurrent.returncode, 1)
            self.assertIn("owns this worktree", concurrent.stderr)
        recursive = self.call("--max-cycles", "1", env={loop.LOOP_ENV: "1"})
        self.assertEqual(recursive.returncode, 1)
        self.assertIn("recursive development-loop launch refused", recursive.stderr)

    def test_bounded_retries_escalate_and_redact_failure_logs(self):
        self.write_agent(r'''
print("plain failure line")
print("password=hunter2")
print("Authorization: Bearer abcDEF1234567890xyz")
print("token=ghp_abcdefghijklmnopqrstuvwxyz012345")
print("api_key=sk-abcdefghijklmnopqrstuvwxyz123456")
print("https://owner:supersecret@example.invalid/path")
raise SystemExit(7)
''')
        result = self.call("--max-cycles", "1", "--max-attempts", "2")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        state = json.loads((self.state_dir() / "state.json").read_text())
        self.assertTrue(state["escalated"])
        logs = sorted(self.state_dir().glob("cycle-0001-attempt-*.log"))
        self.assertEqual(len(logs), 2)
        combined = "\n".join(path.read_text() for path in logs)
        self.assertIn("plain failure line", combined)
        self.assertIn("[REDACTED", combined)
        for secret in ("hunter2", "abcDEF1234567890xyz", "ghp_abcdefghijklmnopqrstuvwxyz012345",
                       "sk-abcdefghijklmnopqrstuvwxyz123456", "supersecret"):
            self.assertNotIn(secret, combined)
        self.assertTrue((self.state_dir() / "escalation.json").is_file())
        again = self.call("--max-cycles", "1")
        self.assertEqual(again.returncode, 1)
        self.assertIn("escalated", again.stderr)

    def test_checkpoint_replay_rejected_and_previous_checkpoint_preserved(self):
        self.write_agent("write_checkpoint()")
        first = self.call("--max-cycles", "1")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        checkpoint_path = self.state_dir() / "checkpoint.json"
        original = checkpoint_path.read_bytes()
        self.write_agent("write_checkpoint()\n# replay fixed cycle\n")
        # Force the agent to replay cycle 1 while the controller reserves cycle 2.
        agent_text = self.agent.read_text().replace(
            'cycle = int(re.search(r"Cycle (\\d+), attempt", prompt).group(1))',
            "cycle = 1")
        self.agent.write_text(agent_text, encoding="utf-8")
        second = self.call("--max-cycles", "1", "--max-attempts", "1")
        self.assertEqual(second.returncode, 3, second.stdout + second.stderr)
        self.assertEqual(checkpoint_path.read_bytes(), original)
        journal = (self.state_dir() / "journal.jsonl").read_text().splitlines()
        self.assertEqual(len(journal), 1)
        self.assertTrue((self.state_dir() / "rejected-checkpoint-0002-01.json").is_file())

    def test_duplicate_journal_cycle_is_refused(self):
        state_dir = self.state_dir()
        state_dir.mkdir(mode=0o700)
        entry = {"schema": 1, "cycle": 1, "after_sha": "0" * 40}
        (state_dir / "journal.jsonl").write_text(
            json.dumps(entry) + "\n" + json.dumps(entry) + "\n", encoding="utf-8")
        result = self.call("--max-cycles", "1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("duplicate-cycle publication", result.stderr)

    def test_pending_publication_recovers_atomically(self):
        state_dir = self.state_dir()
        state_dir.mkdir(mode=0o700)
        journal_path = state_dir / "journal.jsonl"
        loop.append_jsonl(journal_path, {"schema": 1, "cycle": 1, "checkpoint_sha256": "1" * 64})
        pending_checkpoint = {"schema": 1, "cycle": 2, "status": "COMPONENT PASS"}
        pending_entry = {"schema": 1, "cycle": 2, "checkpoint_sha256": "2" * 64}
        loop.atomic_write_json(state_dir / "pending-checkpoint.json", pending_checkpoint)
        loop.atomic_write_json(state_dir / "pending-journal.json", pending_entry)
        journal = loop.load_journal(journal_path)
        loop.recover_pending_publication(state_dir, journal)
        self.assertEqual(json.loads((state_dir / "checkpoint.json").read_text())["cycle"], 2)
        self.assertEqual([entry["cycle"] for entry in loop.load_journal(journal_path)], [1, 2])
        self.assertFalse((state_dir / "pending-checkpoint.json").exists())

    def test_ready_flag_without_manifest_is_rejected(self):
        self.write_agent(r'''
write_checkpoint(status="PASS", ready=True, manifest=".agent-loop/missing.json")
''')
        result = self.call("--max-cycles", "1", "--max-attempts", "1")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertNotIn("READY_FOR_OPERATOR_REVIEW (INDEPENDENTLY VERIFIED", result.stdout)
        self.assertFalse((self.state_dir() / "checkpoint.json").exists())
        self.assertFalse((self.state_dir() / "independent-verification.json").exists())

    def test_malicious_self_authored_release_matrix_is_rejected(self):
        head = run_checked(self.repo, "git", "rev-parse", "HEAD").strip()
        manifest_path, manifest = build_release_fixture(self.repo, head, verifier_module=loop.qv)
        # Make every gate falsely self-verified by the same author.
        manifest["author_id"] = "coding-agent"
        for gate in manifest["gates"]:
            gate["verifier_id"] = "coding-agent"
            evidence_path = self.repo / gate["evidence_path"]
            evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
            evidence["verifier_id"] = "coding-agent"
            payload = (json.dumps(evidence, indent=2, sort_keys=True) + "\n").encode()
            evidence_path.write_bytes(payload)
            gate["evidence_sha256"] = hashlib.sha256(payload).hexdigest()
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        self.write_agent(r'''
write_checkpoint(status="PASS", ready=True, manifest=".agent-loop/release-candidate.json")
''')
        result = self.call("--max-cycles", "1", "--max-attempts", "1")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertNotIn("READY_FOR_OPERATOR_REVIEW (INDEPENDENTLY VERIFIED", result.stdout)
        self.assertFalse((self.state_dir() / "independent-verification.json").exists())

    def test_independent_release_matrix_stops_for_operator_only(self):
        head = run_checked(self.repo, "git", "rev-parse", "HEAD").strip()
        main_before = self.remote_head("main")
        build_release_fixture(self.repo, head, verifier_module=loop.qv)
        self.write_agent(r'''
write_checkpoint(status="PASS", ready=True, manifest=".agent-loop/release-candidate.json")
''')
        result = self.call("--max-cycles", "3")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("READY_FOR_OPERATOR_REVIEW (INDEPENDENTLY VERIFIED; production disabled)", result.stdout)
        verification = json.loads((self.state_dir() / "independent-verification.json").read_text())
        self.assertTrue(verification["ready_for_operator_review"])
        self.assertTrue(verification["production_hold"])
        self.assertFalse(verification["production_activation"])
        self.assertFalse(verification["main_promotion"])
        self.assertFalse(verification["broker_order_authority"])
        self.assertEqual(self.remote_head("main"), main_before)
        self.assertEqual(len((self.state_dir() / "journal.jsonl").read_text().splitlines()), 1)

    def test_pass_with_failed_test_exit_is_contradictory_and_rejected(self):
        self.write_agent('write_checkpoint(status="PASS", exit_code=1)')
        result = self.call("--max-cycles", "1", "--max-attempts", "1")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertFalse((self.state_dir() / "checkpoint.json").exists())
        rejection = json.loads((self.state_dir() / "rejected-checkpoint-0001-01.json").read_text())
        self.assertEqual(rejection["status"], "PASS")
        failure = json.loads((self.state_dir() / "failure-0001-01.json").read_text())
        self.assertIn("contains failed commands", failure["reason"])

    def test_failed_challenger_preserves_qualified_predecessor(self):
        self.write_agent(r'''
if cycle == 1:
    write_checkpoint(status="COMPONENT PASS", exit_code=0)
else:
    write_checkpoint(status="FAIL", exit_code=1,
                     blocked=[{"gate": "M01", "reason": "holdout regression"}],
                     failure_reason="challenger failed frozen gate")
''')
        result = self.call("--max-cycles", "2", "--max-stalls", "5", "--max-failures", "5")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        predecessor = json.loads((self.state_dir() / "qualified-predecessor.json").read_text())
        checkpoint = json.loads((self.state_dir() / "checkpoint.json").read_text())
        self.assertEqual(predecessor["cycle"], 1)
        self.assertEqual(predecessor["status"], "COMPONENT PASS")
        self.assertEqual(checkpoint["cycle"], 2)
        self.assertEqual(checkpoint["status"], "FAIL")

    def test_timeout_is_logged_and_state_is_recoverable(self):
        self.write_agent("time.sleep(30)")
        result = self.call("--max-cycles", "1", "--max-attempts", "1", "--timeout", "1")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        log = (self.state_dir() / "cycle-0001-attempt-01.log").read_text()
        self.assertIn("timed out after 1s", log)
        state = json.loads((self.state_dir() / "state.json").read_text())
        self.assertIsNone(state["in_progress"])
        self.assertTrue(state["escalated"])

    def test_changed_model_hash_invalidates_downstream_qualification(self):
        self.write_agent(r'''
model = repo / ".agent-loop" / "model.bin"
model.write_bytes(("model-v" + str(cycle)).encode())
artifact = {
    "id": "model-xauusd", "kind": "model",
    "path": ".agent-loop/model.bin", "sha256": sha_file(model),
}
write_checkpoint(status="COMPONENT PASS", exit_code=0, extra_artifacts=[artifact])
''')
        result = self.call("--max-cycles", "2", "--max-stalls", "5")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        state = json.loads((self.state_dir() / "state.json").read_text())
        self.assertEqual(len(state["invalidated_qualifications"]), 1)
        event = state["invalidated_qualifications"][0]
        self.assertEqual(event["kind"], "model")
        self.assertIn("M06", event["invalidated_gates"])
        self.assertIn("M12", event["invalidated_gates"])

    def test_unchanged_repeated_checkpoint_stalls(self):
        self.write_agent('write_checkpoint(status="COMPONENT PASS", exit_code=0)')
        result = self.call("--max-cycles", "5", "--max-stalls", "2")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        journal = (self.state_dir() / "journal.jsonl").read_text().splitlines()
        self.assertEqual(len(journal), 3)
        self.assertIn("NO_PROGRESS", result.stdout)


if __name__ == "__main__":
    unittest.main()
