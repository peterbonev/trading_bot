#!/usr/bin/env python3
"""Supervised, resumable coding-agent loop for dev. Never deploys/trades.

The caller supplies an installed coding-agent CLI, e.g. --agent-cmd 'codex exec -'.
The runner itself NEVER starts a daemon, accesses broker credentials, merges
branches, or claims production qualification. Run it in a dedicated linked
worktree; use an external service manager for persistence across sessions.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
import shlex
import subprocess
import sys

REQUIRED = ("AGENTS.md", "SKILLS.md", "IMPLEMENTATION_PLAN.md")
STATES = {"PASS", "COMPONENT PASS", "FAIL", "HOLD", "BLOCKED", "UNVERIFIED", "NOT EXECUTED"}


def command(argv: list[str], cwd: Path, *, input_text: str | None = None,
            timeout: int = 3600) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=cwd, input=input_text, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          check=False, timeout=timeout)


def git(repo: Path, *args: str) -> str:
    p = command(["git", *args], repo, timeout=30)
    if p.returncode:
        raise RuntimeError(f"git {' '.join(args)} failed: {p.stdout.strip()}")
    return p.stdout.strip()


def check_repo(repo: Path) -> None:
    if not repo.is_dir() or any(not (repo / name).is_file() for name in REQUIRED):
        raise RuntimeError("Not an Options Trader checkout with all agent instructions")
    branch = git(repo, "branch", "--show-current")
    if branch != "dev":
        raise RuntimeError(f"Refusing branch {branch!r}: linked dev worktree required")
    if git(repo, "rev-parse", "--is-shallow-repository") not in ("true", "false"):
        raise RuntimeError("Git repository unavailable")


def read_checkpoint(path: Path, cycle: int) -> dict:
    if not path.is_file():
        raise RuntimeError("Agent did not write mandatory checkpoint")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError("Invalid checkpoint JSON") from exc
    if not isinstance(record, dict) or record.get("schema") != 1 or record.get("cycle") != cycle:
        raise RuntimeError("Checkpoint schema/cycle mismatch")
    if record.get("status") not in STATES:
        raise RuntimeError("Checkpoint has invalid qualification status")
    if not isinstance(record.get("next_task"), str) or not record["next_task"].strip():
        raise RuntimeError("Checkpoint needs specific next_task")
    if not isinstance(record.get("evidence"), list) or not all(isinstance(s, str) for s in record["evidence"]):
        raise RuntimeError("Checkpoint needs evidence array (empty only if unverified)")
    if record.get("ready_for_operator_review", False) not in (True, False):
        raise RuntimeError("Invalid review flag")
    return record


def prompt(repo: Path, state_path: Path, cycle: int, last: dict | None) -> str:
    previous = json.dumps(last, sort_keys=True) if last else "No previous cycle."
    return f"""You are the development agent operating in {repo}.
Read AGENTS.md, SKILLS.md and IMPLEMENTATION_PLAN.md before changing code.
Use exactly this linked dev worktree. Preserve unrelated edits and user data.
DO NOT merge/promote main, access real trading credentials or submit real
orders. Authorized demo connections require separate account-specific approval.
Production HOLD is non-negotiable. No GitHub Actions.

Execute the first unfinished technically executable step. Recent state:
{previous}

Verify recover18.py first: DSE.18 real training remains BLOCKED until
DSE16/DSE7/DSE8 archives AND 27 missing DSE17 manifest entries are
recovered, and recover18.py returns zero. If still blocked, continue
independent M02 feature/strategy and M03 tasks rather
than inventing model weights, corrupting holdouts or skipping mandatory gates.

Cycle {cycle}: inspect code, implement a bounded meaningful change, run tests,
review regressions, commit/push to dev only if verified and non-conflicting.
Do not claim PASS unless tests actually executed on the exact artifact.
Provide source and numeric proof, provenance and separate blocked gates.

BEFORE EXITING write UTF-8 JSON to {state_path} with exactly these mandatory
fields: schema=1, cycle={cycle}, status (PASS, COMPONENT PASS, FAIL, HOLD,
BLOCKED, UNVERIFIED or NOT EXECUTED), next_task (specific task string),
evidence (array of proof/report paths, can be empty only for unverified).
Optional: blocked_gates, modified_files, commit_sha, test_results,
ready_for_operator_review (boolean). This file is NOT Git qualification.
Set ready_for_operator_review only when an independently reviewed release
gate matrix for the exact source, models and corpora supports it. The loop
will only STOP for manual approval; it cannot authorize production.
Return a concise result; the runner persists the complete log.
"""


def run_loop(args: argparse.Namespace) -> int:
    repo = args.repo.resolve()
    check_repo(repo)
    if args.max_cycles < 0 or args.max_stalls < 1:
        raise RuntimeError("Invalid cycle or stall limits")
    agent_argv = shlex.split(args.agent_cmd)
    if not agent_argv:
        raise RuntimeError("Agent command cannot be empty")
    state_dir = repo / ".agent-loop"
    state_dir.mkdir(exist_ok=True)
    # Explicitly ensure private runtime files are ignored in this worktree.
    # Do not silently modify shared Git config; require tracked .gitignore.
    ignored = command(["git", "check-ignore", "-q", ".agent-loop/state.json"], repo, timeout=10)
    if ignored.returncode != 0:
        raise RuntimeError(".agent-loop/ must be ignored before running the agent")
    state_path = state_dir / "checkpoint.json"
    previous = None
    if state_path.exists():
        previous = json.loads(state_path.read_text(encoding="utf-8"))
    journal = state_dir / "journal.jsonl"
    next_cycle = int(previous.get("cycle", 0)) + 1 if isinstance(previous, dict) else 1
    stalls = 0
    cycles = 0
    while args.max_cycles == 0 or cycles < args.max_cycles:
        cycle = next_cycle + cycles
        check_repo(repo)
        before_head = git(repo, "rev-parse", "HEAD")
        before_status = git(repo, "status", "--porcelain", "--untracked-files=normal")
        before_main = git(repo, "rev-parse", "refs/heads/main") if command(
            ["git", "rev-parse", "--verify", "refs/heads/main"], repo, timeout=10
        ).returncode == 0 else None
        state_path.unlink(missing_ok=True)
        instruction = prompt(repo, state_path, cycle, previous)
        try:
            result = command(agent_argv, repo, input_text=instruction,
                             timeout=args.timeout)
        except subprocess.TimeoutExpired as exc:
            (state_dir / f"cycle-{cycle:04d}.log").write_text(
                str(exc) + "\n", encoding="utf-8")
            raise RuntimeError("Agent timeout: inspect log and recover checkpoint") from exc
        log = state_dir / f"cycle-{cycle:04d}.log"
        log.write_text(result.stdout, encoding="utf-8")
        if result.returncode:
            raise RuntimeError(f"Agent returned {result.returncode}; see {log}")
        check_repo(repo)
        after_head = git(repo, "rev-parse", "HEAD")
        if before_main is not None and git(repo, "rev-parse", "refs/heads/main") != before_main:
            raise RuntimeError("main changed during cycle; review before continuing")
        current = read_checkpoint(state_path, cycle)
        record = {"cycle": cycle, "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                  "before_sha": before_head, "after_sha": after_head,
                  "status": current["status"], "next_task": current["next_task"],
                  "evidence": current["evidence"], "log": str(log)}
        with journal.open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(record, sort_keys=True) + "\n")
        print(json.dumps(record, sort_keys=True), flush=True)
        if current.get("ready_for_operator_review"):
            print("READY_FOR_OPERATOR_REVIEW (UNVERIFIED BY RUNNER); production disabled")
            return 0
        # Progress can include tracked modifications pending a later commit.
        changed = git(repo, "status", "--porcelain", "--untracked-files=normal")
        if after_head == before_head and changed == before_status:
            stalls += 1
        else:
            stalls = 0
        if stalls >= args.max_stalls:
            print("NO_PROGRESS: reached stall threshold; preserve state, investigate blockers")
            return 2
        previous = current
        cycles += 1
    print("PAUSED: cycle budget exhausted; rerun with the same worktree to resume")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--agent-cmd", required=True,
                        help="Existing coding agent command reading prompt on stdin, e.g. 'codex exec -'")
    parser.add_argument("--max-cycles", type=int, default=8,
                        help="Number of sequential cycles; 0 means unbounded (external supervisor recommended)")
    parser.add_argument("--max-stalls", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=3600)
    args = parser.parse_args(argv)
    try:
        return run_loop(args)
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"DEVELOPMENT LOOP HOLD: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
