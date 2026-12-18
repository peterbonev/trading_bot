#!/usr/bin/env python3
"""Supervised, resumable coding-agent loop for dev. Never deploys/trades.

The caller supplies an installed coding-agent CLI, for example --agent-cmd
"codex exec -". The runner never starts a daemon, accesses broker credentials,
merges main, promotes artifacts or authorizes production. A separate verifier
module validates evidence, remote publication and release gates; an agent's
checkpoint never certifies its own release readiness.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import datetime as dt
import errno
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import uuid


def _load_verifier():
    path = Path(__file__).resolve().with_name("qualification_verifier.py")
    spec = importlib.util.spec_from_file_location("trading_bot_qualification_verifier", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("qualification verifier is unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


qv = _load_verifier()

REQUIRED = ("AGENTS.md", "SKILLS.md", "IMPLEMENTATION_PLAN.md")
STATES = qv.STATES
CONTROLLER_STATE_SCHEMA = 1
LOOP_ENV = "TRADING_BOT_DEVELOPMENT_LOOP_ACTIVE"
LOOP_REPO_ENV = "TRADING_BOT_DEVELOPMENT_LOOP_REPO"
CODE_SUFFIXES = {".c", ".h", ".cc", ".cpp", ".py", ".mjs", ".js", ".sh", ".cmake"}
CODE_NAMES = {"CMakeLists.txt", "Makefile"}


class ControllerError(RuntimeError):
    """A fail-closed controller condition that requires operator attention."""


class CheckpointRejected(ControllerError):
    """An agent checkpoint failed independent structure or evidence checks."""


_REDACTIONS = (
    (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----", re.S),
     "[REDACTED PRIVATE KEY BLOCK]"),
    (re.compile(r"(?i)(\b(?:authorization|proxy-authorization|cookie|set-cookie)\b\s*[:=]\s*)(?:bearer\s+|basic\s+)?[^\r\n]+"),
     r"\1[REDACTED]"),
    (re.compile(r"(?i)(\b(?:access[_-]?token|refresh[_-]?token|auth[_-]?token|api[_-]?key|client[_-]?secret|password|passwd|pwd|secret|credential|private[_-]?key)\b\s*[:=]\s*)(['\"]?)[^\s'\",;}{]+"),
     r"\1\2[REDACTED]"),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{8,}=*"), "Bearer [REDACTED]"),
    (re.compile(r"([A-Za-z][A-Za-z0-9+.-]*://)([^/\s:@]+):([^/\s@]+)@"), r"\1[REDACTED]@"),
    (re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "[REDACTED_JWT]"),
)


def redact_text(text: str) -> tuple[str, int]:
    """Redact credential-like values while preserving all other log content."""
    count = 0
    result = text
    for pattern, replacement in _REDACTIONS:
        result, changed = pattern.subn(replacement, result)
        count += changed
    return result, count


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def iso_now() -> str:
    return utc_now().isoformat()


def canonical_json(value) -> bytes:
    return qv.canonical_json(value)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return qv.sha256_file(path)


def fsync_dir(path: Path) -> None:
    fd = os.open(str(path), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write_bytes(path: Path, data: bytes, *, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(temporary)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
        fsync_dir(path.parent)
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        tmp_path.unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, value) -> None:
    data = (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("utf-8")
    atomic_write_bytes(path, data)


def read_json(path: Path, *, missing_ok: bool = False):
    if not path.exists() and missing_ok:
        return None
    try:
        stat = path.stat()
    except OSError as exc:
        raise ControllerError(f"missing controller state: {path}") from exc
    if not path.is_file() or stat.st_size > 64 * 1024 * 1024:
        raise ControllerError(f"invalid controller state file: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ControllerError(f"corrupt controller JSON: {path}") from exc


def append_jsonl(path: Path, value) -> None:
    line = (json.dumps(value, sort_keys=True, ensure_ascii=True) + "\n").encode("utf-8")
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, line)
        os.fsync(fd)
    finally:
        os.close(fd)
    fsync_dir(path.parent)


@dataclass
class CommandResult:
    returncode: int
    output: str
    log_path: Path
    redacted_count: int
    timed_out: bool


def run_raw(argv: list[str], cwd: Path, *, timeout: int = 30,
            input_text: str | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv, cwd=cwd, input=input_text, text=True, errors="replace",
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        check=False, timeout=timeout, env=env,
    )


def git(repo: Path, *args: str, allow_failure: bool = False) -> str:
    try:
        process = run_raw(["git", *args], repo, timeout=30)
    except subprocess.TimeoutExpired as exc:
        raise ControllerError(f"git {' '.join(args)} timed out") from exc
    if process.returncode and not allow_failure:
        detail, _ = redact_text(process.stdout.strip())
        raise ControllerError(f"git {' '.join(args)} failed: {detail}")
    return process.stdout.strip()


def git_raw(repo: Path, *args: str) -> str:
    process = run_raw(["git", *args], repo, timeout=30)
    if process.returncode:
        detail, _ = redact_text(process.stdout.strip())
        raise ControllerError(f"git {' '.join(args)} failed: {detail}")
    return process.stdout


def remote_heads(repo: Path, remote: str) -> tuple[str, str]:
    try:
        process = run_raw([
            "git", "ls-remote", remote, "refs/heads/dev", "refs/heads/main"
        ], repo, timeout=30)
    except subprocess.TimeoutExpired as exc:
        raise ControllerError(f"remote {remote!r} verification timed out") from exc
    if process.returncode:
        detail, _ = redact_text(process.stdout.strip())
        raise ControllerError(f"remote {remote!r} verification failed: {detail}")
    found: dict[str, str] = {}
    for line in process.stdout.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        sha, ref = parts
        if qv.COMMIT_RE.fullmatch(sha) and ref in ("refs/heads/dev", "refs/heads/main"):
            found[ref] = sha
    if set(found) != {"refs/heads/dev", "refs/heads/main"}:
        raise ControllerError(f"remote {remote!r} is missing dev or main")
    return found["refs/heads/dev"], found["refs/heads/main"]


def git_path(repo: Path, name: str) -> Path:
    raw = git(repo, "rev-parse", "--git-path", name)
    path = Path(raw)
    return path if path.is_absolute() else repo / path


def parse_worktrees(raw: str) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for line in raw.splitlines() + [""]:
        if not line:
            if current:
                entries.append(current)
                current = {}
            continue
        if line.startswith("worktree "):
            current["worktree"] = line[len("worktree "):]
        elif line.startswith("branch "):
            current["branch"] = line[len("branch "):]
        elif line.startswith("HEAD "):
            current["head"] = line[len("HEAD "):]
    return entries


def check_repo(repo: Path) -> None:
    if not repo.is_dir() or any(not (repo / name).is_file() for name in REQUIRED):
        raise ControllerError("Not an Options Trader checkout with all agent instructions")
    top = Path(git(repo, "rev-parse", "--show-toplevel")).resolve()
    if top != repo.resolve():
        raise ControllerError("repository path is not the worktree root")
    branch = git(repo, "branch", "--show-current")
    if branch != "dev":
        raise ControllerError(f"Refusing branch {branch!r}: linked dev worktree required")
    worktrees = parse_worktrees(git(repo, "worktree", "list", "--porcelain"))
    mine = [entry for entry in worktrees if Path(entry.get("worktree", "")).resolve() == repo.resolve()]
    if len(mine) != 1 or mine[0].get("branch") != "refs/heads/dev":
        raise ControllerError("worktree ownership record is inconsistent")
    owners = [entry for entry in worktrees if entry.get("branch") == "refs/heads/dev"]
    if len(owners) != 1:
        raise ControllerError("another worktree claims ownership of refs/heads/dev")
    for marker in ("MERGE_HEAD", "REBASE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD"):
        if git_path(repo, marker).exists():
            raise ControllerError(f"unresolved Git operation marker: {marker}")
    if git_path(repo, "index.lock").exists():
        raise ControllerError("concurrent Git process: index.lock exists")


def parse_status_z(raw: str) -> dict[str, str]:
    fields = raw.split("\0")
    entries: dict[str, str] = {}
    index = 0
    while index < len(fields):
        record = fields[index]
        index += 1
        if not record:
            continue
        if len(record) < 4:
            raise ControllerError("unexpected git status record")
        code = record[:2]
        path = record[3:]
        entries[path] = code
        if code[0] in "RC" or code[1] in "RC":
            index += 1
    return entries


def path_fingerprint(repo: Path, relative: str) -> list[str]:
    path = repo / relative
    try:
        stat = path.lstat()
    except FileNotFoundError:
        return ["missing"]
    if path.is_symlink():
        target = os.readlink(path)
        return ["symlink", sha256_bytes(target.encode("utf-8", "surrogateescape"))]
    if path.is_file():
        return ["file", str(stat.st_mode & 0o777), sha256_file(path)]
    return ["other", str(stat.st_mode)]


def dirty_snapshot(repo: Path) -> dict[str, list[str]]:
    raw = git_raw(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    status = parse_status_z(raw if raw.endswith("\0") or not raw else raw + "\0")
    result: dict[str, list[str]] = {}
    for path, code in status.items():
        if path == ".agent-loop" or path.startswith(".agent-loop/"):
            continue
        result[path] = [code, *path_fingerprint(repo, path)]
    return result


@dataclass
class RepoSnapshot:
    head: str
    branch: str
    local_main: str | None
    remote_dev: str
    remote_main: str
    dirty: dict[str, list[str]]

    def to_dict(self) -> dict:
        return {
            "head": self.head,
            "branch": self.branch,
            "local_main": self.local_main,
            "remote_dev": self.remote_dev,
            "remote_main": self.remote_main,
            "dirty": self.dirty,
        }

    @classmethod
    def from_dict(cls, value: dict) -> "RepoSnapshot":
        return cls(
            head=value["head"], branch=value["branch"],
            local_main=value.get("local_main"), remote_dev=value["remote_dev"],
            remote_main=value["remote_main"], dirty=value["dirty"],
        )


def snapshot_repo(repo: Path, remote: str) -> RepoSnapshot:
    check_repo(repo)
    head = git(repo, "rev-parse", "HEAD")
    if not qv.COMMIT_RE.fullmatch(head):
        raise ControllerError("invalid local HEAD")
    branch = git(repo, "branch", "--show-current")
    main_result = run_raw(["git", "rev-parse", "--verify", "refs/heads/main"], repo, timeout=10)
    local_main = main_result.stdout.strip() if main_result.returncode == 0 else None
    remote_dev, remote_main = remote_heads(repo, remote)
    return RepoSnapshot(
        head=head, branch=branch, local_main=local_main,
        remote_dev=remote_dev, remote_main=remote_main, dirty=dirty_snapshot(repo),
    )


def committed_files(repo: Path, before: str, after: str) -> list[str]:
    if before == after:
        return []
    ancestor = run_raw(["git", "merge-base", "--is-ancestor", before, after], repo, timeout=30)
    if ancestor.returncode != 0:
        raise ControllerError("local history rewrite detected during cycle")
    raw = git_raw(repo, "diff", "--name-only", "--diff-filter=ACDMRTUXB", "-z", before, after)
    return sorted(path for path in raw.split("\0") if path)


def detect_concurrent_change(repo: Path, before: RepoSnapshot, after: RepoSnapshot,
                             remote: str) -> None:
    if after.branch != "dev":
        raise ControllerError("branch changed concurrently during cycle")
    check_repo(repo)
    if before.local_main != after.local_main:
        raise ControllerError("local main changed during cycle")
    if before.remote_main != after.remote_main:
        raise ControllerError("remote main changed during cycle")
    if after.remote_dev not in (before.remote_dev, after.head):
        raise ControllerError("remote dev changed to an unexpected commit during cycle")
    for path, expected in before.dirty.items():
        if after.dirty.get(path) != expected:
            raise ControllerError(f"pre-existing worktree change was modified: {path}")


class WorktreeLock:
    """Non-blocking advisory lock; automatically released if the process dies."""

    def __init__(self, state_dir: Path, repo: Path):
        self.path = state_dir / "controller.lock"
        self.repo = repo
        self.handle = None

    def __enter__(self):
        fd = os.open(str(self.path), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            os.close(fd)
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                detail, _ = redact_text(self.path.read_text(encoding="utf-8", errors="replace"))
                raise ControllerError(f"another development loop owns this worktree: {detail.strip()}") from exc
            raise
        self.handle = os.fdopen(fd, "r+", encoding="utf-8")
        self.handle.seek(0)
        self.handle.truncate()
        json.dump({
            "pid": os.getpid(), "repo": str(self.repo), "started_at_utc": iso_now(),
            "token": uuid.uuid4().hex,
        }, self.handle, sort_keys=True)
        self.handle.write("\n")
        self.handle.flush()
        os.fsync(self.handle.fileno())
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.handle is not None:
            try:
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
            finally:
                self.handle.close()
        return False


def prepare_state_dir(repo: Path) -> Path:
    ignored = run_raw(["git", "check-ignore", "-q", ".agent-loop/state.json"], repo, timeout=10)
    if ignored.returncode != 0:
        raise ControllerError(".agent-loop/ must be ignored before running the agent")
    state_dir = repo / ".agent-loop"
    if state_dir.is_symlink():
        raise ControllerError(".agent-loop/ may not be a symbolic link")
    state_dir.mkdir(mode=0o700, exist_ok=True)
    if state_dir.is_symlink():
        raise ControllerError(".agent-loop/ may not be a symbolic link")
    resolved = state_dir.resolve()
    if repo.resolve() not in resolved.parents:
        raise ControllerError(".agent-loop/ may not escape the repository")
    os.chmod(resolved, 0o700)
    return resolved


def load_journal(path: Path) -> list[dict]:
    if not path.exists():
        return []
    entries: list[dict] = []
    cycles: set[int] = set()
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise ControllerError("cannot read controller journal") from exc
    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ControllerError(f"corrupt journal line {line_number}") from exc
        if not isinstance(entry, dict):
            raise ControllerError(f"journal line {line_number} is not an object")
        cycle = entry.get("cycle")
        if not isinstance(cycle, int) or isinstance(cycle, bool) or cycle < 1:
            raise ControllerError(f"journal line {line_number} has invalid cycle")
        if cycle in cycles:
            raise ControllerError(f"duplicate-cycle publication in journal: {cycle}")
        if cycles and cycle <= max(cycles):
            raise ControllerError("journal cycles are not strictly increasing")
        cycles.add(cycle)
        entries.append(entry)
    return entries


def initial_controller_state(remote_main: str) -> dict:
    return {
        "schema": CONTROLLER_STATE_SCHEMA,
        "last_completed_cycle": 0,
        "consecutive_failures": 0,
        "stalled_cycles": 0,
        "escalated": False,
        "remote_main": remote_main,
        "artifact_lineage": {},
        "invalidated_qualifications": [],
        "last_progress_key": None,
        "in_progress": None,
        "updated_at_utc": iso_now(),
    }


def load_controller_state(path: Path, remote_main: str, journal: list[dict]) -> dict:
    raw = read_json(path, missing_ok=True)
    if raw is None:
        return initial_controller_state(remote_main)
    if not isinstance(raw, dict) or raw.get("schema") != CONTROLLER_STATE_SCHEMA:
        raise ControllerError("controller state schema is invalid")
    state = initial_controller_state(remote_main)
    state.update(raw)
    if not isinstance(state.get("artifact_lineage"), dict):
        raise ControllerError("controller artifact lineage is corrupt")
    if not isinstance(state.get("invalidated_qualifications"), list):
        raise ControllerError("controller invalidation history is corrupt")
    journal_last = journal[-1]["cycle"] if journal else 0
    recorded = state.get("last_completed_cycle", 0)
    if not isinstance(recorded, int) or isinstance(recorded, bool) or recorded < 0:
        raise ControllerError("controller last_completed_cycle is invalid")
    if recorded > journal_last:
        raise ControllerError("checkpoint publication exists without a matching journal entry")
    state["last_completed_cycle"] = max(recorded, journal_last)
    progress = state.get("in_progress")
    if isinstance(progress, dict) and int(progress.get("cycle", 0)) <= state["last_completed_cycle"]:
        state["in_progress"] = None
    return state


def recover_pending_publication(state_dir: Path, journal: list[dict]) -> list[tuple[dict, dict]]:
    """Finish an interrupted atomic journal/checkpoint publication."""
    pending_checkpoint = state_dir / "pending-checkpoint.json"
    pending_journal = state_dir / "pending-journal.json"
    if not pending_checkpoint.exists() and not pending_journal.exists():
        return []
    if not pending_checkpoint.exists() or not pending_journal.exists():
        raise ControllerError("interrupted checkpoint publication is incomplete")
    checkpoint = read_json(pending_checkpoint)
    entry = read_json(pending_journal)
    if not isinstance(checkpoint, dict) or not isinstance(entry, dict):
        raise ControllerError("interrupted checkpoint publication is corrupt")
    cycle = entry.get("cycle")
    if not isinstance(cycle, int) or checkpoint.get("cycle") != cycle:
        raise ControllerError("interrupted checkpoint publication cycle mismatch")
    existing = [item for item in journal if item.get("cycle") == cycle]
    if not existing:
        append_jsonl(state_dir / "journal.jsonl", entry)
        journal.append(entry)
    elif existing[0].get("checkpoint_sha256") != entry.get("checkpoint_sha256"):
        raise ControllerError("interrupted checkpoint publication conflicts with journal")
    atomic_write_json(state_dir / "checkpoint.json", checkpoint)
    pending_checkpoint.unlink(missing_ok=True)
    pending_journal.unlink(missing_ok=True)
    return [(checkpoint, entry)]


def ensure_not_recursive() -> None:
    if os.environ.get(LOOP_ENV) == "1":
        raise ControllerError("recursive development-loop launch refused")


def prompt(repo: Path, candidate_path: Path, cycle: int, previous: dict | None,
           attempt: int, last_error: str | None) -> str:
    previous_text = json.dumps(previous, sort_keys=True) if previous else "No previous cycle."
    error_text = redact_text(last_error)[0] if last_error else "None."
    return f"""You are the development agent operating in {repo}.
Read AGENTS.md, SKILLS.md and IMPLEMENTATION_PLAN.md before changing code.
Use exactly this linked dev worktree. Preserve unrelated edits and user data.
DO NOT merge/promote main, access real trading credentials or submit real
orders. Authorized demo connections require separate account-specific approval.
Production HOLD is non-negotiable. No GitHub Actions.

Execute the first unfinished technically executable step. Recent state:
{previous_text}

Verify recover18.py first: DSE.18 real training remains BLOCKED until
DSE16/DSE7/DSE8 archives AND 27 missing DSE17 manifest entries are
recovered, and recover18.py returns zero. If still blocked, continue
independent M02 feature/strategy and M03 tasks rather than inventing model
weights, corrupting holdouts or skipping mandatory gates.

Cycle {cycle}, attempt {attempt}: inspect code, implement a bounded meaningful
change, run tests, review regressions, commit with explicit paths and push to
remote dev only if verified and non-conflicting. Never commit pre-existing
unrelated worktree changes. Do not claim PASS unless tests actually executed on
the exact committed artifact. Provide source and numeric proof, provenance and
separate blocked gates. Previous rejection reason: {error_text}

Write the candidate checkpoint atomically to {candidate_path}. The controller
keeps the last accepted checkpoint intact until independent validation passes.
The JSON object must contain ALL mandatory fields: schema=1, cycle={cycle},
status (PASS, COMPONENT PASS, FAIL, HOLD, BLOCKED, UNVERIFIED or NOT EXECUTED),
source_sha (exact 40-character HEAD SHA), commit_sha (same SHA for PASS),
next_task (specific), summary, generated_at (UTC ISO-8601), evidence (non-empty
repository-relative file locations), artifact_hashes (objects with path and
lowercase SHA-256 for every evidence/test log and produced artifact; include
id/kind for models, normalizers, corpora, calibrations and risk policies),
test_results (objects with name, command argument array, integer exit_code,
evidence path and source_sha), modified_files (exact committed repository paths
for PASS), blocked_gates (objects with gate M00-M12 and reason) when applicable,
and ready_for_operator_review (boolean).

This checkpoint is not independent qualification. Set
ready_for_operator_review=true only as a REQUEST, with status PASS, no blocked
gates, and release_manifest pointing to a complete TBRC-MANIFEST-1 that binds
all M00-M12 gate evidence and artifact hashes to the exact published source.
The separate controller verifier will reject missing, malformed, stale,
mismatched, self-authored or contradictory evidence. It will never authorize
production promotion, broker access or orders. Return a concise result; the
controller preserves the redacted complete log.
"""


def run_agent(argv: list[str], repo: Path, instruction: str, log_path: Path,
              timeout: int) -> CommandResult:
    env = dict(os.environ)
    env[LOOP_ENV] = "1"
    env[LOOP_REPO_ENV] = str(repo)
    try:
        process = subprocess.Popen(
            argv, cwd=repo, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            env=env, start_new_session=True,
        )
    except OSError as exc:
        message = f"[controller] agent launch failed: {exc.__class__.__name__}: {exc}\n"
        redacted, count = redact_text(message)
        atomic_write_bytes(log_path, redacted.encode("utf-8"))
        return CommandResult(127, redacted, log_path, count, False)
    timed_out = False
    try:
        output, _ = process.communicate(instruction, timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        output, _ = process.communicate()
        output = f"[controller] agent timed out after {timeout}s\n" + (output or "")
    output = output or ""
    redacted, count = redact_text(output)
    if count:
        redacted += f"\n[controller] redacted_credential_like_values={count}\n"
    atomic_write_bytes(log_path, redacted.encode("utf-8"))
    return CommandResult(process.returncode if not timed_out else 124,
                         redacted, log_path, count, timed_out)


def record_failure(state_dir: Path, cycle: int, attempt: int, reason: str,
                   log_path: Path | None, *, conflict: bool = False) -> dict:
    redacted, _ = redact_text(reason)
    record = {
        "schema": 1,
        "cycle": cycle,
        "attempt": attempt,
        "timestamp_utc": iso_now(),
        "reason": redacted,
        "log": str(log_path) if log_path else None,
        "log_sha256": sha256_file(log_path) if log_path and log_path.is_file() else None,
        "conflict": conflict,
    }
    path = state_dir / f"failure-{cycle:04d}-{attempt:02d}.json"
    atomic_write_json(path, record)
    return record


def preserve_rejected(path: Path, state_dir: Path, cycle: int, attempt: int) -> Path | None:
    if not path.exists():
        return None
    destination = state_dir / f"rejected-checkpoint-{cycle:04d}-{attempt:02d}.json"
    atomic_write_bytes(destination, path.read_bytes())
    path.unlink(missing_ok=True)
    return destination


def write_escalation(state_dir: Path, state: dict, reason: str) -> None:
    redacted, _ = redact_text(reason)
    atomic_write_json(state_dir / "escalation.json", {
        "schema": 1,
        "timestamp_utc": iso_now(),
        "escalated": True,
        "reason": redacted,
        "last_completed_cycle": state.get("last_completed_cycle"),
        "consecutive_failures": state.get("consecutive_failures"),
        "next_action": "operator review required; restart with --clear-escalation after correcting the cause",
    })


def is_code_path(path: str) -> bool:
    p = Path(path)
    if p.suffix.lower() == ".md" or (p.parts and p.parts[0] == "docs"):
        return False
    return p.suffix.lower() in CODE_SUFFIXES or p.name in CODE_NAMES


def progress_key(before: RepoSnapshot, after: RepoSnapshot, checkpoint: dict,
                 committed: list[str]) -> str:
    meaningful_commit = any(is_code_path(path) for path in committed)
    lineage_artifacts = sorted(
        (item.get("kind"), item["sha256"]) for item in checkpoint["artifact_hashes"]
        if item.get("kind") in qv.TRACKED_LINEAGE_KINDS
    )
    tests = sorted((test["name"], test["exit_code"], sha256_bytes(canonical_json(test["command"])))
                   for test in checkpoint["test_results"])
    payload = {
        "head": after.head if meaningful_commit or before.head != after.head else before.head,
        "lineage": lineage_artifacts,
        "status": checkpoint["status"],
        "tests": tests if checkpoint["status"] in qv.PASS_STATES else [],
    }
    return sha256_bytes(canonical_json(payload))


def finalize_checkpoint(
    *, repo: Path, remote: str, state_dir: Path, state: dict, journal: list[dict],
    before: RepoSnapshot, after: RepoSnapshot, cycle: int, attempt: int,
    result: CommandResult, validated: dict, release_verification: dict | None,
    max_failures: int,
) -> tuple[str, int]:
    checkpoint = validated["checkpoint"]
    if any(entry.get("cycle") == cycle for entry in journal):
        raise ControllerError(f"duplicate-cycle publication refused: {cycle}")
    if after.head != checkpoint["source_sha"]:
        raise ControllerError("source SHA changed before checkpoint publication")
    if checkpoint["status"] in qv.PASS_STATES and after.remote_dev != after.head:
        raise ControllerError("remote dev does not match the passing source SHA")

    committed = committed_files(repo, before.head, after.head)
    previous_lineage = state.get("artifact_lineage", {})
    new_lineage, invalidations = qv.update_artifact_lineage(
        previous_lineage, checkpoint["artifact_hashes"], cycle=cycle)
    if invalidations:
        state.setdefault("invalidated_qualifications", []).extend(invalidations)

    journal_entry = {
        "schema": 1,
        "cycle": cycle,
        "timestamp_utc": iso_now(),
        "before_sha": before.head,
        "after_sha": after.head,
        "remote_dev": after.remote_dev,
        "remote_main": after.remote_main,
        "status": checkpoint["status"],
        "next_task": checkpoint["next_task"],
        "evidence": checkpoint["evidence"],
        "checkpoint_sha256": validated["fingerprint"],
        "log": str(result.log_path),
        "log_sha256": sha256_file(result.log_path),
        "attempt": attempt,
        "manifest_sha256": release_verification.get("manifest_sha256") if release_verification else None,
    }
    # Write both pending records first. If the process dies after the journal
    # append but before checkpoint replacement, startup finishes the exact pair.
    atomic_write_json(state_dir / "pending-journal.json", journal_entry)
    atomic_write_json(state_dir / "pending-checkpoint.json", checkpoint)
    append_jsonl(state_dir / "journal.jsonl", journal_entry)
    journal.append(journal_entry)
    atomic_write_json(state_dir / "checkpoint.json", checkpoint)
    (state_dir / "pending-checkpoint.json").unlink(missing_ok=True)
    (state_dir / "pending-journal.json").unlink(missing_ok=True)

    state["last_completed_cycle"] = cycle
    state["remote_main"] = after.remote_main
    state["artifact_lineage"] = new_lineage
    state["in_progress"] = None
    state["updated_at_utc"] = iso_now()
    if checkpoint["status"] == "FAIL":
        state["consecutive_failures"] = int(state.get("consecutive_failures", 0)) + 1
    elif checkpoint["status"] in qv.PASS_STATES:
        state["consecutive_failures"] = 0

    previous_key = state.get("last_progress_key")
    current_key = progress_key(before, after, checkpoint, committed)
    if previous_key == current_key:
        state["stalled_cycles"] = int(state.get("stalled_cycles", 0)) + 1
    else:
        state["stalled_cycles"] = 0
        state["last_progress_key"] = current_key

    if checkpoint["status"] in qv.PASS_STATES:
        predecessor = {
            "schema": 1,
            "cycle": cycle,
            "source_sha": checkpoint["source_sha"],
            "status": checkpoint["status"],
            "artifact_hashes": checkpoint["artifact_hashes"],
            "checkpoint_sha256": validated["fingerprint"],
            "preserved_at_utc": iso_now(),
            "note": "Challengers that fail do not replace this qualified predecessor.",
        }
        atomic_write_json(state_dir / "qualified-predecessor.json", predecessor)

    if release_verification is not None:
        atomic_write_json(state_dir / "independent-verification.json", release_verification)

    atomic_write_json(state_dir / "state.json", state)
    print(json.dumps(journal_entry, sort_keys=True), flush=True)

    if release_verification and release_verification.get("ready_for_operator_review"):
        print("READY_FOR_OPERATOR_REVIEW (INDEPENDENTLY VERIFIED; production disabled)", flush=True)
        return "READY", 0
    if state.get("consecutive_failures", 0) >= max_failures:
        state["escalated"] = True
        write_escalation(state_dir, state, "repeated accepted FAIL checkpoints")
        atomic_write_json(state_dir / "state.json", state)
        print("ESCALATED: repeated failure threshold reached; operator review required", flush=True)
        return "ESCALATED", 3
    if state.get("stalled_cycles", 0) >= 2:
        print("NO_PROGRESS: reached stall threshold; preserve state, investigate blockers", flush=True)
        return "STALL", 2
    return "CONTINUE", 0


def validate_candidate(candidate_path: Path, *, repo: Path, cycle: int, before: RepoSnapshot,
                       after: RepoSnapshot, committed: list[str], new_dirty: list[str],
                       allowed_roots: tuple[Path, ...]) -> dict:
    if not candidate_path.is_file():
        raise CheckpointRejected("agent did not write the candidate checkpoint")
    try:
        record = json.loads(candidate_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CheckpointRejected("candidate checkpoint is not valid JSON") from exc
    try:
        return qv.validate_checkpoint(
            record, repo=repo, expected_cycle=cycle, allowed_roots=allowed_roots,
            actual_head=after.head, remote_dev=after.remote_dev, before_head=before.head,
            committed_files=committed, new_dirty_files=new_dirty,
        )
    except qv.QualificationError as exc:
        raise CheckpointRejected(str(exc)) from exc


def verify_requested_release(validated: dict, *, repo: Path, after: RepoSnapshot,
                             allowed_roots: tuple[Path, ...]) -> dict | None:
    checkpoint = validated["checkpoint"]
    if not checkpoint.get("ready_for_operator_review"):
        return None
    manifest_raw = checkpoint.get("release_manifest")
    try:
        manifest_path = qv.safe_file(repo, manifest_raw, allowed_roots)
        result = qv.verify_release_candidate(
            manifest_path, repo=repo, source_sha=after.head,
            remote_dev=after.remote_dev, remote_main=after.remote_main,
            allowed_roots=allowed_roots,
        )
    except qv.QualificationError as exc:
        raise CheckpointRejected(f"release readiness rejected: {exc}") from exc
    if not result.get("ready_for_operator_review"):
        detail = "; ".join(result.get("errors", [])[:8]) or "mandatory gates are incomplete"
        raise CheckpointRejected(f"release readiness rejected by independent verifier: {detail}")
    return result


def run_loop(args: argparse.Namespace) -> int:
    repo = args.repo.resolve()
    ensure_not_recursive()
    check_repo(repo)
    if args.max_cycles < 0 or args.max_stalls < 1 or args.max_attempts < 1 or args.max_failures < 1:
        raise ControllerError("cycle, stall, attempt and failure limits must be valid")
    if args.timeout < 1:
        raise ControllerError("timeout must be positive")
    agent_argv = shlex.split(args.agent_cmd)
    if not agent_argv:
        raise ControllerError("agent command cannot be empty")
    allowed_roots = tuple(path.resolve() for path in args.artifact_root)
    for root in allowed_roots:
        if not root.is_dir():
            raise ControllerError(f"artifact root does not exist: {root}")

    state_dir = prepare_state_dir(repo)
    with WorktreeLock(state_dir, repo):
        snapshot = snapshot_repo(repo, args.remote)
        if snapshot.head != snapshot.remote_dev:
            raise ControllerError(
                "local dev HEAD does not match verified remote dev; reconcile before starting")
        journal_path = state_dir / "journal.jsonl"
        journal = load_journal(journal_path)
        recovered_publications = recover_pending_publication(state_dir, journal)
        state_path = state_dir / "state.json"
        state = load_controller_state(state_path, snapshot.remote_main, journal)
        for recovered_checkpoint, recovered_entry in recovered_publications:
            recovered_cycle = recovered_entry["cycle"]
            state["last_completed_cycle"] = max(state["last_completed_cycle"], recovered_cycle)
            state["in_progress"] = None
            if recovered_entry.get("remote_main"):
                state["remote_main"] = recovered_entry["remote_main"]
            lineage, invalidations = qv.update_artifact_lineage(
                state.get("artifact_lineage", {}), recovered_checkpoint.get("artifact_hashes", []),
                cycle=recovered_cycle)
            state["artifact_lineage"] = lineage
            if invalidations:
                state.setdefault("invalidated_qualifications", []).extend(invalidations)
            atomic_write_json(state_path, state)
        if args.clear_escalation:
            state["escalated"] = False
            state["consecutive_failures"] = 0
            state["stalled_cycles"] = 0
            state["remote_main"] = snapshot.remote_main
            atomic_write_json(state_path, state)
        elif state.get("escalated"):
            raise ControllerError("controller is escalated; inspect escalation.json and use --clear-escalation")

        previous_external = read_json(state_dir / "checkpoint.json", missing_ok=True)
        cycles_run = 0
        while args.max_cycles == 0 or cycles_run < args.max_cycles:
            before = snapshot_repo(repo, args.remote)
            if before.head != before.remote_dev:
                raise ControllerError("remote dev moved or local HEAD changed; reconcile before continuing")
            if state.get("remote_main") not in (None, before.remote_main):
                raise ControllerError("remote main changed since the previous checkpoint")
            cycle = max(state.get("last_completed_cycle", 0),
                        journal[-1]["cycle"] if journal else 0) + 1
            if any(entry.get("cycle") == cycle for entry in journal):
                raise ControllerError(f"duplicate-cycle publication refused: {cycle}")
            candidate_path = state_dir / f"checkpoint.candidate.{cycle:04d}.json"
            last_error: str | None = None
            starting_attempt = 1
            recovered = state.get("in_progress")
            if isinstance(recovered, dict) and recovered.get("cycle") == cycle:
                starting_attempt = int(recovered.get("attempt", 1))
                if candidate_path.exists():
                    try:
                        after = snapshot_repo(repo, args.remote)
                        detect_concurrent_change(repo, before, after, args.remote)
                        committed = committed_files(repo, before.head, after.head)
                        new_dirty = sorted(set(after.dirty) - set(before.dirty))
                        validated = validate_candidate(
                            candidate_path, repo=repo, cycle=cycle, before=before, after=after,
                            committed=committed, new_dirty=new_dirty, allowed_roots=allowed_roots)
                        verification = verify_requested_release(
                            validated, repo=repo, after=after, allowed_roots=allowed_roots)
                        log_path = Path(recovered.get("log_path", state_dir / f"cycle-{cycle:04d}.log"))
                        if not log_path.is_file():
                            raise CheckpointRejected("recovered attempt log is missing")
                        result = CommandResult(0, "", log_path, 0, False)
                        _, code = finalize_checkpoint(
                            repo=repo, remote=args.remote, state_dir=state_dir, state=state,
                            journal=journal, before=before, after=after, cycle=cycle,
                            attempt=starting_attempt, result=result,
                            validated=validated, release_verification=verification,
                            max_failures=args.max_failures)
                        return code
                    except (ControllerError, qv.QualificationError) as exc:
                        last_error = f"interrupted attempt recovery failed: {exc}"
                        preserve_rejected(candidate_path, state_dir, cycle, starting_attempt)
                        record_failure(state_dir, cycle, starting_attempt, last_error, None)
                        state["consecutive_failures"] = int(state.get("consecutive_failures", 0)) + 1
                        state["in_progress"] = None
                        atomic_write_json(state_path, state)
                        starting_attempt += 1
                else:
                    last_error = "controller interrupted before candidate checkpoint was written"
                    record_failure(state_dir, cycle, starting_attempt, last_error, None)
                    state["consecutive_failures"] = int(state.get("consecutive_failures", 0)) + 1
                    state["in_progress"] = None
                    atomic_write_json(state_path, state)
                    starting_attempt += 1

            if starting_attempt > args.max_attempts:
                state["escalated"] = True
                write_escalation(state_dir, state, last_error or "bounded retries exhausted")
                atomic_write_json(state_path, state)
                print("ESCALATED: bounded retries exhausted; operator review required", flush=True)
                return 3

            outcome, code = "CONTINUE", 0
            for attempt in range(starting_attempt, args.max_attempts + 1):
                before = snapshot_repo(repo, args.remote)
                if before.head != before.remote_dev:
                    raise ControllerError("local dev is no longer published at remote dev")
                candidate_path.unlink(missing_ok=True)
                log_path = state_dir / f"cycle-{cycle:04d}-attempt-{attempt:02d}.log"
                state["in_progress"] = {
                    "cycle": cycle, "attempt": attempt, "before": before.to_dict(),
                    "log_path": str(log_path), "started_at_utc": iso_now(),
                    "pid": os.getpid(),
                }
                atomic_write_json(state_path, state)
                instruction = prompt(repo, candidate_path, cycle, previous_external,
                                     attempt, last_error)
                result = run_agent(agent_argv, repo, instruction, log_path, args.timeout)
                try:
                    after = snapshot_repo(repo, args.remote)
                    detect_concurrent_change(repo, before, after, args.remote)
                    if result.timed_out:
                        raise CheckpointRejected(f"agent timed out after {args.timeout}s")
                    if result.returncode:
                        raise CheckpointRejected(f"agent exited with status {result.returncode}")
                    committed = committed_files(repo, before.head, after.head)
                    new_dirty = sorted(set(after.dirty) - set(before.dirty))
                    if any(path in before.dirty for path in new_dirty):
                        raise ControllerError("concurrent edit to pre-existing worktree content")
                    validated = validate_candidate(
                        candidate_path, repo=repo, cycle=cycle, before=before, after=after,
                        committed=committed, new_dirty=new_dirty, allowed_roots=allowed_roots)
                    verification = verify_requested_release(
                        validated, repo=repo, after=after, allowed_roots=allowed_roots)
                except (CheckpointRejected, ControllerError, qv.QualificationError) as exc:
                    last_error = str(exc)
                    conflict = isinstance(exc, ControllerError) and not isinstance(exc, CheckpointRejected)
                    preserve_rejected(candidate_path, state_dir, cycle, attempt)
                    record_failure(state_dir, cycle, attempt, last_error, log_path, conflict=conflict)
                    state["consecutive_failures"] = int(state.get("consecutive_failures", 0)) + 1
                    state["in_progress"] = None
                    atomic_write_json(state_path, state)
                    if conflict:
                        state["escalated"] = True
                        write_escalation(state_dir, state, last_error)
                        atomic_write_json(state_path, state)
                        raise ControllerError(last_error) from exc
                    continue

                outcome, code = finalize_checkpoint(
                    repo=repo, remote=args.remote, state_dir=state_dir, state=state,
                    journal=journal, before=before, after=after, cycle=cycle,
                    attempt=attempt, result=result, validated=validated,
                    release_verification=verification,
                    max_failures=args.max_failures)
                previous_external = validated["checkpoint"]
                break
            else:
                state["escalated"] = True
                write_escalation(state_dir, state, last_error or "bounded retries exhausted")
                atomic_write_json(state_path, state)
                print("ESCALATED: bounded retries exhausted; operator review required", flush=True)
                return 3

            cycles_run += 1
            if outcome in ("READY", "ESCALATED", "STALL"):
                return code

        print("PAUSED: cycle budget exhausted; rerun with the same worktree to resume", flush=True)
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--agent-cmd", required=True,
                        help="Existing coding agent command reading prompt on stdin, e.g. 'codex exec -'")
    parser.add_argument("--remote", default="origin", help="Remote used for verified dev/main publication")
    parser.add_argument("--max-cycles", type=int, default=8,
                        help="Number of sequential cycles; 0 means unbounded (external supervisor recommended)")
    parser.add_argument("--max-stalls", type=int, default=2)
    parser.add_argument("--max-attempts", type=int, default=2)
    parser.add_argument("--max-failures", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--artifact-root", action="append", type=Path, default=[],
                        help="Additional authorized root for large evidence/artifact files")
    parser.add_argument("--clear-escalation", action="store_true",
                        help="Clear an operator-resolved escalation before resuming")
    args = parser.parse_args(argv)
    try:
        return run_loop(args)
    except (OSError, ControllerError, qv.QualificationError, ValueError, json.JSONDecodeError) as exc:
        message, _ = redact_text(str(exc))
        print(f"DEVELOPMENT LOOP HOLD: {message}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
