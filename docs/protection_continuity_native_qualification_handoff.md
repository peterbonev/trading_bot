# 7q.6r — native lifecycle and protection continuity handoff

Development only; architecture frozen. No market data acquisition, broker authentication, order submission, NN training, or production activation.

## Native integration qualification

Source baseline: e2e05fd3e45c98754715c2ecaab062125dfa62a3.
The exact 55-file dependency closure was reconstructed locally using the repository connector. Each file matched its Git blob SHA-1. The committed inventory is training/native_lifecycle_source_manifest.json (24 C implementations, 28 headers, three test drivers). No native stubs or replacement implementations were used.

Compiler: GCC 14.2.0. C11, -Wall -Wextra -Wpedantic -Werror -ffp-contract=off -UNDEBUG; link libm and libcrypto. Both -O2 and -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie -no-pie were tested. ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 and UBSAN_OPTIONS=halt_on_error=1.

| Executable | Optimized | Sanitized |
|---|---|---|
| behavior_lifecycle_test | PASS | PASS |
| behavior_paired_replay_test | PASS | PASS |
| behavior_stream_replay_test | PASS | PASS |

This validates synthetic four-arm lifecycle, immutable benchmark, acknowledged revisions, unknown/rejected acknowledgement, mirrored quote priority, stream anchor, V1 and V2 receipt production, receipt parent sequence and cost/fill fields, rejection of malformed inputs. No sanitizer errors observed. All six executable runs exited zero.

Reproduce on Linux from an exact recovered subset (or a checkout matching the manifest); select only the manifest's C implementation paths, not all source files in the full repository. Example Python command to check the pinned inventory:

```sh
python3 - <<'PY'
import hashlib,json,pathlib
m=json.load(open('training/native_lifecycle_source_manifest.json'))
for f in m['files']:
    b=pathlib.Path(f['path']).read_bytes()
    assert len(b)==f['bytes'] and hashlib.sha1(b'blob '+str(len(b)).encode()+b'\\0'+b).hexdigest()==f['git_blob'], f['path']
print('55/55 exact native files')
PY
```

Direct Git checkout and cloud execution remain unavailable in this environment (DNS and exhausted ProductOS credits respectively). The three native drivers ran via direct GCC linkage, not the repository CMake/CTest entry point. The full seven-test CMake gate remains HOLD; no repository-wide build is claimed.

## Protection continuity

New training/protection_checkpoint_migration.py and updated durable_protection_journal.py implement reviewed checkpoint migration. A strict execution source prefix is independently reconstructed using the actual allocation cursor. Reviewed old and new watermark bindings, roster hashes, protection heads, source identity and interval evidence are checked. Surviving positions preserve confirmed SL/TP and revisions, retired positions are removed, newly opened positions need independently reviewed protection. Used amendment IDs survive successive migrations. Unknown/pending amendments, unresolved execution, overlapping watermark, modified history and wrong predecessor heads fail closed. Migration record can be exclusively created, file-fsynced and directory-fsynced; canonical replay requires an independently retained pin. New TBPROTECTIONBIND02 binds the migration digest; V1 generation remains compatible.

Executed python3 -m unittest -v protection_checkpoint_migration_test: 11/11 PASS, 0.319 s. Tests included two migrations, partial/full close, duplicate amendment ID refusal, reopen, exact snapshot reconciliation, durable transition pin, and pending predecessor refusal. Source and tests were recovered/verified against their Git blobs. This is a fixed-checkpoint offline handoff, not automatic live interleaving. There is no atomic active-generation pointer or automatic recovery across partial successor pair creation. Independently reviewed manifests, interval evidence, old generation artifacts and pins must be retained. No actual broker snapshot authenticity is established. Prior regression results are not rerun here.

## Optimized 100K publication

Reexecuted the existing external_execution_head_bench.py, with exact source from the baseline including prior prepare optimization. 100,000 synthetic events per environment, 33,333 positions, 45,511,319 journal bytes, 268 head bytes. Reopened and checked sequence, position count, and committed heads. Five synchronization barriers retained.

| Metric | Container filesystem | tmpfs |
|---|---:|---:|
| append seconds | 173.834342409 | 15.692026916 |
| events/s | 575.260323 | 6372.663043 |
| p50 ms | 1.651111 | 0.146885 |
| p95 ms | 2.157223 | 0.221024 |
| p99 ms | 3.059567 | 0.294782 |
| max ms | 120.705361 | 41.159873 |
| reopen and status seconds | 5.523900079 | 5.275739512 |
| peak RSS KiB | 153324 | 153112 |

Prior filesystem run 474.33 events/s; observed increase 21.3%. Prior p99 4.994 ms; observed decrease 38.7%. Maximum latency increased, so worst-case latency is not improved. Separate runs, not controlled physical SSD benchmark. tmpfs is volatile. Physical hardware qualification, power-loss and controller fault testing remain HOLD.

## Checkpoint

Native synthetic lifecycle: PASS.
Native V2 receipt synthetic generation: PASS.
Protection checkpoint migration and synthetic reconciliation: PASS.
Optimized 100K filesystem and tmpfs: PASS.
Full repository CMake gate: HOLD.
Authenticated broker reconciliation: HOLD.
Physical SSD qualification: HOLD.
NN training and production: HOLD.

Next 7q.6s: full seven-test CMake execution in clean local checkout, native V2 receipt consumption into execution reconciliation with independent evidence, durable active-generation pointer and restart across migration publication, physical SSD fault and performance qualification, real historical data only on approved local machine.
