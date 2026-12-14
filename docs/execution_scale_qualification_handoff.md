# A4.13A.169A.12h.8e.7q.6o — scaled execution qualification

Dev only; architecture frozen. No market data acquisition, broker authentication,
orders, NN fitting or production activation.

## Executed storage qualification

Recovered seven exact predecessor Python source blobs using GitHub connector.
Local hashes matched the repository before modification. Direct Git checkout
failed DNS; ProductOS execution refused because available credits were exhausted.
Native dependency closure and complete CMake build remain blocked.

The combined journal now uses a bounded 65536-byte read buffer over a duplicate
of the already locked descriptor; the writer remains unbuffered. The explicit
allow_missing_successor mode requires a reviewed successor and accepts only the
exact old prefix or one exact complete successor. Session uses this mode to avoid
a second full scan when a prepared head survives interruption. Default strict
successor behavior is unchanged. No wire schema change, no extra journal, no
removed or deferred fsync, no new runtime/trading authorization.

Local tests: 19/19 PASS, consisting of the 12 predecessor external-head tests
and seven recovery-scale regression tests. Predecessor test blob verified
b5855bb7f8710580fd3d5de531e329644dee16f9.
Six actual child process exits, injected directory/journal sync failures,
lock ownership across read-buffer close, pending old/new states, malformed
and extra tails, strict successor refusal and exact append after crossing
the read buffer boundary. Fault injection is software-level, not a physical
disk failure or power-cut experiment.

Exact new tested blob hashes:
- b1d2b63850159f4d9dd8e4643930bb24a703c7f7 combined_execution_journal.py
- eb205a58db76b901f84f25f46097faa6a5030350 external_execution_head.py
- 02e0194851bd749c944478e36015b742743093ff recovery_scale_test.py

From training/:
    python3 -m unittest -v external_execution_head_test recovery_scale_test
    python3 external_execution_head_bench.py --events 100000 --root /path/to/test/filesystem

100,000 synthetic execution events: 33,333 complete orders/positions and one
final pending intent. Both runs completed the append and full reopen assertions,
all five fsync calls per event retained. Container /tmp uses overlay, /dev/shm
is volatile tmpfs. Single runs; physical power-loss durability is NOT established.

| Storage | append seconds | events/s | p50 ms | p95 ms | p99 ms | max ms | reopen seconds | peak RSS KiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| overlay filesystem |210.823693|474.329990|1.949950|2.927006|4.993972|78.778252|6.421193|153248|
| tmpfs |19.028026|5255.405777|0.163345|0.318928|0.506189|67.342015|5.245519|153316|

Both journal sizes 45511319 bytes, head size 268 bytes. RSS includes status
reconstruction and latency sorting. No claim of bounded inventory RAM.

Matched 10,000-event tmpfs journal, identical status and head:
baseline reopen + status 2.254683 and 2.169502 s; buffered 0.685734 and
0.730862 s, means 2.212092 and 0.708298 s, 3.12x faster.
This measures recovery, not durable append optimization. The five publication
barriers are preserved. No controlled append-latency improvement claimed.

## Native integration additions (not qualified)

The existing CMake test behavior_native_stream_replay now exercises both
V1 and V2 writer paths against the actual native lifecycle fixture. Added
V2 byte layout, local/parent exit ordinals (4/1004 despite duplicate timestamp),
updates, fill, cost and net checks, two directions, bad digest/binding/torn input
and parent ordinal overflow refusal. C test source blob
f027055a37df9b10af03e2b44f85a2f60e27814b. It has NOT been compiled or run
in this stage. No claim of full native V2 receipt qualification.

New training/ctrader_ratio_diagnostic.py (blob
71dba75655d471b3fe96e54f151e9ac900898b4f) chains the existing pinned diagnostic
M1/H1 parity to provider_ratio_qualification.replay for BID, ASK, midpoint.
It independently pins report, stream, sidecar, calendar, M1/H1 executables
and ratio executable before and after the operation, requires positive
ready counts and full bar/quote counts, emits diagnostic only and never
produces split features, labels or admission evidence. Local py_compile and
a mocked routing/pin rejection check passed; no actual native parity run.
Requires enough calendar-aware history for a ready packet; 101 H1 bars
alone do not guarantee readiness. Fixed diagnostic cadence 60 minutes,
minimum 50, no training or real-market acquisition.

In a complete local checkout, configure with native dependencies including
OpenSSL and the reviewed HyperROOT development revision when exercising the
optional native memory tests. The last documented membership pin is
6b825079f79eb6656185587cdc62cef07a1735c8 (verify current intended pin).
For the ratio/lifecycle gates:
    cmake -S . -B /tmp/tb-build -DBUILD_TESTING=ON -DTB_BUILD_SHADOW=ON
    cmake --build /tmp/tb-build -j
    ctest --test-dir /tmp/tb-build -N
    ctest --test-dir /tmp/tb-build --output-on-failure -R '^(dynamic_native_ratio_component|offline_corpus_qualification_contracts|behavior_native_lifecycle|behavior_paired_quote_lifecycle|behavior_native_stream_replay|native_receipt_assembly_contracts)$'

Ensure all six named tests are actually registered and executed; a zero-test
CTest run is not a pass. Run again with TB_SANITIZE=ON in a distinct build.
Run the actual cTrader diagnostic bridge against locally retained reviewed
capture artifacts:
    python3 training/ctrader_ratio_diagnostic.py --bundle BUNDLE --calendar CALENDAR \
      --m1 /tmp/tb-build/test_real_quote_parity_dump \
      --h1 /tmp/tb-build/test_real_h1_parity_dump \
      --ratio /tmp/tb-build/test_dynamic_ratio_dump --pins REVIEWED_PINS_JSON

Pins must be independently reviewed, not freshly trusted from unreviewed
capture inputs. No acquisition or authorization performed in this stage.

## Checkpoint

EXTERNAL_HEAD_COMPONENT_PASS — PROCESS_DEATH_REGRESSION_PASS —
RECOVERY_19_PASS — OVERLAY_100K_SYNTHETIC_PASS — TMPFS_100K_SYNTHETIC_PASS —
BUFFERED_RECOVERY_PASS — NATIVE_DEPENDENCY_HOLD — CTRADER_RATIO_NATIVE_HOLD —
NATIVE_V2_LIFECYCLE_HOLD — DURABLE_APPEND_OPTIMIZATION_HOLD —
PHYSICAL_STORAGE_FAILURE_HOLD — BROKER_RECONCILIATION_HOLD —
ADMISSION_HOLD — DATA_HOLD — TRAINING_HOLD — ECONOMIC_HOLD —
DEMO_EXECUTION_HOLD — PRODUCTION_HOLD.

Next 7q.6p: complete native dependency build, run all six gates, execute cTrader
ratio and V2 receipt checks; optimize durable append only without altering
the publication ordering or five barriers; independently qualify physical
storage failures and compare broker-position snapshots on local hardware.
