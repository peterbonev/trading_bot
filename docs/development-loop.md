# Supervised development-loop and independent qualification verifier

The automatic development loop is a foreground controller, not a daemon and not
an authorization to trade. It runs one bounded coding-agent session at a time in
the linked `dev` worktree. A coding agent may propose changes and write a
cycle candidate, but it cannot certify release readiness or authorize promotion,
broker access or order submission.

## Components

- `scripts/development_loop.py` owns worktree locking, remote reconciliation,
  agent execution, bounded retries, redacted logs, journal/checkpoint/state
  publication and stop conditions.
- `scripts/qualification_verifier.py` independently validates checkpoint
  structure, source/remote bindings, artifact hashes, release-manifest gates and
  gate dependencies. It is also usable as a standalone CLI:

```sh
python3 scripts/qualification_verifier.py \
  --repo . \
  --manifest .agent-loop/release-candidate.json \
  --source-sha "$(git rev-parse HEAD)" \
  --remote-dev "$(git ls-remote origin refs/heads/dev | cut -f1)" \
  --remote-main "$(git ls-remote origin refs/heads/main | cut -f1)"
```

- `tests/test_development_loop.py` exercises the controller with a disposable
  local bare remote and fake adversarial agents.
- `tests/test_qualification_verifier.py` tests malformed, stale, weakened and
  self-authored release evidence.

## Verified controller behavior

1. **Remote reconciliation.** Every cycle queries `git ls-remote` for
   `refs/heads/dev` and `refs/heads/main`. Local `dev` must equal remote
   `dev`; a passing source commit must be published there; local or remote
   `main` changes during a cycle are conflicts.
2. **Worktree ownership.** An advisory flock on
   `.agent-loop/controller.lock` rejects a second controller. An inherited
   `TRADING_BOT_DEVELOPMENT_LOOP_ACTIVE=1` marker rejects recursive launches.
   The controller also rejects unresolved merge/rebase markers,
   `index.lock`, duplicate `dev` worktree ownership and modifications to
   pre-existing dirty files.
3. **Copy-on-write checkpoints.** Agents write
   `.agent-loop/checkpoint.candidate.NNNN.json`. The prior accepted
   `.agent-loop/checkpoint.json` stays intact until validation and publication
   succeed. Journal, pending checkpoint and final checkpoint writes use fsync,
   same-directory temporary files and atomic replacement. A pending publication
   is completed idempotently on restart.
4. **Bounded retries and escalation.** Each cycle has at most
   `--max-attempts` attempts. Repeated technical failures or accepted
   `FAIL` checkpoints write `.agent-loop/escalation.json` and stop until an
   operator resolves the cause and explicitly uses `--clear-escalation`.
5. **Fail-closed logs.** Complete agent output is preserved with credential-like
   headers, tokens, URLs and private-key blocks redacted. Failure records bind
   the redacted log SHA-256.
6. **Predecessor preservation.** A qualified predecessor is recorded only from
   published `PASS`/`COMPONENT PASS` checkpoints. Failed challengers do not
   replace it.
7. **Artifact lineage.** Model, normalizer, corpus, calibration and risk-policy
   hashes are tracked across cycles. A changed hash records affected downstream
   gates (M01-M12 as applicable) in `state.json`; old gate evidence that still
   binds the prior hash is rejected by the verifier.

## Checkpoint contract (schema 1)

An accepted checkpoint contains:

| Field | Requirement |
| --- | --- |
| `schema` | integer `1` |
| `cycle` | exact controller-reserved cycle number |
| `status` | `PASS`, `COMPONENT PASS`, `FAIL`, `HOLD`, `BLOCKED`, `UNVERIFIED` or `NOT EXECUTED` |
| `source_sha` | full lowercase 40-hex commit equal to local HEAD and remote `dev` |
| `commit_sha` | source SHA for passing checkpoints |
| `next_task` / `summary` | specific non-empty strings |
| `generated_at` | timezone-aware, fresh ISO-8601 timestamp |
| `evidence` | existing repository/artifact-root file locations |
| `artifact_hashes` | `{path, sha256[, id, kind]}` matching the files on disk |
| `test_results` | `{name, command[], exit_code, source_sha, evidence}` |
| `modified_files` | exact committed path set for passing checkpoints |
| `blocked_gates` | optional `{gate, reason}` entries using M00-M12 |
| `ready_for_operator_review` | boolean request only; never proof |
| `release_manifest` | required path when requesting operator review |

`PASS`/`COMPONENT PASS` needs at least one executed test result with zero
exit codes, no new uncommitted worktree changes and remote publication.
Contradictory declarations (for example, PASS plus a nonzero test exit) are
rejected and preserved as rejected evidence.

## Release manifest and gate evidence

A readiness request must reference a `TBRC-MANIFEST-1` JSON object containing:

- exact `source_sha`, release ID, author and fresh timestamp;
- hash-verified artifacts covering model, normalizer, corpus, calibration,
  risk policy, feature ABI and native binary;
- all M00-M12 gate records, each with an independent verifier identity, exact
  evidence file hash and evidence object using schema `TBGATE-EVIDENCE-1`;
- evidence inputs bound to every manifest artifact family that can invalidate
  that gate;
- non-empty successful checks with per-check log paths and SHA-256 hashes;
- gate-specific requirement records. M01 and M06 enforce the frozen coverage,
  XAU/USD accuracy, non-regression, utility, disaster and execution-safety
  thresholds; M09 rejects virtualized physical qualification; M10 requires no
  order authority; M11 requires account-specific demo-only authorization and no
  production credentials; M12 keeps production activation and main promotion
  disabled.

Missing, corrupt, stale, self-authored, duplicate, mismatched or dependency-
inconsistent evidence causes a HOLD. The verifier does not execute arbitrary
agent-supplied shell commands and does not establish real-market profitability
or production authorization. A valid matrix permits only the terminal state
`READY_FOR_OPERATOR_REVIEW`; an independent operator must still review the
immutable source, data, model, hardware, shadow and demo evidence. Production
deployment, `main` promotion, broker login and real-money orders require
separate explicit authorization.

## Commands

```sh
python3 -m unittest -v tests.test_qualification_verifier tests.test_development_loop
python3 scripts/development_loop.py \
  --repo /tmp/trading_bot-dev-20261218 \
  --agent-cmd 'codex exec -' \
  --max-cycles 1
```

Exit codes: `0` paused at cycle budget or independently verified operator
review; `1` fail-closed HOLD/conflict/escalated state on restart; `2`
NO_PROGRESS threshold; `3` bounded retry or repeated-failure escalation.

